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
