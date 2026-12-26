# Sergei Rachmaninoff — Vocalise & Elegy Reference

**Reference Works:** *Vocalise Op. 34 No. 14*, *Élégie Op. 3 No. 1*, *Symphony No. 2 (Adagio)*, *Prelude Op. 23 No. 4*.

## Idiomatic Guidelines

* **Unbroken Singing Line (*Cantabile*):**
  - Prioritize long, aching melodic arches with tender `russian_cantabile` inner support—never overwhelm the singing line with premature thunder.
  - Keep verses dark and intimate (`p`–`mp`, `tempo_scale: 0.90–0.94`), using `rachmaninoff_surge` softly with rich low roots (`A1–B2`) warming the piano's overtones.
* **Thumb Counter-Melodies (*Podgoloski*) via `measure_overrides`:**
  - Whenever the melody rests or holds a long note (`>= 2` beats), let a warm baritone/cello inner voice move stepwise or chromatically in the tenor register (`C3–G4`) to answer the soprano voice—this dialogue is the heart of *Vocalise*.
* **Plagal Melancholy & *Morendo* Close:**
  - Lean lovingly into minor-subdominant (`iv`) and diminished passing chords (`#iv°7`, `bIII°7`), building to one heartfelt `f` *appassionato* crest before dissolving into sparse, rolled low-bass chords (`sustained_pad`, `pp` → `ppp`, *morendo*).

## Recommended Section Blueprint

| Section | LH `texture` | RH `rh_style` | Dynamics | Expression |
| :--- | :--- | :--- | :--- | :--- |
| Intro / Verse 1 | `sustained_pad` | `bel_canto` | `p` | *Lentamente, molto cantabile* |
| Verse 2 / Chorus | `rachmaninoff_surge` | `russian_cantabile` | `mp` / `mf` | *Dolce espressivo* |
| Emotional Crest | `rachmaninoff_surge` | `chord_voicing` | `f` | *Appassionato, rubato* |
| Epilogue / Outro | `sustained_pad` | `bel_canto` | `pp` / `ppp` | *Morendo, dolcissimo* |
