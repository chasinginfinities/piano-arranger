"""Optional neural MIR adapters: Demucs stem separation & Spotify Basic Pitch transcription."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass(frozen=True)
class SeparatedStems:
    vocals: Optional[Path]
    bass: Optional[Path]
    other: Optional[Path]
    drums: Optional[Path]
    piano: Optional[Path] = None


def find_demucs() -> Optional[List[str]]:
    exe = shutil.which("demucs")
    if exe:
        return [exe]
    for candidate in (
        Path(sys.executable).parent / "demucs",
        Path.home() / ".local" / "bin" / "demucs",
    ):
        if candidate.is_file():
            return [str(candidate)]
    if importlib.util.find_spec("demucs") is not None:
        return [sys.executable, "-m", "demucs"]
    return None


def find_basic_pitch() -> Optional[List[str]]:
    exe = shutil.which("basic-pitch")
    if exe:
        return [exe]
    if importlib.util.find_spec("basic_pitch") is not None:
        return [sys.executable, "-m", "basic_pitch.predict"]
    return None


def separate_stems_demucs(
    audio_path: str | Path,
    output_dir: str | Path,
    model: str = "htdemucs",
    timeout_sec: int = 600,
) -> SeparatedStems:
    """Run Demucs stem separation (vocals, bass, other, drums) when installed."""
    cmd_base = find_demucs()
    if not cmd_base:
        raise RuntimeError(
            "Demucs is not installed. Install optional audio extras (`pip install demucs`) "
            "or run with `--no-stems` to use the built-in DSP pipeline."
        )

    in_path = Path(audio_path).resolve()
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    cmd = list(cmd_base) + ["-n", model, "-o", str(out_dir), str(in_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Demucs failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")

    stem_root = out_dir / model / in_path.stem
    if not stem_root.is_dir():
        # Locate newest generated directory under out_dir/model
        model_dir = out_dir / model
        dirs = [p for p in model_dir.iterdir() if p.is_dir()] if model_dir.is_dir() else []
        if not dirs:
            raise RuntimeError(f"Demucs succeeded but produced no stem directory in {out_dir}")
        stem_root = max(dirs, key=lambda p: p.stat().st_mtime)

    def maybe(name: str) -> Optional[Path]:
        p = stem_root / f"{name}.wav"
        return p if p.is_file() else None

    return SeparatedStems(
        vocals=maybe("vocals"),
        bass=maybe("bass"),
        other=maybe("other"),
        drums=maybe("drums"),
        piano=maybe("piano"),
    )


def transcribe_midi_basic_pitch(
    audio_path: str | Path,
    output_dir: str | Path,
    timeout_sec: int = 300,
) -> Path:
    """Transcribe an audio file to MIDI using Spotify Basic Pitch when installed."""
    cmd_base = find_basic_pitch()
    if not cmd_base:
        raise RuntimeError(
            "basic-pitch is not installed. Install optional audio extras (`pip install basic-pitch`) "
            "or use `--backend dsp` for the built-in pure-Python transcriber."
        )

    in_path = Path(audio_path).resolve()
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    cmd = list(cmd_base) + [str(out_dir), str(in_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"basic-pitch failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")

    mids = sorted(out_dir.glob("*.mid"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not mids:
        raise RuntimeError(f"basic-pitch finished but no MIDI file was written to {out_dir}")
    return mids[0]
