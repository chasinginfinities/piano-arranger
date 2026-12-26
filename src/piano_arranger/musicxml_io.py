"""MuseScore 4 compatible MusicXML 4.0 grand-staff piano exporter and importer."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
from xml.dom import minidom

from .models import (
    ArrangedMeasure,
    ArrangedScore,
    ChordEvent,
    LeadSheet,
    MeasureLead,
    MelodyNote,
    PianoEvent,
    TimeSignature,
)
from .theory import (
    FIFTHS_TO_MAJOR_KEY,
    FIFTHS_TO_MINOR_KEY,
    KeyInfo,
    ParsedChord,
    estimate_key_from_pitches,
    infer_chord_from_pitches,
    parse_chord,
    parse_key,
    spell_pitch,
)

DIVISIONS = 24  # 24 ticks per quarter note: cleanly supports 32nds, 16ths, 8ths, dotted, and triplets!

# (ticks, musicxml_type, dots, time_mod: Optional[(actual, normal)])
_DURATION_TABLE: Tuple[Tuple[int, str, int, Optional[Tuple[int, int]]], ...] = (
    (96, "whole", 0, None),
    (72, "half", 1, None),
    (48, "half", 0, None),
    (36, "quarter", 1, None),
    (24, "quarter", 0, None),
    (18, "eighth", 1, None),
    (16, "quarter", 0, (3, 2)),
    (12, "eighth", 0, None),
    (9, "16th", 1, None),
    (8, "eighth", 0, (3, 2)),
    (6, "16th", 0, None),
    (4, "16th", 0, (3, 2)),
    (3, "32nd", 0, None),
    (2, "32nd", 0, (3, 2)),
    (1, "64th", 0, (3, 2)),
)

_MUSICXML_HARMONY_KIND: Dict[str, str] = {
    "": "major",
    "maj": "major",
    "M": "major",
    "m": "minor",
    "min": "minor",
    "dim": "diminished",
    "o": "diminished",
    "dim7": "diminished-seventh",
    "o7": "diminished-seventh",
    "m7b5": "half-diminished",
    "aug": "augmented",
    "+": "augmented",
    "7": "dominant",
    "maj7": "major-seventh",
    "M7": "major-seventh",
    "m7": "minor-seventh",
    "6": "major-sixth",
    "69": "major-sixth",
    "6/9": "major-sixth",
    "m6": "minor-sixth",
    "m69": "minor-sixth",
    "sus2": "suspended-second",
    "sus4": "suspended-fourth",
    "7sus4": "suspended-fourth",
    "9sus4": "suspended-fourth",
    "13sus4": "suspended-fourth",
    "9": "dominant-ninth",
    "11": "dominant-11th",
    "13": "dominant-13th",
    "maj9": "major-ninth",
    "maj7#11": "major-seventh",
    "maj9#11": "major-ninth",
    "m9": "minor-ninth",
    "m11": "minor-11th",
    "mM7": "major-minor",
    "mmaj7": "major-minor",
    "add9": "major",
    "madd9": "minor",
}


def decompose_ticks(ticks: int) -> List[Tuple[int, str, int, Optional[Tuple[int, int]]]]:
    """Decompose any positive tick count into exact MusicXML note durations summing to `ticks`."""
    rem = int(ticks)
    if rem <= 0:
        return []
    parts: List[Tuple[int, str, int, Optional[Tuple[int, int]]]] = []
    while rem > 0:
        for t, note_type, dots, time_mod in _DURATION_TABLE:
            if t <= rem:
                parts.append((t, note_type, dots, time_mod))
                rem -= t
                break
    return parts


def _chord_at_offset(chords: Sequence[ChordEvent], offset: float) -> Optional[ParsedChord]:
    active: Optional[ChordEvent] = None
    for c in sorted(chords, key=lambda x: x.offset):
        if c.offset <= offset + 1e-4:
            active = c
    if active is None and chords:
        active = chords[0]
    if active is None:
        return None
    try:
        return parse_chord(active.symbol)
    except ValueError:
        return None


def _emit_rest(parent: ET.Element, ticks: int, voice: int, staff: int) -> None:
    for seg_ticks, note_type, dots, time_mod in decompose_ticks(ticks):
        note_el = ET.SubElement(parent, "note")
        ET.SubElement(note_el, "rest")
        ET.SubElement(note_el, "duration").text = str(seg_ticks)
        ET.SubElement(note_el, "voice").text = str(voice)
        ET.SubElement(note_el, "type").text = note_type
        for _ in range(dots):
            ET.SubElement(note_el, "dot")
        if time_mod is not None:
            tm = ET.SubElement(note_el, "time-modification")
            ET.SubElement(tm, "actual-notes").text = str(time_mod[0])
            ET.SubElement(tm, "normal-notes").text = str(time_mod[1])
        ET.SubElement(note_el, "staff").text = str(staff)


def _emit_event(
    parent: ET.Element,
    event: PianoEvent,
    ticks: int,
    voice: int,
    staff: int,
    key: KeyInfo,
    chord_ctx: Optional[ParsedChord],
) -> None:
    if event.is_rest:
        _emit_rest(parent, ticks, voice=voice, staff=staff)
        return

    segments = decompose_ticks(ticks)
    pitches = tuple(sorted(set(event.pitches)))

    for seg_idx, (seg_ticks, note_type, dots, time_mod) in enumerate(segments):
        tie_start = seg_idx < len(segments) - 1
        tie_stop = seg_idx > 0

        for p_idx, midi_pitch in enumerate(pitches):
            note_el = ET.SubElement(parent, "note")
            if p_idx > 0:
                ET.SubElement(note_el, "chord")

            step, alter, octave = spell_pitch(midi_pitch, key=key, chord=chord_ctx)
            pitch_el = ET.SubElement(note_el, "pitch")
            ET.SubElement(pitch_el, "step").text = step
            if alter != 0:
                ET.SubElement(pitch_el, "alter").text = str(alter)
            ET.SubElement(pitch_el, "octave").text = str(octave)

            ET.SubElement(note_el, "duration").text = str(seg_ticks)
            if tie_stop:
                ET.SubElement(note_el, "tie", {"type": "stop"})
            if tie_start:
                ET.SubElement(note_el, "tie", {"type": "start"})

            ET.SubElement(note_el, "voice").text = str(voice)
            ET.SubElement(note_el, "type").text = note_type
            for _ in range(dots):
                ET.SubElement(note_el, "dot")
            if time_mod is not None:
                tm = ET.SubElement(note_el, "time-modification")
                ET.SubElement(tm, "actual-notes").text = str(time_mod[0])
                ET.SubElement(tm, "normal-notes").text = str(time_mod[1])

            ET.SubElement(note_el, "staff").text = str(staff)

            # Notations (ties, slurs, articulations, arpeggiate)
            has_notations = (
                tie_start
                or tie_stop
                or (seg_idx == 0 and p_idx == 0 and (event.slur_start or event.articulations))
                or (seg_idx == len(segments) - 1 and p_idx == 0 and event.slur_stop)
                or (seg_idx == 0 and "arpeggiate" in event.articulations)
            )
            if has_notations:
                notations = ET.SubElement(note_el, "notations")
                if tie_stop:
                    ET.SubElement(notations, "tied", {"type": "stop"})
                if tie_start:
                    ET.SubElement(notations, "tied", {"type": "start"})
                if seg_idx == 0 and p_idx == 0 and event.slur_start:
                    ET.SubElement(notations, "slur", {"type": "start", "number": str(staff)})
                if seg_idx == len(segments) - 1 and p_idx == 0 and event.slur_stop:
                    ET.SubElement(notations, "slur", {"type": "stop", "number": str(staff)})
                if seg_idx == 0 and "arpeggiate" in event.articulations:
                    ET.SubElement(notations, "arpeggiate", {"number": str(staff)})
                if seg_idx == 0 and p_idx == 0:
                    art_tags = [a for a in event.articulations if a in ("accent", "tenuto", "staccato")]
                    if art_tags:
                        art_el = ET.SubElement(notations, "articulations")
                        for tag in art_tags:
                            ET.SubElement(art_el, tag)


def _emit_voice_stream(
    measure_el: ET.Element,
    events: Sequence[PianoEvent],
    measure_ticks: int,
    voice: int,
    staff: int,
    key: KeyInfo,
    chords: Sequence[ChordEvent],
) -> None:
    """Emit all events for one voice on one staff, padding gaps so total == measure_ticks."""
    ordered = sorted(events, key=lambda e: e.offset)
    cursor = 0
    for idx, ev in enumerate(ordered):
        start_t = max(0, int(round(ev.offset * DIVISIONS)))
        if start_t >= measure_ticks:
            continue
        if start_t > cursor:
            _emit_rest(measure_el, start_t - cursor, voice=voice, staff=staff)
            cursor = start_t
        elif start_t < cursor:
            # Avoid overlapping within a single voice stream
            start_t = cursor

        dur_t = max(1, int(round(ev.duration * DIVISIONS)))
        # Clamp to next event start in the same voice and measure boundary
        if idx + 1 < len(ordered):
            next_t = max(start_t, int(round(ordered[idx + 1].offset * DIVISIONS)))
            if next_t > start_t:
                dur_t = min(dur_t, next_t - start_t)
        dur_t = min(dur_t, measure_ticks - cursor)
        if dur_t <= 0:
            continue

        chord_ctx = _chord_at_offset(chords, ev.offset)
        _emit_event(measure_el, ev, dur_t, voice=voice, staff=staff, key=key, chord_ctx=chord_ctx)
        cursor += dur_t

    if cursor < measure_ticks:
        _emit_rest(measure_el, measure_ticks - cursor, voice=voice, staff=staff)


def _emit_harmony(measure_el: ET.Element, chord: ParsedChord) -> None:
    harm = ET.SubElement(measure_el, "harmony", {"print-frame": "no"})
    root_el = ET.SubElement(harm, "root")
    ET.SubElement(root_el, "root-step").text = chord.root_name[0]
    if chord.root_name.endswith("#"):
        ET.SubElement(root_el, "root-alter").text = "1"
    elif chord.root_name.endswith("b"):
        ET.SubElement(root_el, "root-alter").text = "-1"

    kind_text = _MUSICXML_HARMONY_KIND.get(chord.quality, "major")
    kind_el = ET.SubElement(harm, "kind", {"text": chord.quality})
    kind_el.text = kind_text

    if "add9" in chord.quality or chord.quality in ("69", "6/9", "m69"):
        deg = ET.SubElement(harm, "degree")
        ET.SubElement(deg, "degree-value").text = "9"
        ET.SubElement(deg, "degree-alter").text = "0"
        ET.SubElement(deg, "degree-type").text = "add"
    if "#11" in chord.quality:
        deg = ET.SubElement(harm, "degree")
        ET.SubElement(deg, "degree-value").text = "11"
        ET.SubElement(deg, "degree-alter").text = "1"
        ET.SubElement(deg, "degree-type").text = "add"

    if chord.bass_name != chord.root_name:
        bass_el = ET.SubElement(harm, "bass")
        ET.SubElement(bass_el, "bass-step").text = chord.bass_name[0]
        if chord.bass_name.endswith("#"):
            ET.SubElement(bass_el, "bass-alter").text = "1"
        elif chord.bass_name.endswith("b"):
            ET.SubElement(bass_el, "bass-alter").text = "-1"


def score_to_musicxml(score: ArrangedScore, include_chord_symbols: bool = False) -> str:
    """Serialize an ArrangedScore into a clean, MuseScore 4 compatible MusicXML 4.0 string."""
    root = ET.Element("score-partwise", {"version": "4.0"})

    work = ET.SubElement(root, "work")
    ET.SubElement(work, "work-title").text = score.title

    ident = ET.SubElement(root, "identification")
    if score.composer:
        c_el = ET.SubElement(ident, "creator", {"type": "composer"})
        c_el.text = score.composer
    arr_el = ET.SubElement(ident, "creator", {"type": "arranger"})
    arr_el.text = score.arranger
    enc = ET.SubElement(ident, "encoding")
    ET.SubElement(enc, "software").text = "piano-arranger 0.1.0"

    part_list = ET.SubElement(root, "part-list")
    sp = ET.SubElement(part_list, "score-part", {"id": "P1"})
    ET.SubElement(sp, "part-name").text = "Piano"
    ET.SubElement(sp, "part-abbreviation").text = "Pno."
    si = ET.SubElement(sp, "score-instrument", {"id": "P1-I1"})
    ET.SubElement(si, "instrument-name").text = "Acoustic Grand Piano"
    ET.SubElement(si, "instrument-sound").text = "keyboard.piano.grand"
    mi = ET.SubElement(sp, "midi-instrument", {"id": "P1-I1"})
    ET.SubElement(mi, "midi-channel").text = "1"
    ET.SubElement(mi, "midi-program").text = "1"

    part = ET.SubElement(root, "part", {"id": "P1"})

    prev_key: Optional[str] = None
    prev_ts: Optional[TimeSignature] = None
    prev_tempo: Optional[float] = None
    total_measures = len(score.measures)

    for idx, m in enumerate(score.measures):
        measure_el = ET.SubElement(part, "measure", {"number": str(m.number)})
        key_info = parse_key(m.key)
        measure_ticks = int(round(m.time_signature.measure_quarters * DIVISIONS))

        # Attributes on bar 1 or whenever key/time changes
        if idx == 0 or m.key != prev_key or m.time_signature != prev_ts:
            attrs = ET.SubElement(measure_el, "attributes")
            if idx == 0:
                ET.SubElement(attrs, "divisions").text = str(DIVISIONS)
            if idx == 0 or m.key != prev_key:
                key_el = ET.SubElement(attrs, "key")
                ET.SubElement(key_el, "fifths").text = str(key_info.fifths)
                ET.SubElement(key_el, "mode").text = key_info.mode
                prev_key = m.key
            if idx == 0 or m.time_signature != prev_ts:
                time_el = ET.SubElement(attrs, "time")
                ET.SubElement(time_el, "beats").text = str(m.time_signature.beats)
                ET.SubElement(time_el, "beat-type").text = str(m.time_signature.beat_type)
                prev_ts = m.time_signature
            if idx == 0:
                ET.SubElement(attrs, "staves").text = "2"
                c1 = ET.SubElement(attrs, "clef", {"number": "1"})
                ET.SubElement(c1, "sign").text = "G"
                ET.SubElement(c1, "line").text = "2"
                c2 = ET.SubElement(attrs, "clef", {"number": "2"})
                ET.SubElement(c2, "sign").text = "F"
                ET.SubElement(c2, "line").text = "4"

        # Rehearsal mark
        if m.rehearsal:
            d = ET.SubElement(measure_el, "direction", {"placement": "above"})
            dt = ET.SubElement(d, "direction-type")
            ET.SubElement(dt, "rehearsal", {"enclosure": "rectangle"}).text = m.rehearsal
            ET.SubElement(d, "staff").text = "1"

        # Expression / tempo words + MIDI playback tempo
        m_tempo = m.tempo_bpm if m.tempo_bpm is not None else (score.tempo_bpm if idx == 0 else None)
        if m.expression or (m_tempo is not None and (prev_tempo is None or abs(m_tempo - prev_tempo) > 0.5)):
            d = ET.SubElement(measure_el, "direction", {"placement": "above"})
            if m.expression:
                dt = ET.SubElement(d, "direction-type")
                ET.SubElement(dt, "words", {"font-style": "italic", "font-weight": "bold"}).text = m.expression
            elif m_tempo is not None and idx == 0:
                dt = ET.SubElement(d, "direction-type")
                met = ET.SubElement(dt, "metronome")
                ET.SubElement(met, "beat-unit").text = "quarter"
                ET.SubElement(met, "per-minute").text = str(int(round(m_tempo)))
            if m_tempo is not None:
                ET.SubElement(d, "sound", {"tempo": f"{m_tempo:.1f}"})
                prev_tempo = m_tempo
            ET.SubElement(d, "staff").text = "1"

        # Dynamics between staves
        if m.dynamics:
            d = ET.SubElement(measure_el, "direction", {"placement": "below"})
            dt = ET.SubElement(d, "direction-type")
            dyn = ET.SubElement(dt, "dynamics")
            ET.SubElement(dyn, m.dynamics)
            ET.SubElement(d, "staff").text = "1"

        # Optional chord symbols
        if include_chord_symbols and m.chord_symbols:
            try:
                _emit_harmony(measure_el, parse_chord(m.chord_symbols[0].symbol))
            except ValueError:
                pass

        # Group RH events by voice (default voice 1; optional inner voices e.g. 3)
        rh_by_voice: Dict[int, List[PianoEvent]] = defaultdict(list)
        for ev in m.right_hand:
            rh_by_voice[ev.voice if ev.voice else 1].append(ev)
        if not rh_by_voice:
            rh_by_voice[1] = []

        rh_voices = sorted(rh_by_voice.keys())
        for v_idx, v_num in enumerate(rh_voices):
            if v_idx > 0:
                bk = ET.SubElement(measure_el, "backup")
                ET.SubElement(bk, "duration").text = str(measure_ticks)
            _emit_voice_stream(
                measure_el,
                rh_by_voice[v_num],
                measure_ticks=measure_ticks,
                voice=v_num,
                staff=1,
                key=key_info,
                chords=m.chord_symbols,
            )

        # Backup to start of measure for Left Hand (staff 2)
        bk = ET.SubElement(measure_el, "backup")
        ET.SubElement(bk, "duration").text = str(measure_ticks)

        # Pedal start marking on staff 2
        if m.pedal in ("measure", "half_measure"):
            dp = ET.SubElement(measure_el, "direction", {"placement": "below"})
            dtp = ET.SubElement(dp, "direction-type")
            ET.SubElement(dtp, "pedal", {"type": "start", "line": "yes"})
            ET.SubElement(dp, "staff").text = "2"

        lh_by_voice: Dict[int, List[PianoEvent]] = defaultdict(list)
        for ev in m.left_hand:
            v = ev.voice if ev.voice and ev.voice != 1 else 2
            lh_by_voice[v].append(ev)
        if not lh_by_voice:
            lh_by_voice[2] = []

        lh_voices = sorted(lh_by_voice.keys())
        for v_idx, v_num in enumerate(lh_voices):
            if v_idx > 0:
                bk2 = ET.SubElement(measure_el, "backup")
                ET.SubElement(bk2, "duration").text = str(measure_ticks)
            _emit_voice_stream(
                measure_el,
                lh_by_voice[v_num],
                measure_ticks=measure_ticks,
                voice=v_num,
                staff=2,
                key=key_info,
                chords=m.chord_symbols,
            )

        if m.pedal in ("measure", "half_measure"):
            dp_stop = ET.SubElement(measure_el, "direction", {"placement": "below"})
            dtp_stop = ET.SubElement(dp_stop, "direction-type")
            ET.SubElement(dtp_stop, "pedal", {"type": "stop", "line": "yes"})
            ET.SubElement(dp_stop, "staff").text = "2"

        if idx == total_measures - 1:
            bl = ET.SubElement(measure_el, "barline", {"location": "right"})
            ET.SubElement(bl, "bar-style").text = "light-heavy"

    rough = ET.tostring(root, encoding="utf-8")
    parsed = minidom.parseString(rough)
    pretty_body = parsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    # Insert standard MusicXML 4.0 DOCTYPE right after XML declaration
    lines = pretty_body.splitlines()
    doctype = (
        '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" '
        '"http://www.musicxml.org/dtds/partwise.dtd">'
    )
    if lines and lines[0].startswith("<?xml"):
        return "\n".join([lines[0], doctype] + lines[1:]) + "\n"
    return doctype + "\n" + pretty_body


def write_musicxml(
    score: ArrangedScore,
    path: str | Path,
    include_chord_symbols: bool = False,
) -> Path:
    """Write an ArrangedScore to `.musicxml` or compressed `.mxl`."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    xml_text = score_to_musicxml(score, include_chord_symbols=include_chord_symbols)

    if out_path.suffix.lower() == ".mxl":
        inner_name = f"{out_path.stem}.musicxml"
        container_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            "<container>\n"
            "  <rootfiles>\n"
            f'    <rootfile full-path="{inner_name}"/>\n'
            "  </rootfiles>\n"
            "</container>\n"
        )
        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("META-INF/container.xml", container_xml)
            zf.writestr(inner_name, xml_text.encode("utf-8"))
    else:
        out_path.write_text(xml_text, encoding="utf-8")
    return out_path


_STEP_TO_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_KIND_TO_SUFFIX = {
    "major": "",
    "minor": "m",
    "dominant": "7",
    "major-seventh": "maj7",
    "minor-seventh": "m7",
    "diminished": "dim",
    "diminished-seventh": "dim7",
    "half-diminished": "m7b5",
    "augmented": "aug",
    "suspended-fourth": "sus4",
    "suspended-second": "sus2",
    "major-sixth": "6",
    "minor-sixth": "m6",
}


def load_musicxml_leadsheet(path: str | Path) -> LeadSheet:
    """Read a `.musicxml`, `.xml`, or `.mxl` file into a LeadSheet."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".mxl":
        with zipfile.ZipFile(file_path, "r") as zf:
            xml_bytes: Optional[bytes] = None
            if "META-INF/container.xml" in zf.namelist():
                container = ET.fromstring(zf.read("META-INF/container.xml"))
                rf = container.find(".//rootfile")
                if rf is not None and rf.attrib.get("full-path") in zf.namelist():
                    xml_bytes = zf.read(rf.attrib["full-path"])
            if xml_bytes is None:
                for name in zf.namelist():
                    if name.endswith((".musicxml", ".xml")) and not name.startswith("META-INF/"):
                        xml_bytes = zf.read(name)
                        break
            if xml_bytes is None:
                raise ValueError(f"No MusicXML score found inside {file_path}")
            root = ET.fromstring(xml_bytes)
    else:
        root = ET.parse(file_path).getroot()

    title_el = root.find(".//work/work-title")
    title = title_el.text.strip() if title_el is not None and title_el.text else file_path.stem
    composer_el = root.find(".//identification/creator[@type='composer']")
    composer = composer_el.text.strip() if composer_el is not None and composer_el.text else None

    part = root.find("part")
    if part is None:
        return LeadSheet(title=title, composer=composer, source=str(file_path))

    divisions = 1
    key_str: Optional[str] = None
    time_sig = TimeSignature(4, 4)
    tempo_bpm = 100.0
    found_tempo = False

    raw_measures: List[Tuple[int, List[Tuple[float, float, int, int]], List[ChordEvent]]] = []
    all_pitches: List[Tuple[int, float]] = []

    for m_idx, m_el in enumerate(part.findall("measure"), start=1):
        attrs = m_el.find("attributes")
        if attrs is not None:
            div_el = attrs.find("divisions")
            if div_el is not None and div_el.text:
                divisions = max(1, int(float(div_el.text)))
            key_el = attrs.find("key")
            if key_el is not None and key_str is None:
                fifths = int(key_el.findtext("fifths", "0"))
                mode = key_el.findtext("mode", "major").strip().lower()
                fifths = max(-7, min(7, fifths))
                key_str = FIFTHS_TO_MINOR_KEY[fifths] if mode == "minor" else FIFTHS_TO_MAJOR_KEY[fifths]
            time_el = attrs.find("time")
            if time_el is not None:
                b = int(time_el.findtext("beats", "4"))
                bt = int(time_el.findtext("beat-type", "4"))
                time_sig = TimeSignature(b, bt)

        if not found_tempo:
            sound = m_el.find(".//sound[@tempo]")
            if sound is not None:
                try:
                    tempo_bpm = float(sound.attrib["tempo"])
                    found_tempo = True
                except ValueError:
                    pass

        cursor = 0
        last_onset = 0
        m_notes: List[Tuple[float, float, int, int]] = []  # (offset_q, dur_q, pitch, staff)
        m_chords: List[ChordEvent] = []

        for child in list(m_el):
            tag = child.tag
            if tag == "backup":
                cursor = max(0, cursor - int(float(child.findtext("duration", "0"))))
            elif tag == "forward":
                cursor += int(float(child.findtext("duration", "0")))
            elif tag == "harmony":
                r_step = child.findtext("root/root-step")
                if r_step:
                    r_alt = int(child.findtext("root/root-alter", "0"))
                    acc = "#" if r_alt == 1 else ("b" if r_alt == -1 else "")
                    kind_el = child.find("kind")
                    suffix = _KIND_TO_SUFFIX.get((kind_el.text or "").strip(), "") if kind_el is not None else ""
                    sym = f"{r_step}{acc}{suffix}"
                    b_step = child.findtext("bass/bass-step")
                    if b_step:
                        b_alt = int(child.findtext("bass/bass-alter", "0"))
                        b_acc = "#" if b_alt == 1 else ("b" if b_alt == -1 else "")
                        sym += f"/{b_step}{b_acc}"
                    m_chords.append(ChordEvent(symbol=sym, offset=round(cursor / divisions, 4)))
            elif tag == "note":
                if child.find("grace") is not None:
                    continue
                is_chord = child.find("chord") is not None
                dur_ticks = int(float(child.findtext("duration", "0")))
                onset_ticks = last_onset if is_chord else cursor
                if not is_chord:
                    last_onset = cursor
                    cursor += dur_ticks
                pitch_el = child.find("pitch")
                if pitch_el is not None:
                    step = pitch_el.findtext("step", "C").upper()
                    alter = int(float(pitch_el.findtext("alter", "0")))
                    octave = int(pitch_el.findtext("octave", "4"))
                    midi_p = (octave + 1) * 12 + _STEP_TO_PC[step] + alter
                    staff = int(child.findtext("staff", "1"))
                    dur_q = round(dur_ticks / divisions, 4)
                    off_q = round(onset_ticks / divisions, 4)
                    m_notes.append((off_q, dur_q, midi_p, staff))
                    all_pitches.append((midi_p, dur_q))

        raw_measures.append((m_idx, m_notes, m_chords))

    key_info = parse_key(key_str) if key_str else estimate_key_from_pitches(all_pitches)
    measures: List[MeasureLead] = []
    last_chord = infer_chord_from_pitches(all_pitches, key_info) if all_pitches else f"{key_info.tonic_name}{'m' if key_info.mode == 'minor' else ''}"

    for m_num, m_notes, m_chords in raw_measures:
        # Melody from staff 1 skyline
        staff1 = [n for n in m_notes if n[3] == 1] or m_notes
        by_off: Dict[float, List[Tuple[float, int]]] = defaultdict(list)
        for off, dur, pitch, _staff in staff1:
            by_off[off].append((dur, pitch))
        melody: List[MelodyNote] = []
        for off in sorted(by_off.keys()):
            dur, pitch = max(by_off[off], key=lambda item: item[1])
            melody.append(MelodyNote(pitch=pitch, offset=off, duration=dur))

        chords = m_chords
        if not chords:
            if m_notes:
                inferred = infer_chord_from_pitches([(p, d) for _o, d, p, _s in m_notes], key_info)
                chords = [ChordEvent(symbol=inferred, offset=0.0)]
                last_chord = inferred
            else:
                chords = [ChordEvent(symbol=last_chord, offset=0.0)]

        measures.append(MeasureLead(number=m_num, chords=chords, melody=melody))

    return LeadSheet(
        title=title,
        key=key_info.name,
        tempo_bpm=tempo_bpm,
        time_signature=time_sig,
        measures=measures,
        composer=composer,
        source=str(file_path),
    )
