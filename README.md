# piano-arranger

An audio/YouTube/MIDI-to-solo-piano arranging toolkit and **Antigravity agent plugin** that turns audio recordings, YouTube links, Spotify track URLs, MIDI, MusicXML, or lead sheets into playable, engraved two-staff piano scores compatible with **MuseScore 4** (`.musicxml`, `.mxl`, `.mid`, and headless `.mscz` / `.pdf` / `.mp3` rendering).

Built with **zero required core dependencies** (pure Python 3.9+ stdlib), designed so Antigravity's own Gemini agent acts as your interactive arranger directly on your Antigravity session quota—no separate API key required.

---

## Features

### MVP 1 — Core Symbolic Arranger & MuseScore 4 Export
* **Symbolic Ingestion:** Reads Standard MIDI Files (`.mid` Type 0/1 with Krumhansl-Schmuckler key estimation, skyline melody extraction, and sustained-note chord inference), MusicXML (`.musicxml` / `.mxl`), and canonical Lead Sheet `.json`.
* **Style-Guided Arranger:** Ships with idiomatic Romantic style profiles—anchored by **Chopin Ballade No. 1 (Op. 23)** (`chopin-ballade-1`), **Chopin Nocturne** (`chopin-nocturne`), and **Modern Romantic** (`romantic-cinematic`):
  * Optional 2-bar *Largo* Neapolitan (`bII6 -> V7 -> i`) recitative intro & *Presto con fuoco* coda
  * Native compound meter support (`6/8` & `6/4` barcarolle/waltz pulses, plus `4/4` & `3/4`)
  * Evolving LH textures (`chopin_waltz_lh`, `nocturne_arpeggio`, `agitato_surge`, `chordal_climax`) and RH voicing styles (`bel_canto`, `sixth_harmony`, `chord_voicing`, `octaves`)
  * Bar-level `measure_overrides` with a compact note DSL (`"G4:1.5, Bb4:0.5, [D5+G5]:2.0"`)
* **Deterministic Playability & Theory Critic:** Audits every measure for exact beat math, hand-span limits (≤ 10th), muddy low-register intervals below C3, fast leaps, hand crossings, and harmonic clashes.
* **MuseScore 4 Native Export:** Emits clean MusicXML 4.0 grand-staff scores with key-aware enharmonic spelling, dynamics, pedal lines, slurs, rehearsal marks, plus expressive MIDI with CC64 pedaling. Auto-detects MuseScore 4 CLI (`mscore`) to render `.mscz`, `.pdf`, `.png`, and `.mp3`.

### MVP 2 — Audio, YouTube & Spotify Ingestion
* **Zero-Dependency Local Audio Decoding (macOS):** Uses built-in `/usr/bin/afconvert` (or `ffmpeg`) to decode `.mp3`, `.m4a`, `.aac`, `.flac`, `.aiff`, and `.wav` into mono PCM WAV.
* **Pure-Python Musical DSP Analyzer:** Built-in radix-2 FFT, onset-autocorrelation tempo & beat-phase tracking, harmonic-summation chroma + bass analysis, Krumhansl-Schmuckler key detection, measure/half-measure chord detection, and skyline melody quantization (`--start` / `--duration` clip slicing supported).
* **YouTube & Spotify Track Links:**
  * YouTube URLs download cleanly via `yt-dlp` (with auto-detected `deno` JS runtime for YouTube EJS; fetches `m4a` on macOS so `ffmpeg` isn't required).
  * Spotify track URLs (`open.spotify.com/track/...`, `spotify:track:...`) resolve DRM-safely via Spotify's public oEmbed endpoint to match track title/artist via YouTube search.
* **Automatic Neural MIR Upgrades:** When optional `demucs` (vocal/bass/harmonic stem separation) or `basic-pitch` (neural polyphonic transcription) are installed, the ingestion pipeline upgrades automatically while keeping pure-Python DSP as an always-available fallback.

---

## Quick Start

### 1. Check Local Capabilities

```bash
PYTHONPATH=src python3 -m piano_arranger audio-status
PYTHONPATH=src python3 -m piano_arranger musescore-status
```

### 2. Arrange Directly from Audio, YouTube, MIDI, or Lead Sheet

```bash
# Extract a LeadSheet JSON + MIDI from a local MP3/M4A/WAV (or YouTube/Spotify URL)
PYTHONPATH=src python3 -m piano_arranger ingest path/to/song.mp3 \
  --start 0 --duration 45 \
  -o out/song_leadsheet.json \
  --save-midi out/song_extracted.mid

# Arrange directly in Chopin Ballade No. 1 style (6/4) and render via MuseScore 4
PYTHONPATH=src python3 -m piano_arranger arrange path/to/song.mp3 \
  --style chopin-ballade-1 \
  --meter 6/4 \
  --save-leadsheet out/song_leadsheet.json \
  --save-spec out/song_spec.json \
  -o out/song_chopin.musicxml \
  --render mscz,pdf,mp3
```

### 3. Use Directly Inside Antigravity (No API Key Needed)

Install the bundled plugin into Antigravity's plugins folder:

```bash
cp -R antigravity-plugin ~/.gemini/config/plugins/piano-arranger
```

Then prompt Antigravity directly:
> *"Help me arrange `song.mp3` similar to Chopin Ballade No. 1, keep the verse intimate, and build to a stormy octave climax."*

### 4. Optional Extras

```bash
# YouTube + Spotify link ingestion
pip install -e ".[audio]"

# Neural stem separation (Demucs) + neural transcription (Basic Pitch) for dense full-band mixes
pip install -e ".[audio-ml]"

# Standalone headless Gemini Developer API mode (`--api` with GEMINI_API_KEY)
pip install -e ".[gemini]"
```

---

## Roadmap

* **MVP 1 (Done):** MIDI / MusicXML / LeadSheet ingestion → Chopin Ballade No. 1 style engine & editable spec → Playability Critic → MusicXML 4.0 + expressive MIDI + MuseScore 4 CLI bridge + Antigravity plugin.
* **MVP 2 (Done):** Audio ingestion pipeline (local MP3/M4A/WAV/FLAC via `afconvert`/`ffmpeg`, pure-Python DSP tempo/key/chord/melody extraction, YouTube `yt-dlp` & Spotify oEmbed resolution, optional Demucs + Basic Pitch upgrades).
* **MVP 3 (Next):** Live MuseScore 4 QML plugin + local MCP bridge for interactive measure-selection editing inside an open MuseScore window.

---

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
