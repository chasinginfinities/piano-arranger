---
name: style-cool-jazz
description: >-
  Tier-1 Cool Jazz and modern lyrical jazz piano school guide: guide-tone voice
  leading (3rds and 7ths), rootless left-hand voicings, 9th/11th/13th upper
  structures, quartal harmony, rhythmic displacement, and understated dynamics.
  Load alongside arrange-piano (and optionally style-bill-evans).
---

# Cool Jazz & Modern Lyrical Jazz Piano School

Use this Tier-1 school skill for understated, harmonically rich solo jazz piano
(or pair it with `style-bill-evans` for Bill Evans's exact voicing craft).

## Core Jazz Piano Principles

1. **Guide Tones (3rd & 7th) Drive Everything:**
   - The 3rd defines major/minor quality; the 7th defines harmonic function and resolves smoothly by half-step (`7th → 3rd`) across `ii–V–I` and circle-of-fifths motion.
   - Omit redundant roots in middle-register chords to keep the texture airy, clear, and modern (`E3–G4`).
2. **Extended Color Palette (9, 11, 13):**
   - Plain triads sound overly stark in Cool Jazz—enrich major chords to `maj7` / `maj9` / `6/9`, minor chords to `m7` / `m9` / `m11`, and dominants to `13` / `9` / `7alt`.
   - Use **tritone substitutions** (`bII7` replacing `V7`, e.g. `Db13 → Cmaj9`) and passing diminished/chromatic `ii–V` insertions sparingly at phrase turnarounds via `measure_overrides`.
3. **Quartal Harmony & Open Space:**
   - Stack perfect fourths (`P4 + P4 + M3`) on modal or static sections to create floating, Impressionist-inflected space.
   - Leave breathing room: silence and single-note melodic statements carry as much weight as dense chords.
4. **Rhythmic Elasticity & Displacement:**
   - Never lock the left hand into a rigid classical pulse—displace comping chords onto beat 2, the "and" of 2, or beat 3, tie harmonies across barlines, and use gentle hemiola phrasing in `3/4` waltzes.
5. **Understated Dynamics & Warm Pedaling:**
   - Live predominantly in `pp`–`mf` with intimate touch; save `f` for rare emotional peaks. Use clean measure or half-measure pedaling so extended 9ths and 13ths never blur across chord changes.

## Mapping to `piano-arranger` Primitives

* **Style IDs:** `cool-jazz`, `bill-evans-jazz`
* **LH Textures:** `jazz_waltz_comp` (`3/4` displaced root + Type A/B comping), `jazz_rootless_comp` (smooth alternating Type A/B rootless voicings), `jazz_quartal_comp` (open modal stacked 4ths), `sustained_pad`
* **RH Styles:** `jazz_melody_shells` (melody + 3rd/7th/9th guide-tone shells), `jazz_locked_hands` (close block-chord / Drop-2 voicings), `direct_melody` (clean single-note lyrical lines)
* **Reharmonization:** `reharmonize: "jazz_color"` upgrades plain triads into `maj9` / `m9` / `13` automatically.
