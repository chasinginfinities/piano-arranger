# piano-arranger

An audio/YouTube/MIDI-to-solo-piano arranging toolkit and **Antigravity agent plugin** that turns audio recordings, YouTube links, Spotify track URLs, MIDI, MusicXML, or lead sheets into playable, engraved two-staff piano scores compatible with **MuseScore 4** (`.musicxml`, `.mxl`, `.mid`, and headless `.mscz` / `.pdf` / `.mp3` rendering).

Built with **zero required core dependencies** (pure Python 3.9+ stdlib), designed so Antigravity's own Gemini agent acts as your interactive arranger directly on your Antigravity session quota—no separate API key required.

---

## Features

### MVP 1 — Core Symbolic Arranger & MuseScore 4 Export
* **Symbolic Ingestion:** Reads Standard MIDI Files (`.mid` Type 0/1 with Krumhansl-Schmuckler key estimation, skyline melody extraction, and sustained-note chord inference), MusicXML (`.musicxml` / `.mxl`), and canonical Lead Sheet `.json`.
* **Modular Multi-Style Engine & Progressive-Disclosure Skills (`v0.3.0`):**
  * Style-agnostic core conductor (`arrange-piano`) that enforces meter/tempo/form/duration fidelity first and routes on demand to **School skills** (`style-romantic-school`, with extension contract for Russian Romantic, French Impressionism, Cool Jazz) and **Composer skills** (`style-chopin` with Level-2 `waltz.md` / `nocturne.md` / `ballade.md` references).
  * Composable LH textures (`waltz_3_4`, `waltz_lyrical_arp`, `nocturne_arpeggio`, `sustained_pad`, `chopin_waltz_lh`, `agitato_surge`, `chordal_climax`, `jazz_waltz_comp`, `impressionist_shimmer`, `rachmaninoff_surge`) and RH voicings (`bel_canto`, `sixth_harmony`, `chord_voicing`, `octaves`, `jazz_melody_shells`, `impressionist_planing`, `russian_cantabile`).
  * Built-in presets across Chopin (Waltz, Nocturne, Ballade 1), Ravel / French Impressionism, Bill Evans / Cool Jazz, and Rachmaninoff / Russian Romantic.
  * Bar-level `measure_overrides` with a compact note DSL (`"G4:1.5, Bb4:0.5, [D5+G5]:2.0"`).
* **Deterministic Playability, Theory & Pacing Critic:** Audits exact beat math, hand-span limits (≤ 10th), muddy low-register intervals below C3, fast leaps, hand crossings, harmonic clashes, and **total duration / pacing** against the source song (`--expected-duration`).
* **MuseScore 4 Native Export:** Emits clean MusicXML 4.0 grand-staff scores with key-aware enharmonic spelling, dynamics, pedal lines, slurs, rehearsal marks, plus expressive MIDI with CC64 pedaling. Auto-detects MuseScore 4 CLI (`mscore`) to render `.mscz`, `.pdf`, `.png`, and `.mp3`.

### MVP 2 — Staged Audio, YouTube & Spotify Pipeline (`extract` → `quantize` → `preview`)
* **Zero-Dependency Local Audio Decoding (macOS):** Uses built-in `/usr/bin/afconvert` (or `ffmpeg`) to decode `.mp3`, `.m4a`, `.aac`, `.flac`, `.aiff`, and `.wav` into mono/stereo PCM WAV.
* **YouTube & Spotify Track Links:**
  * YouTube URLs download cleanly via `yt-dlp` (with auto-detected `deno` JS runtime for YouTube EJS; fetches `m4a` on macOS so `ffmpeg` isn't required).
  * Spotify track URLs (`open.spotify.com/track/...`, `spotify:track:...`) resolve DRM-safely via Spotify's public oEmbed endpoint to match track title/artist via YouTube search.
* **Vocal-First Melody & Elastic Beat Extraction (`extract`):**
  * `demucs` (`htdemucs`, cached via `--stems-dir`) isolates `vocals.wav`, `bass.wav`, and `other.wav`.
  * **Elastic Beat Grid (`beats.json`):** Tracks fluctuating beats (`librosa.beat.beat_track` or zero-dependency pure-Python Ellis DP) so natural singer/pianist rubato is absorbed before quantization.
  * `librosa.pyin` (plus pure-Python `YIN` fallback) extracts continuous-time sung F0 notes into an unquantized `raw_transcription.json`, automatically falling back to `other.wav` during purely instrumental intros/outros.
* **Rubato-Aware Smart Quantizer (`quantize`) & Bare Lead Sheet Checkpoint (`preview`):**
  * **Smart Quantization (`--mode smart` / `strict`):** Estimates and compensates global + local vocal lag, absorbs vocal pitch scoops, closes consonant micro-gaps, and uses metrically weighted 1D Viterbi DP to eliminate rubato 16th-note stutters in milliseconds (without re-running Demucs!). Works on both `raw_transcription.json` and existing `leadsheet.json` / `.mid` files.
  * **Lead Sheet Preview (`preview`):** Renders a transparent bare Lead Sheet (exact quantized melody + quiet block chords + chord symbols) to `.pdf`/`.mp3`/`.mscz` so you can verify melody and harmony *before* applying composer styles.

---

## Quick Start

### 1. Check Local Capabilities

```bash
PYTHONPATH=src python3 -m piano_arranger audio-status
PYTHONPATH=src python3 -m piano_arranger musescore-status
```

### 2. Staged Pipeline: Extract → Smart Quantize → Lead Sheet Preview → Arrange

```bash
# Stages 1-3: Acquire audio, cache Demucs stems, track elastic beats, save unquantized transcription
piano-arranger extract path/to/song.mp3 \
  --stems-dir work/song/stems \
  --beats-out work/song/beats.json \
  --source-meter 3/4 \
  -o work/song/raw_transcription.json

# Stage 4: Rubato-aware smart quantization (instant & repeatable!) -> clean LeadSheet JSON
piano-arranger quantize work/song/raw_transcription.json \
  --mode smart \
  --vocal-lag auto \
  -o work/song/leadsheet.json \
  --save-midi work/song/leadsheet.mid

# Stage 4 Checkpoint: Render bare Lead Sheet preview (melody + quiet block chords) to verify before styling
piano-arranger preview work/song/leadsheet.json \
  -o work/song/leadsheet_preview.musicxml \
  --render pdf,mp3

# Stages 5-6: Arrange verified Lead Sheet in Chopin style and render via MuseScore 4
piano-arranger arrange work/song/leadsheet.json \
  --style chopin-waltz \
  --save-spec work/song/chopin_spec.json \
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
