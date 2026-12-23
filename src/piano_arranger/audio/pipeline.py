"""End-to-end audio ingestion pipeline: URL/File -> Decode -> Optional Stems -> Vocal F0 + Chords -> LeadSheet."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..midi_io import load_midi_leadsheet
from ..models import LeadSheet, TimeSignature
from .dsp import analyze_audio_to_leadsheet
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
        tips.append("pip install librosa soundfile  (enables Viterbi-smoothed pYIN vocal F0 pitch tracking)")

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
    """Configuration for ingesting audio/URLs into a symbolic LeadSheet."""

    sample_rate: int = 11025
    start_sec: float = 0.0
    duration_sec: Optional[float] = None
    time_signature: Optional[TimeSignature] = None
    tempo_bpm: Optional[float] = None
    key: Optional[str] = None
    quantize_grid: float = 0.25
    backend: str = "auto"  # "auto", "dsp", "basic-pitch"
    use_stems: str = "auto"  # "auto", "always", "never"
    vocal_tracker: str = "auto"  # "auto", "pyin", "yin", "skyline"
    stems_dir: Optional[str] = None  # Cache/save separated stems (vocals/bass/other/drums)
    title: Optional[str] = None


@dataclass
class AudioIngestResult:
    """Structured output of audio ingestion including provenance and diagnostics."""

    leadsheet: LeadSheet
    source_kind: str
    backend_used: str
    stems_used: bool
    vocal_tracker_used: str
    duration_sec: float
    stems_paths: Dict[str, str] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)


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


def ingest_audio(
    source: str,
    options: Optional[AudioIngestOptions] = None,
) -> AudioIngestResult:
    """Ingest a local audio file, YouTube URL, or Spotify track URL into a LeadSheet."""
    opts = options or AudioIngestOptions()
    notes: List[str] = []
    stems_paths: Dict[str, str] = {}

    with tempfile.TemporaryDirectory(prefix="piano_arranger_audio_") as tmp:
        work_dir = Path(tmp)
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
            # For Demucs, feed full-bandwidth 44.1kHz decoded WAV if available for cleanest vocal separation
            working_wav = resolved.wav_path

        dur_sec = round(len(samples) / float(sr), 2) if samples else 0.0

        # Optional Demucs stem separation (with caching via opts.stems_dir!)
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
                # Decode full-fidelity 44100 Hz stereo WAV for Demucs when not sliced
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
                # Use 22050 Hz for pYIN vocal F0 precision when librosa is installed
                melody_sr = 22050 if has_librosa() else sr
                v_wav = decode_to_mono_wav(stems.vocals, work_dir / "vocals_mono.wav", target_sr=melody_sr)
                melody_samples, melody_sr = read_mono_wav(v_wav)
                if opts.start_sec > 0 or opts.duration_sec is not None:
                    # Only slice if cached stems were full-length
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

        # Optional Basic Pitch neural backend (only when explicitly selected or no vocal F0 path)
        use_bp = opts.backend == "basic-pitch" or (
            opts.backend == "auto" and not stems_used and find_basic_pitch() is not None
        )
        if use_bp:
            try:
                bp_mid = transcribe_midi_basic_pitch(working_wav, work_dir / "basic_pitch")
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
                notes.append(f"Basic Pitch fallback ({exc}); using DSP/vocal F0 analyzer.")

        vocal_tracker_used = (
            "skyline"
            if melody_samples is None or opts.vocal_tracker == "skyline"
            else ("pyin" if (opts.vocal_tracker == "pyin" or (opts.vocal_tracker == "auto" and has_librosa())) else "yin")
        )
        lead = analyze_audio_to_leadsheet(
            samples=harmony_samples,
            sample_rate=sr,
            title=resolved.title,
            composer=resolved.artist,
            source=resolved.original_source,
            time_signature=opts.time_signature,
            tempo_override=opts.tempo_bpm,
            key_override=opts.key,
            quantize_grid=opts.quantize_grid,
            melody_samples=melody_samples,
            melody_sample_rate=melody_sr,
            bass_samples=bass_samples,
            vocal_tracker=opts.vocal_tracker,
        )
        notes.append(
            f"Analyzed {dur_sec:.1f}s (stems={stems_used}, melody={vocal_tracker_used}): "
            f"key={lead.key}, meter={lead.time_signature}, tempo={lead.tempo_bpm:.1f} BPM, measures={len(lead.measures)}."
        )
        return AudioIngestResult(
            leadsheet=lead,
            source_kind=resolved.source_kind,
            backend_used="dsp+vocal_f0" if stems_used else "dsp",
            stems_used=stems_used,
            vocal_tracker_used=vocal_tracker_used,
            duration_sec=dur_sec,
            stems_paths=stems_paths,
            notes=notes,
        )
