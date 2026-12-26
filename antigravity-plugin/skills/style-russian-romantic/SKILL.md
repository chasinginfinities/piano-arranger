---
name: style-russian-romantic
description: >-
  Tier-1 Russian Romantic solo piano school guide (Rachmaninoff, Scriabin,
  Tchaikovsky, Medtner): symphonic piano sonority, deep contraoctave bass
  anchors, sweeping multi-octave arpeggios, chromatic inner counter-melodies
  (podgoloski), plagal melancholy, and monumental dynamic arcs. Load alongside
  arrange-piano (and optionally style-rachmaninoff).
---

# Russian Romantic Piano School

Use this Tier-1 school skill for broad, deeply emotional, orchestrally conceived
Russian Romantic piano writing (or pair it with `style-rachmaninoff`).

## Core Russian Romantic Principles

1. **The Piano as a Symphony Orchestra:**
   - Exploit the full compass of the keyboard—deep contraoctave bass anchors (`E1–G2`) supporting warm cello/horn tenor harmonies (`C3–G4`) and soaring violin-like treble melodies (`G4–C6`).
   - Favor rich, resonant doublings across registers over dry classical sparseness, while always keeping individual chord spans ergonomically playable (`<= 12` semitones, or rolled with `arpeggiate`).
2. **Long-Breathed Cantabile & *Podgoloski* (Inner Counter-Voices):**
   - Russian lyric melodies are broad, vocal, and stepwise—often circling around a poignant upper pitch before sighing downward.
   - Weave dark, yearning chromatic inner lines (descending half-steps in the tenor/alto voices, played by the thumbs) underneath sustained melody notes.
3. **Harmonic Gravity & Modal Pathos:**
   - Emphasize rich **plagal** cadences (`iv → I` / `iiø7 → I`), sudden minor-to-major rays of sunlight (`bVI` / `IV` / `I`), expressive diminished-7th passing harmonies, and aching 9th/11th suspensions over dominant pedals.
4. **Monumental Elastic Rubato & Dynamic Architecture:**
   - Shape entire sections like slow ocean swells: brooding `p`/`mp` opening → surging `mf` growth → passionate `f` *agitato* buildup → one towering `ff` *Maestoso* climax (with *allargando* breadth, `tempo_scale ~ 0.94–0.96`) → hushed nostalgic epilogue.

## Mapping to `piano-arranger` Primitives

* **Style IDs:** `russian-romantic`, `rachmaninoff-romantic`
* **LH Textures:** `rachmaninoff_surge` (cathedral octave + sweeping 2-octave wave), `rachmaninoff_bells` (tolling bass octaves + resonant chords), `agitato_surge`, `sustained_pad`
* **RH Styles:** `russian_cantabile` (warm inner-thumb filled lyricism), `chord_voicing`, `russian_climax_chords` (massive 4-note octave-framed symphonic chords), `octaves`
