"""MuseScore 4 CLI auto-detection and headless score rendering (.mscz, .pdf, .png, .mp3, .wav)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


MACOS_CANDIDATES: List[Path] = [
    Path("/Applications/MuseScore 4.app/Contents/MacOS/mscore"),
    Path.home() / "Applications" / "MuseScore 4.app" / "Contents" / "MacOS" / "mscore",
    Path("/Applications/MuseScore Studio 4.app/Contents/MacOS/mscore"),
    Path("/Applications/MuseScore 3.app/Contents/MacOS/mscore"),
]


@dataclass(frozen=True)
class MuseScoreStatus:
    available: bool
    binary_path: Optional[str]
    muse_hub_installed: bool
    message: str


def find_musescore_binary() -> Optional[str]:
    """Locate the MuseScore CLI executable on macOS, Linux, or PATH."""
    for name in ("mscore", "musescore4", "musescore", "mscore4"):
        found = shutil.which(name)
        if found:
            return found

    for candidate in MACOS_CANDIDATES:
        if candidate.is_file():
            return str(candidate)

    # Glob for any MuseScore*.app in /Applications
    apps_dir = Path("/Applications")
    if apps_dir.is_dir():
        for app in sorted(apps_dir.glob("MuseScore*.app"), reverse=True):
            exe = app / "Contents" / "MacOS" / "mscore"
            if exe.is_file():
                return str(exe)

    return None


def get_musescore_status() -> MuseScoreStatus:
    binary = find_musescore_binary()
    hub = Path("/Applications/Muse Hub.app").exists()
    if binary:
        return MuseScoreStatus(
            available=True,
            binary_path=binary,
            muse_hub_installed=hub,
            message=f"MuseScore CLI detected at {binary}",
        )
    if hub:
        return MuseScoreStatus(
            available=False,
            binary_path=None,
            muse_hub_installed=True,
            message=(
                "Muse Hub is installed (/Applications/Muse Hub.app), but MuseScore 4.app is not "
                "installed yet. Open Muse Hub and install MuseScore Studio 4 to enable headless "
                ".mscz / .pdf / .mp3 rendering."
            ),
        )
    return MuseScoreStatus(
        available=False,
        binary_path=None,
        muse_hub_installed=False,
        message=(
            "MuseScore 4 CLI not found. Install MuseScore Studio 4 (https://musescore.org) "
            "to enable direct .mscz / .pdf / .mp3 rendering; .musicxml and .mid files work right away."
        ),
    )


def render_with_musescore(
    input_score: str | Path,
    output_path: str | Path,
    timeout_sec: int = 120,
) -> Path:
    """Convert a MusicXML file to `.mscz`, `.pdf`, `.png`, `.mp3`, or `.wav` via MuseScore CLI."""
    status = get_musescore_status()
    if not status.available or not status.binary_path:
        raise RuntimeError(status.message)

    in_path = Path(input_score).resolve()
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    proc = subprocess.run(
        [status.binary_path, "-o", str(out_path), str(in_path)],
        capture_output=True,
        text=True,
        timeout=timeout_sec,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"MuseScore CLI failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
        )
    return out_path
