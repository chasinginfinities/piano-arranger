"""End-to-end staged audio pipeline:

Stage 1: Acquire & Normalize   (YouTube/Spotify/local audio -> decoded WAV)
Stage 2: Separate & Beat-Track (Demucs stems + elastic BeatGrid `beats.json`)
Stage 3: Raw Extraction        (unquantized `RawTranscription` `raw_transcription.json`)
Stage 4: Smart Quantize        (rubato-aware metrical quantization -> clean `LeadSheet`)
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..midi_io import load_midi_leadsheet
from ..models import LeadSheet, TimeSignature
from .beats import BeatGrid
from .quantize import QuantizeOptions, QuantizeReport, quantize_transcription
from .sources import (
    decode_to_mono_wav,
    find_afconvert,
    find_ffmpeg,
    find_yt_dlp,
    read_mono_wav,
    resolve_audio_source,
    write_mono_wav,
)
from .stems import (
    SeparatedStems,
    find_basic_pitch,
    find_demucs,
    separate_stems_demucs,
    transcribe_midi_basic_pitch,
)
from .transcription import RawTranscription, extract_raw_transcription
from .vocal import has_librosa


@dataclass(frozen=True)
class AudioToolStatus:
    afconvert: Optional[str]
    ffmpeg: Optional[str]
    yt_dlp: Optional[str]
    demucs: Optional[str]
    librosa_pyin: bool
    basic_pitch: Optional[str]
    can_decode_local_audio: bool
    can_ingest_youtube: bool
    can_ingest_spotify: bool
    recommended_next_install: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def get_audio_tool_status() -> AudioToolStatus:
    af = find_afconvert()
    ff = find_ffmpeg()
    yt = find_yt_dlp()
    dm = find_demucs()
    lb = has_librosa()
    bp = find_basic_pitch()

    tips: List[str] = []
    if not yt:
        tips.append("pip install yt-dlp  (enables YouTube & Spotify link ingestion)")
    if not ff and not af:
        tips.append("brew install ffmpeg  (enables MP3/M4A/FLAC/OGG decoding)")
    elif not ff:
        tips.append("brew install ffmpeg  (optional on macOS; adds OGG/Opus/WebM decoding)")
    if not dm:
        tips.append("pip install demucs  (isolates singer vocals from accompaniment for accurate vocal melodies)")
    if not lb:
        tips.append("pip install librosa soundfile  (enables Viterbi-smoothed pYIN vocal F0 & elastic beat tracking)")

    return AudioToolStatus(
        afconvert=af,
        ffmpeg=ff,
        yt_dlp=" ".join(yt) if yt else None,
        demucs=" ".join(dm) if dm else None,
        librosa_pyin=lb,
        basic_pitch=" ".join(bp) if bp else None,
        can_decode_local_audio=bool(af or ff),
        can_ingest_youtube=bool(yt),
        can_ingest_spotify=bool(yt),
        recommended_next_install=tips,
    )


@dataclass
class AudioIngestOptions:
    """Configuration for ingesting audio/URLs through Stages 1–4."""

    sample_rate: int = 11025
    start_sec: float = 0.0
    duration_sec: Optional[float] = None
    time_signature: Optional[TimeSignature] = None
    tempo_bpm: Optional[float] = None
    key: Optional[str] = None
    quantize_grid: float = 0.25
    quantize_mode: str = "smart"  # "smart", "strict", "nearest"
    vocal_lag: str = "auto"  # "auto", "none", or numeric beats
    beat_backend: str = "auto"  # "auto", "librosa", "dsp_dp", "uniform"
    preserve_rubato_tempo: bool = False
    backend: str = "auto"  # "auto", "dsp", "basic-pitch"
    use_stems: str = "auto"  # "auto", "always", "never"
    vocal_tracker: str = "auto"  # "auto", "pyin", "yin", "skyline"
    stems_dir: Optional[str] = None  # Cache/save separated stems (vocals/bass/other/drums)
    raw_out: Optional[str] = None  # Optional path to save Stage-3 raw_transcription.json
    beats_out: Optional[str] = None  # Optional path to save Stage-2 beats.json
    title: Optional[str] = None


@dataclass
class AudioExtractResult:
    """Structured output of Stages 1–3 (`extract`): unquantized transcription + beat grid + stems."""

    raw: RawTranscription
    source_kind: str
    stems_used: bool
    vocal_tracker_used: str
    duration_sec: float
    stems_paths: Dict[str, str] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)


@dataclass
class AudioIngestResult:
    """Structured output of full Stages 1–4 ingestion including provenance and quantize diagnostics."""

    leadsheet: LeadSheet
    source_kind: str
    backend_used: str
    stems_used: bool
    vocal_tracker_used: str
    duration_sec: float
    stems_paths: Dict[str, str] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)
    raw_transcription: Optional[RawTranscription] = None
    quantize_report: Optional[QuantizeReport] = None


def _slice_samples(samples: List[float], sr: int, start_sec: float, duration_sec: Optional[float]) -> List[float]:
    start_idx = max(0, int(round(max(0.0, start_sec) * sr)))
    if start_idx >= len(samples):
        return []
    if duration_sec is not None and duration_sec > 0:
        end_idx = min(len(samples), start_idx + int(round(duration_sec * sr)))
        return samples[start_idx:end_idx]
    return samples[start_idx:]


def _mix_signals(a: List[float], b: List[float], wa: float = 0.5, wb: float = 0.5) -> List[float]:
    n = max(len(a), len(b))
    out = [0.0] * n
    for i in range(n):
        va = a[i] if i < len(a) else 0.0
        vb = b[i] if i < len(b) else 0.0
        out[i] = va * wa + vb * wb
    return out


def _load_cached_stems(stems_dir: Path) -> Optional[SeparatedStems]:
    v = stems_dir / "vocals.wav"
    o = stems_dir / "other.wav"
    if v.is_file() and o.is_file():
        b = stems_dir / "bass.wav"
        d = stems_dir / "drums.wav"
        p = stems_dir / "piano.wav"
        return SeparatedStems(
            vocals=v,
            bass=b if b.is_file() else None,
            other=o,
            drums=d if d.is_file() else None,
            piano=p if p.is_file() else None,
        )
    return None


def _prepare_audio_and_stems(
    source: str,
    opts: AudioIngestOptions,
    work_dir: Path,
    notes: List[str],
    stems_paths: Dict[str, str],
) -> Dict[str, Any]:
    """Stages 1–2: Resolve source, decode WAV, and optionally separate/reuse Demucs stems."""
    resolved = resolve_audio_source(
        source=source,
        work_dir=work_dir,
        target_sr=opts.sample_rate,
        title_override=opts.title,
    )
    notes.append(f"Resolved {resolved.source_kind} source '{resolved.title}'.")

    samples, sr = read_mono_wav(resolved.wav_path)
    if opts.start_sec > 0 or opts.duration_sec is not None:
        samples = _slice_samples(samples, sr, opts.start_sec, opts.duration_sec)
        sliced_wav = work_dir / "sliced.wav"
        write_mono_wav(samples, sr, sliced_wav)
        working_wav = sliced_wav
        notes.append(
            f"Sliced excerpt starting at {opts.start_sec:.1f}s "
            f"({len(samples) / float(sr):.1f}s analyzed)."
        )
    else:
        working_wav = resolved.wav_path

    dur_sec = round(len(samples) / float(sr), 2) if samples else 0.0

    stems_used = False
    melody_samples: Optional[List[float]] = None
    melody_sr: int = sr
    bass_samples: Optional[List[float]] = None
    harmony_samples: List[float] = samples

    want_stems = opts.use_stems == "always" or (opts.use_stems == "auto" and find_demucs() is not None)
    cached_dir = Path(opts.stems_dir).resolve() if opts.stems_dir else None
    stems: Optional[SeparatedStems] = _load_cached_stems(cached_dir) if cached_dir else None

    if stems is not None:
        notes.append(f"Reused cached vocal/accompaniment stems from {cached_dir}.")
    elif want_stems:
        try:
            demucs_input = working_wav
            if opts.start_sec == 0 and opts.duration_sec is None and resolved.raw_downloaded_path:
                hi_wav = work_dir / "demucs_input_44k_stereo.wav"
                try:
                    decode_to_mono_wav(resolved.raw_downloaded_path, hi_wav, target_sr=44100, channels=2)
                    demucs_input = hi_wav
                except Exception:
                    demucs_input = working_wav

            stems = separate_stems_demucs(demucs_input, work_dir / "stems")
            if cached_dir is not None:
                cached_dir.mkdir(parents=True, exist_ok=True)
                for name, spath in (
                    ("vocals", stems.vocals),
                    ("bass", stems.bass),
                    ("other", stems.other),
                    ("drums", stems.drums),
                ):
                    if spath and spath.is_file():
                        dst = cached_dir / f"{name}.wav"
                        shutil.copy2(spath, dst)
                        stems_paths[name] = str(dst)
                stems = _load_cached_stems(cached_dir) or stems
            notes.append("Separated mix into stems via Demucs (vocals + bass + other; drums dropped).")
        except Exception as exc:
            if opts.use_stems == "always":
                raise
            notes.append(f"Demucs unavailable ({exc}); fell back to direct mix analysis.")

    if stems is not None:
        stems_used = True
        for name, spath in (("vocals", stems.vocals), ("bass", stems.bass), ("other", stems.other)):
            if spath and spath.is_file() and name not in stems_paths:
                stems_paths[name] = str(spath)
        if stems.vocals:
            melody_sr = 22050 if has_librosa() else sr
            v_wav = decode_to_mono_wav(stems.vocals, work_dir / "vocals_mono.wav", target_sr=melody_sr)
            melody_samples, melody_sr = read_mono_wav(v_wav)
            if opts.start_sec > 0 or opts.duration_sec is not None:
                if len(melody_samples) > int((dur_sec + 1.0) * melody_sr):
                    melody_samples = _slice_samples(melody_samples, melody_sr, opts.start_sec, opts.duration_sec)
        if stems.bass:
            b_wav = decode_to_mono_wav(stems.bass, work_dir / "bass_mono.wav", target_sr=sr)
            bass_samples, _ = read_mono_wav(b_wav)
            if len(bass_samples) > int((dur_sec + 1.0) * sr):
                bass_samples = _slice_samples(bass_samples, sr, opts.start_sec, opts.duration_sec)
        if stems.other:
            o_wav = decode_to_mono_wav(stems.other, work_dir / "other_mono.wav", target_sr=sr)
            other_s, _ = read_mono_wav(o_wav)
            if len(other_s) > int((dur_sec + 1.0) * sr):
                other_s = _slice_samples(other_s, sr, opts.start_sec, opts.duration_sec)
            harmony_samples = _mix_signals(other_s, bass_samples or [], 0.65, 0.35) if bass_samples else other_s

    return {
        "resolved": resolved,
        "working_wav": working_wav,
        "samples": samples,
        "sr": sr,
        "dur_sec": dur_sec,
        "stems_used": stems_used,
        "melody_samples": melody_samples,
        "melody_sr": melody_sr,
        "bass_samples": bass_samples,
        "harmony_samples": harmony_samples,
    }


def extract_audio_transcription(
    source: str,
    options: Optional[AudioIngestOptions] = None,
) -> AudioExtractResult:
    """Stages 1–3: Acquire audio, separate stems, track elastic beats, and save unquantized RawTranscription."""
    opts = options or AudioIngestOptions()
    notes: List[str] = []
    stems_paths: Dict[str, str] = {}

    with tempfile.TemporaryDirectory(prefix="piano_arranger_extract_") as tmp:
        prep = _prepare_audio_and_stems(source, opts, Path(tmp), notes, stems_paths)
        resolved = prep["resolved"]
        raw = extract_raw_transcription(
            samples=prep["harmony_samples"],
            sample_rate=prep["sr"],
            title=resolved.title,
            composer=resolved.artist,
            source=resolved.original_source,
            time_signature=opts.time_signature,
            tempo_override=opts.tempo_bpm,
            key_override=opts.key,
            melody_samples=prep["melody_samples"],
            melody_sample_rate=prep["melody_sr"],
            bass_samples=prep["bass_samples"],
            vocal_tracker=opts.vocal_tracker,
            beat_backend=opts.beat_backend,
            stems_used=prep["stems_used"],
        )

        if opts.beats_out:
            raw.beat_grid.save_json(opts.beats_out)
            notes.append(f"Saved elastic BeatGrid ({raw.beat_grid.tracker_used}, {len(raw.beat_grid.beat_times)} beats) to {opts.beats_out}.")
        if opts.raw_out:
            raw.save_json(opts.raw_out)
            notes.append(f"Saved Stage-3 RawTranscription ({len(raw.vocal_notes)} vocal notes) to {opts.raw_out}.")

        notes.append(
            f"Extracted {prep['dur_sec']:.1f}s (beats={raw.beat_grid.tracker_used}, stems={prep['stems_used']}, "
            f"melody={raw.vocal_tracker_used}): key={raw.key}, meter={raw.time_signature}, "
            f"tempo={raw.beat_grid.tempo_bpm:.1f} BPM, measures={raw.num_measures}."
        )
        return AudioExtractResult(
            raw=raw,
            source_kind=resolved.source_kind,
            stems_used=prep["stems_used"],
            vocal_tracker_used=raw.vocal_tracker_used,
            duration_sec=prep["dur_sec"],
            stems_paths=stems_paths,
            notes=notes,
        )


def ingest_audio(
    source: str,
    options: Optional[AudioIngestOptions] = None,
) -> AudioIngestResult:
    """Full Stages 1–4 pipeline: URL/File -> Stems -> Elastic Beats + Raw Extract -> Smart Quantize -> LeadSheet."""
    opts = options or AudioIngestOptions()
    notes: List[str] = []
    stems_paths: Dict[str, str] = {}

    with tempfile.TemporaryDirectory(prefix="piano_arranger_audio_") as tmp:
        work_dir = Path(tmp)
        prep = _prepare_audio_and_stems(source, opts, work_dir, notes, stems_paths)
        resolved = prep["resolved"]
        stems_used = prep["stems_used"]
        dur_sec = prep["dur_sec"]

        # Optional Basic Pitch neural backend (only when explicitly selected or no vocal F0 path)
        use_bp = opts.backend == "basic-pitch" or (
            opts.backend == "auto" and not stems_used and find_basic_pitch() is not None
        )
        if use_bp:
            try:
                bp_mid = transcribe_midi_basic_pitch(prep["working_wav"], work_dir / "basic_pitch")
                lead = load_midi_leadsheet(bp_mid, quantize_grid=opts.quantize_grid, title=resolved.title)
                lead.composer = resolved.artist
                lead.source = resolved.original_source
                if opts.key:
                    lead.key = opts.key
                if opts.tempo_bpm:
                    lead.tempo_bpm = float(opts.tempo_bpm)
                notes.append("Transcribed audio to symbolic MIDI using Spotify Basic Pitch.")
                return AudioIngestResult(
                    leadsheet=lead,
                    source_kind=resolved.source_kind,
                    backend_used="basic-pitch",
                    stems_used=stems_used,
                    vocal_tracker_used="basic-pitch",
                    duration_sec=dur_sec,
                    stems_paths=stems_paths,
                    notes=notes,
                )
            except Exception as exc:
                if opts.backend == "basic-pitch":
                    raise
                notes.append(f"Basic Pitch fallback ({exc}); using elastic beat + vocal F0 pipeline.")

        # Stage 3: Unquantized elastic-beat raw transcription
        raw = extract_raw_transcription(
            samples=prep["harmony_samples"],
            sample_rate=prep["sr"],
            title=resolved.title,
            composer=resolved.artist,
            source=resolved.original_source,
            time_signature=opts.time_signature,
            tempo_override=opts.tempo_bpm,
            key_override=opts.key,
            melody_samples=prep["melody_samples"],
            melody_sample_rate=prep["melody_sr"],
            bass_samples=prep["bass_samples"],
            vocal_tracker=opts.vocal_tracker,
            beat_backend=opts.beat_backend,
            stems_used=stems_used,
        )

        if opts.beats_out:
            raw.beat_grid.save_json(opts.beats_out)
        if opts.raw_out:
            raw.save_json(opts.raw_out)

        # Stage 4: Rubato-aware smart quantization -> clean LeadSheet
        q_opts = QuantizeOptions(
            mode=opts.quantize_mode,
            fine_grid=opts.quantize_grid,
            vocal_lag_mode=opts.vocal_lag,
            preserve_rubato_tempo=opts.preserve_rubato_tempo,
        )
        q_res = quantize_transcription(raw, options=q_opts)
        lead = q_res.leadsheet
        rep = q_res.report

        notes.append(
            f"Analyzed {dur_sec:.1f}s (beats={raw.beat_grid.tracker_used}, stems={stems_used}, "
            f"melody={raw.vocal_tracker_used}, quantize={rep.mode}): "
            f"key={lead.key}, meter={lead.time_signature}, tempo={lead.tempo_bpm:.1f} BPM, "
            f"measures={len(lead.measures)}, lag={rep.estimated_global_lag_ms:+.0f}ms, "
            f"offbeat-16ths={rep.offbeat_sixteenths_before}->{rep.offbeat_sixteenths_after}."
        )
        return AudioIngestResult(
            leadsheet=lead,
            source_kind=resolved.source_kind,
            backend_used="dsp+vocal_f0" if stems_used else "dsp",
            stems_used=stems_used,
            vocal_tracker_used=raw.vocal_tracker_used,
            duration_sec=dur_sec,
            stems_paths=stems_paths,
            notes=notes,
            raw_transcription=raw,
            quantize_report=rep,
        )
