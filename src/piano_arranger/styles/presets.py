"""Multi-style solo piano presets spanning Romantic, Russian Romantic, French Impressionist, and Cool Jazz idioms."""

from __future__ import annotations

from typing import Tuple

from . import StyleProfile
from .chopin_ballade_1 import CHOPIN_BALLADE_1, CHOPIN_NOCTURNE, ROMANTIC_CINEMATIC

DIRECT_TRANSCRIPTION = StyleProfile(
    id="direct-transcription",
    name="Direct Transcription (Faithful Piano Reduction)",
    school="transcription",
    reference_work="Faithful 4-layer solo piano reduction (vocal lead + bass anchor + inner pad + groove)",
    description=(
        "As accurate to the source recording as possible on solo piano: exact vocal melody with "
        "zero stylistic ornaments, faithful original chords/bassline, open non-muddy inner voices, "
        "and natural dynamic scaling matching the original arrangement."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(45.0, 180.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Zero reharmonization: strictly honors source chords, slash basses, and harmonic rhythm",
        "4-layer piano reduction: vocal melody (top), bass/kick anchor (LH low), inner pad/strings, groove pulse",
        "Clean open-voiced inner harmonies preventing the 'hollow middle' without burying the melody",
        "Dynamic contrast mirroring the recording (sparse verses -> flowing pre-chorus -> full chorus)",
    ),
    texture_arc=(
        {
            "phase": "Faithful Intimate Verse",
            "texture": "direct_bass_chords",
            "rh_style": "direct_melody",
            "dynamics": "mp",
            "expression": "Faithful, cantabile",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Clean bass anchor + warm voice-led inner pad under the exact unornamented melody.",
        },
        {
            "phase": "Flowing Pre-Chorus / Verse 2",
            "texture": "direct_broken_pop",
            "rh_style": "direct_melody",
            "dynamics": "mp",
            "expression": "Flowing, steady pulse",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Modern broken-chord accompaniment capturing rhythmic momentum cleanly.",
        },
        {
            "phase": "Full Chorus Reduction",
            "texture": "direct_chorus_drive",
            "rh_style": "direct_harmony_fill",
            "dynamics": "mf",
            "expression": "Full, resonant",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Resonant octave/fifth bass anchor + pulsing mid chords + subtle RH inner fill on strong beats.",
        },
        {
            "phase": "Peak Chorus / Climax",
            "texture": "direct_chorus_drive",
            "rh_style": "direct_harmony_fill",
            "dynamics": "f",
            "expression": "Broad, expressive",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Full orchestral-to-piano reduction retaining exact source melody and chords.",
        },
    ),
    agent_prompt_guidance=(
        "Prioritize fidelity to the recording above all else: keep exact melody rhythms/pitches, "
        "exact chords and basslines, and original tempo/meter/form. Use measure_overrides to "
        "capture signature riffs, piano intros, cello counter-melodies, or instrumental outros verbatim."
    ),
)

CHOPIN_WALTZ = StyleProfile(
    id="chopin-waltz",
    name="Chopin Waltz & Nocturne",
    school="romantic-school",
    reference_work="Frédéric Chopin — Waltzes Op. 64 No. 2, Op. 69 No. 1 & Nocturnes Op. 9",
    description=(
        "Graceful, melancholic 3/4 salon waltz blending buoyant bass-chord-chord pulse with "
        "flowing lyrical arpeggios, cantabile bel canto phrasing, and gentle rubato."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(78.0, 126.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Graceful 3/4 bass-chord-chord waltz pulse alternating root and 5th across multi-bar harmonies",
        "Expressive chromatic appoggiaturas, upper-neighbor sighs, and cantabile right-hand phrasing",
        "Bittersweet minor-subdominant (iv) and chromatic descending bass color (I/3 -> bIIIo7 -> ii7 -> V7)",
        "Transparent nocturnal arpeggio accompaniment for contrasting lyrical sections",
    ),
    texture_arc=(
        {
            "phase": "Intimate Opening Waltz",
            "texture": "waltz_3_4",
            "rh_style": "bel_canto",
            "dynamics": "p",
            "expression": "Moderato, dolce espressivo",
            "tempo_scale": 0.96,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Buoyant 3/4 Chopin salon waltz LH under a singing, uncluttered melody.",
        },
        {
            "phase": "Flowing Lyrical Chorus",
            "texture": "waltz_lyrical_arp",
            "rh_style": "sixth_harmony",
            "dynamics": "mp",
            "expression": "Con anima, cantabile",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Sweeping 3/4 rising arpeggio accompaniment supporting warm RH thirds and sixths.",
        },
        {
            "phase": "Passionate Development",
            "texture": "nocturne_arpeggio",
            "rh_style": "chord_voicing",
            "dynamics": "mf",
            "expression": "Appassionato, rubato",
            "tempo_scale": 1.04,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Continuous sweeping eighth-note waves with fuller singing RH harmonies.",
        },
        {
            "phase": "Radiant Climax",
            "texture": "waltz_3_4",
            "rh_style": "octaves",
            "dynamics": "f",
            "expression": "Con fuoco, espressivo",
            "tempo_scale": 1.04,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Resonant octave-reinforced waltz bass under singing octave RH melody.",
        },
    ),
    agent_prompt_guidance=(
        "Preserve the source song's natural waltz breathing room—never compress multi-bar chords. "
        "Alternate crisp Chopin waltz bass-chord-chord bars with flowing lyrical 8th-note arpeggio "
        "bars so the left hand feels alive, graceful, and transparent rather than heavy."
    ),
)

ROMANTIC_SCHOOL = StyleProfile(
    id="romantic-school",
    name="19th-Century Romantic School",
    school="romantic-school",
    reference_work="Schumann, Brahms, Chopin, Mendelssohn — Romantic lyric piano pieces",
    description=(
        "Expressive 19th-century European Romantic piano style emphasizing singing melody projection, "
        "warm tenor harmonies, rubato pacing, modal mixture, and clear dynamic arcs."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(68.0, 120.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Warm tenor inner voices and singing bel canto top voice",
        "Modal mixture (iv, bVI, bII6) and secondary dominants on phrase climaxes",
        "Balanced dynamic storytelling from intimate piano to warm forte peaks",
    ),
    texture_arc=CHOPIN_WALTZ.texture_arc,
    agent_prompt_guidance=(
        "Focus on lyrical songfulness, clear bass-tenor-soprano stratification, and organic dynamic "
        "growth across the song's true form."
    ),
)

RAVEL_IMPRESSIONIST = StyleProfile(
    id="ravel-impressionist",
    name="Ravel — French Impressionism",
    school="french-impressionism",
    reference_work="Maurice Ravel — Pavane pour une infante défunte, Valses nobles et sentimentales, Jeux d'eau",
    description=(
        "Crystalline French colorist piano writing: shimmering mid/upper-register harp-like arpeggios, "
        "lush major-7th/9th/11th harmonies, parallel planing 4ths/5ths, and delicate una corda clarity."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(66.0, 114.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Unresolved major 7ths, major 9ths, and add11 sonorities treated as pure color",
        "Parallel chord planing (open 4ths, 5ths, and 9th voicings)",
        "Harp-like shimmering broken figures in the middle/upper register",
        "Dorian, Lydian, and pentatonic melodic decorations with crisp articulation",
    ),
    texture_arc=(
        {
            "phase": "Crystalline Opening",
            "texture": "sustained_pad",
            "rh_style": "impressionist_planing",
            "dynamics": "pp",
            "expression": "Très doux, sans rigueur",
            "tempo_scale": 0.94,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Transparent open-voiced bass + crystalline upper planing.",
        },
        {
            "phase": "Shimmering Flow",
            "texture": "impressionist_shimmer",
            "rh_style": "impressionist_planing",
            "dynamics": "mp",
            "expression": "Souple et lumineux",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Harp-like broken 5th/9th waves shimmering beneath luminous RH intervals.",
        },
        {
            "phase": "Luminous Swell",
            "texture": "impressionist_shimmer",
            "rh_style": "chord_voicing",
            "dynamics": "mf",
            "expression": "Un peu plus animé, expressif",
            "tempo_scale": 1.03,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Richer bell-like 9th chords without losing French transparency.",
        },
        {
            "phase": "Radiant Peak",
            "texture": "nocturne_arpeggio",
            "rh_style": "impressionist_planing",
            "dynamics": "f",
            "expression": "Large et sonore",
            "tempo_scale": 1.02,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Resonant harp-sweep peak before fading into delicate bell overtones.",
        },
    ),
    agent_prompt_guidance=(
        "Avoid heavy Teutonic octave pounding—keep textures translucent, sparkling, and colorful. "
        "Lean into major-7th/9th color tones, open 5ths/4ths, and shimmering harp-like figurations."
    ),
)

DEBUSSY_IMPRESSIONIST = StyleProfile(
    id="debussy-impressionist",
    name="Debussy — Atmospheric French Impressionism",
    school="french-impressionism",
    reference_work="Claude Debussy — Clair de Lune, Préludes (La Cathédrale engloutie, Voiles), Arabesques",
    description=(
        "Atmospheric, colorist French Impressionist piano writing: deep open-fifth pedal points, "
        "floating pentatonic/modal clouds, parallel planing chords, wide register spacing, and hazy half-pedaling."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(56.0, 108.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Static open-fifth bass pedal points supporting floating non-functional 7th/9th color clouds",
        "Diatonic and modal parallel chord planing (open 4ths/5ths, organum triads, 9th blocks)",
        "Pentatonic, Lydian, Dorian, and whole-tone melodic veil without heavy V-I cadences",
        "Extreme register spacing (deep resonant bass vs. delicate high-treble bell harmonics)",
    ),
    texture_arc=(
        {
            "phase": "Atmospheric Mist",
            "texture": "impressionist_pedal_mist",
            "rh_style": "impressionist_planing",
            "dynamics": "pp",
            "expression": "Très calme, dans une brume sonore",
            "tempo_scale": 0.90,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Open-fifth bass pedal point beneath floating parallel planing melody.",
        },
        {
            "phase": "Luminous Ripples",
            "texture": "impressionist_shimmer",
            "rh_style": "impressionist_planing",
            "dynamics": "p",
            "expression": "Doux et expressif, sans rigueur",
            "tempo_scale": 0.96,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Liquid harp-like 5th/9th shimmer carrying floating pentatonic/modal colors.",
        },
        {
            "phase": "Cathedral Swell",
            "texture": "impressionist_pedal_mist",
            "rh_style": "chord_voicing",
            "dynamics": "mf",
            "expression": "Sonore sans dureté",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Deep resonant fifths and broad organ-like planing chords without harsh percussion.",
        },
        {
            "phase": "Dissolving Reflections",
            "texture": "impressionist_pedal_mist",
            "rh_style": "impressionist_planing",
            "dynamics": "pp",
            "expression": "En s'éloignant, perdendosi",
            "tempo_scale": 0.86,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Wide-register bell harmonics fading into resonant pedal mist.",
        },
    ),
    agent_prompt_guidance=(
        "Think like Claude Debussy: treat the piano as an acoustic mist of overtones, not hammers. "
        "Anchor sections with open-fifth bass pedals, plane parallel 4ths/5ths/9ths, avoid heavy "
        "dominant-tonic pounding, and let silence and pedal resonance speak."
    ),
)

FRENCH_IMPRESSIONISM = StyleProfile(
    id="french-impressionism",
    name="French Impressionist School (Debussy & Ravel)",
    school="french-impressionism",
    reference_work="Claude Debussy & Maurice Ravel — Préludes, Clair de Lune, Pavane, Jeux d'eau, Miroirs",
    description=(
        "Atmospheric French Impressionist school blending Debussy's open-fifth pedal mist and "
        "parallel planing with Ravel's crystalline harp shimmer and lush major-7th/9th clarity."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(60.0, 112.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=DEBUSSY_IMPRESSIONIST.harmonic_idioms + RAVEL_IMPRESSIONIST.harmonic_idioms[:2],
    texture_arc=(
        DEBUSSY_IMPRESSIONIST.texture_arc[0],
        RAVEL_IMPRESSIONIST.texture_arc[1],
        RAVEL_IMPRESSIONIST.texture_arc[2],
        DEBUSSY_IMPRESSIONIST.texture_arc[3],
    ),
    agent_prompt_guidance=(
        "Balance Debussy's atmospheric pedal mist and parallel planing with Ravel's crystalline "
        "harp shimmer and extended 9th/11th colors. Avoid heavy Germanic octave pounding."
    ),
)

BILL_EVANS_JAZZ = StyleProfile(
    id="bill-evans-jazz",
    name="Bill Evans — Lyrical Jazz Piano",
    school="cool-jazz",
    reference_work="Bill Evans — Waltz for Debby, Peace Piece, Blue in Green",
    description=(
        "Introspective, Impressionist-infused jazz piano: signature rootless Type A/B left-hand "
        "voicings (3-5-7-9 / 7-9-3-5), gentle 3/4 jazz waltz sway, inner-voice counterpoint, and tender shells."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(72.0, 132.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=11,
    harmonic_idioms=(
        "Rootless Type A (3-5-7-9) and Type B (7-9-3-5) left-hand voicings in warm middle register",
        "Gentle jazz waltz bass-root -> rootless-voicing comping (Waltz for Debby feel)",
        "Upper-structure extensions (9, 11, 13), minor-6/9 colors, and tritone substitutions on V7",
        "Conversational inner-voice guide-tone lines (7th -> 3rd smooth half-step resolutions)",
    ),
    texture_arc=(
        {
            "phase": "Intimate Rubato Head",
            "texture": "jazz_waltz_comp",
            "rh_style": "jazz_melody_shells",
            "dynamics": "p",
            "expression": "Tenderly, lyrical jazz waltz",
            "tempo_scale": 0.95,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Warm bass + Type A/B rootless jazz waltz comping under melody + subtle shells.",
        },
        {
            "phase": "Flowing Chorus",
            "texture": "jazz_rootless_comp",
            "rh_style": "jazz_melody_shells",
            "dynamics": "mp",
            "expression": "Flowing, singing",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "jazz_color",
            "notes": "Smooth voice-led Type A/B rootless comping with guide-tone continuity and lush 9ths/13ths.",
        },
        {
            "phase": "Expressive Bridge",
            "texture": "jazz_quartal_comp",
            "rh_style": "jazz_locked_hands",
            "dynamics": "mf",
            "expression": "Warm, building gently",
            "tempo_scale": 1.02,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "jazz_color",
            "notes": "Bill Evans quartal ('So What') colors and locked-hands block-chord melody voicings.",
        },
        {
            "phase": "Luminous Return",
            "texture": "jazz_quartal_comp",
            "rh_style": "jazz_melody_shells",
            "dynamics": "p",
            "expression": "Reflective, rubato",
            "tempo_scale": 0.90,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Open shimmering quartal & rootless jazz ballad pads fading delicately.",
        },
    ),
    agent_prompt_guidance=(
        "Think like Bill Evans: prioritize smooth 3rd/7th guide-tone voice leading, warm 9th/13th "
        "extensions, understated dynamics, and breathing space over heavy Romantic octaves."
    ),
)

COOL_JAZZ = StyleProfile(
    id="cool-jazz",
    name="Cool Jazz & Modern Jazz Ballad",
    school="cool-jazz",
    reference_work="Bill Evans, Chet Baker, Brad Mehldau, Ahmad Jamal — Cool Jazz piano",
    description=(
        "Understated, harmonically rich solo jazz piano: rootless and shell voicings, quartal colors, "
        "walking-bass hints, and relaxed phrasing."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(70.0, 136.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=11,
    harmonic_idioms=BILL_EVANS_JAZZ.harmonic_idioms,
    texture_arc=BILL_EVANS_JAZZ.texture_arc,
    agent_prompt_guidance=BILL_EVANS_JAZZ.agent_prompt_guidance,
)

RACHMANINOFF_ROMANTIC = StyleProfile(
    id="rachmaninoff-romantic",
    name="Rachmaninoff — Russian Romantic",
    school="russian-romantic",
    reference_work="Sergei Rachmaninoff — Preludes Op. 23/32, Vocalise, Concerto No. 2",
    description=(
        "Lush, symphonic Russian Romantic piano writing: deep cathedral-bell bass sonorities, "
        "sweeping wide left-hand arpeggio washes, singing inner-thumb counter-melodies, and massive climaxes."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(66.0, 114.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Deep resonant cathedral-bell bass octaves anchoring sweeping 2-octave LH arpeggio washes",
        "Singing inner-voice counter-melodies (podgoloski) shared between the thumbs",
        "Rich chromatic inner voice-leading, plagal minor-iv sighs, and lush 9th/11th suspensions",
        "Broad, symphonic chordal climaxes with full resonant voicing (always playable via rolled 10ths)",
    ),
    texture_arc=(
        {
            "phase": "Dark Lyrical Opening",
            "texture": "rachmaninoff_surge",
            "rh_style": "russian_cantabile",
            "dynamics": "mp",
            "expression": "Andante cantabile, molto espressivo",
            "tempo_scale": 0.92,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Deep bell bass + sweeping wide broken-chord wash supporting warm inner-voiced melody.",
        },
        {
            "phase": "Swelling Passion",
            "texture": "rachmaninoff_surge",
            "rh_style": "chord_voicing",
            "dynamics": "mf",
            "expression": "Poco più mosso, appassionato",
            "tempo_scale": 0.98,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Broader sweeping LH waves with rich mid-register RH chord support.",
        },
        {
            "phase": "Stormy Buildup",
            "texture": "agitato_surge",
            "rh_style": "russian_cantabile",
            "dynamics": "f",
            "expression": "Agitato, crescendo",
            "tempo_scale": 1.04,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Driving Romantic surge leading to the orchestral peak.",
        },
        {
            "phase": "Cathedral Climax",
            "texture": "rachmaninoff_bells",
            "rh_style": "russian_climax_chords",
            "dynamics": "ff",
            "expression": "Maestoso, con tutta forza",
            "tempo_scale": 0.95,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Massive Russian cathedral-bell bass octaves and thick symphonic octave-framed RH chords.",
        },
    ),
    agent_prompt_guidance=(
        "Write with orchestral warmth and cathedral resonance: deep low roots/octaves, sweeping LH "
        "arpeggio washes, expressive thumb inner voices, and broad rubato—using rolled arpeggiate "
        "markings whenever chords reach wide spans so mortal hands can play them cleanly."
    ),
)

RUSSIAN_ROMANTIC = StyleProfile(
    id="russian-romantic",
    name="Russian Romantic School",
    school="russian-romantic",
    reference_work="Rachmaninoff, Scriabin, Tchaikovsky, Medtner — Russian lyric & heroic piano works",
    description=(
        "Broad, deeply expressive Russian Romantic piano school with bell-like bass sonorities, "
        "sweeping arpeggio waves, chromatic inner counterlines, and symphonic climaxes."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(66.0, 116.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=RACHMANINOFF_ROMANTIC.harmonic_idioms,
    texture_arc=RACHMANINOFF_ROMANTIC.texture_arc,
    agent_prompt_guidance=RACHMANINOFF_ROMANTIC.agent_prompt_guidance,
)

JOE_HISAISHI = StyleProfile(
    id="joe-hisaishi",
    name="Joe Hisaishi — Studio Ghibli & Piano Stories",
    school="cinematic-minimalist",
    reference_work="Joe Hisaishi — One Summer's Day, Ashitaka and San, Merry-Go-Round of Life, Piano Stories",
    description=(
        "Nostalgic, sunlit Studio Ghibli solo piano style blending French Impressionist open-air "
        "harmony (quartals, add9, 7sus4, IV/V cadences) with cinematic sweeping 1-5-8-9 arpeggios "
        "and crystalline upper-register bell voicings."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(64.0, 126.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Quartal stacked-fourth clusters, add9/maj7 warmth, and floating IV/V suspended cadences",
        "Royal Road (IVmaj7 -> V7 -> iii7 -> vi7) and stepwise descending slash-bass lyricism",
        "Open-fifth + 9th sweeping left-hand arpeggio washes avoiding muddy low thirds",
        "Delicate music-box/bell openings swelling into wide rolled cinematic climaxes",
    ),
    texture_arc=(
        {
            "phase": "Nostalgic Quartal Opening",
            "texture": "sustained_pad",
            "rh_style": "hisaishi_quartal_rh",
            "dynamics": "p",
            "expression": "Tenderly, with open space",
            "tempo_scale": 0.94,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "hisaishi_color",
            "notes": "Transparent open-voiced bass beneath sparkling quartal/add9 melody bells.",
        },
        {
            "phase": "Sunlit Ghibli Flow",
            "texture": "hisaishi_quartal_wash",
            "rh_style": "hisaishi_quartal_rh",
            "dynamics": "mp",
            "expression": "Nostalgic, flowing",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "hisaishi_color",
            "notes": "Wide 1-5-8-9 left-hand arpeggio waves supporting open-interval bell tones.",
        },
        {
            "phase": "Lyrical Swell",
            "texture": "hisaishi_quartal_wash",
            "rh_style": "sixth_harmony",
            "dynamics": "mf",
            "expression": "Espressivo, soaring",
            "tempo_scale": 1.02,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "hisaishi_color",
            "notes": "Warm soaring thirds/sixths over fluid open-fifth Ghibli waves.",
        },
        {
            "phase": "Cinematic Climax",
            "texture": "rachmaninoff_surge",
            "rh_style": "chord_voicing",
            "dynamics": "f",
            "expression": "Broad, cinematic",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Sweeping wide-rolled orchestral climax that stays warm and luminous rather than percussive.",
        },
    ),
    agent_prompt_guidance=(
        "Think like Joe Hisaishi's Piano Stories: favor open 5ths, stacked 4ths, add9 warmth, and "
        "IV/V suspended cadences (via measure_overrides where melody permits). Keep the middle register "
        "crystalline and airy, and close with delicate high-register echoes."
    ),
)

JOE_HISAISHI_OSTINATO = StyleProfile(
    id="joe-hisaishi-ostinato",
    name="Joe Hisaishi — Minimalist Ostinato (Summer / Spring)",
    school="cinematic-minimalist",
    reference_work="Joe Hisaishi — Summer (Kikujiro), Spring, Asian Dream Song",
    description=(
        "Joyful, rhythmically taut Joe Hisaishi minimalism: crisp repeating 8th-note left-hand "
        "ostinato cells, light half-measure pedaling, bright pentatonic/quartal melody accents, "
        "and nostalgic lyrical contrast."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(92.0, 144.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Hypnotic minimalist 8th-note left-hand ostinato cells (Philip Glass / Steve Reich lineage)",
        "Crisp half-measure pedaling preserving sunlit rhythmic clarity",
        "Gradual 4-to-8 bar textural metamorphosis between tight ostinato and sweeping open-5th waves",
        "Bright pentatonic & quartal upper-register hooks over warm add9 harmonies",
    ),
    texture_arc=(
        {
            "phase": "Crisp Minimalist Pulse",
            "texture": "hisaishi_ostinato",
            "rh_style": "direct_melody",
            "dynamics": "mp",
            "expression": "Bright, crisp ostinato",
            "tempo_scale": 1.0,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "hisaishi_color",
            "notes": "Tight, buoyant 8th-note LH ostinato beneath a clean, crisp melody.",
        },
        {
            "phase": "Sparkling Lift",
            "texture": "hisaishi_ostinato",
            "rh_style": "hisaishi_quartal_rh",
            "dynamics": "mf",
            "expression": "Buoyant, luminous",
            "tempo_scale": 1.0,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "hisaishi_color",
            "notes": "Ostinato motor energized with open 4th/5th/add9 RH bell intervals.",
        },
        {
            "phase": "Nostalgic Lyrical Contrast",
            "texture": "hisaishi_quartal_wash",
            "rh_style": "sixth_harmony",
            "dynamics": "mp",
            "expression": "Nostalgic, cantabile",
            "tempo_scale": 0.96,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "hisaishi_color",
            "notes": "Brief open-air arpeggio release contrasting the rhythmic drive.",
        },
        {
            "phase": "Joyful Peak",
            "texture": "hisaishi_ostinato",
            "rh_style": "chord_voicing",
            "dynamics": "f",
            "expression": "Radiant, con gioia",
            "tempo_scale": 1.02,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Full radiant minimalist peak with driving LH pulse and resonant RH chords.",
        },
    ),
    agent_prompt_guidance=(
        "Channel Summer and Spring: keep the left-hand ostinato crisp and rhythmic with half-measure "
        "or light pedaling, introduce gradual register shifts every 4-8 bars, and open into an airy "
        "quartal wash for the contrasting bridge."
    ),
)

ALL_STYLE_PROFILES: Tuple[StyleProfile, ...] = (
    DIRECT_TRANSCRIPTION,
    CHOPIN_WALTZ,
    CHOPIN_NOCTURNE,
    CHOPIN_BALLADE_1,
    ROMANTIC_SCHOOL,
    ROMANTIC_CINEMATIC,
    FRENCH_IMPRESSIONISM,
    DEBUSSY_IMPRESSIONIST,
    RAVEL_IMPRESSIONIST,
    BILL_EVANS_JAZZ,
    COOL_JAZZ,
    RACHMANINOFF_ROMANTIC,
    RUSSIAN_ROMANTIC,
    JOE_HISAISHI,
    JOE_HISAISHI_OSTINATO,
)
