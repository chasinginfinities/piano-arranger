# piano-arranger

A symbolic solo piano arranging toolkit and **Antigravity agent plugin** that turns MIDI, MusicXML, or lead sheets into playable, engraved two-staff piano scores compatible with **MuseScore 4** (`.musicxml`, `.mxl`, `.mid`, and optional `.mscz` / `.pdf` / `.mp3` rendering).

Built with **zero required core dependencies** (pure Python 3.9+ stdlib for MVP 1), designed so Antigravity's own Gemini agent can act as your interactive arranger directly on your Antigravity session quota—no separate API key required.

---

## Features (MVP 1)

* **Symbolic Ingestion:** Reads Standard MIDI Files (`.mid` Type 0/1 with Krumhansl-Schmuckler key estimation, skyline melody extraction, and chord inference), MusicXML (`.musicxml` / `.mxl`), and canonical Lead Sheet `.json`.
* **Style-Guided Arranger:** Ships with idiomatic Romantic style profiles—anchored by **Chopin Ballade No. 1 (Op. 23)** (`chopin-ballade-1`), **Chopin Nocturne** (`chopin-nocturne`), and **Modern Romantic** (`romantic-cinematic`):
  * Optional 2-bar *Largo* Neapolitan (`bII6 -> V7 -> i`) recitative intro & *Presto con fuoco* coda
  * Meter recasting (e.g., transforming `4/4` into Chopin's rocking `6/4` barcarolle pulse)
  * Evolving LH textures (`chopin_waltz_lh`, `nocturne_arpeggio`, `agitato_surge`, `chordal_climax`) and RH voicing styles (`bel_canto`, `sixth_harmony`, `chord_voicing`, `octaves`)
  * Bar-level `measure_overrides` with a compact note DSL (`"G4:1.5, Bb4:0.5, [D5+G5]:2.0"`) so an agent or pianist can hand-craft transitions, counter-melodies, or cadenzas
* **Deterministic Playability & Theory Critic:** Audits every measure for exact beat math, hand-span limits (≤ 10th), muddy low-register intervals below C3, fast leaps, hand crossings, and harmonic clashes.
* **MuseScore 4 Native Export:** Emits clean MusicXML 4.0 grand-staff scores with enharmonic key-aware pitch spelling (e.g., `F#` leading tone and `Ab` Neapolitan in G minor), dynamics, pedal lines, slurs, rehearsal marks, plus expressive MIDI with CC64 sustain pedaling. Auto-detects MuseScore 4 CLI (`mscore`) to render `.mscz`, `.pdf`, `.png`, and `.mp3`.
* **Antigravity-Native Plugin:** Bundled in [`antigravity-plugin/`](antigravity-plugin/) so you can prompt *"Help me arrange this song similar to Chopin Ballade 1"* directly inside Antigravity using your existing Antigravity quota.

---

## Quick Start

### 1. Run with Zero Dependencies (Python 3.9+)

```bash
# List available style profiles
PYTHONPATH=src python3 -m piano_arranger styles

# Inspect a MIDI, MusicXML, or JSON lead sheet
PYTHONPATH=src python3 -m piano_arranger inspect examples/autumn_elegy_leadsheet.json

# Arrange in Chopin Ballade No. 1 style (recast into 6/4 barcarolle meter)
PYTHONPATH=src python3 -m piano_arranger arrange examples/autumn_elegy_leadsheet.json \
  --style chopin-ballade-1 \
  --meter 6/4 \
  -o out/autumn_elegy_chopin.musicxml \
  --save-spec out/autumn_elegy_spec.json
```

This writes:
* `out/autumn_elegy_chopin.musicxml` — open directly in **MuseScore 4**
* `out/autumn_elegy_chopin.mid` — expressive piano MIDI with sustain pedal
* `out/autumn_elegy_spec.json` — editable arrangement blueprint for bar-by-bar iteration

### 2. Edit a Plan & Rebuild

```bash
PYTHONPATH=src python3 -m piano_arranger build examples/autumn_elegy_leadsheet.json \
  --spec out/autumn_elegy_spec.json \
  -o out/autumn_elegy_chopin.musicxml \
  --render mscz,pdf,mp3
```

### 3. Use Directly Inside Antigravity (No API Key Needed)

Install/copy the bundled plugin into Antigravity's plugins folder:

```bash
cp -R antigravity-plugin ~/.gemini/config/plugins/piano-arranger
```

Then ask Antigravity directly:
> *"Arrange `examples/autumn_elegy_leadsheet.json` similar to Chopin Ballade No. 1, make the climax stormier, and validate hand playability."*

Antigravity's agent will plan the form, edit `ArrangementSpec` + custom passages, loop against the playability critic, and export MuseScore-ready scores on your Antigravity quota.

### 4. Optional Standalone Gemini API Mode

If you want headless CLI generation outside Antigravity:

```bash
pip install -e ".[gemini]"
export GEMINI_API_KEY="your-key"
piano-arranger arrange song.mid --style chopin-ballade-1 --api \
  --prompt "Arrange like Chopin Ballade No. 1 with a hushed lyrical bridge" \
  -o out/song_chopin.musicxml
```

---

## Roadmap

* **MVP 1 (Implemented):** MIDI / MusicXML / LeadSheet ingestion → Chopin Ballade No. 1 style engine & editable spec → Playability Critic → MusicXML 4.0 + expressive MIDI + MuseScore 4 CLI bridge + Antigravity plugin.
* **MVP 2 (Next):** Audio ingestion pipeline (`yt-dlp` + `Demucs` stem separation + beat/chord/melody transcription) for YouTube links and local MP3/WAV files.
* **MVP 3 (Planned):** Live MuseScore 4 QML plugin + local MCP bridge for interactive measure-selection editing inside an open MuseScore window.

---

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
