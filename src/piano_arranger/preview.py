"""Stage-4 Lead Sheet Verification Checkpoint: transparent bare melody + block-chord preview.

Renders a clean, unornamented two-staff preview score from any `LeadSheet`:
- Right hand: exact quantized melody (monophonic, zero added ornaments or harmonies)
- Left hand: soft, voice-led block chords at each chord change (stays clear of melody)
- Chord symbols and section rehearsal marks displayed clearly above the staff

Listening to `leadsheet_preview.mp3` and skimming `leadsheet_preview.pdf` lets you
verify tempo, chords, and melody rhythms in seconds *before* applying Chopin or
other composer stylization.
"""

from __future__ import annotations

from typing import List, Optional, Sequence

from .models import ArrangedMeasure, ArrangedScore, LeadSheet, PianoEvent
from .theory import choose_bass_pitch, parse_chord, voice_lead_chord


def _fill_rests(events: List[PianoEvent], measure_q: float) -> List[PianoEvent]:
    """Ensure a single-voice event list spans [0, measure_q] cleanly with no gaps or overlaps."""
    ordered = sorted(events, key=lambda e: e.offset)
    out: List[PianoEvent] = []
    cursor = 0.0

    for ev in ordered:
        start = max(cursor, ev.offset)
        if start >= measure_q - 1e-4:
            break
        if start - cursor > 1e-3:
            out.append(PianoEvent(pitches=(), offset=round(cursor, 4), duration=round(start - cursor, 4), velocity=0))
            cursor = start
        dur = min(ev.duration, measure_q - cursor)
        if dur > 1e-3:
            out.append(
                PianoEvent(
                    pitches=ev.pitches,
                    offset=round(cursor, 4),
                    duration=round(dur, 4),
                    velocity=ev.velocity,
                    voice=ev.voice,
                    articulations=ev.articulations,
                    slur_start=ev.slur_start,
                    slur_stop=ev.slur_stop,
                )
            )
            cursor = round(cursor + dur, 4)

    if measure_q - cursor > 1e-3:
        out.append(PianoEvent(pitches=(), offset=round(cursor, 4), duration=round(measure_q - cursor, 4), velocity=0))
    return out


def build_leadsheet_preview_score(lead: LeadSheet) -> ArrangedScore:
    """Create a plain, transparent Lead Sheet preview ArrangedScore (melody + quiet block chords)."""
    measures: List[ArrangedMeasure] = []
    prev_voicing: Optional[Sequence[int]] = None
    prev_section: Optional[str] = None
    last_symbol = "C"

    for m in lead.measures:
        ts = m.time_signature or lead.time_signature
        mq = ts.measure_quarters
        m_key = m.key or lead.key

        # 1. Exact melody on RH (zero stylization)
        rh_raw: List[PianoEvent] = []
        mel_pitches: List[int] = []
        for n in m.melody:
            if n.pitch is None:
                continue
            mel_pitches.append(n.pitch)
            rh_raw.append(
                PianoEvent(
                    pitches=(n.pitch,),
                    offset=round(n.offset, 4),
                    duration=round(n.duration, 4),
                    velocity=max(76, min(104, n.velocity)),
                )
            )
        rh_events = _fill_rests(rh_raw, mq)

        # Keep LH block chords comfortably underneath the melody so nothing collides
        mel_floor = min(mel_pitches) if mel_pitches else 64
        lh_ceiling = max(55, min(64, mel_floor - 3))
        lh_center = max(48, min(55, lh_ceiling - 5))

        # 2. Clean quiet block chords on LH at each chord symbol offset
        chords = sorted(m.chords, key=lambda c: c.offset)
        lh_raw: List[PianoEvent] = []
        if chords:
            last_symbol = chords[-1].symbol
            for idx, ch in enumerate(chords):
                next_off = chords[idx + 1].offset if idx + 1 < len(chords) else mq
                dur = round(max(0.25, next_off - ch.offset), 4)
                parsed = parse_chord(ch.symbol)
                voicing = voice_lead_chord(
                    parsed,
                    center_midi=lh_center,
                    max_span=10,
                    num_voices=3,
                    prev_voicing=prev_voicing,
                    min_midi=45,
                    max_midi=lh_ceiling,
                )
                prev_voicing = voicing
                bass = choose_bass_pitch(parsed.bass_pc, low=36, high=47)
                # Include bass only if total LH span stays playable (<= 12 semitones); otherwise keep close triad
                if voicing and max(voicing) - bass <= 12:
                    pitches = tuple(sorted(set([bass, *voicing])))
                else:
                    pitches = tuple(sorted(set(voicing))) if voicing else (bass,)
                lh_raw.append(
                    PianoEvent(
                        pitches=pitches,
                        offset=round(ch.offset, 4),
                        duration=dur,
                        velocity=54,
                    )
                )
        else:
            parsed = parse_chord(last_symbol)
            voicing = voice_lead_chord(
                parsed,
                center_midi=lh_center,
                max_span=10,
                num_voices=3,
                prev_voicing=prev_voicing,
                min_midi=45,
                max_midi=lh_ceiling,
            )
            prev_voicing = voicing
            lh_raw.append(
                PianoEvent(
                    pitches=tuple(sorted(set(voicing))),
                    offset=0.0,
                    duration=mq,
                    velocity=50,
                )
            )
        lh_events = _fill_rests(lh_raw, mq)

        rehearsal = None
        if m.section and m.section != prev_section:
            rehearsal = m.section
            prev_section = m.section

        measures.append(
            ArrangedMeasure(
                number=m.number,
                time_signature=ts,
                key=m_key,
                right_hand=rh_events,
                left_hand=lh_events,
                chord_symbols=list(m.chords),
                tempo_bpm=m.tempo_bpm if m.tempo_bpm is not None else (lead.tempo_bpm if m.number == 1 else None),
                dynamics="mf" if m.number == 1 else None,
                rehearsal=rehearsal,
                pedal="none",
                texture="leadsheet_preview",
                section=m.section,
            )
        )

    return ArrangedScore(
        title=f"{lead.title} — Lead Sheet Preview",
        arranger="Lead Sheet Verification Checkpoint",
        style_id="leadsheet-preview",
        key=lead.key,
        time_signature=lead.time_signature,
        tempo_bpm=lead.tempo_bpm,
        measures=measures,
        composer=lead.composer,
    )
