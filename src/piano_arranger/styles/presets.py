"""Multi-style solo piano presets spanning Romantic, Russian Romantic, French Impressionist, and Cool Jazz idioms."""

from __future__ import annotations

from typing import Tuple

from . import StyleProfile
from .chopin_ballade_1 import CHOPIN_BALLADE_1, CHOPIN_NOCTURNE, ROMANTIC_CINEMATIC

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

FRENCH_IMPRESSIONISM = StyleProfile(
    id="french-impressionism",
    name="French Impressionist School",
    school="french-impressionism",
    reference_work="Claude Debussy & Maurice Ravel — Préludes, Arabesques, Miroirs",
    description=(
        "Atmospheric Impressionist piano school prioritizing resonance, modal color, planing intervals, "
        "and shimmering water/harp arpeggio textures over heavy functional bass."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(64.0, 112.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=RAVEL_IMPRESSIONIST.harmonic_idioms,
    texture_arc=RAVEL_IMPRESSIONIST.texture_arc,
    agent_prompt_guidance=RAVEL_IMPRESSIONIST.agent_prompt_guidance,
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
            "reharmonize": "none",
            "notes": "Smooth voice-led rootless comping with guide-tone continuity and lush 9ths.",
        },
        {
            "phase": "Expressive Bridge",
            "texture": "jazz_waltz_comp",
            "rh_style": "chord_voicing",
            "dynamics": "mf",
            "expression": "Warm, building gently",
            "tempo_scale": 1.02,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Fuller Bill Evans locked-hands / chordal melody voicings.",
        },
        {
            "phase": "Luminous Return",
            "texture": "sustained_pad",
            "rh_style": "jazz_melody_shells",
            "dynamics": "p",
            "expression": "Reflective, rubato",
            "tempo_scale": 0.90,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Open shimmering jazz ballad pads fading delicately.",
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
            "texture": "chordal_climax",
            "rh_style": "octaves",
            "dynamics": "ff",
            "expression": "Maestoso, con tutta forza",
            "tempo_scale": 0.96,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Massive Russian bell bass octaves and soaring octave melody with rich inner fill.",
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

ALL_STYLE_PROFILES: Tuple[StyleProfile, ...] = (
    CHOPIN_WALTZ,
    CHOPIN_NOCTURNE,
    CHOPIN_BALLADE_1,
    ROMANTIC_SCHOOL,
    ROMANTIC_CINEMATIC,
    RAVEL_IMPRESSIONIST,
    FRENCH_IMPRESSIONISM,
    BILL_EVANS_JAZZ,
    COOL_JAZZ,
    RACHMANINOFF_ROMANTIC,
    RUSSIAN_ROMANTIC,
)
