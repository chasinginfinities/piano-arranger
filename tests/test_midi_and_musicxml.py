"""Tests for MIDI and MusicXML 4.0 serialization and round-trip parsing."""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from piano_arranger.arranger import create_arrangement_plan, realize_arrangement
from piano_arranger.midi_io import load_midi_leadsheet, write_leadsheet_midi, write_score_midi
from piano_arranger.models import ArrangementSpec, LeadSheet
from piano_arranger.musicxml_io import (
    DIVISIONS,
    decompose_ticks,
    load_musicxml_leadsheet,
    score_to_musicxml,
    write_musicxml,
)

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


class TestMidiAndMusicXML(unittest.TestCase):
    def setUp(self) -> None:
        data = json.loads((EXAMPLES_DIR / "autumn_elegy_leadsheet.json").read_text(encoding="utf-8"))
        self.lead = LeadSheet.from_dict(data)

    def test_decompose_ticks_exact_sum(self) -> None:
        for ticks in (1, 3, 4, 6, 8, 9, 12, 18, 24, 30, 36, 42, 48, 60, 72, 96, 144):
            parts = decompose_ticks(ticks)
            self.assertEqual(sum(p[0] for p in parts), ticks)

    def test_midi_roundtrip_leadsheet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mid_path = Path(tmp) / "sample.mid"
            write_leadsheet_midi(self.lead, mid_path)
            self.assertTrue(mid_path.is_file())
            loaded = load_midi_leadsheet(mid_path)
            self.assertEqual(loaded.key, "G minor")
            self.assertEqual(str(loaded.time_signature), "4/4")
            self.assertEqual(len(loaded.measures), 16)
            # First melody note should match G4 (67) and whole-bar Gm chord should stay clean
            self.assertTrue(any(n.pitch == 67 for n in loaded.measures[0].melody))
            self.assertEqual([c.symbol for c in loaded.measures[0].chords], ["Gm"])

    def test_musicxml_structure_exact_measure_ticks_and_mxl(self) -> None:
        plan = create_arrangement_plan(self.lead, style_id="chopin-ballade-1", target_meter="6/4")
        score = realize_arrangement(self.lead, ArrangementSpec(plan=plan))
        xml_str = score_to_musicxml(score, include_chord_symbols=True)

        # Verify valid XML and MusicXML 4.0 DOCTYPE
        self.assertIn("MusicXML 4.0 Partwise", xml_str)
        root = ET.fromstring(xml_str)
        part = root.find("part")
        assert part is not None
        measures = part.findall("measure")
        # 2 intro + 16 body + 2 coda = 20 measures
        self.assertEqual(len(measures), 20)

        # Verify grand staff attributes on bar 1
        attrs = measures[0].find("attributes")
        assert attrs is not None
        self.assertEqual(attrs.findtext("divisions"), str(DIVISIONS))
        self.assertEqual(attrs.findtext("staves"), "2")
        self.assertEqual(attrs.findtext("time/beats"), "6")
        self.assertEqual(attrs.findtext("time/beat-type"), "4")

        # Verify every single measure sums to EXACTLY 6 * 24 = 144 ticks in voice 1 and voice 2!
        expected_ticks = 6 * DIVISIONS
        for m_el in measures:
            voice_totals = {}
            for note_el in m_el.findall("note"):
                if note_el.find("chord") is not None:
                    continue
                voice = note_el.findtext("voice", "1")
                dur = int(note_el.findtext("duration", "0"))
                voice_totals[voice] = voice_totals.get(voice, 0) + dur
            self.assertEqual(voice_totals.get("1"), expected_ticks, f"Measure {m_el.attrib['number']} RH ticks mismatch")
            self.assertEqual(voice_totals.get("2"), expected_ticks, f"Measure {m_el.attrib['number']} LH ticks mismatch")

        # Test compressed .mxl export + MusicXML re-import + MIDI score export
        with tempfile.TemporaryDirectory() as tmp:
            mxl_path = Path(tmp) / "chopin_demo.mxl"
            mid_path = Path(tmp) / "chopin_demo.mid"
            write_musicxml(score, mxl_path)
            write_score_midi(score, mid_path)

            self.assertTrue(zipfile.is_zipfile(mxl_path))
            self.assertGreater(mid_path.stat().st_size, 500)

            reimported = load_musicxml_leadsheet(mxl_path)
            self.assertEqual(reimported.key, "G minor")
            self.assertEqual(str(reimported.time_signature), "6/4")
            self.assertEqual(len(reimported.measures), 20)


if __name__ == "__main__":
    unittest.main()
