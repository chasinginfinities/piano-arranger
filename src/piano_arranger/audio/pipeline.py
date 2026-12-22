"""End-to-end audio ingestion pipeline: URL/File -> Decode -> Optional Stems -> LeadSheet."""

from __future__ import annotations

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
from .stems import find_basic_pitch, find_demucs, separate_stems_demucs, transcribe_midi_basic_pitch


@dataclass(frozen=True)
class AudioToolStatus:
    afconvert: Optional[str]
    ffmpeg: Optional[str]
    yt_dlp: Optional[str]
    demucs: Optional[str]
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
    bp = find_basic_pitch()

    tips: List[str] = []
    if not yt:
        tips.append("pip install yt-dlp  (enables YouTube & Spotify link ingestion)")
    if not ff and not af:
        tips.append("brew install ffmpeg  (enables MP3/M4A/FLAC/OGG decoding)")
    elif not ff:
        tips.append("brew install ffmpeg  (optional on macOS; adds OGG/Opus/WebM decoding)")
    if not dm:
        tips.append("pip install demucs  (optional neural stem separation for dense full-band mixes)")
    if not bp:
        tips.append("pip install basic-pitch  (optional neural polyphonic transcription backend)")

    return AudioToolStatus(
        afconvert=af,
        ffmpeg=ff,
        yt_dlp=" ".join(yt) if yt else None,
        demucs=" ".join(dm) if dm else None,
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
    quantize_grid: float = 0.5
    backend: str = "auto"  # "auto", "dsp", "basic-pitch"
    use_stems: str = "auto"  # "auto", "always", "never"
    title: Optional[str] = None


@dataclass
class AudioIngestResult:
    """Structured output of audio ingestion including provenance and diagnostics."""

    leadsheet: LeadSheet
    source_kind: str
    backend_used: str
    stems_used: bool
    duration_sec: float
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


def ingest_audio(
    source: str,
    options: Optional[AudioIngestOptions] = None,
) -> AudioIngestResult:
    """Ingest a local audio file, YouTube URL, or Spotify track URL into a LeadSheet."""
    opts = options or AudioIngestOptions()
    notes: List[str] = []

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
            working_wav = resolved.wav_path

        dur_sec = round(len(samples) / float(sr), 2) if samples else 0.0

        # Optional Demucs stem separation
        stems_used = False
        melody_samples: Optional[List[float]] = None
        bass_samples: Optional[List[float]] = None
        harmony_samples: List[float] = samples

        want_stems = opts.use_stems == "always" or (opts.use_stems == "auto" and find_demucs() is not None)
        if want_stems:
            try:
                stems = separate_stems_demucs(working_wav, work_dir / "stems")
                if stems.vocals:
                    v_wav = decode_to_mono_wav(stems.vocals, work_dir / "vocals_mono.wav", target_sr=sr)
                    melody_samples, _ = read_mono_wav(v_wav)
                if stems.bass:
                    b_wav = decode_to_mono_wav(stems.bass, work_dir / "bass_mono.wav", target_sr=sr)
                    bass_samples, _ = read_mono_wav(b_wav)
                if stems.other:
                    o_wav = decode_to_mono_wav(stems.other, work_dir / "other_mono.wav", target_sr=sr)
                    other_s, _ = read_mono_wav(o_wav)
                    harmony_samples = _mix_signals(other_s, bass_samples or [], 0.65, 0.35) if bass_samples else other_s
                stems_used = True
                notes.append("Separated mix into stems via Demucs (vocals + bass + harmonic accompaniment).")
            except Exception as exc:
                if opts.use_stems == "always":
                    raise
                notes.append(f"Demucs unavailable ({exc}); fell back to direct mix analysis.")

        # Optional Basic Pitch neural backend
        use_bp = opts.backend == "basic-pitch" or (opts.backend == "auto" and find_basic_pitch() is not None)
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
                    duration_sec=dur_sec,
                    notes=notes,
                )
            except Exception as exc:
                if opts.backend == "basic-pitch":
                    raise
                notes.append(f"Basic Pitch fallback ({exc}); using built-in DSP analyzer.")

        # Built-in zero-dependency DSP musical analyzer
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
            bass_samples=bass_samples,
        )
        notes.append(
            f"Analyzed {dur_sec:.1f}s with built-in DSP: key={lead.key}, "
            f"tempo={lead.tempo_bpm:.1f} BPM, measures={len(lead.measures)}."
        )
        return AudioIngestResult(
            leadsheet=lead,
            source_kind=resolved.source_kind,
            backend_used="dsp",
            stems_used=stems_used,
            duration_sec=dur_sec,
            notes=notes,
        )
