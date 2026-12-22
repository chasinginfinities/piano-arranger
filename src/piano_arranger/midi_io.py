"""Pure-Python Standard MIDI File (SMF Type 0/1) reader and expressive piano writer."""

from __future__ import annotations

import struct
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict, List, Optional, Sequence, Tuple

from .models import (
    ArrangedScore,
    ChordEvent,
    LeadSheet,
    MeasureLead,
    MelodyNote,
    TimeSignature,
)
from .theory import (
    FIFTHS_TO_MAJOR_KEY,
    FIFTHS_TO_MINOR_KEY,
    estimate_key_from_pitches,
    infer_chord_from_pitches,
    parse_key,
)

DYNAMICS_VELOCITY: Dict[str, int] = {
    "ppp": 32,
    "pp": 44,
    "p": 56,
    "mp": 68,
    "mf": 80,
    "f": 94,
    "ff": 108,
    "fff": 118,
}


def _read_vlq(data: bytes, pos: int) -> Tuple[int, int]:
    val = 0
    while True:
        if pos >= len(data):
            raise ValueError("Unexpected EOF reading MIDI variable-length quantity")
        b = data[pos]
        pos += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            return val, pos


def _encode_vlq(val: int) -> bytes:
    if val < 0:
        val = 0
    out = [val & 0x7F]
    val >>= 7
    while val > 0:
        out.append((val & 0x7F) | 0x80)
        val >>= 7
    out.reverse()
    return bytes(out)


def _quantize(value: float, grid: float = 0.25) -> float:
    return round(value / grid) * grid


def load_midi_leadsheet(
    path: str | Path,
    quantize_grid: float = 0.25,
    title: Optional[str] = None,
) -> LeadSheet:
    """Parse a Type 0/1 MIDI file into a quantized symbolic LeadSheet.

    - Ignores GM percussion channel 10 (0-indexed channel 9)
    - Extracts tempo, time signature, and key signature (or estimates key if absent)
    - Extracts top-voice skyline melody and infers measure/half-measure chord symbols
    """
    file_path = Path(path)
    raw = file_path.read_bytes()
    if len(raw) < 14 or raw[:4] != b"MThd":
        raise ValueError(f"Not a valid MIDI file: {file_path}")

    header_len = struct.unpack(">I", raw[4:8])[0]
    _fmt, num_tracks, division = struct.unpack(">HHH", raw[8:14])
    if division & 0x8000:
        raise ValueError("SMPTE timecode MIDI files are not supported")
    ppq = max(1, division)

    pos = 8 + header_len

    # Raw note list: (start_q, dur_q, pitch, velocity, track_idx, channel)
    notes: List[Tuple[float, float, int, int, int, int]] = []
    tempo_bpm: float = 100.0
    found_tempo = False
    time_sig = TimeSignature(4, 4)
    found_ts = False
    key_str: Optional[str] = None
    track_names: List[str] = []

    for track_idx in range(num_tracks):
        if pos + 8 > len(raw) or raw[pos : pos + 4] != b"MTrk":
            break
        trk_len = struct.unpack(">I", raw[pos + 4 : pos + 8])[0]
        trk_end = min(len(raw), pos + 8 + trk_len)
        pos += 8

        abs_ticks = 0
        running_status = 0
        active: Dict[Tuple[int, int], Deque[Tuple[int, int]]] = defaultdict(deque)

        while pos < trk_end:
            delta, pos = _read_vlq(raw, pos)
            abs_ticks += delta
            if pos >= trk_end:
                break

            status = raw[pos]
            if status < 0x80:
                if running_status == 0:
                    break
                status = running_status
            else:
                pos += 1
                if status < 0xF0:
                    running_status = status

            if status == 0xFF:
                if pos >= trk_end:
                    break
                meta_type = raw[pos]
                pos += 1
                length, pos = _read_vlq(raw, pos)
                meta_data = raw[pos : pos + length]
                pos += length

                if meta_type == 0x51 and len(meta_data) == 3 and not found_tempo:
                    us_per_q = (meta_data[0] << 16) | (meta_data[1] << 8) | meta_data[2]
                    if us_per_q > 0:
                        tempo_bpm = round(60_000_000.0 / us_per_q, 2)
                        found_tempo = True
                elif meta_type == 0x58 and len(meta_data) >= 2 and not found_ts:
                    beats = meta_data[0]
                    beat_type = 1 << meta_data[1]
                    if beats > 0 and beat_type in (2, 4, 8, 16):
                        time_sig = TimeSignature(beats=beats, beat_type=beat_type)
                        found_ts = True
                elif meta_type == 0x59 and len(meta_data) == 2 and key_str is None:
                    sf = struct.unpack("b", meta_data[0:1])[0]
                    mi = meta_data[1]
                    sf = max(-7, min(7, sf))
                    key_str = FIFTHS_TO_MINOR_KEY[sf] if mi == 1 else FIFTHS_TO_MAJOR_KEY[sf]
                elif meta_type == 0x03 and meta_data:
                    decoded = meta_data.decode("utf-8", errors="ignore").strip()
                    if decoded:
                        track_names.append(decoded)
                elif meta_type == 0x2F:
                    pos = trk_end
                    break
            elif status in (0xF0, 0xF7):
                length, pos = _read_vlq(raw, pos)
                pos += length
            else:
                msg_type = status & 0xF0
                channel = status & 0x0F
                if msg_type in (0xC0, 0xD0):
                    pos += 1
                elif msg_type in (0x80, 0x90, 0xA0, 0xB0, 0xE0):
                    if pos + 2 > trk_end:
                        break
                    d1, d2 = raw[pos], raw[pos + 1]
                    pos += 2
                    if channel == 9:
                        continue  # Skip GM drum track
                    if msg_type == 0x90 and d2 > 0:
                        active[(channel, d1)].append((abs_ticks, d2))
                    elif msg_type == 0x80 or (msg_type == 0x90 and d2 == 0):
                        q = active[(channel, d1)]
                        if q:
                            start_tick, vel = q.popleft()
                            dur_ticks = max(1, abs_ticks - start_tick)
                            notes.append(
                                (start_tick / ppq, dur_ticks / ppq, d1, vel, track_idx, channel)
                            )
                else:
                    break

        # Close any hanging notes
        for (channel, pitch), q in active.items():
            while q:
                start_tick, vel = q.popleft()
                dur_ticks = max(ppq // 2, abs_ticks - start_tick)
                notes.append((start_tick / ppq, dur_ticks / ppq, pitch, vel, track_idx, channel))
        pos = trk_end

    if not notes:
        return LeadSheet(
            title=title or file_path.stem.replace("_", " ").title(),
            key=key_str or "C major",
            tempo_bpm=tempo_bpm,
            time_signature=time_sig,
            measures=[],
            source=str(file_path),
        )

    key_info = (
        parse_key(key_str)
        if key_str is not None
        else estimate_key_from_pitches((n[2], n[1]) for n in notes)
    )

    measure_q = time_sig.measure_quarters
    max_end = max(n[0] + n[1] for n in notes)
    num_measures = max(1, int((max_end - 1e-6) // measure_q) + 1)

    # Group notes by measure
    by_measure: Dict[int, List[Tuple[float, float, int, int]]] = defaultdict(list)
    for start_q, dur_q, pitch, vel, _trk, _ch in notes:
        q_start = max(0.0, _quantize(start_q, quantize_grid))
        q_dur = max(quantize_grid, _quantize(dur_q, quantize_grid))
        m_idx = int((q_start + 1e-6) // measure_q) + 1
        m_offset = round(q_start - (m_idx - 1) * measure_q, 4)
        if m_offset >= measure_q - 1e-6:
            m_idx += 1
            m_offset = 0.0
        clipped_dur = min(q_dur, round(measure_q - m_offset, 4))
        if clipped_dur > 0:
            by_measure[m_idx].append((m_offset, clipped_dur, pitch, vel))

    num_measures = max(num_measures, max(by_measure.keys(), default=1))
    measures: List[MeasureLead] = []
    last_chord = infer_chord_from_pitches(((n[2], n[1]) for n in notes), key_info)

    for m_num in range(1, num_measures + 1):
        m_notes = by_measure.get(m_num, [])

        # Skyline melody extraction: pick highest pitch at each onset, keeping melodic continuity
        by_onset: Dict[float, List[Tuple[float, int, int]]] = defaultdict(list)
        for off, dur, pitch, vel in m_notes:
            by_onset[off].append((dur, pitch, vel))

        sorted_onsets = sorted(by_onset.keys())
        melody: List[MelodyNote] = []
        for i, off in enumerate(sorted_onsets):
            candidates = by_onset[off]
            # Highest pitch at this onset is the skyline melody candidate
            dur, pitch, vel = max(candidates, key=lambda item: (item[1], item[2]))
            # Skip isolated deep bass notes if there are higher melody notes elsewhere in the bar
            if pitch < 52 and any(n[2] >= 60 for n in m_notes):
                continue
            if i + 1 < len(sorted_onsets):
                next_off = sorted_onsets[i + 1]
                dur = min(dur, round(next_off - off, 4))
            dur = max(quantize_grid, min(dur, round(measure_q - off, 4)))
            melody.append(MelodyNote(pitch=pitch, offset=off, duration=dur, velocity=vel))

        # Infer chords: check whole bar vs split at midpoint using ALL sounding notes (including sustained notes)
        chords: List[ChordEvent] = []
        if m_notes:
            half = measure_q / 2.0
            first_half: List[Tuple[int, float]] = []
            second_half: List[Tuple[int, float]] = []
            for off, dur, p, _v in m_notes:
                end = off + dur
                o1 = max(0.0, min(end, half) - max(off, 0.0))
                o2 = max(0.0, min(end, measure_q) - max(off, half))
                if o1 > 1e-4:
                    first_half.append((p, o1))
                if o2 > 1e-4:
                    second_half.append((p, o2))
            c_full = infer_chord_from_pitches([(p, d) for _o, d, p, _v in m_notes], key_info)
            # Only split mid-bar if there is an actual bass/accompaniment onset in the second half
            has_second_half_harmony = sum(1 for off, _d, p, _v in m_notes if off >= half - 1e-4 and p < 67) >= 2
            if has_second_half_harmony and first_half and second_half:
                c1 = infer_chord_from_pitches(first_half, key_info)
                c2 = infer_chord_from_pitches(second_half, key_info)
                if c1 != c2:
                    chords = [ChordEvent(symbol=c1, offset=0.0), ChordEvent(symbol=c2, offset=half)]
                    last_chord = c2
                else:
                    chords = [ChordEvent(symbol=c_full, offset=0.0)]
                    last_chord = c_full
            else:
                chords = [ChordEvent(symbol=c_full, offset=0.0)]
                last_chord = c_full
        else:
            chords = [ChordEvent(symbol=last_chord, offset=0.0)]

        measures.append(MeasureLead(number=m_num, chords=chords, melody=melody))

    inferred_title = title or (track_names[0] if track_names else file_path.stem.replace("_", " ").title())
    return LeadSheet(
        title=inferred_title,
        key=key_info.name,
        tempo_bpm=tempo_bpm,
        time_signature=time_sig,
        measures=measures,
        source=str(file_path),
    )


def _build_track(events: List[Tuple[int, int, bytes]]) -> bytes:
    """Encode sorted (abs_tick, order, raw_bytes) MIDI events into an MTrk chunk."""
    events.sort(key=lambda e: (e[0], e[1]))
    body = bytearray()
    prev_tick = 0
    for tick, _order, payload in events:
        delta = max(0, tick - prev_tick)
        body.extend(_encode_vlq(delta))
        body.extend(payload)
        prev_tick = tick
    body.extend(b"\x00\xFF\x2F\x00")
    return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def _tempo_meta(bpm: float) -> bytes:
    us_per_q = max(100_000, min(2_000_000, int(round(60_000_000.0 / max(20.0, bpm)))))
    return b"\xFF\x51\x03" + struct.pack(">I", us_per_q)[1:]


def _time_sig_meta(ts: TimeSignature) -> bytes:
    denom_pow = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}.get(ts.beat_type, 2)
    return bytes([0xFF, 0x58, 0x04, ts.beats, denom_pow, 24, 8])


def _key_sig_meta(key_str: str) -> bytes:
    ki = parse_key(key_str)
    sf = struct.pack("b", max(-7, min(7, ki.fifths)))
    mi = b"\x01" if ki.mode == "minor" else b"\x00"
    return b"\xFF\x59\x02" + sf + mi


def write_score_midi(score: ArrangedScore, path: str | Path, ppq: int = 480) -> Path:
    """Write an ArrangedScore to an expressive 3-track Type 1 MIDI file (Meta, RH, LH)."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    meta_events: List[Tuple[int, int, bytes]] = [
        (0, 0, b"\xFF\x03" + _encode_vlq(len(score.title.encode("utf-8"))) + score.title.encode("utf-8")),
        (0, 1, _key_sig_meta(score.key)),
        (0, 2, _time_sig_meta(score.time_signature)),
        (0, 3, _tempo_meta(score.tempo_bpm)),
    ]

    rh_events: List[Tuple[int, int, bytes]] = [
        (0, 0, b"\xFF\x03\x0A" + b"Right Hand"),
        (0, 1, bytes([0xC0, 0])),  # Acoustic Grand Piano
    ]
    lh_events: List[Tuple[int, int, bytes]] = [
        (0, 0, b"\xFF\x03\x09" + b"Left Hand"),
        (0, 1, bytes([0xC1, 0])),
    ]

    cur_tick = 0
    cur_tempo = score.tempo_bpm
    cur_ts = score.time_signature
    cur_key = score.key
    cur_dyn_vel = 78

    for m in score.measures:
        m_ticks = int(round(m.time_signature.measure_quarters * ppq))
        if m.time_signature != cur_ts:
            meta_events.append((cur_tick, 2, _time_sig_meta(m.time_signature)))
            cur_ts = m.time_signature
        if m.key != cur_key:
            meta_events.append((cur_tick, 1, _key_sig_meta(m.key)))
            cur_key = m.key
        if m.tempo_bpm is not None and abs(m.tempo_bpm - cur_tempo) > 0.5:
            meta_events.append((cur_tick, 3, _tempo_meta(m.tempo_bpm)))
            cur_tempo = m.tempo_bpm
        if m.dynamics and m.dynamics in DYNAMICS_VELOCITY:
            cur_dyn_vel = DYNAMICS_VELOCITY[m.dynamics]

        # Right hand events (voicing: boost top melody note slightly for cantabile tone)
        for ev in m.right_hand:
            if ev.is_rest:
                continue
            start_t = cur_tick + int(round(ev.offset * ppq))
            dur_t = max(12, int(round(ev.duration * ppq)) - 12)
            end_t = start_t + dur_t
            base_vel = int(round(0.6 * ev.velocity + 0.4 * cur_dyn_vel))
            arpeggio = "arpeggiate" in ev.articulations
            for idx, pitch in enumerate(ev.pitches):
                p = max(21, min(108, pitch))
                roll_shift = idx * 24 if arpeggio else 0
                is_top = idx == len(ev.pitches) - 1
                vel = min(124, max(28, base_vel + (8 if is_top and len(ev.pitches) > 1 else -4 if not is_top else 0)))
                rh_events.append((start_t + roll_shift, 20, bytes([0x90, p, vel])))
                rh_events.append((max(start_t + roll_shift + 12, end_t), 10, bytes([0x80, p, 0])))

        # Left hand events (slightly softer than RH melody for piano balance)
        for ev in m.left_hand:
            if ev.is_rest:
                continue
            start_t = cur_tick + int(round(ev.offset * ppq))
            dur_t = max(12, int(round(ev.duration * ppq)) - 10)
            end_t = start_t + dur_t
            base_vel = int(round(0.55 * ev.velocity + 0.45 * max(34, cur_dyn_vel - 12)))
            arpeggio = "arpeggiate" in ev.articulations
            for idx, pitch in enumerate(ev.pitches):
                p = max(21, min(108, pitch))
                roll_shift = idx * 20 if arpeggio else 0
                vel = min(115, max(26, base_vel + (4 if idx == 0 else -4)))
                lh_events.append((start_t + roll_shift, 20, bytes([0x91, p, vel])))
                lh_events.append((max(start_t + roll_shift + 12, end_t), 10, bytes([0x81, p, 0])))

        # Expressive CC64 sustain pedal on LH channel (clears cleanly at harmony changes)
        if m.pedal == "measure":
            lh_events.append((cur_tick + 12, 15, bytes([0xB1, 64, 127])))
            lh_events.append((cur_tick + max(24, m_ticks - 24), 14, bytes([0xB1, 64, 0])))
        elif m.pedal == "half_measure":
            half = m_ticks // 2
            lh_events.append((cur_tick + 12, 15, bytes([0xB1, 64, 127])))
            lh_events.append((cur_tick + max(24, half - 24), 14, bytes([0xB1, 64, 0])))
            lh_events.append((cur_tick + half + 12, 15, bytes([0xB1, 64, 127])))
            lh_events.append((cur_tick + max(half + 24, m_ticks - 24), 14, bytes([0xB1, 64, 0])))
        else:
            lh_events.append((cur_tick, 14, bytes([0xB1, 64, 0])))

        cur_tick += m_ticks

    header = b"MThd" + struct.pack(">IHHH", 6, 1, 3, ppq)
    data = header + _build_track(meta_events) + _build_track(rh_events) + _build_track(lh_events)
    out_path.write_bytes(data)
    return out_path


def write_leadsheet_midi(lead: LeadSheet, path: str | Path, ppq: int = 480) -> Path:
    """Write a simple LeadSheet (melody + block chords) to a Type 1 MIDI file for testing/demos."""
    from .theory import parse_chord, voice_lead_chord

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    meta_events: List[Tuple[int, int, bytes]] = [
        (0, 0, b"\xFF\x03" + _encode_vlq(len(lead.title.encode("utf-8"))) + lead.title.encode("utf-8")),
        (0, 1, _key_sig_meta(lead.key)),
        (0, 2, _time_sig_meta(lead.time_signature)),
        (0, 3, _tempo_meta(lead.tempo_bpm)),
    ]
    mel_events: List[Tuple[int, int, bytes]] = [(0, 1, bytes([0xC0, 0]))]
    chd_events: List[Tuple[int, int, bytes]] = [(0, 1, bytes([0xC1, 0]))]

    cur_tick = 0
    prev_voicing: Optional[Sequence[int]] = None
    for m in lead.measures:
        ts = m.time_signature or lead.time_signature
        m_ticks = int(round(ts.measure_quarters * ppq))
        for n in m.melody:
            if n.pitch is None:
                continue
            s = cur_tick + int(round(n.offset * ppq))
            e = s + max(12, int(round(n.duration * ppq)) - 10)
            mel_events.append((s, 20, bytes([0x90, max(21, min(108, n.pitch)), n.velocity])))
            mel_events.append((e, 10, bytes([0x80, max(21, min(108, n.pitch)), 0])))

        sorted_chords = sorted(m.chords, key=lambda c: c.offset)
        for idx, c in enumerate(sorted_chords):
            parsed = parse_chord(c.symbol)
            voicing = voice_lead_chord(parsed, center_midi=54, prev_voicing=prev_voicing)
            prev_voicing = voicing
            s = cur_tick + int(round(c.offset * ppq))
            next_off = sorted_chords[idx + 1].offset if idx + 1 < len(sorted_chords) else ts.measure_quarters
            e = cur_tick + int(round(next_off * ppq)) - 15
            for p in voicing:
                chd_events.append((s, 20, bytes([0x91, p, 60])))
                chd_events.append((max(s + 12, e), 10, bytes([0x81, p, 0])))
        cur_tick += m_ticks

    header = b"MThd" + struct.pack(">IHHH", 6, 1, 3, ppq)
    out_path.write_bytes(header + _build_track(meta_events) + _build_track(mel_events) + _build_track(chd_events))
    return out_path
