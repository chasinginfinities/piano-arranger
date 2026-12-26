"""Solo piano arrangement planner and realization engine.

Translates a LeadSheet + ArrangementSpec (plan + optional custom measure overrides)
into a playable, idiomatically voiced two-staff ArrangedScore ready for MusicXML & MIDI export.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .models import (
    ArrangedMeasure,
    ArrangedScore,
    ArrangementPlan,
    ArrangementSpec,
    ChordEvent,
    LeadSheet,
    MeasureLead,
    MelodyNote,
    PianoEvent,
    SectionPlan,
    TimeSignature,
)
from .styles import StyleProfile, get_style
from .theory import (
    KeyInfo,
    ParsedChord,
    choose_bass_pitch,
    format_chord_from_pc,
    note_name_to_midi,
    parse_chord,
    parse_key,
    transpose_chord_symbol,
    voice_lead_chord,
)


def _group_lead_sections(lead: LeadSheet) -> List[Tuple[str, int, int]]:
    """Infer contiguous section ranges (name, start_m, end_m) from a LeadSheet."""
    n = len(lead.measures)
    if n == 0:
        return []

    has_labels = any(m.section for m in lead.measures)
    if has_labels:
        groups: List[Tuple[str, int, int]] = []
        cur_name = lead.measures[0].section or "Section A"
        cur_start = 1
        for idx, m in enumerate(lead.measures, start=1):
            sec = m.section or cur_name
            if idx > 1 and m.section and m.section != cur_name:
                groups.append((cur_name, cur_start, idx - 1))
                cur_name = sec
                cur_start = idx
        groups.append((cur_name, cur_start, n))
        return groups

    # Auto-segment into 4-bar or balanced musical phrases
    if n <= 4:
        return [("Theme I", 1, n)]
    if n <= 8:
        mid = n // 2
        return [("Theme I", 1, mid), ("Development & Climax", mid + 1, n)]
    if n <= 12:
        return [("Theme I", 1, 4), ("Lyrical Contrast", 5, 8), ("Climax", 9, n)]

    chunk = max(4, (n + 3) // 4)
    labels = ["Theme I", "Lyrical Contrast", "Agitato Development", "Heroic Climax"]
    groups = []
    start = 1
    idx = 0
    while start <= n:
        end = min(n, start + chunk - 1)
        # Avoid tiny 1-2 bar orphan tail
        if n - end in (1, 2):
            end = n
        name = labels[min(idx, len(labels) - 1)]
        groups.append((name, start, end))
        start = end + 1
        idx += 1
    return groups


def create_arrangement_plan(
    lead: LeadSheet,
    style_id: str = "chopin-ballade-1",
    target_key: Optional[str] = None,
    target_meter: Optional[str] = None,
    difficulty: str = "advanced",
    add_intro: Optional[bool] = None,
    add_coda: Optional[bool] = None,
) -> ArrangementPlan:
    """Create a musical section-by-section ArrangementPlan from a LeadSheet and StyleProfile."""
    style = get_style(style_id)
    src_key = parse_key(lead.key)

    # Resolve target key: keep source key unless caller overrides (preserving fidelity to input song)
    chosen_key = target_key if target_key else src_key.name

    # Resolve meter: explicit override > keep source meter (safe default; user/agent can pass "6/4")
    if target_meter:
        chosen_ts = TimeSignature.parse(target_meter)
    else:
        chosen_ts = TimeSignature(lead.time_signature.beats, lead.time_signature.beat_type)

    lo_bpm, hi_bpm = style.default_tempo_range
    base_tempo = max(lo_bpm, min(hi_bpm, float(lead.tempo_bpm)))

    use_intro = style.intro_recommended if add_intro is None else add_intro
    use_coda = style.coda_recommended if add_coda is None else add_coda

    groups = _group_lead_sections(lead)
    arc = style.texture_arc
    sections: List[SectionPlan] = []

    for g_idx, (sec_name, start_m, end_m) in enumerate(groups):
        # Map group index onto the style's narrative texture arc
        if len(groups) == 1:
            arc_idx = 0
        else:
            arc_idx = min(
                len(arc) - 1,
                int(round(g_idx * (len(arc) - 1) / max(1, len(groups) - 1))),
            )
        template = arc[arc_idx]
        rh_style = str(template["rh_style"])
        texture = str(template["texture"])
        if difficulty == "intermediate" and rh_style == "octaves":
            rh_style = "chord_voicing"
        elif difficulty == "intermediate" and texture == "chordal_climax":
            texture = "agitato_surge"

        sections.append(
            SectionPlan(
                name=sec_name,
                start_measure=start_m,
                end_measure=end_m,
                texture=texture,
                rh_style=rh_style,
                dynamics=str(template["dynamics"]),
                expression=str(template["expression"]),
                tempo_scale=float(template["tempo_scale"]),
                pedal=str(template["pedal"]),
                octave_shift_rh=int(template["octave_shift_rh"]),
                reharmonize=str(template["reharmonize"]),
                notes=str(template["notes"]),
            )
        )

    rationale = (
        f"Arranging '{lead.title}' in the style of {style.name} ({chosen_key}, {chosen_ts}, "
        f"~{int(round(base_tempo))} BPM, {difficulty}). "
        + (
            "Includes a 2-bar Largo Neapolitan recitative prologue and dramatic coda. "
            if use_intro and use_coda
            else ("Includes a 2-bar Largo Neapolitan recitative prologue. " if use_intro else "")
        )
        + f"Form spans {len(sections)} evolving sections."
    )

    return ArrangementPlan(
        title=f"{lead.title} — {style.name}",
        style_id=style.id,
        target_key=chosen_key,
        target_time_signature=chosen_ts,
        base_tempo_bpm=base_tempo,
        difficulty=difficulty,
        add_chopin_intro=use_intro,
        add_coda=use_coda,
        sections=sections,
        rationale=rationale,
    )


def _semitone_shift(src_key: KeyInfo, dst_key: KeyInfo) -> int:
    diff = (dst_key.tonic_pc - src_key.tonic_pc) % 12
    if diff > 6:
        diff -= 12
    return diff


def _reharmonize_chord(
    chord_sym: str,
    mode: str,
    key: KeyInfo,
    is_cadence_bar: bool,
    bar_idx_in_section: int,
) -> str:
    """Apply tasteful Romantic reharmonization colors without fighting the melody."""
    if mode == "none":
        return chord_sym

    parsed = parse_chord(chord_sym)
    dom_pc = (key.tonic_pc + 7) % 12
    subdom_pc = (key.tonic_pc + 5) % 12
    neap_pc = (key.tonic_pc + 1) % 12

    if mode == "neapolitan_cadence" and is_cadence_bar and parsed.root_pc == subdom_pc:
        # Classic Chopin Ballade No. 1 move: replace iv pre-dominant with Neapolitan bII6!
        third_pc = (neap_pc + 4) % 12
        root_s = format_chord_from_pc(neap_pc, "", key)
        bass_s = format_chord_from_pc(third_pc, "", key)
        return f"{root_s}/{bass_s}"

    if mode == "hisaishi_color":
        # Joe Hisaishi Studio Ghibli & Piano Stories harmonic palette:
        # lush maj9 / add9 / m9 / m11 / 9sus4 extensions that give chords luminous open-air nostalgia.
        if parsed.bass_pc == parsed.root_pc:
            if parsed.root_pc == dom_pc and key.mode == "major" and parsed.quality in ("", "maj", "M", "7"):
                return f"{parsed.root_name}9sus4" if is_cadence_bar else f"{parsed.root_name}7sus4"
            if parsed.quality in ("", "maj", "M"):
                if parsed.root_pc == subdom_pc:
                    return f"{parsed.root_name}maj9"
                if parsed.root_pc == key.tonic_pc:
                    return f"{parsed.root_name}maj9" if (bar_idx_in_section % 2 == 1) else f"{parsed.root_name}add9"
                return f"{parsed.root_name}add9"
            if parsed.quality in ("maj7", "M7"):
                return f"{parsed.root_name}maj9"
            if parsed.quality in ("m", "min"):
                return f"{parsed.root_name}m11" if (bar_idx_in_section % 2 == 1) else f"{parsed.root_name}m9"
            if parsed.quality in ("m7", "min7"):
                return f"{parsed.root_name}m9"
        return chord_sym

    if mode == "jazz_color":
        # Bill Evans / Cool Jazz tasteful harmonic extensions: upgrade plain triads to 7th/9th colors
        if parsed.quality in ("", "maj", "M") and parsed.bass_pc == parsed.root_pc:
            if parsed.root_pc == dom_pc:
                return f"{parsed.root_name}13"
            return f"{parsed.root_name}maj9"
        if parsed.quality in ("m", "min") and parsed.bass_pc == parsed.root_pc:
            return f"{parsed.root_name}m9"
        return chord_sym

    if mode in ("romantic_color", "dramatic", "neapolitan_cadence"):
        # Enrich plain dominant triads to dominant 7ths (or 7b9 in dramatic minor passages)
        if parsed.root_pc == dom_pc and parsed.quality in ("", "maj", "M"):
            return f"{parsed.root_name}7"
        # Add smooth first-inversion bass on repeating minor/major tonic bars for Romantic bass flow
        if mode == "dramatic" and bar_idx_in_section % 2 == 1 and parsed.root_pc == key.tonic_pc and parsed.bass_pc == parsed.root_pc:
            third_iv = 3 if "m" in parsed.quality and "maj" not in parsed.quality else 4
            bass_s = format_chord_from_pc((parsed.root_pc + third_iv) % 12, "", key)
            return f"{parsed.root_name}{parsed.quality}/{bass_s}"

    return chord_sym


def _build_chopin_intro_measures(
    key: KeyInfo,
    ts: TimeSignature,
    base_tempo: float,
) -> List[ArrangedMeasure]:
    """Build a 2-bar Largo recitative intro inspired by Chopin Ballade No. 1 (bII6 -> V7 -> i)."""
    mq = ts.measure_quarters
    neap_pc = (key.tonic_pc + 1) % 12  # Ab in G minor
    neap_3rd_pc = (neap_pc + 4) % 12  # C in G minor
    neap_5th_pc = (neap_pc + 7) % 12  # Eb in G minor
    dom_pc = (key.tonic_pc + 7) % 12  # D in G minor
    lt_pc = (key.tonic_pc + 11) % 12  # F# in G minor
    tonic_3rd_pc = (key.tonic_pc + (3 if key.mode == "minor" else 4)) % 12

    neap_sym = f"{format_chord_from_pc(neap_pc, '', key)}/{format_chord_from_pc(neap_3rd_pc, '', key)}"
    dom_sym = format_chord_from_pc(dom_pc, "7", key)
    tonic_sym = format_chord_from_pc(key.tonic_pc, "m" if key.mode == "minor" else "", key)

    # Bar 1: Slow ascending unison/octave recitative arpeggio on Neapolitan bII6 (like Op. 23 bars 1-3!)
    low_c = choose_bass_pitch(neap_3rd_pc, low=36, high=47)
    p1 = low_c
    p2 = p1 + ((neap_5th_pc - p1) % 12 or 12)
    p3 = p2 + ((neap_pc - p2) % 12 or 12)
    p4 = p3 + ((neap_3rd_pc - p3) % 12 or 12)
    p5 = p4 + ((neap_5th_pc - p4) % 12 or 12)
    p6 = p5 + ((neap_pc - p5) % 12 or 12)

    step = mq / 4.0
    m1_lh = [
        PianoEvent(pitches=(p1,), offset=0.0, duration=step, velocity=62, voice=2, articulations=("tenuto",), slur_start=True),
        PianoEvent(pitches=(p2,), offset=step, duration=step, velocity=66, voice=2),
        PianoEvent(pitches=(p3,), offset=2 * step, duration=step, velocity=70, voice=2),
        PianoEvent(pitches=(p4,), offset=3 * step, duration=step, velocity=74, voice=2, slur_stop=True),
    ]
    m1_rh = [
        PianoEvent(pitches=(), offset=0.0, duration=step, velocity=0, voice=1),
        PianoEvent(pitches=(p2 + 12,), offset=step, duration=step, velocity=68, voice=1, slur_start=True),
        PianoEvent(pitches=(p3 + 12,), offset=2 * step, duration=step, velocity=74, voice=1),
        PianoEvent(pitches=(p4 + 12,), offset=3 * step, duration=step, velocity=80, voice=1, slur_stop=True),
    ]

    # Bar 2: Expressive sigh from Neapolitan peak -> suspended leading tone -> dominant arrival
    peak = min(84, p6 + 12)
    sigh_mid = peak - ((peak - (key.tonic_pc + 12)) % 12)
    if sigh_mid >= peak:
        sigh_mid -= 12
    sigh_lt = sigh_mid - 1  # Chromatic sigh down to leading tone (e.g. G -> F#!)
    sigh_res = sigh_mid

    dom_bass = choose_bass_pitch(dom_pc, low=34, high=45)
    dom_chord = voice_lead_chord(parse_chord(dom_sym), center_midi=55, max_span=10, num_voices=3, min_midi=46, max_midi=66)

    half = mq / 2.0
    q_step = mq / 4.0
    m2_rh = [
        PianoEvent(pitches=(peak,), offset=0.0, duration=q_step, velocity=82, voice=1, articulations=("tenuto",), slur_start=True),
        PianoEvent(pitches=(sigh_mid,), offset=q_step, duration=q_step, velocity=72, voice=1),
        PianoEvent(pitches=(sigh_lt,), offset=2 * q_step, duration=q_step, velocity=64, voice=1),
        PianoEvent(pitches=(sigh_res,), offset=3 * q_step, duration=q_step, velocity=56, voice=1, slur_stop=True),
    ]
    m2_lh = [
        PianoEvent(pitches=(dom_bass, dom_bass + 12), offset=0.0, duration=half, velocity=64, voice=2, articulations=("tenuto",)),
        PianoEvent(pitches=dom_chord, offset=half, duration=half, velocity=54, voice=2, articulations=("arpeggiate",)),
    ]

    return [
        ArrangedMeasure(
            number=1,
            time_signature=ts,
            key=key.name,
            right_hand=m1_rh,
            left_hand=m1_lh,
            chord_symbols=[ChordEvent(symbol=neap_sym, offset=0.0)],
            tempo_bpm=round(max(50.0, base_tempo * 0.62), 1),
            dynamics="p",
            expression="Largo, pesante",
            rehearsal="Intro",
            pedal="measure",
            texture="recitative_octave_intro",
            section="Intro",
        ),
        ArrangedMeasure(
            number=2,
            time_signature=ts,
            key=key.name,
            right_hand=m2_rh,
            left_hand=m2_lh,
            chord_symbols=[
                ChordEvent(symbol=dom_sym, offset=0.0),
                ChordEvent(symbol=tonic_sym, offset=half),
            ],
            tempo_bpm=round(max(46.0, base_tempo * 0.56), 1),
            dynamics="pp",
            expression="rit. e dim.",
            pedal="half_measure",
            texture="recitative_octave_intro",
            section="Intro",
        ),
    ]


def _build_chopin_coda_measures(
    start_number: int,
    key: KeyInfo,
    ts: TimeSignature,
    base_tempo: float,
) -> List[ArrangedMeasure]:
    """Build a 2-bar Presto con fuoco Romantic coda (dominant surge -> final tonic octaves)."""
    mq = ts.measure_quarters
    dom_pc = (key.tonic_pc + 7) % 12
    tonic_pc = key.tonic_pc
    third_pc = (tonic_pc + (3 if key.mode == "minor" else 4)) % 12
    fifth_pc = (tonic_pc + 7) % 12

    dom_sym = format_chord_from_pc(dom_pc, "7", key)
    tonic_sym = format_chord_from_pc(tonic_pc, "m" if key.mode == "minor" else "", key)

    # Bar 1 of coda: stormy surging dominant 7th arpeggio + V7 driving octaves resolving to tonic
    dom_bass = choose_bass_pitch(dom_pc, low=34, high=45)
    dom_parsed = parse_chord(dom_sym)
    arp_pcs = [
        dom_parsed.root_pc,
        (dom_parsed.root_pc + 4) % 12,
        (dom_parsed.root_pc + 7) % 12,
        (dom_parsed.root_pc + 10) % 12,
    ]
    steps = max(4, int(round(mq * 2)))  # eighth-note surge
    step_dur = mq / steps

    rh_low_start = 60 + dom_pc  # C4..B4 (low note of RH octave)
    lh_cap = rh_low_start - 3
    v7_rh_climb = [
        rh_low_start,
        rh_low_start + 4,
        rh_low_start + 7,
        rh_low_start + 10,
        rh_low_start + 12,
    ]

    c1_lh: List[PianoEvent] = []
    c1_rh: List[PianoEvent] = []
    rh_idx = 0
    for i in range(steps):
        off = round(i * step_dur, 4)
        # LH surging bass arpeggio kept cleanly below RH octaves
        pc = arp_pcs[i % len(arp_pcs)]
        oct_lift = (i // len(arp_pcs)) * 12
        lh_p = dom_bass + ((pc - dom_bass) % 12) + min(12, oct_lift)
        while lh_p > lh_cap:
            lh_p -= 12
        c1_lh.append(PianoEvent(pitches=(lh_p,), offset=off, duration=step_dur, velocity=96 + (i % 2) * 8, voice=2))
        # RH driving V7 octaves culminating on the harmonic leading tone (3rd of V7)
        if i % 2 == 0:
            if i >= steps - 2:
                rh_low = rh_low_start + 4  # leading tone octave (e.g. F#4/F#5 in G minor)
            else:
                rh_low = v7_rh_climb[rh_idx % len(v7_rh_climb)]
            rh_idx += 1
            rh_top = min(96, rh_low + 12)
            c1_rh.append(
                PianoEvent(
                    pitches=(rh_top - 12, rh_top),
                    offset=off,
                    duration=min(step_dur * 2, mq - off),
                    velocity=106,
                    voice=1,
                    articulations=("accent",),
                )
            )

    # Bar 2 of coda: decisive heroic tonic resolution (octave + full tonic chord + deep pedal bass)
    tonic_bass = choose_bass_pitch(tonic_pc, low=31, high=42)
    t_root_rh = 60 + tonic_pc
    t_chord_rh = tuple(sorted({t_root_rh, t_root_rh + (3 if key.mode == "minor" else 4), t_root_rh + 7, t_root_rh + 12}))
    t_lh_open = (tonic_bass, tonic_bass + 7, tonic_bass + 12)  # Resonant open 5th+8ve, never muddy!
    half = mq / 2.0
    c2_rh = [
        PianoEvent(pitches=t_chord_rh, offset=0.0, duration=half, velocity=114, voice=1, articulations=("accent",)),
        PianoEvent(pitches=(t_root_rh, t_root_rh + 12), offset=half, duration=mq - half, velocity=118, voice=1, articulations=("accent", "tenuto")),
    ]
    c2_lh = [
        PianoEvent(pitches=(tonic_bass, tonic_bass + 12), offset=0.0, duration=half, velocity=112, voice=2, articulations=("accent",)),
        PianoEvent(pitches=t_lh_open, offset=half, duration=mq - half, velocity=116, voice=2, articulations=("accent", "tenuto")),
    ]

    return [
        ArrangedMeasure(
            number=start_number,
            time_signature=ts,
            key=key.name,
            right_hand=c1_rh,
            left_hand=c1_lh,
            chord_symbols=[ChordEvent(symbol=dom_sym, offset=0.0)],
            tempo_bpm=round(min(152.0, base_tempo * 1.24), 1),
            dynamics="ff",
            expression="Presto con fuoco",
            rehearsal="Coda",
            pedal="half_measure",
            texture="presto_coda_octaves",
            section="Coda",
        ),
        ArrangedMeasure(
            number=start_number + 1,
            time_signature=ts,
            key=key.name,
            right_hand=c2_rh,
            left_hand=c2_lh,
            chord_symbols=[ChordEvent(symbol=tonic_sym, offset=0.0)],
            tempo_bpm=round(max(60.0, base_tempo * 0.85), 1),
            dynamics="ff",
            expression="Maestoso",
            pedal="measure",
            texture="presto_coda_octaves",
            section="Coda",
        ),
    ]


def _build_bill_evans_rootless_voicing(
    parsed: ParsedChord,
    prev_voicing: Optional[Sequence[int]],
    min_midi: int = 50,
    max_midi: int = 67,
) -> Tuple[int, ...]:
    """Build an authentic Bill Evans Type A (3-5/13-7-9) or Type B (7-9-3-5/13) rootless LH voicing.

    Automatically alternates between Type A and Type B to minimize guide-tone voice-leading distance.
    """
    q = parsed.quality
    root = parsed.root_pc
    if q in ("dim", "dim7"):
        shapes = ([3, 6, 9, 12], [9, 12, 15, 18])
    elif q in ("m7b5", "hdim7"):
        shapes = ([3, 6, 10, 14], [10, 12, 15, 18])
    elif q in ("7", "9", "11", "13", "7b9", "7#9", "7alt"):
        # Textbook Bill Evans Dominant Type A (3-13-b7-9) and Type B (b7-9-3-13)
        shapes = ([4, 9, 10, 14], [10, 14, 16, 21])
    elif "m" in q and "maj" not in q:
        # Minor 9 Type A (b3-5-b7-9) and Type B (b7-9-b3-5)
        shapes = ([3, 7, 10, 14], [10, 14, 15, 19])
    else:
        # Major 9 Type A (3-5-7-9) and Type B (7-9-3-5)
        shapes = ([4, 7, 11, 14], [11, 14, 16, 19])

    target_center = (
        sum(prev_voicing) / len(prev_voicing) if prev_voicing else min(58.0, (min_midi + max_midi) * 0.5)
    )
    candidates: List[Tuple[int, ...]] = []
    for ivs in shapes:
        for base_oct in (36, 48, 60):
            base = base_oct + root
            notes = tuple(sorted(base + iv for iv in ivs))
            # Transpose down an octave if above max_midi
            while notes[-1] > max_midi and notes[0] - 12 >= 48:
                notes = tuple(p - 12 for p in notes)
            while notes[0] < min_midi and notes[-1] + 12 <= max_midi:
                notes = tuple(p + 12 for p in notes)
            # Drop top note if hand span > 11 or top breaches ceiling
            trimmed = tuple(p for p in notes if 48 <= p <= max_midi)
            if len(trimmed) >= 3 and (trimmed[-1] - trimmed[0]) <= 11:
                candidates.append(trimmed)

    if not candidates:
        return voice_lead_chord(
            parsed,
            center_midi=min(57, max_midi - 3),
            max_span=10,
            num_voices=3,
            prev_voicing=prev_voicing,
            min_midi=48,
            max_midi=max_midi,
        )

    def score(v: Tuple[int, ...]) -> float:
        center = sum(v) / len(v)
        dist = abs(center - target_center)
        if prev_voicing:
            # Reward smooth stepwise voice-leading across inner voices
            vl = sum(min(abs(p - pp) for pp in prev_voicing) for p in v) / len(v)
            dist += vl * 1.4
        # Slight preference for rich 4-note Bill Evans shapes
        if len(v) == 4:
            dist -= 0.8
        return dist

    return min(candidates, key=score)


def _build_quartal_voicing(
    parsed: ParsedChord,
    prev_voicing: Optional[Sequence[int]],
    min_midi: int = 48,
    max_midi: int = 67,
) -> Tuple[int, ...]:
    """Build a Bill Evans / modal jazz quartal ('So What') voicing: stacked P4s + M3 top."""
    root = parsed.root_pc
    q = parsed.quality
    # Anchor on root (minor/modal) or 3rd (major/dominant) for lush non-clashing quartals
    if "m" in q and "maj" not in q and q not in ("m7b5", "hdim7"):
        ivs = (0, 5, 10, 14)  # root - 11th - b7 - 9th (pure quartal modal color!)
    elif q in ("7", "9", "11", "13"):
        ivs = (4, 9, 14)  # 3 - 13 - 9 (stacked perfect 4ths!)
    elif q in ("dim", "dim7", "m7b5", "hdim7"):
        return _build_bill_evans_rootless_voicing(parsed, prev_voicing, min_midi=min_midi, max_midi=max_midi)
    else:
        ivs = (4, 9, 14)  # 3 - 6 - 9 (stacked perfect 4ths: Bill Evans maj6/9 quartal!)

    best: Optional[Tuple[int, ...]] = None
    best_dist = 1e9
    center_t = sum(prev_voicing) / len(prev_voicing) if prev_voicing else min(57.0, (min_midi + max_midi) * 0.5)
    for oct_base in (36, 48, 60):
        notes = tuple(oct_base + root + iv for iv in ivs)
        valid = tuple(p for p in notes if min_midi <= p <= max_midi)
        if len(valid) >= 3 and (valid[-1] - valid[0]) <= 11:
            d = abs((sum(valid) / len(valid)) - center_t)
            if d < best_dist:
                best_dist = d
                best = valid
    if best is not None:
        return best
    return _build_bill_evans_rootless_voicing(parsed, prev_voicing, min_midi=min_midi, max_midi=max_midi)


def _generate_lh_pattern(
    texture: str,
    chords: Sequence[ChordEvent],
    ts: TimeSignature,
    prev_voicing: Optional[Sequence[int]],
    rh_min_pitch: int,
    bar_index: int = 0,
    prev_chord_symbol: Optional[str] = None,
    rh_pcs: Optional[Sequence[int]] = None,
) -> Tuple[List[PianoEvent], Optional[Tuple[int, ...]]]:
    """Realize an idiomatic, playable left-hand piano accompaniment for one measure."""
    mq = ts.measure_quarters
    sorted_chords = sorted(chords, key=lambda c: c.offset) if chords else [ChordEvent(symbol="C", offset=0.0)]
    mel_pc_set = set(rh_pcs) if rh_pcs else set()

    def clashes_with_melody(pitch: int, chord_pcs: set[int]) -> bool:
        pc = pitch % 12
        if pc in chord_pcs:
            return False
        return any((pc - mpc) % 12 in (1, 11) for mpc in mel_pc_set)

    # Cap LH top pitch below RH melody while preserving at least C3..C4 (48..60) for non-muddy chords
    lh_ceiling = max(60, min(68, rh_min_pitch - 2))
    events: List[PianoEvent] = []
    last_voicing = prev_voicing

    for idx, c_ev in enumerate(sorted_chords):
        seg_start = max(0.0, c_ev.offset)
        seg_end = sorted_chords[idx + 1].offset if idx + 1 < len(sorted_chords) else mq
        seg_dur = round(seg_end - seg_start, 4)
        if seg_dur <= 0.125:
            continue

        parsed = parse_chord(c_ev.symbol)
        # Alternate root / 5th bass on consecutive bars holding the exact same root-position harmony
        same_as_prev = prev_chord_symbol == c_ev.symbol and parsed.bass_pc == parsed.root_pc
        if same_as_prev and (bar_index % 2 == 1):
            bass_pc_use = (parsed.root_pc + 7) % 12
        else:
            bass_pc_use = parsed.bass_pc
        bass = choose_bass_pitch(bass_pc_use, low=33, high=46)
        mid_voicing = voice_lead_chord(
            parsed,
            center_midi=min(56, lh_ceiling - 4),
            max_span=9,
            num_voices=3,
            prev_voicing=last_voicing,
            min_midi=48,  # Always >= C3 for warm, non-muddy piano chords!
            max_midi=lh_ceiling,
        )
        last_voicing = mid_voicing

        if texture == "waltz_3_4":
            # Graceful Chopin salon waltz (Op. 64 No. 2 / Op. 69 No. 1):
            # In 3/4 -> buoyant bass on beat 1, warm chord on beat 2, lighter lilting chord on beat 3
            if seg_dur >= 2.8:
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=1.0, velocity=68, voice=2))
                events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + 1.0, 4), duration=1.0, velocity=56, voice=2))
                events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + 2.0, 4), duration=round(seg_dur - 2.0, 4), velocity=48, voice=2))
            elif seg_dur >= 1.8:
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=1.0, velocity=68, voice=2))
                events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + 1.0, 4), duration=round(seg_dur - 1.0, 4), velocity=54, voice=2))
            else:
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=seg_dur, velocity=64, voice=2))

        elif texture == "waltz_lyrical_arp":
            # Flowing 3/4 Chopin waltz/nocturne arpeggio: bass -> 5th -> 8ve -> 10th -> 5th -> 8ve (6 eighths/bar)
            fifth = bass + ((parsed.root_pc + 7 - bass) % 12 or 7)
            octave = bass + 12
            third_iv = 3 if "m" in parsed.quality and "maj" not in parsed.quality else 4
            tenth = octave + third_iv
            if tenth > lh_ceiling:
                tenth = mid_voicing[-1]
            arp_seq = [bass, fifth, octave, tenth, mid_voicing[0], mid_voicing[-1]]
            n_notes = max(2, int(round(seg_dur * 2)))
            step = seg_dur / n_notes
            for i in range(n_notes):
                p = arp_seq[i % len(arp_seq)]
                vel = 66 if i == 0 else (56 + (i % 3) * 2)
                events.append(
                    PianoEvent(
                        pitches=(p,),
                        offset=round(seg_start + i * step, 4),
                        duration=step,
                        velocity=vel,
                        voice=2,
                        slur_start=(i == 0),
                        slur_stop=(i == n_notes - 1),
                    )
                )

        elif texture == "sustained_pad":
            # Fragile, transparent open-voiced pad for ethereal intros, epilogues, and piano outros
            if seg_dur >= 2.5:
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=1.0, velocity=52, voice=2, slur_start=True))
                events.append(
                    PianoEvent(
                        pitches=mid_voicing,
                        offset=round(seg_start + 1.0, 4),
                        duration=round(seg_dur - 1.0, 4),
                        velocity=46,
                        voice=2,
                        articulations=("arpeggiate",),
                        slur_stop=True,
                    )
                )
            else:
                events.append(
                    PianoEvent(
                        pitches=(bass, min(bass + 12, lh_ceiling)),
                        offset=seg_start,
                        duration=seg_dur,
                        velocity=50,
                        voice=2,
                    )
                )

        elif texture == "direct_bass_chords":
            # Faithful solo-piano reduction (intimate verses): clean bass anchor + warm sustained/pulsed inner pad
            if seg_dur >= 2.8:
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=1.0, velocity=64, voice=2))
                events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + 1.0, 4), duration=round(seg_dur - 1.0, 4), velocity=54, voice=2))
            elif seg_dur >= 1.5:
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=round(seg_dur * 0.5, 4), velocity=64, voice=2))
                events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + seg_dur * 0.5, 4), duration=round(seg_dur * 0.5, 4), velocity=54, voice=2))
            else:
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=seg_dur, velocity=62, voice=2))

        elif texture == "direct_broken_pop":
            # Faithful modern pop/ballad piano reduction: clean bass -> 5th -> 8ve -> 10th/chord tone broken eighths
            pop_bass = choose_bass_pitch(bass_pc_use, low=43, high=54) if (seg_start > 0 and seg_dur <= 1.6) else bass
            fifth = pop_bass + ((parsed.root_pc + 7 - pop_bass) % 12 or 7)
            if fifth > lh_ceiling:
                fifth = pop_bass + 7 if (pop_bass + 7) <= lh_ceiling else (mid_voicing[0] if mid_voicing else pop_bass)
            octave = min(lh_ceiling, pop_bass + 12)
            third_iv = 3 if ("m" in parsed.quality and "maj" not in parsed.quality) or "dim" in parsed.quality else 4
            tenth = octave + third_iv
            if tenth <= lh_ceiling and (tenth % 12) in set(parsed.pitch_classes):
                inner_top = tenth
            else:
                non_oct = [p for p in reversed(mid_voicing) if p != octave]
                inner_top = non_oct[0] if non_oct else (mid_voicing[-1] if mid_voicing else octave)
            inner_mid = mid_voicing[0] if mid_voicing else fifth
            n_notes = max(2, int(round(seg_dur * 2)))
            if n_notes == 2:
                pattern_seq = [pop_bass, fifth]
            elif n_notes == 3:
                pattern_seq = [pop_bass, fifth, inner_mid]
            elif n_notes == 4:
                pattern_seq = [pop_bass, fifth, octave, fifth]
            elif n_notes == 8:
                pattern_seq = [pop_bass, fifth, octave, inner_top, octave, inner_mid, octave, fifth]
            else:
                pattern_seq = [pop_bass, fifth, octave, inner_top, octave, fifth]
            step = seg_dur / n_notes
            for i in range(n_notes):
                events.append(
                    PianoEvent(
                        pitches=(pattern_seq[i % len(pattern_seq)],),
                        offset=round(seg_start + i * step, 4),
                        duration=step,
                        velocity=66 if i == 0 else (56 + (i % 2) * 3),
                        voice=2,
                    )
                )

        elif texture == "direct_chorus_drive":
            # Faithful full-band / orchestral chorus reduction: resonant root-octave/5th bass + steady mid chord pulse
            bass_anchor = (bass, bass + 12) if (bass + 12) <= lh_ceiling else (bass, bass + 7)
            beats_in_seg = max(2, int(round(seg_dur)))
            b_dur = seg_dur / beats_in_seg
            for b in range(beats_in_seg):
                off = round(seg_start + b * b_dur, 4)
                if b == 0:
                    events.append(PianoEvent(pitches=bass_anchor, offset=off, duration=b_dur, velocity=82, voice=2))
                elif beats_in_seg == 4 and b == 2:
                    events.append(PianoEvent(pitches=(bass,), offset=off, duration=b_dur, velocity=72, voice=2))
                else:
                    events.append(PianoEvent(pitches=mid_voicing, offset=off, duration=b_dur, velocity=66, voice=2))

        elif texture in ("jazz_waltz_comp", "jazz_rootless_comp", "jazz_quartal_comp"):
            # Authentic Bill Evans / Cool Jazz LH: Type A/B rootless voicings or quartal ('So What') voicings
            if texture == "jazz_quartal_comp":
                jazz_voicing = _build_quartal_voicing(parsed, prev_voicing=last_voicing, min_midi=48, max_midi=lh_ceiling)
            else:
                jazz_voicing = _build_bill_evans_rootless_voicing(parsed, prev_voicing=last_voicing, min_midi=48, max_midi=lh_ceiling)
            last_voicing = jazz_voicing
            if texture == "jazz_waltz_comp" and seg_dur >= 2.8:
                # Waltz for Debby rhythmic displacement: warm bass on 1 -> sustained rootless voicing on 2 -> gentle upbeat lift on 2.5/3
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=1.0, velocity=62, voice=2))
                events.append(PianoEvent(pitches=jazz_voicing, offset=round(seg_start + 1.0, 4), duration=1.5, velocity=56, voice=2))
                events.append(PianoEvent(pitches=jazz_voicing, offset=round(seg_start + 2.5, 4), duration=round(seg_dur - 2.5, 4), velocity=46, voice=2))
            elif texture == "jazz_quartal_comp" and seg_dur >= 2.5:
                # Spacious modal ballad / quartal pad with gentle arpeggiated roll
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=1.0, velocity=54, voice=2, slur_start=True))
                events.append(
                    PianoEvent(
                        pitches=jazz_voicing,
                        offset=round(seg_start + 1.0, 4),
                        duration=round(seg_dur - 1.0, 4),
                        velocity=50,
                        voice=2,
                        articulations=("arpeggiate",),
                        slur_stop=True,
                    )
                )
            elif seg_dur >= 2.5:
                # Syncopated Bill Evans rootless comping (dotted-quarter + upbeat anticipation)
                events.append(PianoEvent(pitches=jazz_voicing, offset=seg_start, duration=1.5, velocity=58, voice=2))
                events.append(PianoEvent(pitches=jazz_voicing, offset=round(seg_start + 1.5, 4), duration=round(seg_dur - 1.5, 4), velocity=48, voice=2))
            else:
                events.append(PianoEvent(pitches=jazz_voicing, offset=seg_start, duration=seg_dur, velocity=54, voice=2))

        elif texture == "hisaishi_quartal_wash":
            # Joe Hisaishi nostalgic Ghibli canvas (One Summer's Day / Ashitaka and San / Piano Stories):
            # Breathing, airy, asymmetric open-5th + 9th/11th/maj7 phrases (3-5 attacks/bar — NEVER a robotic 8th-note treadmill!)
            chord_pcs = set(parsed.pitch_classes)
            wash_bass = choose_bass_pitch(bass_pc_use, low=43, high=54) if (seg_start > 0 and seg_dur <= 1.6) else bass
            fifth_cand = wash_bass + ((parsed.root_pc + 7 - wash_bass) % 12 or 7)
            fifth = (
                fifth_cand
                if (fifth_cand <= lh_ceiling and fifth_cand % 12 in chord_pcs)
                else (mid_voicing[0] if mid_voicing else min(lh_ceiling, wash_bass + 7))
            )
            octave = min(lh_ceiling, wash_bass + 12)
            # Build lush Hisaishi upper color tone (prefer true 9th, 11th on minor, or maj7/3rd — keep rich extensions!)
            is_minor = ("m" in parsed.quality and "maj" not in parsed.quality) and "dim" not in parsed.quality
            is_dim = parsed.quality in ("dim", "dim7", "m7b5", "hdim7")
            ninth_cand = wash_bass + 14
            eleventh_cand = wash_bass + 17
            seventh_iv = 10 if (is_minor or "7" in parsed.quality or "9" in parsed.quality or "sus" in parsed.quality) else 11
            seventh_cand = wash_bass + seventh_iv

            color_top = mid_voicing[-1] if mid_voicing else octave
            if not is_dim and parsed.bass_pc == parsed.root_pc:
                if ninth_cand <= lh_ceiling:
                    color_top = ninth_cand
                elif is_minor and eleventh_cand <= lh_ceiling:
                    color_top = eleventh_cand
            color_second = (
                eleventh_cand
                if (is_minor and eleventh_cand <= lh_ceiling and abs(eleventh_cand - color_top) >= 2)
                else (seventh_cand if (not is_dim and 48 <= seventh_cand <= lh_ceiling and abs(seventh_cand - color_top) >= 2) else (mid_voicing[0] if mid_voicing else fifth))
            )
            bell_pair = tuple(sorted({p for p in (color_second, color_top) if 48 <= p <= lh_ceiling})) or (color_top,)
            if len(bell_pair) >= 2 and (bell_pair[-1] - bell_pair[0]) > 10:
                bell_pair = (bell_pair[-1],)

            if seg_dur >= 3.8:
                # Rotate 3 organic, breathing 4/4 Ghibli phrases so LH feels alive, poetic, and spacious
                mode_idx = bar_index % 3
                if mode_idx == 0:
                    # Open Bell Space (3 attacks): bass (q) -> 5th (q) -> rolled 9th/11th shimmer (half)
                    events.append(PianoEvent(pitches=(wash_bass,), offset=seg_start, duration=1.0, velocity=62, voice=2, slur_start=True))
                    events.append(PianoEvent(pitches=(fifth,), offset=round(seg_start + 1.0, 4), duration=1.0, velocity=54, voice=2))
                    events.append(PianoEvent(pitches=bell_pair, offset=round(seg_start + 2.0, 4), duration=round(seg_dur - 2.0, 4), velocity=50, voice=2, articulations=("arpeggiate",) if len(bell_pair) >= 2 else (), slur_stop=True))
                elif mode_idx == 1:
                    # Asymmetric Rising Wave (5 attacks): bass(0.5) -> 5th(0.5) -> 9th/color(1.5) -> inner echo(0.5) -> settle(1.0)
                    events.append(PianoEvent(pitches=(wash_bass,), offset=seg_start, duration=0.5, velocity=64, voice=2, slur_start=True))
                    events.append(PianoEvent(pitches=(fifth,), offset=round(seg_start + 0.5, 4), duration=0.5, velocity=56, voice=2))
                    events.append(PianoEvent(pitches=(color_top,), offset=round(seg_start + 1.0, 4), duration=1.5, velocity=54, voice=2))
                    events.append(PianoEvent(pitches=(color_second,), offset=round(seg_start + 2.5, 4), duration=0.5, velocity=48, voice=2))
                    events.append(PianoEvent(pitches=(fifth,), offset=round(seg_start + 3.0, 4), duration=round(seg_dur - 3.0, 4), velocity=46, voice=2, slur_stop=True))
                else:
                    # Syncopated Singing Tenor (4 attacks): dotted-q bass(1.5) -> 5th(0.5) -> warm color chord(1.0) -> gentle ring(1.0)
                    events.append(PianoEvent(pitches=(wash_bass,), offset=seg_start, duration=1.5, velocity=64, voice=2, slur_start=True))
                    events.append(PianoEvent(pitches=(fifth,), offset=round(seg_start + 1.5, 4), duration=0.5, velocity=54, voice=2))
                    events.append(PianoEvent(pitches=bell_pair, offset=round(seg_start + 2.0, 4), duration=1.0, velocity=52, voice=2))
                    events.append(PianoEvent(pitches=(octave,), offset=round(seg_start + 3.0, 4), duration=round(seg_dur - 3.0, 4), velocity=46, voice=2, slur_stop=True))
            elif seg_dur >= 2.8:
                # Breathing 3/4 Ghibli phrase: alternate open-space (1+2) and flowing-arch (0.5+0.5+1.0+1.0)
                if bar_index % 2 == 0:
                    events.append(PianoEvent(pitches=(wash_bass,), offset=seg_start, duration=1.0, velocity=62, voice=2, slur_start=True))
                    events.append(PianoEvent(pitches=bell_pair, offset=round(seg_start + 1.0, 4), duration=round(seg_dur - 1.0, 4), velocity=52, voice=2, articulations=("arpeggiate",) if len(bell_pair) >= 2 else (), slur_stop=True))
                else:
                    events.append(PianoEvent(pitches=(wash_bass,), offset=seg_start, duration=0.5, velocity=64, voice=2, slur_start=True))
                    events.append(PianoEvent(pitches=(fifth,), offset=round(seg_start + 0.5, 4), duration=0.5, velocity=56, voice=2))
                    events.append(PianoEvent(pitches=(color_top,), offset=round(seg_start + 1.0, 4), duration=1.0, velocity=54, voice=2))
                    events.append(PianoEvent(pitches=(color_second,), offset=round(seg_start + 2.0, 4), duration=round(seg_dur - 2.0, 4), velocity=48, voice=2, slur_stop=True))
            elif seg_dur >= 1.5:
                # Spacious half-bar harmonic move: root(0.5) -> 5th(0.5) -> lingering color tone
                events.append(PianoEvent(pitches=(wash_bass,), offset=seg_start, duration=0.5, velocity=62, voice=2, slur_start=True))
                events.append(PianoEvent(pitches=(fifth,), offset=round(seg_start + 0.5, 4), duration=0.5, velocity=54, voice=2))
                events.append(PianoEvent(pitches=(color_top,), offset=round(seg_start + 1.0, 4), duration=round(seg_dur - 1.0, 4), velocity=50, voice=2, slur_stop=True))
            else:
                events.append(PianoEvent(pitches=(wash_bass, fifth) if (fifth - wash_bass) <= 10 else (wash_bass,), offset=seg_start, duration=seg_dur, velocity=58, voice=2))

        elif texture == "hisaishi_ostinato":
            # Joe Hisaishi minimalist motoric ostinato (Summer / Spring):
            # crisp, hypnotic repeating 8th-note rhythmic cell with gentle buoyancy
            chord_pcs = set(parsed.pitch_classes)
            ost_bass = choose_bass_pitch(bass_pc_use, low=43, high=54) if (seg_start > 0 and seg_dur <= 1.6) else choose_bass_pitch(bass_pc_use, low=38, high=49)
            fifth_cand = ost_bass + ((parsed.root_pc + 7 - ost_bass) % 12 or 7)
            fifth = (
                fifth_cand
                if (fifth_cand <= lh_ceiling and fifth_cand % 12 in chord_pcs)
                else (mid_voicing[0] if mid_voicing else min(lh_ceiling, ost_bass + 7))
            )
            octave = min(lh_ceiling, ost_bass + 12)
            inner_a = mid_voicing[0] if mid_voicing else fifth
            inner_b = mid_voicing[-1] if mid_voicing else octave
            n_notes = max(2, int(round(seg_dur * 2)))
            if n_notes == 2:
                ost_seq = [ost_bass, fifth]
            elif n_notes == 3:
                ost_seq = [ost_bass, fifth, inner_a]
            elif n_notes == 4:
                ost_seq = [ost_bass, fifth, inner_a, fifth]
            elif n_notes == 6:
                ost_seq = [ost_bass, fifth, octave, fifth, inner_a, fifth]
            else:
                ost_seq = [ost_bass, fifth, inner_b, fifth, ost_bass, fifth, inner_a, fifth]
            step = seg_dur / n_notes
            for i in range(n_notes):
                vel = 68 if (i % 4 == 0) else (60 if (i % 2 == 0) else 52)
                events.append(
                    PianoEvent(
                        pitches=(ost_seq[i % len(ost_seq)],),
                        offset=round(seg_start + i * step, 4),
                        duration=step,
                        velocity=vel,
                        voice=2,
                    )
                )

        elif texture == "impressionist_pedal_mist":
            # Debussy atmospheric pedal point: deep resonant open-5th (root-pos) or octave (slash/dim) + floating non-clashing color cloud
            chord_pcs = set(parsed.pitch_classes)
            has_root_fifth = parsed.bass_pc == parsed.root_pc and ((parsed.root_pc + 7) % 12 in chord_pcs)
            pedal_anchor = (bass, bass + 7) if has_root_fifth else (bass, bass + 12)
            raw_cloud = _build_quartal_voicing(parsed, prev_voicing=last_voicing, min_midi=52, max_midi=lh_ceiling)
            # Filter any added color tone (e.g. 9th) that clashes by a minor 2nd/9th against the active melody
            safe_cloud = tuple(p for p in raw_cloud if not clashes_with_melody(p, chord_pcs))
            cloud = safe_cloud if len(safe_cloud) >= 2 else mid_voicing
            last_voicing = cloud
            if seg_dur >= 2.5:
                events.append(PianoEvent(pitches=pedal_anchor, offset=seg_start, duration=1.0, velocity=50, voice=2, slur_start=True))
                events.append(
                    PianoEvent(
                        pitches=cloud,
                        offset=round(seg_start + 1.0, 4),
                        duration=round(seg_dur - 1.0, 4),
                        velocity=44,
                        voice=2,
                        articulations=("arpeggiate",),
                        slur_stop=True,
                    )
                )
            else:
                events.append(PianoEvent(pitches=pedal_anchor, offset=seg_start, duration=seg_dur, velocity=48, voice=2))

        elif texture == "impressionist_shimmer":
            # Ravel / Debussy shimmering open-5th + 9th/7th crystalline harp figure (melody- and quality-safe)
            chord_pcs = set(parsed.pitch_classes)
            fifth_cand = bass + ((parsed.root_pc + 7 - bass) % 12 or 7)
            fifth = fifth_cand if fifth_cand % 12 in chord_pcs else (mid_voicing[0] if mid_voicing else bass + 7)
            octave = min(lh_ceiling, bass + 12)
            ninth_cand = min(lh_ceiling, bass + 14)
            is_dim = parsed.quality in ("dim", "dim7", "m7b5", "hdim7")
            use_ninth = (not is_dim) and (parsed.bass_pc == parsed.root_pc) and (not clashes_with_melody(ninth_cand, chord_pcs))
            color_top = ninth_cand if use_ninth else mid_voicing[-1]
            color_mid = mid_voicing[0] if mid_voicing else octave
            shimmer = [bass, fifth, octave, color_top, color_mid, fifth]
            n_notes = max(3, int(round(seg_dur * 2)))
            step = seg_dur / n_notes
            for i in range(n_notes):
                events.append(
                    PianoEvent(
                        pitches=(shimmer[i % len(shimmer)],),
                        offset=round(seg_start + i * step, 4),
                        duration=step,
                        velocity=50 + (i % 3) * 3,
                        voice=2,
                        slur_start=(i == 0),
                        slur_stop=(i == n_notes - 1),
                    )
                )

        elif texture == "rachmaninoff_surge":
            # Rachmaninoff wide 2-octave sonic canvas: cathedral bass octave -> 5th -> 8ve -> 10th -> upper chord tone -> arch return
            fifth = bass + ((parsed.root_pc + 7 - bass) % 12 or 7)
            octave = bass + 12
            third_iv = 3 if ("m" in parsed.quality and "maj" not in parsed.quality) or "dim" in parsed.quality else 4
            tenth = min(lh_ceiling, octave + third_iv)
            top_tone = min(lh_ceiling, max(tenth, mid_voicing[-1]))
            wave = [bass, fifth, octave, tenth, top_tone, octave]
            n_notes = max(4, int(round(seg_dur * 2)))
            step = seg_dur / n_notes
            for i in range(n_notes):
                pitches = (bass, bass + 12) if i == 0 else (wave[i % len(wave)],)
                events.append(
                    PianoEvent(
                        pitches=pitches,
                        offset=round(seg_start + i * step, 4),
                        duration=step,
                        velocity=88 if i == 0 else (68 + (i % 3) * 4),
                        voice=2,
                        articulations=("accent",) if i == 0 else (),
                        slur_start=(i == 0),
                        slur_stop=(i == n_notes - 1),
                    )
                )

        elif texture == "rachmaninoff_bells":
            # Russian Orthodox cathedral bells (Campanelli): tolling low bass octaves + resonant swelling mid chords
            bell_top = voice_lead_chord(
                parsed,
                center_midi=min(58, lh_ceiling - 2),
                max_span=10,
                num_voices=3,
                prev_voicing=last_voicing,
                min_midi=48,
                max_midi=lh_ceiling,
            )
            last_voicing = bell_top
            if seg_dur >= 2.8:
                events.append(PianoEvent(pitches=(bass, bass + 12), offset=seg_start, duration=1.0, velocity=98, voice=2, articulations=("accent", "tenuto")))
                events.append(PianoEvent(pitches=bell_top, offset=round(seg_start + 1.0, 4), duration=1.0, velocity=86, voice=2, articulations=("tenuto",)))
                events.append(PianoEvent(pitches=bell_top, offset=round(seg_start + 2.0, 4), duration=round(seg_dur - 2.0, 4), velocity=90, voice=2, articulations=("accent",)))
            else:
                half = seg_dur / 2.0
                events.append(PianoEvent(pitches=(bass, bass + 12), offset=seg_start, duration=half, velocity=98, voice=2, articulations=("accent", "tenuto")))
                events.append(PianoEvent(pitches=bell_top, offset=round(seg_start + half, 4), duration=seg_dur - half, velocity=88, voice=2, articulations=("tenuto",)))

        elif texture == "chopin_waltz_lh":
            # Signature Ballade No. 1 / Nocturne rocking pulse:
            # In 6/8 -> [bass, chord, chord | 5th-bass, chord, chord] in eighth notes (0.5 each)
            # In 6/4 -> [bass, chord, chord | 5th-bass, chord, chord] in quarter notes (1.0 each)
            # In 3/4 -> [bass, chord, chord]
            # In 4/4 -> [bass, chord, 5th-bass, chord]
            if ts.beats == 6 and ts.beat_type == 8:
                fifth_bass = choose_bass_pitch((parsed.root_pc + 7) % 12, low=36, high=48)
                if seg_dur >= 2.8:
                    pattern = [
                        ((bass,), 0.0, 0.5, 70),
                        (mid_voicing, 0.5, 0.5, 56),
                        (mid_voicing, 1.0, 0.5, 52),
                        ((fifth_bass,), 1.5, 0.5, 66),
                        (mid_voicing, 2.0, 0.5, 56),
                        (mid_voicing, 2.5, 0.5, 52),
                    ]
                    for pitches, off, dur, vel in pattern:
                        events.append(PianoEvent(pitches=pitches, offset=round(seg_start + off, 4), duration=dur, velocity=vel, voice=2))
                elif seg_dur >= 1.4:
                    pattern = [
                        ((bass,), 0.0, 0.5, 70),
                        (mid_voicing, 0.5, 0.5, 56),
                        (mid_voicing, 1.0, 0.5, 52),
                    ]
                    for pitches, off, dur, vel in pattern:
                        events.append(PianoEvent(pitches=pitches, offset=round(seg_start + off, 4), duration=dur, velocity=vel, voice=2))
                else:
                    half = seg_dur / 2.0
                    events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=half, velocity=70, voice=2))
                    events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + half, 4), duration=seg_dur - half, velocity=56, voice=2))
            elif ts.beats == 6 and ts.beat_type == 4 and seg_dur >= 5.5:
                fifth_bass = choose_bass_pitch((parsed.root_pc + 7) % 12, low=36, high=48)
                pattern = [
                    ((bass,), 0.0, 1.0, 70),
                    (mid_voicing, 1.0, 1.0, 56),
                    (mid_voicing, 2.0, 1.0, 52),
                    ((fifth_bass,), 3.0, 1.0, 66),
                    (mid_voicing, 4.0, 1.0, 56),
                    (mid_voicing, 5.0, 1.0, 52),
                ]
                for pitches, off, dur, vel in pattern:
                    events.append(PianoEvent(pitches=pitches, offset=seg_start + off, duration=dur, velocity=vel, voice=2))
            elif seg_dur >= 2.9:
                beats_in_seg = max(2, int(round(seg_dur)))
                b_dur = seg_dur / beats_in_seg
                for b in range(beats_in_seg):
                    off = round(seg_start + b * b_dur, 4)
                    if b == 0:
                        events.append(PianoEvent(pitches=(bass,), offset=off, duration=b_dur, velocity=70, voice=2))
                    elif beats_in_seg == 4 and b == 2:
                        alt_bass = choose_bass_pitch((parsed.root_pc + 7) % 12, low=36, high=48)
                        events.append(PianoEvent(pitches=(alt_bass,), offset=off, duration=b_dur, velocity=64, voice=2))
                    else:
                        events.append(PianoEvent(pitches=mid_voicing, offset=off, duration=b_dur, velocity=56, voice=2))
            else:
                half = seg_dur / 2.0
                events.append(PianoEvent(pitches=(bass,), offset=seg_start, duration=half, velocity=70, voice=2))
                events.append(PianoEvent(pitches=mid_voicing, offset=seg_start + half, duration=seg_dur - half, velocity=56, voice=2))

        elif texture == "nocturne_arpeggio":
            # Flowing liquid Chopin arpeggio: bass -> 5th -> 8ve -> 10th -> 8ve -> 5th (eighth notes)
            fifth = bass + ((parsed.root_pc + 7 - bass) % 12 or 7)
            octave = bass + 12
            third_iv = 3 if "m" in parsed.quality and "maj" not in parsed.quality else 4
            tenth = octave + third_iv
            if tenth > lh_ceiling:
                tenth -= 12
            arp_cycle = [bass, fifth, octave, tenth, octave, fifth]
            n_notes = max(2, int(round(seg_dur * 2)))  # eighth-note wave (6 per 6/8 bar, 3 per half bar)
            step = seg_dur / n_notes
            for i in range(n_notes):
                p = arp_cycle[i % len(arp_cycle)]
                vel = 68 if i == 0 else (58 + (i % 3) * 3)
                events.append(
                    PianoEvent(
                        pitches=(p,),
                        offset=round(seg_start + i * step, 4),
                        duration=step,
                        velocity=vel,
                        voice=2,
                        slur_start=(i == 0),
                        slur_stop=(i == n_notes - 1),
                    )
                )

        elif texture == "agitato_surge":
            # Surging dramatic Romantic wave: octave/root anchor -> rushing arch broken chord
            fifth = bass + 7
            octave = bass + 12
            if ts.beats == 6 and ts.beat_type == 8:
                # True Chopin 6-sixteenth arch contour per dotted-quarter beat:
                # climbs to peak on note 3 and descends back to 5th on note 5 so beat 4 needs no huge leap!
                third_iv = 3 if "m" in parsed.quality and "maj" not in parsed.quality else 4
                arch_top = min(lh_ceiling, octave + third_iv)
                arch6 = [bass, fifth, octave, arch_top, octave, fifth]
                n_notes = max(6, int(round(seg_dur * 4)))  # 6 sixteenths per dotted-quarter
                step = seg_dur / n_notes
                for i in range(n_notes):
                    p = arch6[i % 6]
                    is_strong = (i % 6) == 0
                    pitches = (bass, bass + 12) if is_strong else (p,)
                    vel = 86 if is_strong else 72 + (i % 3) * 4
                    events.append(
                        PianoEvent(
                            pitches=pitches,
                            offset=round(seg_start + i * step, 4),
                            duration=step,
                            velocity=vel,
                            voice=2,
                            articulations=("accent",) if is_strong else (),
                        )
                    )
            else:
                chord_tones = sorted(set([fifth, octave] + list(mid_voicing)))
                wave = [bass] + chord_tones + list(reversed(chord_tones[:-1]))
                n_notes = max(4, int(round(seg_dur * 2)))
                step = seg_dur / n_notes
                for i in range(n_notes):
                    p = wave[i % len(wave)]
                    pitches = (bass, bass + 12) if i == 0 else (p,)
                    vel = 86 if i == 0 else 72 + (i % 2) * 6
                    events.append(
                        PianoEvent(
                            pitches=pitches,
                            offset=round(seg_start + i * step, 4),
                            duration=step,
                            velocity=vel,
                            voice=2,
                            articulations=("accent",) if i == 0 else (),
                        )
                    )

        elif texture == "chordal_climax":
            # Heroic fortissimo Chopin texture: resonant bass octaves leaping to rich mid chords
            if ts.beats == 6 and ts.beat_type == 8:
                alt_bass = choose_bass_pitch((parsed.root_pc + 7) % 12, low=34, high=46)
                if seg_dur >= 2.8:
                    pattern = [
                        ((bass, bass + 12), 0.0, 0.5, 98, ("accent",)),
                        (mid_voicing, 0.5, 0.5, 86, ()),
                        (mid_voicing, 1.0, 0.5, 84, ()),
                        ((alt_bass, alt_bass + 12), 1.5, 0.5, 94, ("accent",)),
                        (mid_voicing, 2.0, 0.5, 86, ()),
                        (mid_voicing, 2.5, 0.5, 84, ()),
                    ]
                    for pitches, off, dur, vel, arts in pattern:
                        events.append(PianoEvent(pitches=pitches, offset=round(seg_start + off, 4), duration=dur, velocity=vel, voice=2, articulations=arts))
                elif seg_dur >= 1.4:
                    pattern = [
                        ((bass, bass + 12), 0.0, 0.5, 98, ("accent",)),
                        (mid_voicing, 0.5, 0.5, 86, ()),
                        (mid_voicing, 1.0, 0.5, 84, ()),
                    ]
                    for pitches, off, dur, vel, arts in pattern:
                        events.append(PianoEvent(pitches=pitches, offset=round(seg_start + off, 4), duration=dur, velocity=vel, voice=2, articulations=arts))
                else:
                    half = seg_dur / 2.0
                    events.append(PianoEvent(pitches=(bass, bass + 12), offset=seg_start, duration=half, velocity=96, voice=2, articulations=("accent",)))
                    events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + half, 4), duration=seg_dur - half, velocity=86, voice=2))
            elif ts.beats == 3 and ts.beat_type == 4 and seg_dur >= 2.8:
                # Heroic 3/4 Chopin Grand Valse climax: bass octave on 1, resonant chords on 2 & 3
                events.append(PianoEvent(pitches=(bass, bass + 12), offset=seg_start, duration=1.0, velocity=94, voice=2, articulations=("accent",)))
                events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + 1.0, 4), duration=1.0, velocity=82, voice=2))
                events.append(PianoEvent(pitches=mid_voicing, offset=round(seg_start + 2.0, 4), duration=round(seg_dur - 2.0, 4), velocity=74, voice=2))
            else:
                beats_in_seg = max(2, int(round(seg_dur)))
                b_dur = seg_dur / beats_in_seg
                for b in range(beats_in_seg):
                    off = round(seg_start + b * b_dur, 4)
                    if b % 2 == 0:
                        # Resonant octave on strong beats (never muddy!)
                        bass_oct = (bass, bass + 12) if b == 0 else (choose_bass_pitch((parsed.root_pc + 7) % 12, low=34, high=46), choose_bass_pitch((parsed.root_pc + 7) % 12, low=34, high=46) + 12)
                        events.append(PianoEvent(pitches=bass_oct, offset=off, duration=b_dur, velocity=96, voice=2, articulations=("accent",) if b == 0 else ()))
                    else:
                        events.append(PianoEvent(pitches=mid_voicing, offset=off, duration=b_dur, velocity=86, voice=2))

        else:
            # Clean resonant bass + mid chord default
            half = seg_dur / 2.0
            events.append(PianoEvent(pitches=(bass, bass + 12), offset=seg_start, duration=half, velocity=72, voice=2))
            events.append(PianoEvent(pitches=mid_voicing, offset=seg_start + half, duration=seg_dur - half, velocity=62, voice=2))

    return events, last_voicing


def _realize_rh_melody(
    melody: Sequence[MelodyNote],
    chords: Sequence[ChordEvent],
    rh_style: str,
    key: KeyInfo,
    octave_shift: int,
    time_scale: float,
    measure_q: float,
) -> List[PianoEvent]:
    """Realize the right-hand melody with Chopin-idiomatic voicing, octaves, sixths, or ornaments."""
    events: List[PianoEvent] = []
    if not melody:
        return events

    sorted_chords = sorted(chords, key=lambda c: c.offset) if chords else [ChordEvent(symbol="C", offset=0.0)]

    def active_chord(off: float) -> ParsedChord:
        chosen = sorted_chords[0]
        for c in sorted_chords:
            if c.offset <= off + 1e-4:
                chosen = c
        return parse_chord(chosen.symbol)

    for idx, n in enumerate(melody):
        if n.pitch is None:
            continue
        off = round(n.offset * time_scale, 4)
        dur = round(n.duration * time_scale, 4)
        if off >= measure_q - 1e-4:
            continue
        dur = min(dur, round(measure_q - off, 4))
        if dur <= 0.05:
            continue

        top_p = max(55, min(96, n.pitch + 12 * octave_shift))
        chord = active_chord(off)
        chord_pcs = set(chord.pitch_classes)
        is_compound_68 = abs(measure_q - 3.0) < 1e-3
        is_strong_beat = (
            (abs(off % 1.5) < 0.05 and dur >= 0.5)
            if is_compound_68
            else (abs(off % 1.0) < 0.05 and dur >= 0.75)
        )
        is_first = idx == 0
        is_last = idx == len(melody) - 1

        if rh_style == "octaves":
            # Heroic melody in octaves with optional interior chord tone on strong beats (span == 12)
            low_oct = top_p - 12
            pitches: List[int] = [low_oct, top_p]
            if is_strong_beat:
                # Add one interior chord tone comfortably between low_oct and top_p
                for candidate in range(top_p - 5, low_oct + 2, -1):
                    if candidate % 12 in chord_pcs and (top_p - candidate) >= 3 and (candidate - low_oct) >= 3:
                        pitches.append(candidate)
                        break
            events.append(
                PianoEvent(
                    pitches=tuple(sorted(pitches)),
                    offset=off,
                    duration=dur,
                    velocity=min(116, n.velocity + 16),
                    voice=1,
                    articulations=("accent",) if is_strong_beat else (),
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )

        elif rh_style == "chord_voicing":
            # Rich Romantic melody on top with 1-2 chord tones underneath (max span <= 9 semitones)
            pitches = [top_p]
            if is_strong_beat or dur >= 1.0:
                for candidate in range(top_p - 3, top_p - 10, -1):
                    if candidate % 12 in chord_pcs and all(abs(candidate - p) >= 3 for p in pitches):
                        pitches.append(candidate)
                        if len(pitches) == 3:
                            break
            events.append(
                PianoEvent(
                    pitches=tuple(sorted(pitches)),
                    offset=off,
                    duration=dur,
                    velocity=min(108, n.velocity + 8),
                    voice=1,
                    articulations=("arpeggiate",) if len(pitches) >= 3 and dur >= 1.5 else (),
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )

        elif rh_style == "sixth_harmony":
            # Chopin lyrical duet in warm 3rds / 6ths underneath melody:
            # always prioritize chord tones first so non-diatonic chords (e.g. Gbdim7, Eb7) never clash!
            pitches = [top_p]
            if dur >= 0.5:
                chosen: Optional[int] = None
                for iv in (8, 9, 3, 4):
                    cand = top_p - iv
                    if cand % 12 in chord_pcs:
                        chosen = cand
                        break
                if chosen is None:
                    for iv in (8, 9, 3, 4):
                        cand = top_p - iv
                        if cand % 12 in key.scale_pcs and all(abs(cand - cp) % 12 not in (1, 11) for cp in chord_pcs):
                            chosen = cand
                            break
                if chosen is not None:
                    pitches.append(chosen)
            events.append(
                PianoEvent(
                    pitches=tuple(sorted(pitches)),
                    offset=off,
                    duration=dur,
                    velocity=n.velocity,
                    voice=1,
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )

        elif rh_style == "bel_canto":
            # Expressive singing melody; add delicate Chopin-style sigh/turn on long expressive notes
            if dur >= 2.0 and is_strong_beat and idx > 0:
                # Subtle chromatic/diatonic upper neighbor sigh on last eighth of long note -> smooth link
                main_dur = round(dur - 0.5, 4)
                neighbor = top_p + (1 if (top_p + 1) % 12 in key.scale_pcs else 2)
                events.append(
                    PianoEvent(
                        pitches=(top_p,),
                        offset=off,
                        duration=main_dur,
                        velocity=n.velocity + 4,
                        voice=1,
                        articulations=("tenuto",),
                        slur_start=is_first,
                    )
                )
                events.append(
                    PianoEvent(
                        pitches=(neighbor,),
                        offset=round(off + main_dur, 4),
                        duration=0.5,
                        velocity=max(48, n.velocity - 10),
                        voice=1,
                        slur_stop=is_last,
                    )
                )
            else:
                events.append(
                    PianoEvent(
                        pitches=(top_p,),
                        offset=off,
                        duration=dur,
                        velocity=n.velocity + 2,
                        voice=1,
                        slur_start=is_first,
                        slur_stop=is_last,
                    )
                )
        elif rh_style in ("direct_melody", "solo_melody"):
            # Faithful unornamented melody: exact pitches, exact rhythms, zero added turns
            events.append(
                PianoEvent(
                    pitches=(top_p,),
                    offset=off,
                    duration=dur,
                    velocity=n.velocity,
                    voice=1,
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )

        elif rh_style == "direct_harmony_fill":
            # Faithful piano reduction chorus: exact melody on top + 1-2 clean chord tones underneath on strong/long notes
            # Keep inner fill >= Middle C (MIDI 60) so RH never dips into the LH accompaniment zone.
            pitches = [top_p]
            if is_strong_beat or dur >= 1.5:
                for cand in range(top_p - 3, max(59, top_p - 10), -1):
                    if cand >= 60 and cand % 12 in chord_pcs and all(abs(cand - p) >= 3 for p in pitches):
                        pitches.append(cand)
                        if len(pitches) == 3:
                            break
            events.append(
                PianoEvent(
                    pitches=tuple(sorted(pitches)),
                    offset=off,
                    duration=dur,
                    velocity=min(104, n.velocity + 4),
                    voice=1,
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )

        elif rh_style == "jazz_locked_hands":
            # Bill Evans / George Shearing block-chord locked hands (close 3-4 note jazz harmony + 9th/13th colors, span <= 12)
            pitches = [top_p]
            extra_pcs = {pc for pc in ((chord.root_pc + 2) % 12, (chord.root_pc + 9) % 12) if (pc - top_p) % 12 not in (1, 11)}
            color_pcs = set(chord_pcs) | extra_pcs
            if is_strong_beat or dur >= 0.75:
                for cand in range(top_p - 2, top_p - 11, -1):
                    if cand % 12 in color_pcs and all(abs(cand - p) >= 2 for p in pitches):
                        pitches.append(cand)
                        if len(pitches) == 3:
                            break
                if dur >= 1.5 and top_p - 12 >= 55 and all(abs((top_p - 12) - p) >= 2 for p in pitches):
                    pitches.append(top_p - 12)
            events.append(
                PianoEvent(
                    pitches=tuple(sorted(pitches)),
                    offset=off,
                    duration=dur,
                    velocity=min(100, n.velocity + 2),
                    voice=1,
                    articulations=("arpeggiate",) if len(pitches) >= 4 else (),
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )

        elif rh_style == "russian_climax_chords":
            # Rachmaninoff Maestoso symphonic 4-note octave-framed chords (span == 12, rolled on long climactic notes)
            low_oct = top_p - 12
            pitches = [low_oct, top_p]
            if is_strong_beat or dur >= 0.75:
                for cand in range(top_p - 3, low_oct + 2, -1):
                    if cand % 12 in chord_pcs and all(abs(cand - p) >= 3 for p in pitches):
                        pitches.append(cand)
                        if len(pitches) == 4:
                            break
            events.append(
                PianoEvent(
                    pitches=tuple(sorted(pitches)),
                    offset=off,
                    duration=dur,
                    velocity=min(118, n.velocity + 18),
                    voice=1,
                    articulations=("accent", "arpeggiate") if (len(pitches) >= 4 and dur >= 1.5) else (("accent",) if is_strong_beat else ()),
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )

        elif rh_style in ("jazz_melody_shells", "impressionist_planing", "russian_cantabile", "hisaishi_quartal_rh"):
            # Idiomatic multi-style RH voicings:
            # - jazz_melody_shells: 3rd/7th guide-tone shells + 9th/13th colors
            # - impressionist_planing: Debussy/Ravel parallel open 4ths/5ths & modal planing intervals
            # - russian_cantabile: Rachmaninoff warm inner-thumb singing 3rds/6ths/chord fill
            # - hisaishi_quartal_rh: Joe Hisaishi crystalline open 4th/5th/add9 bell support (>= C4)
            pitches = [top_p]
            if is_strong_beat or dur >= 1.0:
                if rh_style == "hisaishi_quartal_rh":
                    # Selective crystalline stacked-4th / open-5th / 9th / 11th bell support ONLY on longer
                    # melodic anchor notes (dur >= 1.0) so moving phrases stay airy and uncluttered!
                    if dur >= 1.0:
                        is_dim = chord.quality in ("dim", "dim7", "m7b5", "hdim7")
                        is_minor = ("m" in chord.quality and "maj" not in chord.quality) and not is_dim
                        ext_pcs = (
                            {(chord.root_pc + 2) % 12, (chord.root_pc + (5 if is_minor else 9)) % 12}
                            if not is_dim
                            else set()
                        )
                        bell_pcs = set(chord_pcs) | {pc for pc in ext_pcs if (pc - top_p) % 12 not in (1, 11)}
                        for iv in (5, 7, 10, 4, 3):
                            cand = top_p - iv
                            if cand >= 60 and cand % 12 in bell_pcs and all(abs(cand - p) >= 2 for p in pitches):
                                pitches.append(cand)
                                if len(pitches) == 3:
                                    break
                elif rh_style == "impressionist_planing":
                    # Parallel open 4ths/5ths + 7ths/9ths constrained to chord or non-clashing color tones
                    extra_pcs = {pc for pc in ((chord.root_pc + 2) % 12, (chord.root_pc + 9) % 12) if (pc - top_p) % 12 not in (1, 11)}
                    planing_pcs = set(chord_pcs) | extra_pcs
                    for iv in (5, 7, 10, 4, 3):
                        cand = top_p - iv
                        if cand % 12 in planing_pcs and all(abs(cand - p) >= 3 for p in pitches):
                            pitches.append(cand)
                            if len(pitches) == 3:
                                break
                elif rh_style == "jazz_melody_shells":
                    # Prefer guide tones (3rd, 7th) and lush 9th/13th extensions underneath melody
                    guide_pcs = {
                        (chord.root_pc + iv) % 12
                        for iv in chord.intervals
                        if iv in (3, 4, 9, 10, 11, 14)
                    } or set(chord_pcs)
                    for iv in (4, 3, 7, 9, 10):
                        cand = top_p - iv
                        if cand % 12 in guide_pcs and all(abs(cand - p) >= 2 for p in pitches):
                            pitches.append(cand)
                            if len(pitches) == 2:
                                break
                else:
                    # russian_cantabile: warm Rachmaninoff thumb inner harmony (rich 3rds/6ths/chord body)
                    for iv in (3, 4, 5, 8, 9):
                        cand = top_p - iv
                        if cand % 12 in chord_pcs and all(abs(cand - p) >= 3 for p in pitches):
                            pitches.append(cand)
                            if len(pitches) == 3:
                                break
            events.append(
                PianoEvent(
                    pitches=tuple(sorted(pitches)),
                    offset=off,
                    duration=dur,
                    velocity=min(108, n.velocity + (6 if rh_style == "russian_cantabile" else 0)),
                    voice=1,
                    articulations=("arpeggiate",) if (rh_style == "russian_cantabile" and len(pitches) >= 3 and dur >= 1.5) else (),
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )
        else:
            events.append(
                PianoEvent(
                    pitches=(top_p,),
                    offset=off,
                    duration=dur,
                    velocity=n.velocity,
                    voice=1,
                    slur_start=is_first,
                    slur_stop=is_last,
                )
            )

    return events


_DSL_TOKEN_RE = re.compile(r"^\s*(R|\[[^\]]+\]|[A-Ga-g][#b]?-?\d+)\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*$")


def _split_dsl_tokens(dsl: str) -> List[str]:
    """Split comma-separated DSL tokens while ignoring commas inside [...] chords."""
    tokens: List[str] = []
    buf: List[str] = []
    depth = 0
    for ch in dsl:
        if ch == "[":
            depth += 1
            buf.append(ch)
        elif ch == "]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            tok = "".join(buf).strip()
            if tok:
                tokens.append(tok)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        tokens.append(tail)
    return tokens


def parse_note_dsl(dsl: str, voice: int = 1, default_velocity: int = 80) -> List[PianoEvent]:
    """Parse compact sequential measure notation into PianoEvents.

    Supports chords separated by `+`, spaces, or commas inside brackets:
        "G4:1.5, Bb4:0.5, [D5+G5]:1.0, [D5,F#5,A5]:1.0, R:1.0"
    """
    events: List[PianoEvent] = []
    cursor = 0.0
    for tok in _split_dsl_tokens(dsl):
        m = _DSL_TOKEN_RE.match(tok)
        if not m:
            raise ValueError(f"Invalid note DSL token {tok!r}; expected e.g. 'G4:1.0', '[D4+G4]:2.0', or 'R:1.0'")
        pitch_spec, dur_str = m.groups()
        dur = float(dur_str)
        if pitch_spec.upper() == "R":
            pitches: Tuple[int, ...] = ()
        elif pitch_spec.startswith("["):
            inner = pitch_spec[1:-1].replace("+", " ").replace(",", " ")
            pitches = tuple(sorted(note_name_to_midi(p.strip()) for p in inner.split() if p.strip()))
        else:
            pitches = (note_name_to_midi(pitch_spec),)
        events.append(
            PianoEvent(
                pitches=pitches,
                offset=round(cursor, 4),
                duration=dur,
                velocity=default_velocity if pitches else 0,
                voice=voice,
            )
        )
        cursor += dur
    return events


def _parse_custom_hand(raw: Any, voice: int) -> List[PianoEvent]:
    """Accept either a compact DSL string or a list of dicts for custom measure hand events."""
    if isinstance(raw, str):
        return parse_note_dsl(raw, voice=voice)
    if isinstance(raw, list):
        out: List[PianoEvent] = []
        for item in raw:
            pitches_raw = item.get("pitches", [])
            pitches: List[int] = []
            for p in pitches_raw:
                pitches.append(note_name_to_midi(p) if isinstance(p, str) else int(p))
            out.append(
                PianoEvent(
                    pitches=tuple(sorted(pitches)),
                    offset=float(item["offset"]),
                    duration=float(item["duration"]),
                    velocity=int(item.get("velocity", 80)),
                    voice=int(item.get("voice", voice)),
                    articulations=tuple(item.get("articulations", ())),
                    slur_start=bool(item.get("slur_start", False)),
                    slur_stop=bool(item.get("slur_stop", False)),
                )
            )
        return out
    raise ValueError(f"Unsupported custom hand specification: {type(raw)}")


def realize_arrangement(
    lead: LeadSheet,
    spec: ArrangementSpec,
    arranger_name: str = "piano-arranger (Antigravity)",
) -> ArrangedScore:
    """Realize a complete ArrangedScore from a LeadSheet and an ArrangementSpec."""
    plan = spec.plan
    src_key = parse_key(lead.key)
    dst_key = parse_key(plan.target_key)
    semi_shift = _semitone_shift(src_key, dst_key)

    target_ts = plan.target_time_signature
    src_ts = lead.time_signature
    time_scale = target_ts.measure_quarters / max(0.5, src_ts.measure_quarters)

    # Index sections by lead measure number
    sec_by_measure: Dict[int, SectionPlan] = {}
    for sec in plan.sections:
        for m_num in range(sec.start_measure, sec.end_measure + 1):
            sec_by_measure[m_num] = sec

    measures: List[ArrangedMeasure] = []
    if plan.add_chopin_intro:
        measures.extend(_build_chopin_intro_measures(dst_key, target_ts, plan.base_tempo_bpm))

    bar_offset = len(measures)
    prev_voicing: Optional[Sequence[int]] = None
    prev_chord_symbol: Optional[str] = None
    seen_sections: set[str] = set()

    for idx, m_lead in enumerate(lead.measures, start=1):
        out_num = bar_offset + idx
        sec = sec_by_measure.get(idx) or (
            plan.sections[-1]
            if plan.sections
            else SectionPlan(name="Main", start_measure=1, end_measure=len(lead.measures), texture="chopin_waltz_lh", rh_style="bel_canto")
        )
        override = spec.measure_overrides.get(out_num) or {}

        texture = str(override.get("texture", sec.texture))
        rh_style = str(override.get("rh_style", sec.rh_style))
        pedal = str(override.get("pedal", sec.pedal))
        reharm = str(override.get("reharmonize", sec.reharmonize))
        oct_shift = int(override.get("octave_shift_rh", sec.octave_shift_rh))

        is_section_start = sec.name not in seen_sections
        if is_section_start:
            seen_sections.add(sec.name)

        dynamics = override.get("dynamics") or (sec.dynamics if is_section_start else None)
        expression = override.get("expression") or (sec.expression if is_section_start else None)
        rehearsal = override.get("rehearsal") or (sec.name if is_section_start else None)
        tempo_bpm = (
            float(override["tempo_bpm"])
            if "tempo_bpm" in override
            else (round(plan.base_tempo_bpm * sec.tempo_scale, 1) if is_section_start else None)
        )

        # Transpose and optionally reharmonize chords
        is_cadence_bar = idx == sec.end_measure or idx == len(lead.measures)
        bar_in_sec = idx - sec.start_measure
        if "chords" in override:
            chords = [
                ChordEvent(symbol=c["symbol"], offset=float(c.get("offset", 0.0)))
                if isinstance(c, dict)
                else ChordEvent(symbol=str(c), offset=0.0)
                for c in override["chords"]
            ]
        else:
            chords = []
            for c_ev in m_lead.chords:
                transposed = transpose_chord_symbol(c_ev.symbol, semi_shift, dst_key)
                reharm_sym = _reharmonize_chord(transposed, reharm, dst_key, is_cadence_bar, bar_in_sec)
                chords.append(ChordEvent(symbol=reharm_sym, offset=round(c_ev.offset * time_scale, 4)))
            if not chords:
                chords = [ChordEvent(symbol=format_chord_from_pc(dst_key.tonic_pc, "m" if dst_key.mode == "minor" else "", dst_key), offset=0.0)]

        # Transpose melody
        transposed_melody = [
            MelodyNote(
                pitch=(n.pitch + semi_shift) if n.pitch is not None else None,
                offset=n.offset,
                duration=n.duration,
                velocity=n.velocity,
                lyric=n.lyric,
            )
            for n in m_lead.melody
        ]

        # Realize RH
        if "right_hand" in override:
            rh_events = _parse_custom_hand(override["right_hand"], voice=1)
        else:
            rh_events = _realize_rh_melody(
                transposed_melody,
                chords=chords,
                rh_style=rh_style,
                key=dst_key,
                octave_shift=oct_shift,
                time_scale=time_scale,
                measure_q=target_ts.measure_quarters,
            )

        rh_pitches = [p for ev in rh_events for p in ev.pitches]
        rh_min = min(rh_pitches) if rh_pitches else 64
        rh_pcs = sorted({p % 12 for p in rh_pitches})

        # Realize LH
        if "left_hand" in override:
            lh_events = _parse_custom_hand(override["left_hand"], voice=2)
        else:
            lh_events, prev_voicing = _generate_lh_pattern(
                texture=texture,
                chords=chords,
                ts=target_ts,
                prev_voicing=prev_voicing,
                rh_min_pitch=rh_min,
                bar_index=idx - 1,
                prev_chord_symbol=prev_chord_symbol,
                rh_pcs=rh_pcs,
            )
        prev_chord_symbol = chords[-1].symbol if chords else prev_chord_symbol

        measures.append(
            ArrangedMeasure(
                number=out_num,
                time_signature=target_ts,
                key=dst_key.name,
                right_hand=rh_events,
                left_hand=lh_events,
                chord_symbols=chords,
                tempo_bpm=tempo_bpm,
                dynamics=dynamics,
                expression=expression,
                rehearsal=rehearsal,
                pedal=pedal,
                texture=texture,
                section=sec.name,
            )
        )

    if plan.add_coda:
        measures.extend(_build_chopin_coda_measures(len(measures) + 1, dst_key, target_ts, plan.base_tempo_bpm))

    return ArrangedScore(
        title=plan.title,
        arranger=arranger_name,
        style_id=plan.style_id,
        key=dst_key.name,
        time_signature=target_ts,
        tempo_bpm=plan.base_tempo_bpm,
        measures=measures,
        composer=lead.composer,
        plan=plan,
    )
