# Bill Evans — Solo Jazz Ballad Reference

**Reference Works:** *My Foolish Heart*, *Peace Piece*, *Blue in Green*, *Some Other Time*, *Here's That Rainy Day*.

## Idiomatic Guidelines

* **Suspended Rubato Time:**
  - In slow `4/4` ballads (55–84 BPM), time should feel suspended and poetic (`tempo_scale`: `0.90–0.95` opening, `1.00` middle chorus, `0.85` closing rubato).
  - Never hammer steady quarter-note chords; roll lush voicings gently bottom-to-top (`arpeggiate`) and leave quiet breathing spaces between vocal phrases.
* **Voicing Craft & Inner Counterpoint:**
  - Open transparently with `jazz_quartal_comp` (touching low bass roots softly before rolling open stacked-4th clouds) under `jazz_melody_shells`.
  - In the main chorus, switch to `jazz_rootless_comp` (alternating Type A `3-5-7-9` and Type B `7-9-3-5` voicings) with `reharmonize: "jazz_color"` so every chord glides by half-step guide-tone motion.
  - Use `measure_overrides` on held melody notes (`>= 2` beats) to insert classic Bill Evans thumb inner lines (e.g., descending `maj7 → 6 → b6 → 5` or a brief `4–3` suspension resolving a beat late) and occasional **tritone subs** (`bII13` before `Imaj9`).
* **Emotional Bridge Swell:**
  - Build gently into `mf` using `jazz_locked_hands` (close 3–4 note block chords moving cleanly under the melody), then retreat back to whisper-quiet `p`/`pp` quartal/rootless reflection.

## Recommended Section Blueprint

| Section | LH `texture` | RH `rh_style` | Dynamics | Expression |
| :--- | :--- | :--- | :--- | :--- |
| Intro / Verse 1 | `jazz_quartal_comp` | `jazz_melody_shells` | `p` | *Tenderly, rubato* |
| Chorus / Head | `jazz_rootless_comp` | `jazz_melody_shells` | `mp` | *Cantabile, flowing* |
| Bridge / Peak | `jazz_rootless_comp` | `jazz_locked_hands` | `mf` | *Warm, expressive* |
| Epilogue / Outro | `jazz_quartal_comp` | `direct_melody` | `pp` | *Reflective, molto rubato* |
