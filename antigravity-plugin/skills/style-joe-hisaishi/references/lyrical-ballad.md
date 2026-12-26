# Joe Hisaishi — Lyrical Ballad & Pastoral *Piano Stories*

**Reference Works:** *One Summer's Day* (*Spirited Away*), *Ashitaka and San* (*Princess Mononoke*), *The Wind Rises*, *Town with an Ocean View*, *Piano Stories* solo transcriptions.

Use this reference for **contemplative 4/4 ballads, pastoral themes, and deeply nostalgic anime/film songs** (`tempo_bpm ~ 66–104`).

---

## 1. Signature Opening: Quartal Bells & Suspended Space (*One Summer's Day*)

Hisaishi's most recognizable openings suspend tonal gravity for 2–4 bars before the main melody enters:
- Stack **perfect fourths** (`D–G–C–F`, `E–A–D–G`) or **add9 / 7sus4** bell clusters in the middle-upper register (`p`–`pp`, `rubato`).
- Move quartal shapes in gentle **parallel steps** before landing on a quiet open-fifth tonic pedal.

```json
"1": {
  "left_hand": "[D3+G3]:2.0, [C3+F3]:2.0",
  "right_hand": "[C4+F4+A4]:1.5, G4:0.5, [B3+E4+G4]:2.0",
  "dynamics": "pp",
  "expression": "Tenderly, with space",
  "tempo_bpm": 68.0
}
```

## 2. Left-Hand Canvas: Wide Open-Fifth + 9th Arpeggio Waves

Use `hisaishi_quartal_wash` for lyrical verses and choruses:
- **Contour (`4/4`):** `root → 5th → 8ve → 9th (or 10th) → 10th/chord_top → 8ve → 5th` in flowing eighth notes.
- **Why it sounds like Ghibli:** Putting the **5th and 9th** above the bass (never a muddy low 3rd below `C3`) creates an open, sunlit orchestral resonance where the upper strings seem to float inside the damper pedal.
- **Pedal Points:** Hold a stationary tonic or dominant bass across 2–4 bars while upper chord colors shift overhead (e.g., `F/C → G/C → C`, or `IV/V` held for a full bar before the chorus drops).

## 3. Cadences & Harmonic Color

- **The `IV/V` Pause:** Before a chorus or final cadence, replace plain `V7` with **`IV/V`** (e.g., `F/G` in C major, `Bb/C` in F major, `D/E` in A major) whenever the melody sits on scale degrees `1, 2, 4, 6`—let it bloom with an arpeggiated roll before resolving cleanly to `Iadd9`.
- **Royal Road & Bittersweet Deception:** When a phrase moves `IV → V → iii → vi`, voice `IV` as `IVmaj7`, `iii` as `iii7`, and `vi` as `vi7` (or `vi9`), letting the inner voice descend smoothly (`7 → 6 → 5`).
- **Minor-Subdominant Sigh (`iv` / `iv6`):** In the coda or final chorus turnaround, borrow `iv` (`Fm6` in C major, `Dm/F` in A major) for a poignant farewell before settling onto a wide `Iadd9` chord.

## 4. Section-by-Section Blueprint

| Section | LH Texture | RH Style | Dynamics & Expression |
| :--- | :--- | :--- | :--- |
| **Intro** | `sustained_pad` (or quartal `measure_overrides`) | `hisaishi_quartal_rh` | `pp`–`p`, *Tenderly, rubato* (`tempo_scale: 0.92`) |
| **Verse 1** | `hisaishi_quartal_wash` (or sparse `direct_bass_chords`) | `direct_melody` | `p`–`mp`, *Simple, nostalgic* (`tempo_scale: 0.98`) |
| **Chorus 1** | `hisaishi_quartal_wash` | `hisaishi_quartal_rh` | `mp`–`mf`, *Flowing, espressivo* (`tempo_scale: 1.0`) |
| **Bridge / Lift** | `hisaishi_quartal_wash` + `IV/V` override | `sixth_harmony` | `mf`, *Warm, expanding* (`tempo_scale: 1.02`) |
| **Final Climax** | `rachmaninoff_surge` or wide `hisaishi_quartal_wash` | `chord_voicing` (rolled!) | `f`, *Broad, cinematic* (`tempo_scale: 1.0`) |
| **Coda** | `sustained_pad` | `hisaishi_quartal_rh` (`octave_shift_rh: 1` optional) | `pp` → `ppp`, *poco rit., perdendosi* (`tempo_scale: 0.85`) |

## 5. Signature Music-Box / Celesta Outro (`measure_overrides`)

Close ballads by lifting the final motif an octave higher (`G5–E6`) over a single open `1–5–9` bass chord (`ppp`, `arpeggiate`), fading into silence like closing credits.
