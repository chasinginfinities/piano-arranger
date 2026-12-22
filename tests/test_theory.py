"""Tests for music theory primitives: spelling, chords, key estimation, and voice leading."""

import unittest

from piano_arranger.theory import (
    estimate_key_from_pitches,
    hand_span_semitones,
    infer_chord_from_pitches,
    note_name_to_midi,
    parse_chord,
    parse_key,
    spell_pitch,
    transpose_chord_symbol,
    voice_lead_chord,
)


class TestTheory(unittest.TestCase):
    def test_key_parsing_and_enharmonic_spelling_g_minor(self) -> None:
        gm = parse_key("G minor")
        self.assertEqual(gm.fifths, -2)
        self.assertEqual(gm.mode, "minor")
        self.assertTrue(gm.prefers_flats)

        # Bb4 (MIDI 70) -> ('B', -1, 4)
        self.assertEqual(spell_pitch(70, key=gm), ("B", -1, 4))
        # Eb5 (MIDI 75) -> ('E', -1, 5)
        self.assertEqual(spell_pitch(75, key=gm), ("E", -1, 5))
        # F#4 (MIDI 66) -> harmonic minor leading tone ('F', 1, 4), NOT Gb!
        self.assertEqual(spell_pitch(66, key=gm), ("F", 1, 4))
        # Ab4 (MIDI 68) -> Neapolitan ('A', -1, 4)
        self.assertEqual(spell_pitch(68, key=gm, chord=parse_chord("Ab/C")), ("A", -1, 4))

    def test_chord_parsing_and_slash_bass(self) -> None:
        c = parse_chord("D7/F#")
        self.assertEqual(c.root_name, "D")
        self.assertEqual(c.bass_name, "F#")
        self.assertEqual(c.bass_pc, 6)
        self.assertIn(2, c.pitch_classes)
        self.assertIn(6, c.pitch_classes)
        self.assertIn(0, c.pitch_classes)

        neap = parse_chord("Ab/C")
        self.assertEqual(neap.root_pc, 8)
        self.assertEqual(neap.bass_pc, 0)

    def test_key_estimation_and_chord_inference(self) -> None:
        # Strong G minor pitch distribution: G, Bb, D, F#, C, Eb
        pitches = [(67, 4.0), (70, 3.0), (74, 3.5), (66, 1.5), (72, 2.0), (75, 2.0), (67, 4.0)]
        est = estimate_key_from_pitches(pitches)
        self.assertEqual(est.name, "G minor")

        inferred = infer_chord_from_pitches([(55, 2.0), (58, 1.0), (62, 1.0), (67, 2.0)], est)
        self.assertEqual(inferred, "Gm")

    def test_voice_leading_respects_span_and_register(self) -> None:
        ch = parse_chord("Cm7")
        voicing = voice_lead_chord(ch, center_midi=56, max_span=10, num_voices=3, min_midi=48, max_midi=67)
        self.assertGreaterEqual(min(voicing), 48)
        self.assertLessEqual(max(voicing), 67)
        self.assertLessEqual(hand_span_semitones(voicing), 10)

    def test_transpose_chord_and_note_name(self) -> None:
        self.assertEqual(note_name_to_midi("C4"), 60)
        self.assertEqual(note_name_to_midi("G4"), 67)
        self.assertEqual(note_name_to_midi("F#5"), 78)
        cm = parse_key("C minor")
        self.assertEqual(transpose_chord_symbol("Gm/Bb", 5, cm), "Cm/Eb")


if __name__ == "__main__":
    unittest.main()
