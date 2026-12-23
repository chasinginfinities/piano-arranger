---
name: style-romantic-school
description: >-
  Broad 19th-century European Romantic solo piano style guide (cantabile melody
  voicing, warm tenor harmonies, rubato, pedaling, modal mixture, and dramatic
  dynamic arcs). Load alongside arrange-piano for Romantic piano arrangements.
---

# 19th-Century European Romantic School

Use this skill as the foundational Romantic aesthetic (or pair it with a
composer-specific skill like `style-chopin`).

## Core Piano Principles

1. **Vocal *Bel Canto* Top Voice:**
   - The right-hand melody is a human singer. Never bury it under heavy left-hand chords or cluttered inner voices.
   - Let long melodic notes breathe; avoid over-filling every beat with busy notes.
2. **Three-Layer Piano Stratification:**
   - **Bass (`A1–B2`):** Resonant single roots or open octaves/fifths (never muddy close triads below `C3`).
   - **Tenor Accompaniment (`C3–G4`):** Warm, smoothly voice-led harmonies that fill the middle register without colliding with the melody.
   - **Soprano Melody (`G4–C6`):** Singing line, optionally doubled in warm 3rds/6ths for lyrical contrast and octaves only at true structural climaxes.
3. **Expressive Harmony & Form Arc:**
   - Honor the song's natural breathing room and multi-bar phrases.
   - Highlight built-in bittersweet colors (minor `iv` in major, chromatic descending bass lines, secondary dominants `V/V` and `V/ii`, deceptive `V → vi` turns).
   - Tell a story across dynamics: `p` (intimate opening) → `mp/mf` (flowing middle) → `f/ff` (single earned climax) → `pp/ppp` (reflective coda/epilogue).
4. **Pedaling Discipline:**
   - Clear the sustain pedal cleanly at every harmony change (`measure` for 1-chord bars, `half_measure` whenever chords shift mid-bar).

## Mapping to `piano-arranger` Primitives

* **3/4 Waltzes:** `waltz_3_4`, `waltz_lyrical_arp`, `sustained_pad`, `chordal_climax`
* **4/4 or 6/8 Ballads:** `nocturne_arpeggio`, `chopin_waltz_lh`, `agitato_surge`, `chordal_climax`
* **RH Voicings:** `bel_canto` → `sixth_harmony` → `chord_voicing` → `octaves`
