---
name: arrange-piano
description: >-
  Arrange songs (YouTube URLs, Spotify links, MP3/M4A/WAV audio, MIDI,
  MusicXML, or JSON lead sheets) into playable solo piano scores compatible
  with MuseScore 4, including classical style transformations such as Chopin
  Ballade No. 1, automated playability critique, and iterative bar-level
  refinement using the local piano-arranger toolkit.
---

# Solo Piano Arranger Workflow (Antigravity-Native)

Use this skill whenever the user wants to arrange a song (audio, YouTube,
Spotify, MIDI, or MusicXML) for solo piano, apply a composer/piece style (such
as *Chopin Ballade No. 1*), iterate on specific measures, validate pianist
playability, or export MuseScore 4 files.

This workflow runs **directly on Antigravity's own agent & quota** — no
separate `GEMINI_API_KEY` is needed. You act as the musical arranger and call
the deterministic `piano_arranger` Python toolkit to ingest audio, inspect
inputs, compile MusicXML/MIDI, validate playability, and render via MuseScore 4.

## Locating the Toolkit

Run commands using the `piano-arranger` repository at
`/Users/raymond/.gemini/antigravity/scratch/piano-arranger`:

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger <subcommand>
```

If installed in a virtualenv (`pip install -e .`), you can call `piano-arranger` directly.

## Step 0 (For Audio / YouTube / Spotify Inputs): Ingest to LeadSheet

First check available audio tools (`afconvert`, `ffmpeg`, `yt-dlp`, `demucs`, `basic-pitch`):

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger audio-status
```

Then ingest the audio file or URL into a reusable symbolic LeadSheet JSON (and
optional extracted MIDI) so subsequent arrangement iterations are instant:

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger ingest <audio_or_url> \
  -o work/leadsheet.json \
  --save-midi work/extracted.mid \
  --start 0 --duration 45
```

- Local `.mp3`, `.m4a`, `.aac`, `.flac`, `.wav`, `.aiff` work out of the box on macOS via `afconvert` + the built-in pure-Python DSP analyzer.
- YouTube URLs and Spotify track URLs (resolved DRM-safely via Spotify oEmbed + YouTube audio match) require `yt-dlp`.
- For dense full-band mixes, Demucs stem separation and Basic Pitch neural transcription are used automatically when installed.
- Always inspect `work/leadsheet.json` and, if needed, clean up any obvious audio-extraction hiccups (e.g., pass `--tempo`, `--source-key`, or fix a stray chord/melody note in `work/leadsheet.json`) before arranging!

## Step 1: Inspect the Musical Input

Inspect the `.json`, `.mid`, `.musicxml`, `.mxl`, or audio source and check available styles:

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger inspect work/leadsheet.json --json
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger styles --json
```

Identify:
- Key, mode, meter, tempo, total measures, and melodic range
- Section boundaries (Intro / Verse / Chorus / Bridge / Climax)
- Harmonic cadence points where Romantic colors (Neapolitan `bII6`, secondary
  dominants, chromatic mediants, pedal points) fit naturally

## Step 2: Draft an Arrangement Plan (Spec JSON)

Generate a baseline `ArrangementSpec` JSON, then **customize it thoughtfully**
to match the user's prompt rather than accepting a flat default:

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger plan work/leadsheet.json \
  --style chopin-ballade-1 \
  --meter 6/4 \
  -o work/arrangement_spec.json
```

When editing `work/arrangement_spec.json`:
- **Shape a genuine narrative arc** across `plan.sections`:
  - `texture`: `chopin_waltz_lh`, `nocturne_arpeggio`, `agitato_surge`, `chordal_climax`
  - `rh_style`: `solo_melody`, `bel_canto`, `sixth_harmony`, `chord_voicing`, `octaves`
  - `reharmonize`: `none`, `romantic_color`, `dramatic`, `neapolitan_cadence`
  - `dynamics`: `pp`, `p`, `mp`, `mf`, `f`, `ff`
  - `pedal`: `measure`, `half_measure`, `none`
- **Use `measure_overrides` (keyed by 1-indexed output measure number)** to
  hand-craft signature musical moments (cadenzas, counter-melodies, custom
  reharmonizations, chromatic transitions, or bar-range user edits):
  - Compact note DSL supports single notes, chords (`[D5+G5]`), and rests (`R`):
    `"G4:1.5, Bb4:0.5, [D5+G5]:2.0, [C5+Eb5]:2.0"`
  - Or structured event lists with `pitches`, `offset`, `duration`, `velocity`,
    `articulations` (`"accent"`, `"tenuto"`, `"staccato"`, `"arpeggiate"`),
    `slur_start`, `slur_stop`.

## Step 3: Build, Critique, and Iterate Until Clean

Compile the spec into MuseScore-compatible MusicXML + MIDI and inspect the
automated **Playability & Theory Critic** output:

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger build work/leadsheet.json \
  --spec work/arrangement_spec.json \
  -o out/<piece>.musicxml \
  --midi out/<piece>.mid \
  --json
```

Check the `critique` object:
- **Zero errors required (`passed: true`):** Fix any `MEASURE_OVERFLOW`,
  `VOICE_OVERLAP`, `HAND_SPAN_UNPLAYABLE`, `TOO_MANY_NOTES_IN_HAND`, or
  `OUT_OF_PIANO_RANGE`.
- **Address playability warnings:** Resolve `MUDDY_LOW_CHORD`, `HAND_CROSSING`,
  `FAST_LEAP`, and unwanted `HARMONIC_CLASH` warnings by refining
  `measure_overrides` or section textures and re-running `build`.

## Step 4: Render with MuseScore 4 (When Installed)

Check MuseScore 4 CLI status and export `.mscz`, `.pdf`, or `.mp3` previews:

```bash
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger build work/leadsheet.json \
  --spec work/arrangement_spec.json \
  -o out/<piece>.musicxml \
  --render mscz,pdf,mp3
```

Always report clickable file links to the generated `.musicxml`, `.mid`, and any
rendered `.mscz`/`.pdf`/`.mp3` files, plus a concise summary of the critic score
and musical choices so the user can ask for targeted bar-by-bar revisions.
