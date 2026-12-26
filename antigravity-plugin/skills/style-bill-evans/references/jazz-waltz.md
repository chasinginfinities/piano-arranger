# Bill Evans — Jazz Waltz (`3/4`) Reference

**Reference Works:** *Waltz for Debby*, *Very Early*, *Someday My Prince Will Come*, *Alice in Wonderland*.

## Idiomatic Guidelines

* **Subvert Mechanical "Oom-Pah-Pah":**
  - In `3/4`, Bill Evans rarely hammers rigid `1-2-3` chords. Use `jazz_waltz_comp` (warm bass anchor on beat 1 → rootless Type A/B voicing entering on beat 2 and sustaining across beat 2.5 → gentle upbeat lift on the "and" of 3) to create buoyant, floating swing!
  - Across bridges and flowing choruses, drop into pure `jazz_rootless_comp` (dotted-quarter + upbeat displacement) so the melody feels airborne like a trio with an implied upright bass.
* **Walking Bass Hints & Turnarounds (`measure_overrides`):**
  - On 2-bar cadences or verse-to-chorus transitions, write a tender stepwise LH walking-bass line in quarter notes (e.g., `I → I/7 → vi7 → V7/V → ii9 → bII13 → Imaj9`) connecting sections seamlessly.
  - Use **hemiola** phrasing across 2 bars of `3/4` (grouping 6 beats as `1.5 + 1.5 + 1.5 + 1.5`) on climactic bridge phrases for authentic jazz-waltz lift.
* **Dynamic & Color Arc:**
  - Keep verses light and nostalgic (`p`/`mp`), warm into `jazz_locked_hands` block-chord harmony on the bridge (`mf`), and resolve on a shimmering `maj9` or `6/9` rolled chord (`pp`) in the coda.

## Recommended Section Blueprint

| Section | LH `texture` | RH `rh_style` | Dynamics | Expression |
| :--- | :--- | :--- | :--- | :--- |
| Verse 1 / Head | `jazz_waltz_comp` | `jazz_melody_shells` | `p` | *Tenderly, lyrical jazz waltz* |
| Chorus | `jazz_rootless_comp` | `jazz_melody_shells` | `mp` | *Buoyant, singing* |
| Bridge | `jazz_waltz_comp` | `jazz_locked_hands` | `mf` | *Warm, building gently* |
| Outro / Coda | `jazz_quartal_comp` | `jazz_melody_shells` | `pp` | *Reflective, rubato* |
