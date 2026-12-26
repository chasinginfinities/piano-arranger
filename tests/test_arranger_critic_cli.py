"""Tests for the Chopin Ballade 1 arranger, Playability Critic, and end-to-end CLI."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from piano_arranger.arranger import create_arrangement_plan, parse_note_dsl, realize_arrangement
from piano_arranger.cli import main as cli_main
from piano_arranger.critic import critique_score
from piano_arranger.models import (
    ArrangedMeasure,
    ArrangedScore,
    ArrangementSpec,
    LeadSheet,
    PianoEvent,
    TimeSignature,
)

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


class TestArrangerCriticAndCLI(unittest.TestCase):
    def setUp(self) -> None:
        data = json.loads((EXAMPLES_DIR / "autumn_elegy_leadsheet.json").read_text(encoding="utf-8"))
        self.lead = LeadSheet.from_dict(data)

    def test_chopin_ballade_arrangement_passes_critic(self) -> None:
        for meter in ("4/4", "6/8", "6/4", "3/4"):
            plan = create_arrangement_plan(self.lead, style_id="chopin-ballade-1", target_meter=meter)
            score = realize_arrangement(self.lead, ArrangementSpec(plan=plan))
            report = critique_score(score)
            self.assertTrue(report.passed, f"Critic failed for meter {meter}: {report.summary} {report.issues}")
            self.assertGreaterEqual(report.score, 85.0)
            self.assertLessEqual(report.stats["max_rh_span_semitones"], 12)
            self.assertLessEqual(report.stats["max_lh_span_semitones"], 12)
            self.assertGreaterEqual(len(report.stats["distinct_textures"]), 4)
            self.assertGreater(report.stats["estimated_duration_sec"], 10.0)

    def test_multi_style_presets_and_duration_critic(self) -> None:
        from piano_arranger.arranger import _build_bill_evans_rootless_voicing, _reharmonize_chord
        from piano_arranger.styles import list_styles
        from piano_arranger.theory import parse_chord, parse_key

        all_styles = list_styles()
        self.assertGreaterEqual(len(all_styles), 15)
        style_ids = [s.id for s in all_styles]
        for expected_id in (
            "direct-transcription",
            "joe-hisaishi",
            "joe-hisaishi-ostinato",
            "bill-evans-jazz",
            "cool-jazz",
            "rachmaninoff-romantic",
            "russian-romantic",
            "french-impressionism",
            "debussy-impressionist",
            "ravel-impressionist",
        ):
            self.assertIn(expected_id, style_ids)

        # Verify ALL 15 style presets pass playability & theory critic cleanly in both 3/4 and 4/4!
        for style_id in style_ids:
            for meter in ("3/4", "4/4"):
                plan = create_arrangement_plan(self.lead, style_id=style_id, target_meter=meter)
                score = realize_arrangement(self.lead, ArrangementSpec(plan=plan))
                report = critique_score(score)
                self.assertTrue(report.passed, f"{style_id} ({meter}) failed: {report.summary} {report.issues}")
                self.assertGreaterEqual(report.score, 90.0, f"{style_id} ({meter}) low score: {report.issues}")
                self.assertLessEqual(report.stats["max_rh_span_semitones"], 12)
                self.assertLessEqual(report.stats["max_lh_span_semitones"], 12)

        # Verify Direct Transcription strictly preserves harmony (reharmonize="none") and tempo_scale=1.0
        plan_direct = create_arrangement_plan(self.lead, style_id="direct-transcription")
        self.assertTrue(all(sec.reharmonize == "none" for sec in plan_direct.sections))
        self.assertTrue(all(sec.tempo_scale == 1.0 for sec in plan_direct.sections))

        # Verify Joe Hisaishi color reharmonization adds lush maj9 / add9 / m9 / m11 / 9sus4 extensions
        c_maj = parse_key("C major")
        self.assertEqual(_reharmonize_chord("C", "hisaishi_color", c_maj, False, 0), "Cadd9")
        self.assertEqual(_reharmonize_chord("C", "hisaishi_color", c_maj, False, 1), "Cmaj9")
        self.assertEqual(_reharmonize_chord("F", "hisaishi_color", c_maj, False, 0), "Fmaj9")
        self.assertEqual(_reharmonize_chord("Am", "hisaishi_color", c_maj, False, 0), "Am9")
        self.assertEqual(_reharmonize_chord("Am", "hisaishi_color", c_maj, False, 1), "Am11")
        self.assertEqual(_reharmonize_chord("G", "hisaishi_color", c_maj, True, 0), "G9sus4")
        self.assertEqual(_reharmonize_chord("F/G", "hisaishi_color", c_maj, True, 0), "F/G")

        # Verify extended Ghibli/Jazz chords parse cleanly with upper extensions preserved
        lydian = parse_chord("Cmaj9#11")
        self.assertIn(6, lydian.pitch_classes)  # F# (#11)
        self.assertIn(2, lydian.pitch_classes)  # D (9th)
        self.assertIn(11, lydian.pitch_classes)  # B (maj7)
        six_nine = parse_chord("G69")
        self.assertIn(4, six_nine.pitch_classes)  # E (6th)
        self.assertIn(9, six_nine.pitch_classes)  # A (9th)
        m11 = parse_chord("Bm11")
        self.assertIn(4, m11.pitch_classes)  # E (11th)
        self.assertIn(1, m11.pitch_classes)  # C# (9th)

        # Verify Bill Evans rootless Type A/B voicings omit the root and voice-lead ii -> V -> I smoothly
        v_ii = _build_bill_evans_rootless_voicing(parse_chord("Dm7"), prev_voicing=None)
        v_v = _build_bill_evans_rootless_voicing(parse_chord("G7"), prev_voicing=v_ii)
        v_i = _build_bill_evans_rootless_voicing(parse_chord("Cmaj7"), prev_voicing=v_v)
        for ch_sym, voicing in (("Dm7", v_ii), ("G7", v_v), ("Cmaj7", v_i)):
            parsed = parse_chord(ch_sym)
            pcs = {p % 12 for p in voicing}
            self.assertNotIn(parsed.root_pc, pcs, f"Bill Evans rootless {ch_sym} should omit root: {voicing}")
            self.assertLessEqual(voicing[-1] - voicing[0], 11)
        # Smooth voice leading between Dm7 -> G7 -> Cmaj7 (average voice movement <= 3 semitones)
        vl_ii_v = sum(min(abs(p - pp) for pp in v_ii) for p in v_v) / len(v_v)
        vl_v_i = sum(min(abs(p - pp) for pp in v_v) for p in v_i) / len(v_i)
        self.assertLessEqual(vl_ii_v, 3.0)
        self.assertLessEqual(vl_v_i, 3.0)

        # Verify pacing/duration audit flags compressed arrangements cleanly
        plan_waltz = create_arrangement_plan(self.lead, style_id="chopin-waltz", target_meter="3/4")
        score_waltz = realize_arrangement(self.lead, ArrangementSpec(plan=plan_waltz))
        rep_mismatch = critique_score(score_waltz, expected_duration_sec=170.0)
        codes = {i.code for i in rep_mismatch.issues}
        self.assertIn("PACING_DURATION_MISMATCH", codes)

        rep_ok = critique_score(score_waltz, expected_duration_sec=rep_mismatch.stats["estimated_duration_sec"])
        self.assertNotIn("PACING_DURATION_MISMATCH", {i.code for i in rep_ok.issues})

    def test_compact_note_dsl_and_custom_measure_override(self) -> None:
        events = parse_note_dsl("G4:1.5, Bb4:0.5, [D5+G5]:2.0, [D5,F#5,A5]:1.0, R:1.0")
        self.assertEqual(len(events), 5)
        self.assertEqual(events[2].pitches, (74, 79))
        self.assertEqual(events[3].pitches, (74, 78, 81))
        self.assertTrue(events[4].is_rest)

        plan = create_arrangement_plan(self.lead, style_id="chopin-ballade-1", add_intro=False, add_coda=False)
        spec = ArrangementSpec(
            plan=plan,
            measure_overrides={
                1: {
                    "right_hand": "G4:1.0, Bb4:1.0, [D5+G5]:2.0",
                    "dynamics": "pp",
                    "expression": "sotto voce",
                }
            },
        )
        score = realize_arrangement(self.lead, spec)
        self.assertEqual(score.measures[0].dynamics, "pp")
        self.assertEqual(score.measures[0].expression, "sotto voce")
        self.assertEqual(score.measures[0].right_hand[2].pitches, (74, 79))

    def test_critic_catches_unplayable_span_overflow_and_muddy_bass(self) -> None:
        bad_measure = ArrangedMeasure(
            number=1,
            time_signature=TimeSignature(4, 4),
            key="G minor",
            right_hand=[
                # 18-semitone unplayable chord + measure overflow (offset 3, dur 2 in 4/4)
                PianoEvent(pitches=(60, 78), offset=0.0, duration=2.0, voice=1),
                PianoEvent(pitches=(72,), offset=3.0, duration=2.0, voice=1),
            ],
            left_hand=[
                # Muddy low minor third below C3 (MIDI 36, 39)
                PianoEvent(pitches=(36, 39), offset=0.0, duration=4.0, voice=2),
            ],
        )
        bad_score = ArrangedScore(
            title="Bad Test",
            arranger="test",
            style_id="chopin-ballade-1",
            key="G minor",
            time_signature=TimeSignature(4, 4),
            tempo_bpm=100.0,
            measures=[bad_measure],
        )
        report = critique_score(bad_score)
        self.assertFalse(report.passed)
        codes = {i.code for i in report.issues}
        self.assertIn("HAND_SPAN_UNPLAYABLE", codes)
        self.assertIn("MEASURE_OVERFLOW", codes)
        self.assertIn("MUDDY_LOW_CHORD", codes)

    def test_style_aware_critic_preserves_color_and_flags_lh_monotony(self) -> None:
        from piano_arranger.models import ChordEvent

        # Lush maj7 color rub (LH F#3 against RH G4 over plain 'G' triad) should be celebrated
        # in coloristic styles (joe-hisaishi) rather than sanded down, while flagged in direct-transcription.
        color_bar = ArrangedMeasure(
            number=1,
            time_signature=TimeSignature(4, 4),
            key="G major",
            chord_symbols=[ChordEvent(symbol="G", offset=0.0)],
            right_hand=[PianoEvent(pitches=(67,), offset=0.0, duration=4.0, voice=1)],  # G4
            left_hand=[PianoEvent(pitches=(43, 54), offset=0.0, duration=4.0, voice=2)],  # G2 + F#3
        )
        hisaishi_score = ArrangedScore(
            title="Color Test",
            arranger="test",
            style_id="joe-hisaishi",
            key="G major",
            time_signature=TimeSignature(4, 4),
            tempo_bpm=72.0,
            measures=[color_bar],
        )
        direct_score = ArrangedScore(
            title="Direct Test",
            arranger="test",
            style_id="direct-transcription",
            key="G major",
            time_signature=TimeSignature(4, 4),
            tempo_bpm=72.0,
            measures=[color_bar],
        )
        rep_hisaishi = critique_score(hisaishi_score)
        rep_direct = critique_score(direct_score)
        self.assertNotIn("HARMONIC_CLASH", {i.code for i in rep_hisaishi.issues})
        self.assertIn("HARMONIC_CLASH", {i.code for i in rep_direct.issues})

        # 12 consecutive bars of non-stop dense 8th-note LH patterns should trigger LH_MOTOR_MONOTONY info
        dense_bars = [
            ArrangedMeasure(
                number=idx + 1,
                time_signature=TimeSignature(4, 4),
                key="G major",
                dynamics="mp" if idx < 6 else "mf",
                right_hand=[PianoEvent(pitches=(71,), offset=0.0, duration=4.0, voice=1)],
                left_hand=[
                    PianoEvent(pitches=(43 + (step % 4) * 3,), offset=step * 0.5, duration=0.5, voice=2)
                    for step in range(8)
                ],
            )
            for idx in range(12)
        ]
        monotony_score = ArrangedScore(
            title="Monotony Test",
            arranger="test",
            style_id="joe-hisaishi",
            key="G major",
            time_signature=TimeSignature(4, 4),
            tempo_bpm=72.0,
            measures=dense_bars,
        )
        rep_mono = critique_score(monotony_score)
        self.assertTrue(rep_mono.passed)
        self.assertIn("LH_MOTOR_MONOTONY", {i.code for i in rep_mono.issues})

    def test_cli_end_to_end_plan_and_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            spec_path = tmp_dir / "spec.json"
            xml_path = tmp_dir / "out.musicxml"
            mid_path = tmp_dir / "out.mid"
            lead_path = str(EXAMPLES_DIR / "autumn_elegy_leadsheet.json")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc1 = cli_main(["plan", lead_path, "--style", "chopin-ballade-1", "--meter", "6/4", "-o", str(spec_path)])
            self.assertEqual(rc1, 0)
            self.assertTrue(spec_path.is_file())

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(
                    ["build", lead_path, "--spec", str(spec_path), "-o", str(xml_path), "--midi", str(mid_path), "--json"]
                )
            self.assertEqual(rc2, 0)
            payload = json.loads(buf2.getvalue())
            self.assertTrue(payload["critique"]["passed"])
            self.assertTrue(xml_path.is_file())
            self.assertTrue(mid_path.is_file())


if __name__ == "__main__":
    unittest.main()
