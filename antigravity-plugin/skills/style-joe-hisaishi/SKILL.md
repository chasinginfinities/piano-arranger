---
name: style-joe-hisaishi
description: >-
  Joe Hisaishi solo piano arrangement skill (Studio Ghibli & Piano Stories):
  quartal and add9/7sus4 open-air harmonies, IV/V suspended cadences, Royal Road
  (IV-V-iii-vi) and descending slash-bass lyricism, minimalist motoric ostinatos
  (Summer), and bittersweet rubato waltzes (Merry-Go-Round of Life). Uses
  progressive disclosure with references/lyrical-ballad.md and
  references/waltz-and-ostinato.md.
---

# Joe Hisaishi — Solo Piano Idiom (*Piano Stories* & Studio Ghibli)

Joe Hisaishi's solo piano writing sits at the luminous crossroads of **American
minimalism** (Philip Glass / Steve Reich), **French Impressionism** (Debussy /
Satie), and **cinematic Romantic storytelling**. The piano should sound **open,
nostalgic, bittersweet, and crystal-clear**—like sunlit air and memory, never
muddy or bombastic.

## Sub-Genre Router (Progressive Disclosure — Read Only What Fits!)

| Source Song Character / Meter | Load Reference |
| :--- | :--- |
| **Nostalgic ballad, pastoral theme, contemplative 4/4 or slow 3/4** (*One Summer's Day*, *Ashitaka and San*, *Town with an Ocean View*, *The Wind Rises*) | Read [references/lyrical-ballad.md](references/lyrical-ballad.md) |
| **Bittersweet 3/4 Ghibli Waltz OR buoyant minimalist 4/4 ostinato** (*Merry-Go-Round of Life*, *Waltz of Chihiro*, *Summer*, *Spring*) | Read [references/waltz-and-ostinato.md](references/waltz-and-ostinato.md) |

## Core Joe Hisaishi Fingerprints

1. **Quartal Harmony & `add9` / `7sus4` Openness:**
   - Replace dense, earthy root-position triads with shimmering **open fifths, stacked fourths (quartals), `add9`, `maj7`, and `7sus4`** colors.
   - Spread voicings cleanly across the hands: resonant `1–5` or `1–5–8–9` in the left hand (`hisaishi_quartal_wash`), leaving an airy middle while the right hand carries melody + crystalline open 4th/5th/9th bell tones (`hisaishi_quartal_rh`).
2. **The `IV/V` Suspended Cadence (e.g. `F/G` = `G9sus4`):**
   - Instead of hammering an aggressive `V7 → I`, float on **`IV/V`** (subdominant triad over dominant bass) at phrase climaxes and pre-chorus turnarounds via `measure_overrides` (when the melody avoids the leading tone) to create pure Ghibli yearning before resolving home.
3. **The Royal Road (*Ōdō Shinkō*) & Descending Slash Basses:**
   - Lean into bittersweet Japanese cinematic motion: **`IVmaj7 → V7 (or IV/V) → iii7 → vi7`**, stepwise descending bass lines (`I → V/VII → vi → I/V → IV → I/III → ii7 → IV/V`), and heroic/nostalgic modal mixture (`iv`, `bVI → bVII → I`).
4. **Minimalist Ostinato vs. Sweeping Arpeggio Contrast:**
   - Pair hypnotic repeating 8th-note rhythmic cells (`hisaishi_ostinato`, inspired by *Summer* and *Spring*) with broad, singing pentatonic/diatonic melodies—gradually morphing register and density every 4–8 bars.
5. **Storybook Dynamic Arc & Register Transparency:**
   - Begin delicately—often with a solo music-box/quartal bell prologue (`pp`–`p`)—build through flowing nostalgic waves (`mp`–`mf`), bloom into a soaring wide-rolled orchestral climax (`f`, with rolled wide chords rather than harsh pounded octaves), and dissolve into quiet high-register echoes (`pp`–`ppp`, *rit. e dim.*).

## Mapping to `piano-arranger` Primitives

* **Style IDs:** `joe-hisaishi` (lyrical Ghibli *Piano Stories* / ballad default), `joe-hisaishi-ostinato` (buoyant minimalist *Summer* / *Spring* rhythmic engine)
* **LH Textures:** `hisaishi_quartal_wash` (open `1–5–8–9–10` nostalgic Ghibli wave), `hisaishi_ostinato` (crisp minimalist repeating 8th-note cell), `waltz_3_4` / `waltz_lyrical_arp` (Ghibli salon waltz), `sustained_pad` (quartal/music-box intro & coda)
* **RH Styles:** `hisaishi_quartal_rh` (melody + luminous open 4th/5th/9th bell support), `direct_melody` (pure singing line), `sixth_harmony` (warm lyrical duet), `chord_voicing` (sweeping rolled cinematic climax)
* **Reharmonization:** `hisaishi_color` (tasteful `add9` / `maj7` / `m7` Ghibli warmth without clashing against the melody), plus explicit `IV/V` & parallel quartal `measure_overrides`
