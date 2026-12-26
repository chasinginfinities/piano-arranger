---
name: style-rachmaninoff
description: >-
  Sergei Rachmaninoff solo piano arrangement skill featuring sweeping wide
  arpeggio canvases, singing inner-thumb cantabile melodies, Russian Orthodox
  cathedral bell sonorities (campanelli), chromatic inner counterpoint, and
  ergonomically rolled symphonic climaxes. Uses progressive disclosure with
  references/prelude.md and references/vocalise-elegy.md.
---

# Sergei Rachmaninoff — Solo Piano Style Guide

Rachmaninoff treats the piano as a dark, glowing orchestra haunted by Russian
cathedral bells and sweeping vocal melody. Keep his lush harmonic weight while
ensuring **mortal-hand playability** (cap simultaneous spans at `<= 12`
semitones and mark wide lush sonorities with `arpeggiate`).

## Sub-Genre Router (Progressive Disclosure — Read Only What Fits!)

| Source Song Feel / Request | Load Reference |
| :--- | :--- |
| **Dramatic, heroic, or turbulent climax** — *Preludes Op. 23/32, Concerto No. 2* | Read [references/prelude.md](references/prelude.md) |
| **Nostalgic, bittersweet, singing ballad / waltz** — *Vocalise Op. 34 No. 14, Élégie Op. 3 No. 1* | Read [references/vocalise-elegy.md](references/vocalise-elegy.md) |

*(For songs that begin intimately and surge into a towering climax, combine `references/vocalise-elegy.md` for verses/outro with `references/prelude.md` for bridge/climax!)*

## Signature Rachmaninoff Fingerprints

1. **The Wide "Sonic Canvas" Left Hand:**
   - Replace static block chords with sweeping, wide-ranging broken arpeggios (`bass octave → 5th → octave → 10th → upper chord tone → arch return`, `rachmaninoff_surge`) that flood the middle-low register with warm, harp-like resonance under the pedal.
2. **Singing Inner-Thumb Melody & Counter-Lines:**
   - Wrap rich chord tones around the main melody (`russian_cantabile`), and during sustained melody notes weave a yearning cello-like inner counter-melody between the thumbs (`measure_overrides`).
3. **Cathedral Bell Resonance (*Campanelli*):**
   - Anchor peaks with deep, tolling low bass octaves (`A1–G2`) answered by resonant mid-register overtone chords (`rachmaninoff_bells`), letting the sustain pedal accumulate a grand, metallic bell ring (always cleared cleanly on chord changes!).
4. **Thick Symphonic Climaxes (Playable for Normal Hands):**
   - Frame climactic melody notes in massive 4-note octave-framed chords (`russian_climax_chords`, span `= 12`) with `accent` and `arpeggiate` on sustained summit chords, broadening the tempo (`tempo_scale: 0.94–0.96`, *Maestoso / allargando*) so the climax feels colossal rather than rushed.
5. **Chromatic Inner Sighs & Plagal Shadows:**
   - Highlight minor-subdominant (`iv`) shifts, descending chromatic alto/tenor lines (`5 → b5 → 4 → 3`), and aching 9th/11th suspensions before resolving softly to the tonic.

## Mapping to `piano-arranger` Primitives

* **Style ID:** `rachmaninoff-romantic`
* **LH Textures:** `rachmaninoff_surge` (verses/choruses), `agitato_surge` (stormy buildup), `rachmaninoff_bells` (cathedral climax), `sustained_pad` (hushed epilogue/coda)
* **RH Styles:** `russian_cantabile` → `chord_voicing` → `russian_climax_chords` (peak) → `bel_canto` (fading epilogue)
