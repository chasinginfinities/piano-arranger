---
name: style-direct-transcription
description: >-
  Faithful solo piano reduction and direct transcription skill for vocal, pop,
  soundtrack, and orchestral songs. Prioritizes maximum accuracy to the source
  recording: exact melody, exact harmony/bassline, 4-layer piano reduction
  (vocal lead, bass/kick anchor, inner pad, groove), and zero stylized
  reharmonization. Load alongside arrange-piano when the user asks for a direct,
  accurate, or faithful transcription.
---

# Direct Transcription — Faithful Solo Piano Reduction

Use this skill when the user wants a solo piano score **as accurate to the
source recording as possible** (no Chopin ornaments, no jazz reharmonization,
no foreign meter).

## Core Philosophy: The 4-Layer Reduction Blueprint

A great faithful transcription does not blindly dump every track onto two staves;
it translates the recording's four acoustic layers cleanly to ten fingers:

1. **Layer 1 — Vocal / Lead Melody (Top Priority):**
   - Preserve exact quantized pitches and rhythms from the verified `leadsheet.json`.
   - Never add Baroque/Romantic turns, extra appoggiaturas, or rhythmic embellishments.
   - Keep the melody cleanly projected in the right hand (`direct_melody` in verses; `direct_harmony_fill` only in dense choruses where the track swells).
2. **Layer 2 — Bass & Low-End Anchor (LH Low Register):**
   - Honor every slash bass and chromatic bassline from `bass.wav` verbatim.
   - Use resonant single roots or open 5ths/octaves on downbeats (never muddy close triads below `C3`).
   - Match the recording's low-end feel: sustained low roots for ballads, steady broken pulses for pop/acoustic tracks, octave anchors for full-band choruses.
3. **Layer 3 — Inner Voices & Harmonic Pad (Prevent the "Hollow Middle"):**
   - Avoid leaving a gap between low bass and high melody; spread chord tones into warm, voice-led middle-register chords (`C3–G4`) shared between LH and RH lower fingers.
   - Treat string/synth/cello counter-lines as horizontal melodies—capture iconic counter-melodies or suspensions explicitly with `measure_overrides`.
4. **Layer 4 — Rhythmic Groove & Textural Contrast:**
   - Mirror the source's exact energy arc across sections:
     - **Intro / Verse 1:** Thin and transparent (`direct_bass_chords` + `direct_melody`, `p`/`mp`).
     - **Pre-Chorus / Verse 2:** Flowing forward motion (`direct_broken_pop` + `direct_melody`, `mp`).
     - **Chorus / Peak:** Full orchestral/band spread (`direct_chorus_drive` + `direct_harmony_fill`, `mf`/`f`).
     - **Instrumental Intro / Solo / Piano Outro:** Inspect `other.wav` and transcribe signature riffs, motifs, or solo piano chords directly via `measure_overrides`.

## Strict Fidelity Rules

* **`reharmonize: "none"` everywhere** — never substitute or alter the song's real chords.
* **`tempo_scale: 1.0`** across standard sections (only dip slightly if the recording itself has a true *ritardando* outro).
* **Articulation mirrors the track:** Use `pedal: "none"` and detached touches for pizzicato/staccato sections; `pedal: "measure"` or `"half_measure"` for sustained pads and piano ballads.

## Mapping to `piano-arranger` Primitives

* **Style ID:** `direct-transcription`
* **LH Textures:** `direct_bass_chords` (sparse/intimate), `direct_broken_pop` (flowing pop/ballad groove), `direct_chorus_drive` (full chorus), `sustained_pad` (ambient intro/outro)
* **RH Styles:** `direct_melody` (pure lead line), `direct_harmony_fill` (lead + subtle chord tones on strong/long notes in big choruses), `octaves` (only if the original track has a massive belted climax)
