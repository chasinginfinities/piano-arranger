---
name: style-bill-evans
description: >-
  Bill Evans solo piano arrangement skill featuring alternating Type A/B
  rootless left-hand voicings (3-5/13-7-9 and 7-9-3-5/13), quartal 'So What'
  voicings, inner-voice thumb counterpoint, locked-hands chords, and lyrical
  jazz ballad / waltz displacement. Uses progressive disclosure with
  references/ballad.md and references/jazz-waltz.md.
---

# Bill Evans — Solo Piano Style Guide

Bill Evans fused classical voice-leading (Bach, Debussy, Ravel) with modern jazz
harmony. His solo arrangements feel like an intimate, singing four-part vocal
choir—never mechanical, never loud for show, and always frictionlessly voice-led.

## Sub-Genre Router (Progressive Disclosure — Read Only What Fits!)

| Source Song Feel / Meter | Load Reference |
| :--- | :--- |
| **Slow ballad / rubato (`4/4` or free, 55–88 BPM)** — *My Foolish Heart*, *Peace Piece*, *Blue in Green* | Read [references/ballad.md](references/ballad.md) |
| **Jazz waltz (`3/4`, 90–145 BPM)** — *Waltz for Debby*, *Very Early* | Read [references/jazz-waltz.md](references/jazz-waltz.md) |

## Signature Bill Evans Fingerprints

1. **Alternating Rootless Type A & Type B Left-Hand Voicings:**
   - **Type A (bottom on 3rd):** `Maj9 = 3-5-7-9` · `m9 = b3-5-b7-9` · `Dom13 = 3-13-b7-9`
   - **Type B (bottom on 7th):** `Maj9 = 7-9-3-5` · `m9 = b7-9-b3-5` · `Dom13 = b7-9-3-13`
   - Alternate Type A ↔ Type B through `ii–V–I` progressions so common tones stay glued and inner guide tones slide by half-steps in the warm `E3–G4` zone.
2. **Quartal ("So What") Harmony:**
   - Stack three perfect fourths + a major third on top (e.g., `D–G–C–F–A` on `Dm11`, or `3–6–9` fourth stacks on major/dominant chords) for luminous modal intros, bridges, and reflective codas.
3. **Inner-Voice Counterpoint in the Thumbs:**
   - Treat chords as living horizontal lines, not vertical blocks. Let the LH or RH thumb weave descending chromatic lines (`maj7 → 6 → b6 → 5` or `9 → b9 → 1`), suspensions (`4–3`), and delayed inner resolutions via `measure_overrides`.
4. **Locked-Hands Block Chords (Emotional Swells):**
   - On expressive bridges or secondary choruses, harmonize melody phrases in close 3–4 note jazz block chords (`jazz_locked_hands`) moving in parallel with the melody before relaxing back into sparse, conversational textures.
5. **Solo Piano Bass Strategy:**
   - Without a trio bassist, briefly touch low roots (`A1–B2`) on structural downbeats or harmonic pivots (using sustain pedal to catch the bass resonance), then immediately float up into rootless Type A/B voicings so the mid-register stays crystalline.

## Mapping to `piano-arranger` Primitives

* **Style ID:** `bill-evans-jazz`
* **LH Textures:** `jazz_waltz_comp` (root + displaced Type A/B), `jazz_rootless_comp` (pure voice-led Type A/B), `jazz_quartal_comp` (stacked-4th modal pads)
* **RH Styles:** `jazz_melody_shells` → `jazz_locked_hands` (bridge/peak) → `jazz_melody_shells` (reflective close)
* **Reharmonization:** `reharmonize: "jazz_color"` (or `"none"` when the source already specifies rich 7th/9th jazz chords).
