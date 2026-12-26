---
name: arrange-piano
description: >-
  Core style-agnostic workflow for arranging songs (YouTube URLs, Spotify links,
  MP3/M4A/WAV audio, MIDI, MusicXML, or JSON lead sheets) into full-length,
  playable MuseScore 4 solo piano scores. Handles staged audio ingestion
  (extract -> elastic beats -> rubato-aware smart quantize -> bare lead-sheet
  preview checkpoint), meter/duration fidelity, chord cross-checking,
  progressive-disclosure style skill routing, playability critique, and
  MuseScore rendering.
---

# Solo Piano Arranger — Core Workflow (Style-Agnostic)

Use this skill as the conductor whenever the user wants to arrange a song for
solo piano, inspect an audio/MIDI source, clean rubato transcription into a lead
sheet, refine bars, validate pianist playability, or export MuseScore 4 files.

This workflow runs **directly inside Antigravity using your Antigravity quota**
— no separate `GEMINI_API_KEY` is needed.

## Toolkit Command Prefix

Use the project virtualenv when available (includes `demucs` vocal stem
separation and `librosa` `pYIN` vocal F0 + elastic beat tracking), or fall back
to pure Python stdlib:

```bash
/Users/raymond/.gemini/antigravity/scratch/piano-arranger/.venv/bin/piano-arranger <subcommand>
# Fallback without venv:
PYTHONPATH=/Users/raymond/.gemini/antigravity/scratch/piano-arranger/src python3 -m piano_arranger <subcommand>
```

---

## Staged Data Pipeline (Transcribe & Lock Lead Sheet BEFORE Arranging!)

Separate **Audio → Clean Lead Sheet** from **Clean Lead Sheet → Stylized Arrangement**
using cached, inspectable artifacts in `work/<song>/`:

```text
Stage 1-3: extract   Audio/URL -> stems + beats.json + raw_transcription.json (unquantized!)
Stage 4:   quantize  raw_transcription.json (or leadsheet.json) -> leadsheet.json (rubato-cleaned)
   ★ CHECKPOINT: preview leadsheet.json -> leadsheet_preview.{pdf,mp3,mscz} (bare melody + block chords)
Stage 5:   plan/build leadsheet.json + Style Skill -> spec.json -> arranged.{musicxml,mid}
Stage 6:   audit/render Playability + pacing critic -> MuseScore 4 .{mscz,pdf,mp3}
```

### Stage 1–3: Acquire, Isolate Vocals, Elastic Beats & Raw Extract

1. Check tools (`audio-status`) and run `extract` with cached stems + elastic beats:
   ```bash
   piano-arranger extract <source> \
     --stems-dir work/<song>/stems \
     --beats-out work/<song>/beats.json \
     --source-meter <meter> \
     -o work/<song>/raw_transcription.json
   ```
   - **For songs with a singer, the melody MUST come from the singer's isolated vocal stem (`vocals.wav`) tracked via `pYIN`/`YIN` F0** — never raw full-mix skyline or ear-guesses.
   - During purely instrumental sections (intros, solos, piano outros), the pipeline automatically falls back to the instrumental stem (`other.wav`).
   - **Elastic Beat Grid (`beats.json`):** Tracks fluctuating beats (`librosa.beat.beat_track` or pure-Python Ellis DP) so natural rubato & ritardandos are absorbed before quantization.
   - **Cross-Check Harmony Online:** For known songs, run targeted `search_web` queries for chord charts/tabs to cross-check modal mixture, diminished passing chords, and secondary dominants.
   - **Verify True Meter & Duration Math:** Never force a foreign meter unless asked. Check:
     $$\text{bars} \approx \frac{\text{recording\_seconds}}{\text{measure\_quarters} \times (60 / \text{bpm})}$$

### Stage 4: Rubato-Aware Smart Quantize & ★ Lead Sheet Checkpoint ★

2. Convert `raw_transcription.json` into a clean, beat-aligned `leadsheet.json` (re-runnable in milliseconds without re-running Demucs!):
   ```bash
   piano-arranger quantize work/<song>/raw_transcription.json \
     --mode smart \
     --vocal-lag auto \
     -o work/<song>/leadsheet.json \
     --save-midi work/<song>/leadsheet.mid
   ```
   - `--mode smart` (default): Vocal lag compensation + vocal pitch-scoop absorption + metrically weighted 1D Viterbi quantization (eliminates rubato 16th-note stutters while preserving real fast ornaments).
   - `--mode strict`: Forces clean eighth/quarter-note grid (`0.5` beats)—ideal for lyrical waltzes and ballads.
   - You can also re-quantize an existing `leadsheet.json` or rubato `.mid` directly with `piano-arranger quantize`.
3. **★ Lead Sheet Checkpoint (Verify Phase, Melody & Chords BEFORE Styling!):**
   Run the harmonic & motif phase-drift auditor (catches half-beat / full-beat shifts automatically) and render a bare, zero-ornament preview (exact melody + quiet block chords + chord symbols):
   ```bash
   piano-arranger audit-phase work/<song>/leadsheet.json
   # Auto-fix high-confidence half-beat/beat drift if flagged:
   piano-arranger audit-phase work/<song>/leadsheet.json --fix -o work/<song>/leadsheet.json
   piano-arranger preview work/<song>/leadsheet.json \
     -o work/<song>/leadsheet_preview.musicxml \
     --render pdf,mp3
   ```
   Listen to `leadsheet_preview.mp3` (and compare against `vocals.wav` / original recording via `read_file`) and inspect `leadsheet_preview.pdf`. Fix any chord/rhythm issues or re-quantize until the Lead Sheet is rock-solid—**only then** move to styling!

---

## Stage 5: Route to a Style Skill (Progressive Disclosure) & Author `ArrangementSpec`

Do **not** hardcode one composer's habits into every arrangement. Load **only**
the relevant School and/or Composer skill for the user's request:

| Requested Style / Aesthetic | Load Skill(s) |
| :--- | :--- |
| **Direct / faithful transcription** (maximum accuracy to source recording) | `style-direct-transcription` |
| **General 19th-c. European Romantic** | `style-romantic-school` |
| **Chopin** (Waltz, Nocturne, Ballade) | `style-chopin` *(then load only the matching `references/*.md`)* |
| **Cool Jazz / Modern Jazz Ballad** | `style-cool-jazz` |
| **Bill Evans** (Jazz Ballad, Jazz Waltz) | `style-bill-evans` *(then load only `references/ballad.md` or `jazz-waltz.md`)* |
| **Russian Romantic School** | `style-russian-romantic` |
| **Rachmaninoff** (Prelude/Concerto, Vocalise/Elegy) | `style-rachmaninoff` *(then load only `references/prelude.md` or `vocalise-elegy.md`)* |
| **French Impressionism (Debussy & Ravel)** | `style-french-impressionism` *(then load only `references/debussy.md` or `ravel.md`)* |
| **Joe Hisaishi** (Studio Ghibli / *Piano Stories* Ballad, Waltz, Minimalist Ostinato) | `style-joe-hisaishi` *(then load only `references/lyrical-ballad.md` or `waltz-and-ostinato.md`)* |
| **Adding a new school or composer** | Read [references/adding-styles.md](references/adding-styles.md) |

Run `styles --json` to see all built-in Python presets and texture IDs.

Create `work/<song>/<style>_spec.json` combining:
- `plan.sections`: section-by-section texture, `rh_style`, dynamics, expression, `tempo_scale` (rubato!), `reharmonize` (`none`, `hisaishi_color`, `jazz_color`, `romantic_color`, `neapolitan_cadence`, `dramatic`), and pedaling.
  - LH textures: `direct_bass_chords`, `direct_broken_pop`, `direct_chorus_drive`, `waltz_3_4`, `waltz_lyrical_arp`, `nocturne_arpeggio`, `sustained_pad`, `chopin_waltz_lh`, `agitato_surge`, `chordal_climax`, `jazz_waltz_comp`, `jazz_rootless_comp`, `jazz_quartal_comp`, `impressionist_pedal_mist`, `impressionist_shimmer`, `rachmaninoff_surge`, `rachmaninoff_bells`, `hisaishi_quartal_wash`, `hisaishi_ostinato`.
  - RH styles: `direct_melody`, `direct_harmony_fill`, `solo_melody`, `bel_canto`, `sixth_harmony`, `chord_voicing`, `octaves`, `jazz_melody_shells`, `jazz_locked_hands`, `impressionist_planing`, `russian_cantabile`, `russian_climax_chords`, `hisaishi_quartal_rh`.
- `measure_overrides`: hand-crafted openings, transitions, cadenzas, counter-melodies, and custom endings via compact DSL (`"G4:1.0, Bb4:0.5, [D5+G5]:1.5"`) or explicit event dicts.

---

## Stage 6: Build, Audit Playability + Duration, and Render via MuseScore 4

Always pass `--expected-duration <source_seconds>` so the critic checks both **playability** AND **pacing**:

```bash
piano-arranger build work/<song>/leadsheet.json \
  --spec work/<song>/<style>_spec.json \
  --expected-duration <source_seconds> \
  -o out/<song>.musicxml \
  --midi out/<song>.mid \
  --render mscz,pdf,mp3 \
  --json
```

Iterate until:
- `passed: true` (**0 errors**: no overflows, overlaps, out-of-range notes, or impossible spans)
- **0 avoidable warnings**: fix any `PACING_DURATION_MISMATCH`, `MUDDY_LOW_CHORD`, `FAST_LEAP`, `HAND_CROSSING`, or unwanted `HARMONIC_CLASH`.
- Inspect the rendered PDF (`read_file` on `out/<song>.pdf`) and listen to `out/<song>.mp3`, then share clickable links to `.mscz`, `.pdf`, `.mp3`, `.musicxml`, and `.mid`.
