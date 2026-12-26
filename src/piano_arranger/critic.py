"""Deterministic Playability & Music Theory Critic for solo piano arrangements."""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional, Sequence

from .models import ArrangedMeasure, ArrangedScore, CritiqueIssue, CritiqueReport, PianoEvent
from .theory import hand_span_semitones, parse_chord


def _check_hand_events(
    measure: ArrangedMeasure,
    events: Sequence[PianoEvent],
    hand: str,
    tempo_bpm: float,
    max_span: int,
    issues: List[CritiqueIssue],
) -> Dict[str, int]:
    mq = measure.time_signature.measure_quarters
    by_voice: Dict[int, List[PianoEvent]] = defaultdict(list)
    for ev in events:
        by_voice[ev.voice].append(ev)

    max_obs_span = 0
    note_count = 0

    for voice_id, v_events in by_voice.items():
        ordered = sorted(v_events, key=lambda e: e.offset)
        prev_center: Optional[float] = None
        prev_offset: Optional[float] = None

        for idx, ev in enumerate(ordered):
            if ev.offset < -1e-3 or ev.offset + ev.duration > mq + 1e-2:
                issues.append(
                    CritiqueIssue(
                        severity="error",
                        code="MEASURE_OVERFLOW",
                        measure=measure.number,
                        hand=hand,
                        message=(
                            f"Voice {voice_id} event at offset {ev.offset:.2f} (dur {ev.duration:.2f}) "
                            f"exceeds measure length {mq:.2f} quarters."
                        ),
                        suggestion="Trim or split the event so all notes fit within the measure.",
                    )
                )

            if idx + 1 < len(ordered):
                nxt = ordered[idx + 1]
                if ev.offset + ev.duration > nxt.offset + 1e-2:
                    issues.append(
                        CritiqueIssue(
                            severity="error",
                            code="VOICE_OVERLAP",
                            measure=measure.number,
                            hand=hand,
                            message=(
                                f"Voice {voice_id} notes overlap between offset {ev.offset:.2f} "
                                f"and {nxt.offset:.2f}."
                            ),
                            suggestion="Shorten the earlier note or move the overlapping line into a second voice.",
                        )
                    )

            if ev.is_rest:
                continue

            pitches = sorted(ev.pitches)
            note_count += len(pitches)
            for p in pitches:
                if p < 21 or p > 108:
                    issues.append(
                        CritiqueIssue(
                            severity="error",
                            code="OUT_OF_PIANO_RANGE",
                            measure=measure.number,
                            hand=hand,
                            message=f"Pitch MIDI {p} is outside 88-key piano range (21..108).",
                            suggestion="Transpose pitch inside A0..C8.",
                        )
                    )

            if len(pitches) > 5:
                issues.append(
                    CritiqueIssue(
                        severity="error",
                        code="TOO_MANY_NOTES_IN_HAND",
                        measure=measure.number,
                        hand=hand,
                        message=f"{len(pitches)} simultaneous notes in {hand} at offset {ev.offset:.2f}.",
                        suggestion="Limit each hand to at most 4-5 simultaneous notes.",
                    )
                )

            span = hand_span_semitones(pitches)
            max_obs_span = max(max_obs_span, span)
            is_rolled = "arpeggiate" in ev.articulations
            if span > max_span and not is_rolled:
                sev = "error" if span > 15 else "warning"
                issues.append(
                    CritiqueIssue(
                        severity=sev,
                        code="HAND_SPAN_UNPLAYABLE" if sev == "error" else "HAND_SPAN_WIDE",
                        measure=measure.number,
                        hand=hand,
                        message=(
                            f"{hand} simultaneous span is {span} semitones at offset {ev.offset:.2f} "
                            f"(limit {max_span} without roll)."
                        ),
                        suggestion="Invert the chord, drop an inner doubling, or mark it 'arpeggiate'.",
                    )
                )

            # Muddy low register check (close intervals <= 5 semitones below C3 / MIDI 48)
            if len(pitches) >= 2 and pitches[0] < 48 and pitches[1] < 48 and (pitches[1] - pitches[0]) <= 5:
                issues.append(
                    CritiqueIssue(
                        severity="warning",
                        code="MUDDY_LOW_CHORD",
                        measure=measure.number,
                        hand=hand,
                        message=(
                            f"Close low-register interval ({pitches[0]}, {pitches[1]}) below C3 in {hand} "
                            "will sound muddy on acoustic piano."
                        ),
                        suggestion="Use open octaves or 5ths below C3 and move chord thirds above C3.",
                    )
                )

            # Fast leap check
            center = (pitches[0] + pitches[-1]) / 2.0
            if prev_center is not None and prev_offset is not None:
                leap = abs(center - prev_center)
                delta_q = max(0.05, ev.offset - prev_offset)
                delta_sec = delta_q * (60.0 / max(30.0, tempo_bpm))
                if leap > 19 and delta_sec < 0.25:
                    issues.append(
                        CritiqueIssue(
                            severity="warning",
                            code="FAST_LEAP",
                            measure=measure.number,
                            hand=hand,
                            message=(
                                f"Fast {leap:.0f}-semitone leap in {hand} over {delta_sec:.2f}s "
                                f"at offset {ev.offset:.2f}."
                            ),
                            suggestion="Bring the chord inversion closer or convert to a broken arpeggio bridge.",
                        )
                    )
            prev_center = center
            prev_offset = ev.offset

    return {"max_span": max_obs_span, "notes": note_count}


def critique_score(
    score: ArrangedScore,
    max_hand_span: int = 12,
    expected_duration_sec: Optional[float] = None,
) -> CritiqueReport:
    """Run deterministic playability, engraving, pacing/duration, and musical-arc checks."""
    issues: List[CritiqueIssue] = []
    cur_tempo = score.tempo_bpm

    # Style-aware tolerance: coloristic styles (Joe Hisaishi, Bill Evans/Cool Jazz, Debussy/Ravel)
    # intentionally employ lush extensions (maj7, add9, m9, m11, #11, 13, quartals) and middle-register
    # hand interlocking. Never sand down authentic harmonic color into vanilla triads!
    style_lc = (score.style_id or "").lower()
    is_coloristic = any(
        tok in style_lc
        for tok in ("hisaishi", "evans", "jazz", "impressionis", "debussy", "ravel")
    )

    max_rh_span = 0
    max_lh_span = 0
    total_notes = 0
    total_duration_sec = 0.0
    textures = set()
    dynamics_seen: List[str] = []
    consec_dense_lh_bars = 0
    max_consec_dense_lh_bars = 0

    for m in score.measures:
        if m.tempo_bpm is not None:
            cur_tempo = m.tempo_bpm
        total_duration_sec += m.time_signature.measure_quarters * (60.0 / max(30.0, cur_tempo))
        if m.texture:
            textures.add(m.texture)
        if m.dynamics:
            dynamics_seen.append(m.dynamics)

        # Track sustained non-stop dense 8th-note LH treadmill (anti-monotony musicality feedback)
        lh_sounding = [ev for ev in m.left_hand if not ev.is_rest]
        mq_bar = m.time_signature.measure_quarters
        if len(lh_sounding) >= int(round(mq_bar * 2)) and all(ev.duration <= 0.55 for ev in lh_sounding):
            consec_dense_lh_bars += 1
            max_consec_dense_lh_bars = max(max_consec_dense_lh_bars, consec_dense_lh_bars)
        else:
            consec_dense_lh_bars = 0

        rh_stats = _check_hand_events(m, m.right_hand, "RH", cur_tempo, max_hand_span, issues)
        lh_stats = _check_hand_events(m, m.left_hand, "LH", cur_tempo, max_hand_span, issues)
        max_rh_span = max(max_rh_span, rh_stats["max_span"])
        max_lh_span = max(max_lh_span, lh_stats["max_span"])
        total_notes += rh_stats["notes"] + lh_stats["notes"]

        # Hand crossing / collision check on simultaneous onsets (allow subtle middle-register interlocking in coloristic styles)
        crossing_margin = 5 if is_coloristic else 2
        for rh_ev in m.right_hand:
            if rh_ev.is_rest:
                continue
            rh_low = min(rh_ev.pitches)
            for lh_ev in m.left_hand:
                if lh_ev.is_rest:
                    continue
                # Check time overlap
                if lh_ev.offset < rh_ev.offset + rh_ev.duration - 1e-3 and rh_ev.offset < lh_ev.offset + lh_ev.duration - 1e-3:
                    lh_high = max(lh_ev.pitches)
                    if rh_low < lh_high - crossing_margin:
                        issues.append(
                            CritiqueIssue(
                                severity="info" if is_coloristic else "warning",
                                code="HAND_CROSSING",
                                measure=m.number,
                                hand="BOTH",
                                message=(
                                    f"RH pitch {rh_low} crosses below LH pitch {lh_high} "
                                    f"around offset {rh_ev.offset:.2f}."
                                ),
                                suggestion="Lower LH chord voicing an inversion or raise RH melody an octave.",
                            )
                        )
                        break

        # Style-aware harmonic clash check:
        # In classical/direct styles, flag simultaneous non-chord minor-2nd/9th rubs.
        # In coloristic styles (Hisaishi, Jazz, Impressionism), celebrate upper extensions
        # (9th, 11th, #11, 13th, maj7, quartals) and only flag unintended same-octave crunches (abs==1)
        # outside both chord tones and idiomatic color extensions!
        chord_pcs: set[int] = set()
        color_ext_pcs: set[int] = set()
        for c in m.chord_symbols:
            try:
                pc_obj = parse_chord(c.symbol)
                chord_pcs.update(pc_obj.pitch_classes)
                for ext_iv in (2, 5, 6, 9, 11):
                    color_ext_pcs.add((pc_obj.root_pc + ext_iv) % 12)
            except ValueError:
                pass
        if chord_pcs:
            clash_reported = False
            for rh_ev in m.right_hand:
                if rh_ev.is_rest or clash_reported:
                    break
                for lh_ev in m.left_hand:
                    if lh_ev.is_rest:
                        continue
                    if abs(rh_ev.offset - lh_ev.offset) <= 0.05:
                        for rp in rh_ev.pitches:
                            for lp in lh_ev.pitches:
                                diff = abs(rp - lp)
                                interval = diff % 12
                                if is_coloristic:
                                    # Only flag unintentional tight same-octave semitone crunch (diff == 1)
                                    # where at least one pitch isn't even a chord or color-extension tone
                                    allowed = chord_pcs | color_ext_pcs
                                    is_clash = (diff == 1) and (rp % 12 not in allowed or lp % 12 not in allowed)
                                else:
                                    is_clash = (interval == 1) and (rp % 12 not in chord_pcs or lp % 12 not in chord_pcs)
                                if is_clash:
                                    issues.append(
                                        CritiqueIssue(
                                            severity="warning",
                                            code="HARMONIC_CLASH",
                                            measure=m.number,
                                            hand="BOTH",
                                            message=(
                                                f"Simultaneous minor-2nd clash (MIDI {lp} vs {rp}) "
                                                f"outside chord tones at offset {rh_ev.offset:.2f}."
                                            ),
                                            suggestion="Adjust inner accompaniment voicing to avoid clashing with the melody.",
                                        )
                                    )
                                    clash_reported = True
                                    break
                            if clash_reported:
                                break

    if max_consec_dense_lh_bars >= 12:
        issues.append(
            CritiqueIssue(
                severity="info",
                code="LH_MOTOR_MONOTONY",
                measure=0,
                hand="LH",
                message=(
                    f"{max_consec_dense_lh_bars} consecutive measures use continuous dense 8th-note LH patterns "
                    "without breathing space."
                ),
                suggestion=(
                    "Vary LH rhythm across phrases: leave open sustained fifths/pads when the melody moves, "
                    "and answer with delicate inner counter-melodies when the melody holds long notes."
                ),
            )
        )

    if len(score.measures) >= 8 and len(set(dynamics_seen)) <= 1:
        issues.append(
            CritiqueIssue(
                severity="info",
                code="FLAT_DYNAMICS",
                measure=0,
                hand="BOTH",
                message="Arrangement has minimal dynamic contrast across 8+ measures.",
                suggestion="Add dynamic contrast (e.g., p -> mp -> mf -> ff) across sections.",
            )
        )

    if expected_duration_sec is not None and expected_duration_sec > 10.0:
        ratio = total_duration_sec / expected_duration_sec
        if ratio < 0.70 or ratio > 1.35:
            issues.append(
                CritiqueIssue(
                    severity="warning",
                    code="PACING_DURATION_MISMATCH",
                    measure=0,
                    hand="BOTH",
                    message=(
                        f"Estimated score duration ({total_duration_sec:.1f}s) differs strongly from "
                        f"source duration ({expected_duration_sec:.1f}s, ratio {ratio:.2f}x)."
                    ),
                    suggestion=(
                        "Verify the true meter (e.g. 3/4 waltz vs 6/8), harmonic rhythm (bars per chord), "
                        "and full song form so sections are neither compressed nor truncated."
                    ),
                )
            )

    mins = int(total_duration_sec // 60)
    secs = int(round(total_duration_sec % 60))
    if secs == 60:
        mins += 1
        secs = 0
    mmss = f"{mins}:{secs:02d}"

    errors = sum(1 for i in issues if i.severity == "error")
    warnings = sum(1 for i in issues if i.severity == "warning")
    infos = sum(1 for i in issues if i.severity == "info")

    quality = max(0.0, round(100.0 - errors * 25.0 - warnings * 5.0 - infos * 1.5, 1))
    passed = errors == 0
    summary = (
        f"{'PASS' if passed else 'FAIL'} (score {quality}/100): "
        f"{errors} error(s), {warnings} warning(s), {infos} info across "
        f"{len(score.measures)} measures (~{mmss})."
    )

    return CritiqueReport(
        passed=passed,
        score=quality,
        summary=summary,
        issues=issues,
        stats={
            "measures": len(score.measures),
            "total_notes": total_notes,
            "estimated_duration_sec": round(total_duration_sec, 1),
            "estimated_duration_mmss": mmss,
            "max_rh_span_semitones": max_rh_span,
            "max_lh_span_semitones": max_lh_span,
            "distinct_textures": sorted(textures),
            "dynamics_arc": dynamics_seen,
        },
    )
