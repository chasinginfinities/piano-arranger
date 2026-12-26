# Claude Debussy — Atmospheric Impressionism Reference

**Reference Works:** *Clair de Lune*, *Préludes* (*La Cathédrale engloutie*, *Voiles*, *La fille aux cheveux de lin*), *Arabesques*, *Reflets dans l'eau*.

## Idiomatic Guidelines

* **Acoustic Mist & Pedal Resonance:**
  - Treat the sustain pedal as a watercolor brush. Anchor phrases on a resonant low **open fifth** (`impressionist_pedal_mist`), then let rolled upper-register 9th/quartal clouds shimmer gently into the overtone ring.
  - Keep most of the piece in `pp`–`mp` (*Très calme, doux et expressif*); even climaxes should feel like a submerged cathedral swelling (*Sonore sans dureté*, `mf`–`f`), never pounded.
* **Parallel Organum & Planing:**
  - Harmonize lyrical lines with parallel open 4ths/5ths and diatonic 7th/9th blocks (`impressionist_planing`).
  - On iconic phrase endings or transitions (`measure_overrides`), write descending parallel pentatonic or whole-tone bell chimes in the high treble (`C6–G6`) floating over a sustained low open fifth (`C2+G2` or `Eb2+Bb2`).
* **Fluid *Sans Rigueur* Time:**
  - Let phrases hover and dissolve gently (`tempo_scale`: `0.90` opening → `0.96–1.00` middle ripples → `0.84–0.88` *en s'éloignant / perdendosi* coda).

## Recommended Section Blueprint

| Section | LH `texture` | RH `rh_style` | Dynamics | Expression |
| :--- | :--- | :--- | :--- | :--- |
| Intro / Verse 1 | `impressionist_pedal_mist` | `impressionist_planing` | `pp` | *Très calme, dans une brume sonore* |
| Pre-Chorus / Verse 2 | `impressionist_shimmer` | `impressionist_planing` | `p` | *Doux et fluide, sans rigueur* |
| Chorus / Swell | `impressionist_pedal_mist` | `chord_voicing` | `mf` | *Sonore sans dureté, large* |
| Epilogue / Outro | `impressionist_pedal_mist` | `direct_melody` | `pp` / `ppp` | *En s'éloignant, perdendosi* |
