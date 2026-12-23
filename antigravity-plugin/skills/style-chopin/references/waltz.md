# Chopin Waltz Idiom (`3/4` — Op. 64 No. 2, Op. 69 No. 1 "L'Adieu", Op. 34 No. 2)

Use this sub-guide for songs whose natural pulse is a **`3/4` waltz** (~80–130 BPM).

## Rhythmic & Textural Craft

1. **Let Harmonies Breathe Across Full `3/4` Bars:**
   - Never cram 2 lyrical phrases into a single `3/4` bar. In a ~100 BPM waltz (`~1.7–1.8s` per bar), most chords span **1 or 2 full `3/4` bars**.
   - On 2-bar static harmonies, let the left-hand bass gently alternate (`root` on bar 1 → `5th` or `3rd` on bar 2 — handled automatically by `waltz_3_4`!).
2. **Classic Chopin Waltz Texture Progression:**
   - **Intro / Prologue:** `sustained_pad` or sparse hand-crafted arpeggiated `measure_overrides` (`p`, *Lento / Rubato*).
   - **Intimate Verse:** `waltz_3_4` (buoyant `ONE – two – three` bass-chord-chord pulse, beat 3 lighter than beat 2!) + `bel_canto` RH melody.
   - **Flowing Lyrical Chorus / *Più lento*:** Switch LH to `waltz_lyrical_arp` (sweeping 6-eighth-note rising arpeggios per `3/4` bar, like Op. 64 No. 2's *Più lento* middle section!) + `sixth_harmony` RH.
   - **Passionate Bridge / Development:** `nocturne_arpeggio` or `waltz_lyrical_arp` + `chord_voicing` RH (`mf` → `f`), driving smoothly into the dominant preparation.
   - **Heroic *Grand Valse* Climax:** `chordal_climax` (resonant bass octave on beat 1 → rich mid chords on beats 2 & 3) + `octaves` RH (`f`/`ff`).
   - **Hushed Epilogue & Solo Piano Outro:** Return to `sustained_pad` and delicate `waltz_lyrical_arp` (`p` → `pp` → `ppp`), fading upward into crystalline treble rolled chords (*perdendosi*).
3. **Expressive Melodic Touches (in `measure_overrides`):**
   - Use delicate pickup eighth notes on beat 3 leading across the barline into beat 1.
   - Add occasional Chopin chromatic sigh tones or gentle turn figures at phrase crests, never cluttering the core song's recognizable tune.
