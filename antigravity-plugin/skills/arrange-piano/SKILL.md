---
name: arrange-piano
description: >-
  Core style-agnostic workflow for arranging songs (YouTube URLs, Spotify links,
  MP3/M4A/WAV audio, MIDI, MusicXML, or JSON lead sheets) into full-length,
  playable MuseScore 4 solo piano scores. Handles audio/MIDI ingestion, meter
  and duration fidelity checks, chord cross-checking, progressive-disclosure
  style skill routing, playability critique, and MuseScore rendering.
---

# Solo Piano Arranger — Core Workflow (Style-Agnostic)

Use this skill as the conductor whenever the user wants to arrange a song for
solo piano, inspect an audio/MIDI source, refine bars, validate pianist
playability, or export MuseScore 4 files.

This workflow runs **directly inside Antigravity using your Antigravity quota**
— no separate `GEMINI_API_KEY` is needed.

## Toolkit Command Prefix

Use the project virtualenv when available (includes `demucs` vocal stem
separation and `librosa` `pYIN` vocal F0 tracking), or fall back to pure
Python stdlib:

```bash
/Users/raymond/.gemini/antigravity/scratch/piano-arranger/.venv/bin/piano-arranger <subcommand>
# Fallback without venv:
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger <subcommand>
```

---

## Step 1: Source Fidelity First (Real Vocal Melody, True Meter & Full Form!)

Before picking a single piano texture, lock down the **real musical facts** of
the source song:

1. **Acquire, Isolate Vocals, & Extract Real Singer Melody:**
   - Check tools (`audio-status`) and ingest audio/URLs with stem caching (`ingest <source> --stems-dir work/stems/<song> --source-meter <meter> -o work/leadsheet.json --save-midi work/extracted.mid`).
   - **For songs with a singer, the melody MUST come from the singer's isolated vocal stem (`vocals.wav`) tracked via `pYIN`/`YIN` F0** — never rely on raw full-mix FFT skyline or invent a melody from vague ear-impressions!
   - When the singer is silent (intros, instrumental solos, piano outros), the pipeline automatically falls back to the instrumental stem (`other.wav`).
   - **Listen to the actual audio** (and the isolated `vocals.wav` stem via `read_file`) to verify phrasing, meter, and section boundaries against the extracted notes.
2. **Cross-Check Harmony Online:**
   - When the song is a known track, run targeted `search_web` queries for published chord charts/tabs to cross-check verse, pre-chorus, chorus, bridge, and outro harmonies (especially modal mixture, diminished passing chords, and secondary dominants!).
3. **Verify True Meter & Duration Math (Critical Guardrail!):**
   - Determine the song's natural meter (`3/4` waltz, `4/4`, `6/8`, `12/8`, etc.) — **do NOT force a foreign meter onto a song unless the user explicitly asks to recast it.**
   - Check the pacing formula against the actual recording length:
     $$\text{bars} \approx \frac{\text{recording\_seconds}}{\text{measure\_quarters} \times (60 / \text{bpm})}$$
   - Example: A 2m51s (171s) `3/4` waltz at ~103 BPM (`1.75s/bar`) is roughly **90–100 bars** (where most harmonies breathe across 1–2 full bars), NOT 35–40 compressed bars!
   - Map **every section** of the original form (Intro, Verse 1, Pre-Chorus, Chorus 1, Verse 2/Chorus 1b, Bridge, Final Climax Chorus, Epilogue, Instrumental Outro) unless the user asks for an abridged excerpt.

---

## Step 2: Route to a Style Skill (Progressive Disclosure)

Do **not** hardcode one composer's habits into every arrangement. Load **only**
the relevant School and/or Composer skill for the user's request:

| Requested Style / Aesthetic | Load Skill(s) |
| :--- | :--- |
| General 19th-c. European Romantic | `style-romantic-school` |
| Chopin (Waltz, Nocturne, Ballade, etc.) | `style-chopin` *(then read only the matching `references/*.md`)* |
| Adding a new school or composer (Ravel, Bill Evans, Rachmaninoff, Cool Jazz, Russian Romantic, etc.) | Read [references/adding-styles.md](references/adding-styles.md) |

Run `styles --json` to see all built-in Python presets and texture IDs.

---

## Step 3: Author the Curated Lead Sheet & `ArrangementSpec`

1. Save a clean, full-form `work/<song>_leadsheet.json` with accurate key, true meter, tempo, section labels, verified chords, and faithful melody pitches/rhythms.
2. Create `work/<song>_spec.json` combining:
   - `plan.sections`: section-by-section texture, `rh_style`, dynamics, expression, `tempo_scale` (rubato!), and pedaling.
   - Available LH textures: `waltz_3_4`, `waltz_lyrical_arp`, `nocturne_arpeggio`, `sustained_pad`, `chopin_waltz_lh`, `agitato_surge`, `chordal_climax`, `jazz_waltz_comp`, `jazz_rootless_comp`, `impressionist_shimmer`, `rachmaninoff_surge`.
   - Available RH styles: `solo_melody`, `bel_canto`, `sixth_harmony`, `chord_voicing`, `octaves`, `jazz_melody_shells`, `impressionist_planing`, `russian_cantabile`.
   - `measure_overrides`: hand-crafted openings, transitions, cadenzas, counter-melodies, and custom endings via compact DSL (`"G4:1.0, Bb4:0.5, [D5+G5]:1.5"`) or explicit event dicts.

---

## Step 4: Build, Audit Playability + Duration, and Iterate

Always pass `--expected-duration <source_seconds>` when building full-song arrangements so the critic checks both **playability** AND **pacing**:

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger build \
  work/<song>_leadsheet.json \
  --spec work/<song>_spec.json \
  --expected-duration <source_seconds> \
  -o out/<song>.musicxml \
  --midi out/<song>.mid \
  --json
```

Iterate until:
- `passed: true` (**0 errors**: no overflows, overlaps, out-of-range notes, or impossible spans)
- **0 avoidable warnings**: fix any `PACING_DURATION_MISMATCH`, `MUDDY_LOW_CHORD`, `FAST_LEAP`, `HAND_CROSSING`, or unwanted `HARMONIC_CLASH`.

---

## Step 5: Render via MuseScore 4 & Visually Inspect

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger build \
  work/<song>_leadsheet.json \
  --spec work/<song>_spec.json \
  --expected-duration <source_seconds> \
  -o out/<song>.musicxml \
  --render mscz,pdf,mp3
```

Inspect the rendered PDF (`read_file` on `out/<song>.pdf`) to check for clipped titles/expressions, clean beaming, readable notation, and dynamic balance, then share clickable links to `.mscz`, `.pdf`, `.mp3`, `.musicxml`, and `.mid`.
