# piano-arranger

An audio/YouTube/MIDI-to-solo-piano arranging toolkit and **Antigravity agent plugin** that turns audio recordings, YouTube links, Spotify track URLs, MIDI, MusicXML, or lead sheets into playable, engraved two-staff piano scores compatible with **MuseScore 4** (`.musicxml`, `.mxl`, `.mid`, and headless `.mscz` / `.pdf` / `.mp3` rendering).

Built with **zero required core dependencies** (pure Python 3.9+ stdlib), designed so Antigravity's own Gemini agent acts as your interactive arranger directly on your Antigravity session quota—no separate API key required.

---

## Staged Pipeline Architecture

`piano-arranger` separates **Audio Transcription & Cleaning** from **Style Arrangement**, caching every stage as inspectable artifacts in `work/<song>/` with a **Lead Sheet Verification Checkpoint** before stylizing:

```text
Stage 1-3: extract      Audio / YouTube / Spotify -> Demucs stems + elastic beats.json + raw_transcription.json
Stage 4:   quantize     raw_transcription.json    -> lag-compensated, chord-aware Viterbi -> leadsheet.json
           audit-phase  leadsheet.json            -> detects/fixes half-beat & motif phase drift
           preview      leadsheet.json            -> ★ bare Lead Sheet checkpoint (.pdf/.mp3/.mscz) ★
Stage 5:   plan / build leadsheet.json + Style    -> spec.json -> arranged .musicxml + .mid
Stage 6:   validate     Playability + pacing audit -> MuseScore 4 final .mscz, .pdf, .mp3
```

Because `raw_transcription.json` stores unquantized continuous-time notes and beat coordinates, you can tune quantization (`smart` vs. `strict`), audit phase drift, or arrange the same locked `leadsheet.json` into multiple composer styles in milliseconds—without re-downloading audio or re-running Demucs.

---

## Features

### MVP 1 — Core Symbolic Arranger, Multi-Style Engine & MuseScore 4 Export
* **Symbolic Ingestion:** Reads Standard MIDI Files (`.mid` Type 0/1 with Krumhansl-Schmuckler key estimation, skyline melody extraction, and sustained-note chord inference), MusicXML (`.musicxml` / `.mxl`), and canonical Lead Sheet `.json`.
* **Modular Progressive-Disclosure Skills & Multi-Style Engine (`v0.5.0`):**
  * Style-agnostic core conductor (`arrange-piano`) that enforces meter, tempo, form, and duration fidelity first, then routes on demand to **Direct Transcription** (`style-direct-transcription`), **School skills** (`style-romantic-school`, `style-cool-jazz`, `style-russian-romantic`, `style-french-impressionism` with `debussy.md` & `ravel.md`), and **Composer skills** (`style-joe-hisaishi` with `lyrical-ballad`/`waltz-and-ostinato`, `style-chopin` with `waltz`/`nocturne`/`ballade`, `style-bill-evans` with `ballad`/`jazz-waltz`, `style-rachmaninoff` with `prelude`/`vocalise-elegy`).
  * Composable LH textures (`direct_bass_chords`, `direct_broken_pop`, `direct_chorus_drive`, `waltz_3_4`, `waltz_lyrical_arp`, `nocturne_arpeggio`, `sustained_pad`, `chopin_waltz_lh`, `agitato_surge`, `chordal_climax`, `jazz_waltz_comp`, `jazz_rootless_comp`, `jazz_quartal_comp`, `impressionist_pedal_mist`, `impressionist_shimmer`, `rachmaninoff_surge`, `rachmaninoff_bells`, `hisaishi_quartal_wash`, `hisaishi_ostinato`) and RH voicings (`direct_melody`, `direct_harmony_fill`, `bel_canto`, `sixth_harmony`, `chord_voicing`, `octaves`, `jazz_melody_shells`, `jazz_locked_hands`, `impressionist_planing`, `russian_cantabile`, `russian_climax_chords`, `hisaishi_quartal_rh`).
  * 15 built-in presets: `direct-transcription`, `joe-hisaishi`, `joe-hisaishi-ostinato`, `chopin-waltz`, `chopin-nocturne`, `chopin-ballade-1`, `romantic-school`, `romantic-cinematic`, `french-impressionism`, `debussy-impressionist`, `ravel-impressionist`, `bill-evans-jazz`, `cool-jazz`, `rachmaninoff-romantic`, and `russian-romantic`.
  * Bar-level `measure_overrides` with a compact note DSL (`"G4:1.5, Bb4:0.5, [D5+G5]:2.0"`).
* **Deterministic Playability, Theory & Pacing Critic:** Audits exact measure beat math, hand-span limits (≤ 10th), muddy low-register intervals below C3, fast leaps, hand crossings, harmonic clashes, and **total duration / pacing** against the source song (`--expected-duration`).
* **MuseScore 4 Native Export:** Emits clean MusicXML 4.0 grand-staff scores with key-aware enharmonic spelling, dynamics, pedal lines, slurs, and rehearsal marks, plus expressive MIDI with CC64 pedaling. Auto-detects MuseScore 4 CLI (`mscore`) to render `.mscz`, `.pdf`, `.png`, and `.mp3`.

### MVP 2 — Staged Audio, YouTube & Spotify Pipeline
* **Zero-Dependency Local Audio Decoding (macOS):** Uses built-in `/usr/bin/afconvert` (or `ffmpeg`) to decode `.mp3`, `.m4a`, `.aac`, `.flac`, `.aiff`, and `.wav` into mono/stereo PCM WAV.
* **YouTube & Spotify Track Links:**
  * YouTube URLs download cleanly via `yt-dlp` (with auto-detected `deno` JS runtime for YouTube EJS; fetches `m4a` on macOS so `ffmpeg` isn't required).
  * Spotify track URLs (`open.spotify.com/track/...`, `spotify:track:...`) resolve DRM-safely via Spotify's public oEmbed endpoint to match track title/artist via YouTube search.
* **Vocal-First Extraction & Elastic Beat Grid (`extract`):**
  * `demucs` (`htdemucs`, cached via `--stems-dir`) separates `vocals.wav`, `bass.wav`, and `other.wav`.
  * **Elastic Beat Grid (`beats.json`):** Tracks fluctuating beats (`librosa.beat.beat_track` or zero-dependency pure-Python Ellis DP) and aligns barlines to accompaniment harmonic-change flux so natural rubato & ritardandos are absorbed before quantization.
  * `librosa.pyin` (with pure-Python `YIN` fallback) tracks the singer's monophonic F0 melody into `raw_transcription.json`, automatically falling back to `other.wav` during purely instrumental intros and outros.
* **Rubato-Aware Quantizer (`quantize`), Phase Auditor (`audit-phase`) & Lead Sheet Preview (`preview`):**
  * **Smart Quantization (`--mode smart` / `strict`):** Runs global + local vocal lag compensation, absorbs vocal pitch scoops, closes consonant micro-gaps, and uses chord-aware, metrically weighted 1D Viterbi DP to eliminate rubato 16th-note stutters while respecting beat-1 chord changes. Works on `raw_transcription.json`, `leadsheet.json`, `.mid`, or `.musicxml`.
  * **Phase-Drift Auditor (`audit-phase`):** Flags (and optionally auto-fixes via `--fix` / `--fix-phase`) bars or phrases shifted by `±0.5` or `±1.0` beats using downbeat chord-tone alignment (`DOWNBEAT_PHASE_SHIFT`) and cross-section repeating motif comparison (`MOTIF_PHASE_MISMATCH`).
  * **Lead Sheet Checkpoint (`preview`):** Renders a transparent bare Lead Sheet (exact quantized melody + soft block chords + chord symbols + section rehearsal marks) to `.pdf` / `.mp3` / `.mscz` so you can verify melody and chords before stylizing.

---

## Quick Start

### 1. Check Local Capabilities

```bash
PYTHONPATH=src python3 -m piano_arranger audio-status
PYTHONPATH=src python3 -m piano_arranger musescore-status
```

### 2. Staged Workflow: Extract → Quantize → Audit Phase → Preview → Arrange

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

# Stage 4 Audit: Detect (and optionally auto-fix) half-beat / beat phase shifts
piano-arranger audit-phase work/song/leadsheet.json
# Optional auto-fix:
# piano-arranger audit-phase work/song/leadsheet.json --fix -o work/song/leadsheet.json

# Stage 4 Checkpoint: Render bare Lead Sheet preview (exact melody + quiet block chords)
piano-arranger preview work/song/leadsheet.json \
  -o work/song/leadsheet_preview.musicxml \
  --render pdf,mp3,mscz

# Stages 5-6: Arrange verified Lead Sheet and render via MuseScore 4
piano-arranger arrange work/song/leadsheet.json \
  --style chopin-waltz \
  --save-spec work/song/chopin_spec.json \
  -o out/song_chopin.musicxml \
  --render mscz,pdf,mp3
```

*(For one-shot convenience, `piano-arranger ingest` runs Stages 1–4 in a single command and accepts `--save-raw` and `--save-beats`.)*

### 3. Use Directly Inside Antigravity (No API Key Needed)

Install the bundled plugin into Antigravity's plugins folder:

```bash
cp -R antigravity-plugin ~/.gemini/config/plugins/piano-arranger
```

Then prompt Antigravity directly:
> *"Help me arrange `<youtube-url or song.mp3>` as a Chopin Waltz—verify the vocal melody lead sheet first, then render for MuseScore 4."*

### 4. Optional Extras

```bash
# YouTube + Spotify link ingestion
pip install -e ".[audio]"

# Vocal stem separation (Demucs) + pYIN vocal F0 & elastic beat tracking (librosa)
# Recommended on Python 3.11 (e.g. via `uv venv --python 3.11`)
pip install -e ".[audio-ml]"

# Standalone headless Gemini Developer API mode (`--api` with GEMINI_API_KEY)
pip install -e ".[gemini]"
```

---

## Roadmap

* **MVP 1 (Done):** Symbolic MIDI / MusicXML / LeadSheet ingestion → modular multi-style & progressive-disclosure Chopin/Romantic engine → Playability & Pacing Critic → MusicXML 4.0 + expressive MIDI + MuseScore 4 CLI bridge + Antigravity plugin.
* **MVP 2 (Done):** Staged audio pipeline (`extract` → `quantize` → `audit-phase` → `preview`): local audio decoding (`afconvert`/`ffmpeg`), YouTube (`yt-dlp` + `deno`) & Spotify oEmbed resolution, Demucs stem caching, elastic beat tracking with harmonic-flux downbeat alignment, `pYIN`/`YIN` vocal F0 extraction, chord-aware rubato Viterbi quantizer, phase-drift auditor, and bare Lead Sheet preview.
* **MVP 3 (Next):** Live MuseScore 4 QML plugin + local MCP bridge for interactive measure-selection editing inside an open MuseScore window.

---

## Running Tests

```bash
# Pure Python stdlib (zero dependencies)
PYTHONPATH=src python3 -m unittest discover -s tests -v

# With optional audio-ml venv (Demucs + librosa)
.venv/bin/python -m unittest discover -s tests -v
```
