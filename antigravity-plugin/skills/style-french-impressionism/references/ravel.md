# Maurice Ravel — Crystalline Impressionism Reference

**Reference Works:** *Pavane pour une infante défunte*, *Jeux d'eau*, *Valses nobles et sentimentales*, *Sonatine*, *Miroirs* (*Une barque sur l'océan*).

## Idiomatic Guidelines

* **Classical Clarity Meets Lush Harmony:**
  - Unlike Debussy's misty blur, Ravel prizes **jeweler-like precision**, transparent voice separation, and clear classical phrasing wrapped in intoxicating unresolved major 7ths, major 9ths, `add11`s, and bittersweet Dorian/Lydian colors.
* **Harp & Water Arpeggio Shimmer:**
  - Build flowing sections on `impressionist_shimmer` (sparkling broken 5ths, octaves, and 9ths gliding seamlessly beneath the melody) and `nocturne_arpeggio` for broader swells.
  - Use crisp `slur` phrasing and delicate touch (`pp`–`mp`, *Très doux / Souple et lumineux*).
* **Ravel's Waltz & Pavane Poetry:**
  - In `3/4` (*Valses nobles et sentimentales*), preserve buoyant, aristocratic grace with sparkling harmonic bite (major 7ths and 9ths ringing cleanly without mud).
  - In slow `4/4` (*Pavane*), pair an uncluttered, wistful treble melody (`direct_melody` or `impressionist_planing`) with steady, transparent chordal arpeggiations and gentle modal plagal turns (`iv6 → Imaj9`).
* **Signature Ravel Endings (`measure_overrides`):**
  - Close with a sparkling ascending harp arpeggio of a `maj9` or `6/9` chord (`arpeggiate`, `pp`) floating up to a high crystalline 9th or 5th harmonic.

## Recommended Section Blueprint

| Section | LH `texture` | RH `rh_style` | Dynamics | Expression |
| :--- | :--- | :--- | :--- | :--- |
| Intro / Verse 1 | `sustained_pad` | `impressionist_planing` | `pp` | *Très doux, avec une noble simplicité* |
| Pre-Chorus / Chorus | `impressionist_shimmer` | `impressionist_planing` | `mp` | *Souple et lumineux* |
| Bridge / Swell | `impressionist_shimmer` | `chord_voicing` | `mf` | *Un peu plus animé, expressif* |
| Radiant Peak | `nocturne_arpeggio` | `impressionist_planing` | `f` | *Large et sonore, sans dureté* |
| Coda / Outro | `sustained_pad` | `direct_melody` | `pp` | *Très lent, cristallin* |
