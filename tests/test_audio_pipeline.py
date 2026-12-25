"""Tests for MVP 2 audio ingestion: URL/Spotify resolvers, DSP analysis, afconvert decoding, and CLI."""

import io
import json
import math
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from piano_arranger.audio.dsp import (
    analyze_audio_to_leadsheet,
    estimate_tempo_and_beat_offset,
    rfft_magnitudes,
    synthesize_leadsheet_samples,
)
from piano_arranger.audio.pipeline import AudioIngestOptions, get_audio_tool_status, ingest_audio
from piano_arranger.audio.sources import (
    find_afconvert,
    is_audio_file,
    is_spotify_url,
    is_youtube_url,
    normalize_spotify_url,
    resolve_spotify_metadata,
    write_mono_wav,
)
from piano_arranger.cli import main as cli_main
from piano_arranger.models import LeadSheet

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


class TestAudioPipeline(unittest.TestCase):
    def setUp(self) -> None:
        data = json.loads((EXAMPLES_DIR / "autumn_elegy_leadsheet.json").read_text(encoding="utf-8"))
        self.lead = LeadSheet.from_dict(data)

    def test_url_and_file_classification(self) -> None:
        self.assertTrue(is_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"))
        self.assertTrue(is_youtube_url("https://youtu.be/dQw4w9WgXcQ"))
        self.assertTrue(is_youtube_url("https://music.youtube.com/watch?v=abc123"))
        self.assertFalse(is_youtube_url("song.mp3"))

        self.assertTrue(is_spotify_url("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT"))
        self.assertTrue(is_spotify_url("spotify:track:4cOdK2wGLETKBW3PvgPWqT"))
        self.assertEqual(
            normalize_spotify_url("spotify:track:4cOdK2wGLETKBW3PvgPWqT"),
            "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT",
        )

        self.assertTrue(is_audio_file("recording.mp3"))
        self.assertTrue(is_audio_file("/tmp/demo.m4a"))
        self.assertTrue(is_audio_file("piano.wav"))
        self.assertFalse(is_audio_file("song.mid"))
        self.assertFalse(is_audio_file("https://youtu.be/abc"))

    def test_spotify_oembed_resolution_mocked(self) -> None:
        fake_resp = mock.MagicMock()
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.read.return_value = json.dumps(
            {"title": "Clair de Lune", "author_name": "Claude Debussy"}
        ).encode("utf-8")

        with mock.patch("urllib.request.urlopen", return_value=fake_resp):
            meta = resolve_spotify_metadata("spotify:track:12345abc")
        self.assertEqual(meta["title"], "Clair de Lune")
        self.assertEqual(meta["artist"], "Claude Debussy")
        self.assertIn("Clair de Lune", meta["search_query"])

    def test_rfft_peak_at_a4_440hz(self) -> None:
        sr = 11025
        n_fft = 2048
        samples = [math.sin(2.0 * math.pi * 440.0 * i / sr) for i in range(n_fft)]
        mags = rfft_magnitudes(samples, n_fft=n_fft)
        peak_bin = max(range(1, len(mags)), key=lambda k: mags[k])
        peak_hz = peak_bin * (sr / float(n_fft))
        self.assertAlmostEqual(peak_hz, 440.0, delta=6.0)

    def test_dsp_extracts_tempo_key_chords_and_melody_from_audio(self) -> None:
        sr = 11025
        samples = synthesize_leadsheet_samples(self.lead, sample_rate=sr)

        est_bpm, first_beat = estimate_tempo_and_beat_offset(samples, sr)
        self.assertAlmostEqual(est_bpm, 92.0, delta=6.0)
        self.assertLess(first_beat, 0.5)

        extracted = analyze_audio_to_leadsheet(
            samples=samples,
            sample_rate=sr,
            title="Autumn Elegy Audio",
        )
        self.assertEqual(extracted.key, "G minor")
        self.assertGreaterEqual(len(extracted.measures), 14)
        self.assertLessEqual(len(extracted.measures), 18)

        # Bar 1 should open on G minor and contain melodic notes near G4..D5
        bar1_chords = [c.symbol for c in extracted.measures[0].chords]
        self.assertIn("Gm", bar1_chords)
        bar1_pitches = [n.pitch for n in extracted.measures[0].melody if n.pitch is not None]
        self.assertTrue(any(p in (67, 70, 74) for p in bar1_pitches), f"Unexpected bar 1 melody: {bar1_pitches}")

        # Verify harmonic diversity across the piece (Eb / Cm / D / Gm all appear)
        all_chords = {c.symbol for m in extracted.measures for c in m.chords}
        self.assertIn("Gm", all_chords)
        self.assertTrue(any(sym.startswith("Cm") for sym in all_chords), f"Missing Cm in {all_chords}")
        self.assertTrue(any(sym.startswith("Eb") for sym in all_chords), f"Missing Eb in {all_chords}")

    def test_ingest_and_arrange_cli_from_wav_and_m4a(self) -> None:
        sr = 11025
        samples = synthesize_leadsheet_samples(self.lead, sample_rate=sr)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            wav_path = tmp_dir / "autumn.wav"
            write_mono_wav(samples, sr, wav_path)

            # Test slicing via ingest_audio
            res_slice = ingest_audio(
                str(wav_path),
                options=AudioIngestOptions(start_sec=0.0, duration_sec=11.0, use_stems="never", backend="dsp"),
            )
            self.assertEqual(res_slice.backend_used, "dsp")
            self.assertEqual(res_slice.leadsheet.key, "G minor")
            self.assertLessEqual(len(res_slice.leadsheet.measures), 6)

            # If macOS afconvert is present, encode to compressed AAC .m4a and ingest THAT!
            audio_target = wav_path
            afconvert = find_afconvert()
            if afconvert:
                m4a_path = tmp_dir / "autumn.m4a"
                proc = subprocess.run(
                    [afconvert, "-f", "m4af", "-d", "aac", str(wav_path), str(m4a_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode == 0 and m4a_path.is_file():
                    audio_target = m4a_path

            lead_out = tmp_dir / "extracted.json"
            mid_out = tmp_dir / "extracted.mid"
            xml_out = tmp_dir / "arranged.musicxml"

            buf1 = io.StringIO()
            with redirect_stdout(buf1):
                rc1 = cli_main(
                    ["ingest", str(audio_target), "--no-stems", "-o", str(lead_out), "--save-midi", str(mid_out), "--json"]
                )
            self.assertEqual(rc1, 0)
            ing_payload = json.loads(buf1.getvalue())
            self.assertEqual(ing_payload["leadsheet"]["key"], "G minor")
            self.assertTrue(lead_out.is_file())
            self.assertTrue(mid_out.is_file())

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(
                    [
                        "arrange",
                        str(audio_target),
                        "--no-stems",
                        "--style",
                        "chopin-ballade-1",
                        "--meter",
                        "6/4",
                        "-o",
                        str(xml_out),
                        "--json",
                    ]
                )
            self.assertEqual(rc2, 0)
            arr_payload = json.loads(buf2.getvalue())
            self.assertTrue(arr_payload["critique"]["passed"])
            self.assertTrue(xml_out.is_file())

    def test_vocal_yin_tracks_sung_melody_with_vibrato(self) -> None:
        from piano_arranger.audio.vocal import extract_vocal_notes, quantize_vocal_notes_to_measures

        # Synthesize a 4-note monophonic singing phrase (G4, Bb4, C5, Eb5) with natural +-25 cent vibrato!
        sr = 11025
        target_pitches = [67, 70, 72, 75]
        samples = []
        for midi_p in target_pitches:
            base_hz = 440.0 * (2.0 ** ((midi_p - 69.0) / 12.0))
            n_samp = int(0.5 * sr)
            phase = 0.0
            for i in range(n_samp):
                t = i / float(sr)
                # 5.5 Hz vocal vibrato (+-0.25 semitone) + subtle harmonic formants
                vib_hz = base_hz * (2.0 ** (0.25 * math.sin(2.0 * math.pi * 5.5 * t) / 12.0))
                phase += 2.0 * math.pi * vib_hz / sr
                env = min(1.0, i / 150.0) * min(1.0, (n_samp - i) / 150.0)
                val = env * (0.65 * math.sin(phase) + 0.25 * math.sin(2.0 * phase) + 0.10 * math.sin(3.0 * phase))
                samples.append(val)

        events, used = extract_vocal_notes(samples, sr, backend="yin")
        self.assertEqual(used, "yin")
        extracted_pitches = [e.pitch for e in events]
        self.assertEqual(extracted_pitches, target_pitches)

        by_bar = quantize_vocal_notes_to_measures(
            events, tempo_bpm=120.0, first_beat_sec=0.0, measure_quarters=4.0, num_measures=2, quantize_grid=0.25
        )
        self.assertEqual([n.pitch for n in by_bar[1]], target_pitches)

    def test_elastic_beat_grid_tracks_rubato_and_roundtrips(self) -> None:
        from piano_arranger.audio.beats import BeatGrid, track_elastic_beats

        # Build a beat grid with realistic tempo drift (108 BPM -> 96 BPM)
        beats = [0.0]
        for i in range(12):
            bpm = 108.0 if i < 6 else 96.0
            beats.append(round(beats[-1] + 60.0 / bpm, 4))
        grid = BeatGrid(beat_times=beats, tempo_bpm=102.0, tracker_used="librosa")
        self.assertAlmostEqual(grid.sec_to_quarter(beats[6]), 6.0, places=3)
        self.assertAlmostEqual(grid.quarter_to_sec(6.5), 0.5 * (beats[6] + beats[7]), places=3)

        # JSON roundtrip
        rebuilt = BeatGrid.from_dict(grid.to_dict())
        self.assertEqual(rebuilt.beat_times, grid.beat_times)

        # Pure-Python DP beat tracker on synthesized audio
        sr = 11025
        samples = synthesize_leadsheet_samples(self.lead, sample_rate=sr)
        dp_grid = track_elastic_beats(samples, sr, backend="dsp_dp")
        self.assertEqual(dp_grid.tracker_used, "dsp_dp")
        self.assertAlmostEqual(dp_grid.tempo_bpm, 92.0, delta=6.0)
        self.assertGreater(len(dp_grid.beat_times), 40)

    def test_smart_quantizer_removes_vocal_rubato_lag_scoops_and_sixteenth_stutters(self) -> None:
        from piano_arranger.audio.beats import BeatGrid
        from piano_arranger.audio.quantize import QuantizeOptions, quantize_leadsheet, quantize_transcription
        from piano_arranger.audio.transcription import RawChordSegment, RawNote, RawTranscription
        from piano_arranger.models import ChordEvent, MeasureLead, MelodyNote, TimeSignature

        # Simulate a 3/4 waltz melody (6 smooth eighths/bar) sung +0.14 beats behind the beat with rubato jitter
        # plus a short vocal pitch scoop (B4 -> C5) before beat 1 of bar 1!
        pitches = [72, 75, 77, 79, 77, 75, 71, 75, 77, 79, 77, 75]
        jitter = [0.02, -0.03, 0.04, 0.05, -0.02, 0.01, 0.03, -0.01, 0.04, 0.02, -0.03, 0.02]
        lag = 0.14
        raw_notes = [
            # Brief 0.13-beat vocal scoop a semitone below C5 right before note 0
            RawNote(pitch=71, start_sec=0.0, end_sec=0.07, start_q=0.01, end_q=0.14, velocity=62, confidence=0.7),
        ]
        for idx, (p, jit) in enumerate(zip(pitches, jitter)):
            q0 = idx * 0.5 + lag + jit
            q1 = (idx + 1) * 0.5 + lag + jit - 0.04
            raw_notes.append(
                RawNote(pitch=p, start_sec=q0 * 0.55, end_sec=q1 * 0.55, start_q=q0, end_q=q1, velocity=80, confidence=0.95)
            )

        raw = RawTranscription(
            title="Rubato Waltz Test",
            key="Eb major",
            time_signature=TimeSignature(3, 4),
            duration_sec=4.0,
            num_measures=2,
            beat_grid=BeatGrid.uniform(108.0, 4.0),
            vocal_notes=raw_notes,
            chords=[
                RawChordSegment(measure=1, offset_q=0.0, symbol="Abmaj7"),
                RawChordSegment(measure=2, offset_q=0.0, symbol="Abm"),
            ],
            stems_used=True,
            vocal_tracker_used="pyin",
        )

        res = quantize_transcription(raw, options=QuantizeOptions(mode="smart", vocal_lag_mode="auto"))
        self.assertGreaterEqual(res.report.scoops_absorbed, 1)
        self.assertGreater(res.report.estimated_global_lag_beats, 0.05)
        self.assertEqual(res.report.offbeat_sixteenths_after, 0)
        bar1_offsets = [n.offset for n in res.leadsheet.measures[0].melody]
        bar1_pitches = [n.pitch for n in res.leadsheet.measures[0].melody]
        self.assertEqual(bar1_offsets, [0.0, 0.5, 1.0, 1.5, 2.0, 2.5])
        self.assertEqual(bar1_pitches, [72, 75, 77, 79, 77, 75])

        # Also test quantize_leadsheet directly on an existing shaky 16th-shifted bar (like Bar 10 rubato drift)
        shaky = LeadSheet(
            title="Shaky Bar Test",
            key="Eb major",
            tempo_bpm=108.0,
            time_signature=TimeSignature(3, 4),
            measures=[
                MeasureLead(
                    number=1,
                    section="Pre-Chorus",
                    chords=[ChordEvent("Abmaj7", 0.0)],
                    melody=[
                        MelodyNote(72, 0.0, 0.75, 70),
                        MelodyNote(75, 0.75, 0.5, 70),
                        MelodyNote(77, 1.25, 0.5, 72),
                        MelodyNote(79, 1.75, 0.75, 74),
                        MelodyNote(77, 2.5, 0.5, 70),
                    ],
                )
            ],
        )
        cleaned = quantize_leadsheet(shaky, options=QuantizeOptions(mode="smart"))
        self.assertEqual(cleaned.report.offbeat_sixteenths_before, 3)
        self.assertEqual(cleaned.report.offbeat_sixteenths_after, 0)
        self.assertEqual(cleaned.leadsheet.measures[0].section, "Pre-Chorus")
        self.assertEqual([n.pitch for n in cleaned.leadsheet.measures[0].melody], [72, 75, 77, 79, 77])

    def test_staged_cli_extract_quantize_preview(self) -> None:
        sr = 11025
        samples = synthesize_leadsheet_samples(self.lead, sample_rate=sr)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            wav_path = tmp_dir / "autumn.wav"
            write_mono_wav(samples, sr, wav_path)

            raw_out = tmp_dir / "raw_transcription.json"
            beats_out = tmp_dir / "beats.json"
            lead_out = tmp_dir / "leadsheet.json"
            prev_xml = tmp_dir / "leadsheet_preview.musicxml"

            b1 = io.StringIO()
            with redirect_stdout(b1):
                rc1 = cli_main(
                    [
                        "extract",
                        str(wav_path),
                        "--no-stems",
                        "--beat-backend",
                        "dsp_dp",
                        "--beats-out",
                        str(beats_out),
                        "-o",
                        str(raw_out),
                        "--json",
                    ]
                )
            self.assertEqual(rc1, 0)
            self.assertTrue(raw_out.is_file())
            self.assertTrue(beats_out.is_file())

            b2 = io.StringIO()
            with redirect_stdout(b2):
                rc2 = cli_main(
                    ["quantize", str(raw_out), "--mode", "smart", "-o", str(lead_out), "--json"]
                )
            self.assertEqual(rc2, 0)
            q_payload = json.loads(b2.getvalue())
            self.assertEqual(q_payload["input_kind"], "raw_transcription")
            self.assertEqual(q_payload["leadsheet"]["key"], "G minor")
            self.assertTrue(lead_out.is_file())

            b3 = io.StringIO()
            with redirect_stdout(b3):
                rc3 = cli_main(["preview", str(lead_out), "-o", str(prev_xml), "--json"])
            self.assertEqual(rc3, 0)
            self.assertTrue(prev_xml.is_file())
            self.assertTrue(prev_xml.with_suffix(".mid").is_file())

    def test_phase_auditor_and_chord_aware_quantizer_fix_half_beat_drift(self) -> None:
        from piano_arranger.audio.beats import BeatGrid
        from piano_arranger.audio.quantize import (
            QuantizeOptions,
            audit_phase_alignment,
            quantize_leadsheet,
            quantize_transcription,
        )
        from piano_arranger.audio.transcription import RawChordSegment, RawNote, RawTranscription
        from piano_arranger.models import ChordEvent, MeasureLead, MelodyNote, TimeSignature

        # 1. Chord-aware Viterbi snaps an anticipated defining chord tone (B4 at 2.78 before Abm)
        #    onto beat 1 (3.0 = bar 2 beat 0.0) instead of stranding it in bar 1!
        raw = RawTranscription(
            title="Chord Magnet Test",
            key="Eb major",
            time_signature=TimeSignature(3, 4),
            duration_sec=4.0,
            num_measures=2,
            beat_grid=BeatGrid.uniform(108.0, 4.0),
            vocal_notes=[
                RawNote(72, 0.0, 0.27, 0.00, 0.48, 80, 0.95),  # C5 on Abmaj7
                RawNote(75, 0.28, 0.55, 0.50, 0.98, 80, 0.95),  # Eb5
                RawNote(77, 0.56, 0.82, 1.00, 1.48, 80, 0.95),  # F5
                RawNote(79, 0.83, 1.10, 1.50, 1.98, 80, 0.95),  # G5
                RawNote(77, 1.11, 1.38, 2.00, 2.45, 80, 0.95),  # F5
                RawNote(71, 1.54, 1.85, 2.78, 3.45, 80, 0.95),  # B4 anticipated -0.22q before Abm!
                RawNote(75, 1.95, 2.22, 3.52, 3.98, 80, 0.95),  # Eb5
            ],
            chords=[
                RawChordSegment(measure=1, offset_q=0.0, symbol="Abmaj7"),
                RawChordSegment(measure=2, offset_q=0.0, symbol="Abm"),
            ],
            stems_used=True,
            vocal_tracker_used="pyin",
        )
        q_res = quantize_transcription(raw, options=QuantizeOptions(mode="smart", vocal_lag_mode="none", align_harmony=True))
        self.assertEqual(q_res.leadsheet.measures[1].melody[0].pitch, 71)
        self.assertEqual(q_res.leadsheet.measures[1].melody[0].offset, 0.0)

        # 2. Phase auditor detects BOTH a half-beat clash (A5 on Bb7 -> Bb5 at 0.5) AND a +0.5q motif shift
        shifted = LeadSheet(
            title="Half-Beat Shift Test",
            key="Eb major",
            tempo_bpm=108.0,
            time_signature=TimeSignature(3, 4),
            measures=[
                MeasureLead(1, [ChordEvent("Abmaj7")], [MelodyNote(72, 0.0, 0.5), MelodyNote(75, 0.5, 0.5), MelodyNote(77, 1.0, 0.5), MelodyNote(79, 1.5, 0.5), MelodyNote(77, 2.0, 0.5), MelodyNote(75, 2.5, 0.5)]),
                MeasureLead(2, [ChordEvent("Abm")], [MelodyNote(71, 0.0, 0.5), MelodyNote(75, 0.5, 0.5), MelodyNote(77, 1.0, 0.5), MelodyNote(79, 1.5, 0.5), MelodyNote(77, 2.0, 0.5), MelodyNote(75, 2.5, 0.5)]),
                # Bar 3: recurring motif shifted +0.5 beats late!
                MeasureLead(3, [ChordEvent("Eb/G")], [MelodyNote(75, 0.0, 0.5), MelodyNote(70, 0.5, 0.5), MelodyNote(75, 1.0, 0.5), MelodyNote(77, 1.5, 0.5), MelodyNote(79, 2.0, 0.5), MelodyNote(77, 2.5, 0.5)]),
                # Bar 4: A5 (maj7 clash!) on beat 1 of Bb7 while root Bb5 is half a beat late at 0.5!
                MeasureLead(4, [ChordEvent("Bb7")], [MelodyNote(81, 0.0, 0.5), MelodyNote(82, 0.5, 2.5)]),
            ],
        )
        issues = audit_phase_alignment(shifted)
        codes = {i.code for i in issues}
        self.assertIn("DOWNBEAT_PHASE_SHIFT", codes)
        self.assertIn("MOTIF_PHASE_MISMATCH", codes)

        fixed_res = quantize_leadsheet(shifted, options=QuantizeOptions(mode="strict", auto_fix_phase=True))
        self.assertGreaterEqual(fixed_res.report.phase_fixes_applied, 2)
        self.assertEqual(fixed_res.leadsheet.measures[3].melody[0].pitch, 82)  # Bb5 snapped cleanly onto beat 1!
        self.assertEqual(fixed_res.leadsheet.measures[3].melody[0].offset, 0.0)
        self.assertEqual(fixed_res.report.phase_issues, [])

        # 3. Verify `audit-phase` CLI subcommand
        with tempfile.TemporaryDirectory() as tmp:
            lp = Path(tmp) / "shifted.json"
            fp = Path(tmp) / "fixed.json"
            lp.write_text(json.dumps(shifted.to_dict()), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["audit-phase", str(lp), "--fix", "-o", str(fp), "--grid", "0.5", "--json"])
            self.assertEqual(rc, 0)
            out_data = json.loads(buf.getvalue())
            self.assertGreaterEqual(out_data["fixes_applied"], 2)
            self.assertEqual(out_data["issues_count"], 0)
            self.assertTrue(fp.is_file())

    def test_audio_status_command(self) -> None:
        st = get_audio_tool_status()
        self.assertIsInstance(st.can_decode_local_audio, bool)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["audio-status", "--json"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertIn("can_decode_local_audio", parsed)


if __name__ == "__main__":
    unittest.main()
