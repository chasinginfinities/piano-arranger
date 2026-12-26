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

1. **Quartal Harmony, Rich Extensions (`maj9`, `m9`, `m11`, `maj7#11`, `6/9`, `9sus4`) & Openness:**
   - Do **not** settle for vanilla triads or plain `m7`s: voice chords with luminous **`maj9`, `maj7#11` (Lydian sparkle on IV), `m9`, `m11`, `6/9`, and stacked-fourth quartals**. Let bittersweet major-2nd / `add9` / `m9` rubs shimmer cleanly inside the damper pedal.
   - Spread voicings cleanly across the hands: open `1–5` or `1–5–9` in the left hand (`hisaishi_quartal_wash`), leaving an airy middle while the right hand selectively adds crystalline 4th/5th/9th bell tones (`hisaishi_quartal_rh`) only on spacious anchor notes.
2. **Silence, Breathing Space & Call-and-Response (Never an 8th-Note Treadmill!):**
   - **Resist filling every beat with mechanical eighth-note arpeggios.** When the melody is actively moving, keep the left hand **sparse and open** (let a single open fifth or `1–5–9` chord ring 2–3 beats inside the pedal).
   - When the melody **pauses or sustains a long note**, answer with a delicate **tenor counter-melody** or **high-register quartal celesta chime** via `measure_overrides`.
3. **The `IV/V` Suspended Cadence (e.g. `F/G` / `C/D` = `9sus4`):**
   - Instead of hammering an aggressive `V7 → I`, float on **`IV/V`** (subdominant triad over dominant bass) at phrase climaxes and pre-chorus turnarounds to create pure Ghibli yearning before resolving home.
4. **The Royal Road (*Ōdō Shinkō*) & Descending Slash Basses:**
   - Lean into bittersweet Japanese cinematic motion: **`IVmaj9 → IV/V (or V9sus4) → iii9 → vi11`**, stepwise descending bass lines (`I → V/VII → vi9 → I/V → IVmaj9 → I/III → ii11 → IV/V`), and poignant modal mixture (`iv(maj7)`, `iv6`, `bVI → bVII → I`).
5. **Storybook Dynamic Arc & Selective Minimalist Contrast:**
   - Begin delicately with a sparse quartal bell prologue (`pp`–`p`), let Theme A breathe with open-space phrasing (`p`–`mp`), reserve crisp minimalist ostinatos (`hisaishi_ostinato`, *Summer*) selectively for buoyant lifts, bloom into wide rolled cinematic swells (`f`), and dissolve into quiet high-register echoes (`pp`–`ppp`, *rit. e dim.*).

## Mapping to `piano-arranger` Primitives

* **Style IDs:** `joe-hisaishi` (lyrical Ghibli *Piano Stories* / ballad default), `joe-hisaishi-ostinato` (buoyant minimalist *Summer* / *Spring* rhythmic engine)
* **LH Textures:** `hisaishi_quartal_wash` (open `1–5–8–9–10` nostalgic Ghibli wave), `hisaishi_ostinato` (crisp minimalist repeating 8th-note cell), `waltz_3_4` / `waltz_lyrical_arp` (Ghibli salon waltz), `sustained_pad` (quartal/music-box intro & coda)
* **RH Styles:** `hisaishi_quartal_rh` (melody + luminous open 4th/5th/9th bell support), `direct_melody` (pure singing line), `sixth_harmony` (warm lyrical duet), `chord_voicing` (sweeping rolled cinematic climax)
* **Reharmonization:** `hisaishi_color` (lush `maj9` / `add9` / `m9` / `m11` / `9sus4` Ghibli extensions), plus explicit `maj9#11`, `IV/V`, `6/9`, and parallel quartal `measure_overrides`
