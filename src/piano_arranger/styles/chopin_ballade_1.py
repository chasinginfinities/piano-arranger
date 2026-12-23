"""Romantic piano style profiles anchored by Chopin's Ballade No. 1 in G minor, Op. 23."""

from __future__ import annotations

from . import StyleProfile

CHOPIN_BALLADE_1 = StyleProfile(
    id="chopin-ballade-1",
    name="Chopin Ballade No. 1 (Op. 23)",
    school="romantic-school",
    reference_work="Frédéric Chopin — Ballade No. 1 in G minor, Op. 23",
    description=(
        "Dramatic narrative Romantic solo piano style: solemn Neapolitan recitative opening, "
        "rocking barcarolle/waltz left-hand leaps, singing bel canto right-hand phrasing with "
        "chromatic sighs, liquid wide arpeggios in lyrical sections, and turbulent octave climaxes."
    ),
    preferred_mode="minor",
    signature_key="G minor",
    preferred_meter=(6, 4),
    default_tempo_range=(76.0, 118.0),
    intro_recommended=True,
    coda_recommended=True,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Neapolitan sixth (bII6) dramatic opening & pre-dominant cadences (e.g., Ab/C -> D7 -> Gm)",
        "Harmonic minor leading-tone pulls with expressive appoggiaturas and chromatic neighbor tones",
        "Chromatic mediant lifts (e.g., Gm -> Eb major / E major) for lyrical second themes",
        "Secondary dominants (V/V, V/iv) and diminished-seventh passing chords during agitato builds",
        "Pedal-point dominant tension before structural climaxes",
    ),
    texture_arc=(
        {
            "phase": "Exposition (Theme I)",
            "texture": "chopin_waltz_lh",
            "rh_style": "bel_canto",
            "dynamics": "p",
            "expression": "Moderato, espressivo",
            "tempo_scale": 0.96,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "romantic_color",
            "notes": "Rocking bass-chord barcarolle pulse; intimate bel canto melody with subtle sighs.",
        },
        {
            "phase": "Lyrical Contrast (Theme II)",
            "texture": "nocturne_arpeggio",
            "rh_style": "sixth_harmony",
            "dynamics": "mp",
            "expression": "Meno mosso, cantabile",
            "tempo_scale": 0.90,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "romantic_color",
            "notes": "Sweeping wide left-hand arpeggios (10ths broken smoothly) under warm RH sixths/thirds.",
        },
        {
            "phase": "Agitato Development",
            "texture": "agitato_surge",
            "rh_style": "chord_voicing",
            "dynamics": "mf",
            "expression": "Agitato, poco più mosso",
            "tempo_scale": 1.08,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "dramatic",
            "notes": "Surging LH eighth-note waves with secondary dominants and fuller RH chords.",
        },
        {
            "phase": "Heroic Climax",
            "texture": "chordal_climax",
            "rh_style": "octaves",
            "dynamics": "ff",
            "expression": "Appassionato",
            "tempo_scale": 1.12,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "neapolitan_cadence",
            "notes": "Resonant LH octave leaps + bold RH melody in octaves with interior harmonic fill.",
        },
    ),
    agent_prompt_guidance=(
        "Channel Chopin's Ballade No. 1 in G minor, Op. 23 as a dramatic story rather than a static "
        "loop: start hushed and rhetorical (consider a 2-bar Largo recitative intro leaning on bII6), "
        "give the main melody breathing room over wide-leaping LH bass-to-chord figures, open up into "
        "sweeping liquid arpeggios for lyrical contrast, build tension through chromatic passing chords "
        "and surging LH waves, and reserve thick RH octaves for the true climax. Keep low bass open "
        "(octaves/single roots, never muddy triads below C3) and ensure every simultaneous chord stays "
        "within a realistic pianist hand span (<= 10th, or rolled with arpeggiate)."
    ),
)

CHOPIN_NOCTURNE = StyleProfile(
    id="chopin-nocturne",
    name="Chopin Nocturne (Op. 9 / Op. 27)",
    school="romantic-school",
    reference_work="Frédéric Chopin — Nocturnes, Op. 9 No. 2 & Op. 27 No. 2",
    description=(
        "Intimate, singing bel canto night-piece: delicate LH bass-chord-chord waltz or liquid "
        "six-note arpeggio accompaniment, ornamental right-hand turns/appoggiaturas, and tender rubato."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(64.0, 88.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Expressive chromatic appoggiaturas resolving by half-step into chord tones",
        "Gentle modal mixture (iv in major, bVI colors) and lush dominant 9ths",
        "Delicate pedal-point endings fading to pianissimo",
    ),
    texture_arc=(
        {
            "phase": "Opening Cantabile",
            "texture": "chopin_waltz_lh",
            "rh_style": "bel_canto",
            "dynamics": "p",
            "expression": "Andante, dolce espressivo",
            "tempo_scale": 0.94,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "romantic_color",
            "notes": "Singing cantabile melody over graceful bass-chord-chord Nocturne pulse.",
        },
        {
            "phase": "Flowing Middle Section",
            "texture": "nocturne_arpeggio",
            "rh_style": "sixth_harmony",
            "dynamics": "mp",
            "expression": "Con anima",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "romantic_color",
            "notes": "Continuous sweeping arpeggios with warm duet harmony in the right hand.",
        },
        {
            "phase": "Expressive Peak",
            "texture": "nocturne_arpeggio",
            "rh_style": "chord_voicing",
            "dynamics": "mf",
            "expression": "Appassionato, rubato",
            "tempo_scale": 1.04,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "romantic_color",
            "notes": "Richer melodic voicing before subsiding softly.",
        },
    ),
    agent_prompt_guidance=(
        "Keep the accompaniment transparent and nocturnal: never overpower the singing RH line. "
        "Use warm tenor voicings, gentle chromatic neighbor ornaments, and smooth dynamic swells."
    ),
)

ROMANTIC_CINEMATIC = StyleProfile(
    id="romantic-cinematic",
    name="Modern Romantic Solo Piano",
    school="romantic-school",
    reference_work="Contemporary solo piano ballad / cinematic Romantic style",
    description=(
        "Lush, playable modern solo piano arrangement preserving the source song's meter with "
        "flowing open-tenth arpeggios, clear melody projection, and an uplifting octave chorus."
    ),
    preferred_mode=None,
    signature_key=None,
    preferred_meter=None,
    default_tempo_range=(72.0, 112.0),
    intro_recommended=False,
    coda_recommended=False,
    max_hand_span_semitones=12,
    harmonic_idioms=(
        "Open fifth + ninth left-hand arpeggio patterns (1 - 5 - 8 - 9 - 10)",
        "Warm add9 and suspended resolutions on structural cadences",
    ),
    texture_arc=(
        {
            "phase": "Intimate Verse",
            "texture": "nocturne_arpeggio",
            "rh_style": "solo_melody",
            "dynamics": "mp",
            "expression": "Tenderly, flowing",
            "tempo_scale": 1.0,
            "pedal": "measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Clean, exposed melody over open-spaced left-hand arpeggios.",
        },
        {
            "phase": "Building Pre-Chorus",
            "texture": "agitato_surge",
            "rh_style": "chord_voicing",
            "dynamics": "mf",
            "expression": "Building",
            "tempo_scale": 1.02,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Steady eighth-note left-hand momentum supporting chordal melody.",
        },
        {
            "phase": "Full Chorus",
            "texture": "chordal_climax",
            "rh_style": "octaves",
            "dynamics": "f",
            "expression": "Broadly, soaring",
            "tempo_scale": 1.0,
            "pedal": "half_measure",
            "octave_shift_rh": 0,
            "reharmonize": "none",
            "notes": "Full octave melody with resonant bass octaves and rich mid-register support.",
        },
    ),
    agent_prompt_guidance=(
        "Preserve the original song's groove and readability while elevating texture across sections "
        "from intimate open arpeggios to a soaring octave chorus."
    ),
)
