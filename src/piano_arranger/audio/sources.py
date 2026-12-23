"""Audio acquisition and decoding: local MP3/M4A/FLAC/WAV, YouTube (yt-dlp), and Spotify metadata."""

from __future__ import annotations

import array
import json
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

AUDIO_EXTENSIONS = {
    ".wav",
    ".mp3",
    ".m4a",
    ".aac",
    ".flac",
    ".aiff",
    ".aif",
    ".ogg",
    ".opus",
    ".webm",
    ".caf",
}

_YOUTUBE_RE = re.compile(
    r"^(?:https?://)?(?:www\.|m\.|music\.)?(?:youtube\.com/(?:watch\?.*v=|shorts/|embed/)|youtu\.be/)",
    re.IGNORECASE,
)
_SPOTIFY_URL_RE = re.compile(
    r"^(?:https?://open\.spotify\.com/(?:intl-[a-z-]+/)?track/([A-Za-z0-9]+)|spotify:track:([A-Za-z0-9]+))",
    re.IGNORECASE,
)


@dataclass
class ResolvedAudio:
    """Result of acquiring a local or remote audio source before analysis."""

    wav_path: Path
    original_source: str
    title: str
    artist: Optional[str] = None
    source_kind: str = "file"  # "file", "youtube", "spotify"
    raw_downloaded_path: Optional[Path] = None


def is_youtube_url(source: str) -> bool:
    return bool(_YOUTUBE_RE.match(source.strip()))


def is_spotify_url(source: str) -> bool:
    return bool(_SPOTIFY_URL_RE.match(source.strip()))


def is_audio_file(source: str) -> bool:
    if is_youtube_url(source) or is_spotify_url(source):
        return False
    return Path(source).suffix.lower() in AUDIO_EXTENSIONS


def is_audio_source(source: str) -> bool:
    return is_youtube_url(source) or is_spotify_url(source) or is_audio_file(source)


def find_yt_dlp() -> Optional[List[str]]:
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    for candidate in (
        Path.home() / ".local" / "bin" / "yt-dlp",
        Path("/opt/homebrew/bin/yt-dlp"),
        Path("/usr/local/bin/yt-dlp"),
    ):
        if candidate.is_file():
            return [str(candidate)]
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0:
            return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        pass
    return None


def find_afconvert() -> Optional[str]:
    return shutil.which("afconvert")


def find_deno() -> Optional[str]:
    exe = shutil.which("deno")
    if exe:
        return exe
    for candidate in (
        Path.home() / ".local" / "bin" / "deno",
        Path.home() / ".deno" / "bin" / "deno",
        Path("/opt/homebrew/bin/deno"),
        Path("/usr/local/bin/deno"),
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def find_ffmpeg() -> Optional[str]:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    for candidate in (
        Path.home() / ".local" / "bin" / "ffmpeg",
        Path("/opt/homebrew/bin/ffmpeg"),
        Path("/usr/local/bin/ffmpeg"),
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def normalize_spotify_url(source: str) -> str:
    m = _SPOTIFY_URL_RE.match(source.strip())
    if not m:
        raise ValueError(f"Not a valid Spotify track URL or URI: {source!r}")
    track_id = m.group(1) or m.group(2)
    return f"https://open.spotify.com/track/{track_id}"


def resolve_spotify_metadata(source: str, timeout_sec: int = 15) -> Dict[str, str]:
    """Resolve public Spotify track metadata via Spotify's official oEmbed endpoint (DRM-safe, no key)."""
    canonical = normalize_spotify_url(source)
    oembed_url = f"https://open.spotify.com/oembed?url={urllib.parse.quote(canonical, safe='')}"
    req = urllib.request.Request(
        oembed_url,
        headers={"User-Agent": "piano-arranger/0.2 (+https://github.com)"},
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    title = str(data.get("title") or "").strip()
    author = str(data.get("author_name") or "").strip()
    if not title:
        raise RuntimeError(f"Spotify oEmbed did not return a track title for {canonical}")

    query = f"{title} {author} audio".strip() if author else f"{title} official audio"
    return {
        "canonical_url": canonical,
        "title": title,
        "artist": author,
        "search_query": query,
    }


def download_youtube_audio(
    url_or_query: str,
    work_dir: Path,
    timeout_sec: int = 300,
) -> Tuple[Path, str, Optional[str]]:
    """Download audio from a YouTube URL or `ytsearch1:...` query using yt-dlp."""
    yt_dlp = find_yt_dlp()
    if not yt_dlp:
        raise RuntimeError(
            "yt-dlp is required to ingest YouTube or Spotify links. "
            "Install it with `pip install yt-dlp` (or `brew install yt-dlp`)."
        )

    work_dir.mkdir(parents=True, exist_ok=True)
    out_tpl = str(work_dir / "downloaded.%(ext)s")
    has_ffmpeg = find_ffmpeg() is not None

    cmd = list(yt_dlp) + [
        "--no-playlist",
        "--no-warnings",
        "--print-json",
        "-o",
        out_tpl,
    ]
    deno = find_deno()
    if deno:
        cmd.extend(["--js-runtimes", f"deno:{deno}"])
    if has_ffmpeg:
        cmd.extend(["-x", "--audio-format", "wav"])
    else:
        # Prefer m4a so macOS built-in afconvert can decode without requiring ffmpeg
        cmd.extend(["-f", "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio"])
    cmd.append(url_or_query)

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")

    title = "YouTube Track"
    artist: Optional[str] = None
    for line in reversed(proc.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                info = json.loads(line)
                title = str(info.get("track") or info.get("title") or title)
                artist = info.get("artist") or info.get("uploader") or info.get("channel")
                break
            except json.JSONDecodeError:
                pass

    candidates = sorted(
        (p for p in work_dir.glob("downloaded.*") if p.suffix.lower() != ".part"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise RuntimeError(f"yt-dlp completed but no audio file was found in {work_dir}")
    return candidates[0], title, str(artist) if artist else None


def read_mono_wav(path: str | Path) -> Tuple[List[float], int]:
    """Read a WAV file (PCM 8/16/24/32-bit, IEEE float 32-bit, or WAVE_FORMAT_EXTENSIBLE) to mono floats."""
    import struct

    p = Path(path)
    raw_file = p.read_bytes()
    if len(raw_file) < 12 or raw_file[:4] != b"RIFF" or raw_file[8:12] != b"WAVE":
        raise ValueError(f"Not a valid RIFF/WAVE file: {p}")

    pos = 12
    fmt_tag: Optional[int] = None
    n_channels = 1
    sr = 11025
    bits_per_sample = 16
    data_bytes: Optional[bytes] = None

    while pos + 8 <= len(raw_file):
        chunk_id = raw_file[pos : pos + 4]
        chunk_size = struct.unpack_from("<I", raw_file, pos + 4)[0]
        chunk_start = pos + 8
        chunk_end = min(len(raw_file), chunk_start + chunk_size)

        if chunk_id == b"fmt " and chunk_size >= 16:
            tag, n_channels, sr, _byte_rate, _block_align, bits_per_sample = struct.unpack_from(
                "<HHIIHH", raw_file, chunk_start
            )
            if tag == 0xFFFE and chunk_size >= 40:
                # WAVE_FORMAT_EXTENSIBLE (used by macOS afconvert and DAWs): read SubFormat tag
                tag = struct.unpack_from("<H", raw_file, chunk_start + 24)[0]
            fmt_tag = tag
        elif chunk_id == b"data":
            data_bytes = raw_file[chunk_start:chunk_end]

        pos = chunk_start + chunk_size + (chunk_size & 1)

    if fmt_tag is None or data_bytes is None:
        raise ValueError(f"WAV file missing fmt or data chunk: {p}")

    sampwidth = bits_per_sample // 8
    raw = data_bytes

    if fmt_tag == 3 and bits_per_sample == 32:
        floats = array.array("f")
        trim = len(raw) - (len(raw) % 4)
        floats.frombytes(raw[:trim])
        if sys.byteorder == "big":
            floats.byteswap()
        if n_channels == 1:
            return [max(-1.0, min(1.0, float(v))) for v in floats], sr
        mono: List[float] = []
        inv_ch = 1.0 / n_channels
        for i in range(0, len(floats) - n_channels + 1, n_channels):
            acc = 0.0
            for c in range(n_channels):
                acc += floats[i + c]
            mono.append(max(-1.0, min(1.0, acc * inv_ch)))
        return mono, sr

    if fmt_tag != 1:
        raise ValueError(f"Unsupported WAV format tag: {fmt_tag} (expected PCM=1 or IEEE float=3)")

    if sampwidth == 2:
        ints = array.array("h")
        trim = len(raw) - (len(raw) % 2)
        ints.frombytes(raw[:trim])
        if sys.byteorder == "big":
            ints.byteswap()
        scale = 32768.0
        if n_channels == 1:
            return [v / scale for v in ints], sr
        mono = []
        inv_ch = 1.0 / (scale * n_channels)
        for i in range(0, len(ints) - n_channels + 1, n_channels):
            acc = 0
            for c in range(n_channels):
                acc += ints[i + c]
            mono.append(acc * inv_ch)
        return mono, sr

    if sampwidth == 1:
        scale = 128.0
        if n_channels == 1:
            return [(b - 128) / scale for b in raw], sr
        mono = []
        for i in range(0, len(raw) - n_channels + 1, n_channels):
            mono.append(sum(raw[i + c] - 128 for c in range(n_channels)) / (scale * n_channels))
        return mono, sr

    if sampwidth == 3:
        step = 3 * n_channels
        scale = 8388608.0
        mono = []
        for i in range(0, len(raw) - step + 1, step):
            acc = 0
            for c in range(n_channels):
                off = i + 3 * c
                val = raw[off] | (raw[off + 1] << 8) | (raw[off + 2] << 16)
                if val & 0x800000:
                    val -= 0x1000000
                acc += val
            mono.append(acc / (scale * n_channels))
        return mono, sr

    if sampwidth == 4:
        ints32 = array.array("i")
        trim = len(raw) - (len(raw) % 4)
        ints32.frombytes(raw[:trim])
        if sys.byteorder == "big":
            ints32.byteswap()
        scale = 2147483648.0
        if n_channels == 1:
            return [v / scale for v in ints32], sr
        mono = []
        inv_ch = 1.0 / (scale * n_channels)
        for i in range(0, len(ints32) - n_channels + 1, n_channels):
            acc = 0
            for c in range(n_channels):
                acc += ints32[i + c]
            mono.append(acc * inv_ch)
        return mono, sr

    raise ValueError(f"Unsupported WAV sample width: {bits_per_sample}-bit")


def write_mono_wav(samples: Sequence[float], sample_rate: int, path: str | Path) -> Path:
    """Write normalized float samples in [-1, 1] to a 16-bit mono PCM WAV file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ints = array.array("h", (max(-32767, min(32767, int(round(s * 32767.0)))) for s in samples))
    if sys.byteorder == "big":
        ints.byteswap()
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(ints.tobytes())
    return out


def _resample_linear(samples: Sequence[float], src_sr: int, dst_sr: int) -> List[float]:
    if src_sr == dst_sr or not samples:
        return list(samples)
    ratio = src_sr / float(dst_sr)
    out_len = max(1, int(round(len(samples) / ratio)))
    n = len(samples)
    out: List[float] = [0.0] * out_len
    for i in range(out_len):
        pos = i * ratio
        idx = int(pos)
        frac = pos - idx
        if idx + 1 < n:
            out[i] = samples[idx] * (1.0 - frac) + samples[idx + 1] * frac
        else:
            out[i] = samples[min(idx, n - 1)]
    return out


def decode_to_mono_wav(
    input_path: str | Path,
    output_wav: str | Path,
    target_sr: int = 11025,
    channels: int = 1,
) -> Path:
    """Decode any supported audio file into a clean 16-bit PCM WAV at `target_sr` Hz.

    Uses macOS built-in `afconvert` first, then `ffmpeg`, then pure-Python WAV fallback.
    """
    in_p = Path(input_path).resolve()
    out_p = Path(output_wav).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if not in_p.is_file():
        raise FileNotFoundError(f"Audio file not found: {in_p}")

    afconvert = find_afconvert()
    ffmpeg = find_ffmpeg()

    # Fast pure-Python path for WAV files when avoiding subprocess overhead or unsupported decoders
    if in_p.suffix.lower() == ".wav" and not afconvert and not ffmpeg:
        samples, sr = read_mono_wav(in_p)
        resampled = _resample_linear(samples, sr, target_sr)
        return write_mono_wav(resampled, target_sr, out_p)

    # On macOS, afconvert natively handles mp3, m4a, aac, flac, aiff, wav, caf with zero external installs
    if afconvert and in_p.suffix.lower() not in (".ogg", ".opus", ".webm"):
        cmd = [afconvert, "-f", "WAVE", "-d", f"LEI16@{target_sr}"]
        if channels > 0:
            cmd.extend(["-c", str(channels)])
        cmd.extend([str(in_p), str(out_p)])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        if proc.returncode == 0 and out_p.is_file() and out_p.stat().st_size > 44:
            return out_p

    if ffmpeg:
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(in_p),
                "-ac",
                str(max(1, channels)),
                "-ar",
                str(target_sr),
                "-sample_fmt",
                "s16",
                str(out_p),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        if proc.returncode == 0 and out_p.is_file() and out_p.stat().st_size > 44:
            return out_p

    if in_p.suffix.lower() == ".wav":
        samples, sr = read_mono_wav(in_p)
        resampled = _resample_linear(samples, sr, target_sr)
        return write_mono_wav(resampled, target_sr, out_p)

    raise RuntimeError(
        f"Cannot decode {in_p.suffix} audio file ({in_p.name}): neither `afconvert` nor `ffmpeg` succeeded. "
        "Install `ffmpeg` (e.g., `brew install ffmpeg`) or convert the track to WAV/MP3/M4A."
    )


def resolve_audio_source(
    source: str,
    work_dir: Path,
    target_sr: int = 11025,
    title_override: Optional[str] = None,
) -> ResolvedAudio:
    """Resolve a local audio file, YouTube URL, or Spotify track URL into a decoded mono WAV."""
    work_dir.mkdir(parents=True, exist_ok=True)
    decoded_wav = work_dir / f"mono_{target_sr}.wav"

    if is_spotify_url(source):
        meta = resolve_spotify_metadata(source)
        dl_path, _yt_title, yt_artist = download_youtube_audio(f"ytsearch1:{meta['search_query']}", work_dir)
        decode_to_mono_wav(dl_path, decoded_wav, target_sr=target_sr)
        return ResolvedAudio(
            wav_path=decoded_wav,
            original_source=source,
            title=title_override or meta["title"],
            artist=meta.get("artist") or yt_artist,
            source_kind="spotify",
            raw_downloaded_path=dl_path,
        )

    if is_youtube_url(source):
        dl_path, yt_title, yt_artist = download_youtube_audio(source, work_dir)
        decode_to_mono_wav(dl_path, decoded_wav, target_sr=target_sr)
        return ResolvedAudio(
            wav_path=decoded_wav,
            original_source=source,
            title=title_override or yt_title,
            artist=yt_artist,
            source_kind="youtube",
            raw_downloaded_path=dl_path,
        )

    local_path = Path(source)
    if not local_path.is_file():
        raise FileNotFoundError(f"Audio source not found: {source}")
    decode_to_mono_wav(local_path, decoded_wav, target_sr=target_sr)
    return ResolvedAudio(
        wav_path=decoded_wav,
        original_source=str(local_path),
        title=title_override or local_path.stem.replace("_", " ").replace("-", " ").title(),
        artist=None,
        source_kind="file",
        raw_downloaded_path=local_path,
    )
