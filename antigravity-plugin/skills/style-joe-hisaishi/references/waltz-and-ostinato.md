# Joe Hisaishi — Ghibli Waltz & Minimalist Ostinato

**Reference Works:**
- **Waltz:** *The Merry-Go-Round of Life* (*Howl's Moving Castle*), *Waltz of Chihiro* (*Spirited Away*), *Carrying You* (waltz readings).
- **Minimalist Ostinato:** *Summer* (*Kikujiro*), *Spring*, *Asian Dream Song*, *Madness* (*Porco Rosso*).

Use this reference whenever the source song has a **lilting 3/4 waltz pulse** OR an **energetic, joyful, or driving 4/4 rhythmic groove**.

---

## Part A — The Nostalgic Ghibli Waltz (`3/4`)

Think *The Merry-Go-Round of Life*: European salon-cabaret nostalgia meets sweeping Studio Ghibli fantasy.

1. **Rubato Music-Box Prologue (Bars 1–4):**
   - Introduce the opening motif slowly (`tempo_scale: 0.78–0.85`, `p`, *Tempo di valse rubato*) with sparse bass notes and delicate treble chimes before launching into crisp tempo (*a tempo*).
2. **Flexible Waltz Left Hand (Not Rigid Oom-Pah):**
   - Alternate crisp `waltz_3_4` bars (light buoyant beat 1 bass + warm mid chords on beats 2–3) with sweeping `hisaishi_quartal_wash` / `waltz_lyrical_arp` bars on lyrical phrases so the waltz glides rather than marches.
3. **Chromatic Inner-Voice Counterpoint:**
   - Inside sustained minor/major harmonies, weave creeping half-step lines in the LH thumb or RH lower voice (`C → B → Bb → A` over `Am → Am/G# → Am/G → D/F#`) via `measure_overrides` to capture that swooning bittersweet *Howl's Moving Castle* flavor.
4. **Playful Upper-Register Echoes:**
   - On held melody bars (dotted halves), answer in beats 2–3 with crisp staccato/leggiero treble thirds or pentatonic grace fills.

```json
"12": {
  "left_hand": "A2:1.0, [C4+E4]:1.0, [B3+E4]:1.0",
  "right_hand": "E5:2.0, [C5+A5]:0.5, [B4+G#5]:0.5",
  "expression": "leggiero"
}
```

### Waltz Section Arc (`3/4`)
- **Intro:** `sustained_pad` + `direct_melody` (`p`, `tempo_scale: 0.84`, *rubato*)
- **Main Waltz Theme:** `waltz_3_4` + `hisaishi_quartal_rh` (`mp`, `tempo_scale: 1.0`, *Grazioso, a tempo*)
- **Soaring Major Middle / Chorus:** `hisaishi_quartal_wash` + `sixth_harmony` (`mf`, `tempo_scale: 1.04`, *Con slancio*)
- **Grand Carousel Climax:** `waltz_3_4` (octave bass) + `chord_voicing` (`f`, *Brillante*)
- **Whispered Music-Box Coda:** `sustained_pad` + `hisaishi_quartal_rh` (`pp` → `ppp`, `tempo_scale: 0.82`)

---

## Part B — The Minimalist Motoric Ostinato (`4/4`)

Think *Summer* (*Kikujiro*) and *Spring*: joyful, sun-drenched, rhythmically taut minimalism inspired by Steve Reich and Philip Glass.

1. **The Repeating Rhythmic Engine (`hisaishi_ostinato`):**
   - Lock the left hand into a crisp, hypnotic 8th-note cell (`bass → 5th → inner_tone → 5th`, repeating cleanly with subtle metric accents).
   - Keep `pedal: "half_measure"` (or `"none"` in playful staccato passages!) so every eighth note sparkles with crisp rhythmic definition instead of blurring into fog.
2. **Syncopated Pentatonic Melody & Crisp Touches:**
   - Pair the steady LH motor against buoyant, slightly syncopated RH phrasing (`direct_melody` in opening statements → `hisaishi_quartal_rh` in the lift → `sixth_harmony` or bright `chord_voicing` at the joyful peak).
3. **Gradual Minimalist Metamorphosis (Every 4–8 Bars):**
   - Never leave an ostinato frozen for 32 bars:
     - **Pass 1 (`mp`):** Tight middle-register cell (`hisaishi_ostinato`, `pedal: "none"` or `"half_measure"`).
     - **Pass 2 (`mf`):** Widen to open-air arpeggios (`hisaishi_quartal_wash`) as the harmony lifts (`bVI → bVII → I` or `IVmaj7 → V7 → iii7 → vi7`).
     - **Pass 3 (`f`):** Full bright resonant ostinato + rich RH bell intervals (`hisaishi_quartal_rh` / `chord_voicing`), then pull back cleanly to a single playful echoing cadence!

```json
"1": {
  "left_hand": "D3:0.5, A3:0.5, F#3:0.5, A3:0.5, D3:0.5, A3:0.5, F#3:0.5, A3:0.5",
  "right_hand": "R:4.0",
  "dynamics": "mp",
  "pedal": "half_measure",
  "expression": "Bright, crisp ostinato"
}
```

### Ostinato Section Arc (`4/4`)
- **Intro / Verse 1:** `hisaishi_ostinato` + `direct_melody` (`mp`, `pedal: "half_measure"`, *Crisp, buoyant*)
- **Verse 2 / Lift:** `hisaishi_ostinato` + `hisaishi_quartal_rh` (`mf`, *Bright, flowing*)
- **Lyrical Contrast / Bridge:** `hisaishi_quartal_wash` + `sixth_harmony` (`mp`–`mf`, `pedal: "measure"`, *Nostalgic, cantabile*)
- **Joyful Peak:** `hisaishi_ostinato` + `chord_voicing` (`f`, `pedal: "half_measure"`, *Radiant, con gioia*)
- **Coda:** `sustained_pad` + `hisaishi_quartal_rh` (`p` → `pp`, *poco rit.*)
