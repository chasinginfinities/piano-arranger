---
name: style-french-impressionism
description: >-
  French Impressionist solo piano school guide (Claude Debussy & Maurice Ravel):
  parallel chord planing, modal/pentatonic/whole-tone color palettes, static
  open-fifth bass pedal points, shimmering harp/water arpeggios, extreme
  register spacing, and coloristic pedaling. Uses progressive disclosure with
  references/debussy.md and references/ravel.md.
---

# French Impressionist School (Debussy & Ravel)

French Impressionism treats the piano as an **acoustic canvas of light, color,
and overtones**—never a heavy percussive hammer machine. Harmony exists for its
luminous resonance rather than heavy Germanic dominant-tonic drive.

## Composer Router (Progressive Disclosure — Read Only What Fits!)

| Requested Aesthetic / Mood | Load Reference |
| :--- | :--- |
| **Atmospheric mist, open-fifth bells, hazy pedaling, *Clair de Lune* / *Préludes*** (Claude Debussy) | Read [references/debussy.md](references/debussy.md) |
| **Crystalline precision, sparkling harp/water arpeggios, lush maj9 clarity, *Pavane* / *Jeux d'eau*** (Maurice Ravel) | Read [references/ravel.md](references/ravel.md) |

*(When the user asks broadly for "French Impressionist" style, blend Debussy's open-fifth pedal mist in openings/codas with Ravel's shimmering harp textures in flowing choruses!)*

## Core French Impressionist Fingerprints

1. **Parallel Chord Planing (Parallelism):**
   - Abandon strict classical voice-leading prohibitions—move open 4ths/5ths, triads, 7th, or 9th shapes in parallel blocks (`impressionist_planing`) either **diatonically** (within the key/mode) or **chromatically** for luminous color washes.
2. **Modal, Pentatonic & Whole-Tone Color:**
   - Soften stark V–I cadences with unresolved major 7ths, major 9ths, `add6/9`, and Lydian (`#4`) or Dorian (`#6`) inflections.
   - Use **pentatonic** flourishes (for pastoral/bell-like openness) or brief **whole-tone** drifts (on transitional/dominant bars via `measure_overrides`) to create dreamlike weightlessness.
3. **Static Pedal Points & Open Fifths:**
   - Anchor passages on resonant low **open fifths** (`bass + P5`, never muddy close triads below `C3`) via `impressionist_pedal_mist`, letting upper 9th/quartal clouds float freely overhead.
4. **Shimmer Textures & Extreme Register Spacing:**
   - Leave airy middle space between deep resonant bass anchors and sparkling treble bell harmonics (`G5–E6`), linked by fluid harp-like arpeggio ripples (`impressionist_shimmer`).
5. **Coloristic Pedaling & Understated Peaks:**
   - Keep dynamics refined (`pp`–`mf`, with rare luminous *sonore sans dureté* `f` peaks—never harsh pounded octaves). Favor *una corda* intimacy, *sans rigueur* rubato, and gentle pedal blending.

## Mapping to `piano-arranger` Primitives

* **Style IDs:** `french-impressionism`, `debussy-impressionist`, `ravel-impressionist`
* **LH Textures:** `impressionist_pedal_mist` (open-5th bass pedal + floating quartal/9th cloud), `impressionist_shimmer` (liquid 5th/9th harp wave), `sustained_pad`, `nocturne_arpeggio` (broad luminous peak)
* **RH Styles:** `impressionist_planing` (parallel 4ths/5ths/9ths), `direct_melody` (pure crystalline treble line), `chord_voicing` (luminous non-percussive bell swells)
