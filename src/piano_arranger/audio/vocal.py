"""Monophonic vocal F0 pitch tracking (librosa pYIN + pure-Python YIN) and note segmentation.

Designed specifically for isolated vocal stems (`vocals.wav` from Demucs) so
sung melodies—including vibrato, legato pitch transitions, and repeated
syllables—are transcribed accurately without orchestral bleed.
"""

from __future__ import annotations

import importlib.util
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from ..models import MelodyNote


@dataclass
class VocalNoteEvent:
    """A discrete sung note in continuous time before beat-grid quantization."""

    pitch: int  # MIDI pitch
    start_sec: float
    end_sec: float
    velocity: int = 80
    confidence: float = 1.0


def has_librosa() -> bool:
    return importlib.util.find_spec("librosa") is not None


def _median(vals: Sequence[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    return s[mid] if n % 2 == 1 else 0.5 * (s[mid - 1] + s[mid])


def _trimmed_median_pitch(midi_vals: Sequence[float]) -> int:
    """Take median of middle 60% of a note's pitch trajectory to ignore scoop/release drift."""
    if not midi_vals:
        return 60
    n = len(midi_vals)
    if n >= 5:
        lo = int(n * 0.2)
        hi = max(lo + 1, int(n * 0.8))
        core = midi_vals[lo:hi]
    else:
        core = list(midi_vals)
    return int(round(_median(core)))


def _track_f0_pyin(
    samples: Sequence[float],
    sample_rate: int,
    fmin_hz: float = 130.81,  # C3
    fmax_hz: float = 1046.50,  # C6
    hop_length: int = 256,
) -> Tuple[List[float], List[Optional[float]], List[float], List[float]]:
    """Run librosa probabilistic YIN (Viterbi-smoothed monophonic vocal F0 tracker)."""
    import librosa
    import numpy as np

    y = np.asarray(samples, dtype=np.float32)
    if y.size < 512:
        return [], [], [], []

    frame_length = 2048 if sample_rate >= 16000 else 1024
    f0, voiced_flag, voiced_probs = librosa.pyin(
        y,
        fmin=fmin_hz,
        fmax=fmax_hz,
        sr=sample_rate,
        frame_length=frame_length,
        hop_length=hop_length,
        fill_na=np.nan,
    )
    rms = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length)[0]
    times = librosa.times_like(f0, sr=sample_rate, hop_length=hop_length)

    n = min(len(times), len(f0), len(voiced_flag), len(voiced_probs), len(rms))
    out_times: List[float] = []
    out_midi: List[Optional[float]] = []
    out_probs: List[float] = []
    out_rms: List[float] = []
    for i in range(n):
        out_times.append(float(times[i]))
        out_rms.append(float(rms[i]))
        prob = float(voiced_probs[i]) if not math.isnan(float(voiced_probs[i])) else 0.0
        out_probs.append(prob)
        hz = float(f0[i])
        if bool(voiced_flag[i]) and not math.isnan(hz) and hz > 0:
            out_midi.append(69.0 + 12.0 * math.log2(hz / 440.0))
        else:
            out_midi.append(None)
    return out_times, out_midi, out_probs, out_rms


def _track_f0_yin_pure(
    samples: Sequence[float],
    sample_rate: int,
    fmin_hz: float = 130.81,
    fmax_hz: float = 1046.50,
    hop_length: int = 256,
    threshold: float = 0.20,
) -> Tuple[List[float], List[Optional[float]], List[float], List[float]]:
    """Zero-dependency pure-Python YIN (CMNDF) monophonic vocal pitch tracker."""
    n = len(samples)
    tau_min = max(2, int(sample_rate / fmax_hz))
    tau_max = max(tau_min + 2, int(sample_rate / fmin_hz))
    win = max(tau_max * 2, 512)
    if n < win:
        return [], [], [], []

    out_times: List[float] = []
    out_midi: List[Optional[float]] = []
    out_probs: List[float] = []
    out_rms: List[float] = []

    half_w = win // 2
    for pos in range(0, n - win + 1, hop_length):
        frame = samples[pos : pos + win]
        rms = math.sqrt(sum(x * x for x in frame[:half_w]) / half_w)
        out_times.append((pos + half_w * 0.5) / float(sample_rate))
        out_rms.append(rms)

        if rms < 0.008:
            out_midi.append(None)
            out_probs.append(0.0)
            continue

        # Difference function d(tau)
        diff = [0.0] * (tau_max + 1)
        for tau in range(1, tau_max + 1):
            acc = 0.0
            for j in range(half_w):
                d = frame[j] - frame[j + tau]
                acc += d * d
            diff[tau] = acc

        # Cumulative mean normalized difference function (CMNDF)
        cmndf = [1.0] * (tau_max + 1)
        running_sum = 0.0
        for tau in range(1, tau_max + 1):
            running_sum += diff[tau]
            cmndf[tau] = (diff[tau] * tau / running_sum) if running_sum > 1e-12 else 1.0

        # Pick first local minimum below threshold
        chosen_tau: Optional[int] = None
        for tau in range(tau_min, tau_max):
            if cmndf[tau] < threshold:
                while tau + 1 < tau_max and cmndf[tau + 1] < cmndf[tau]:
                    tau += 1
                chosen_tau = tau
                break

        if chosen_tau is None:
            # Fallback to global minimum if reasonably periodic
            best_t = min(range(tau_min, tau_max + 1), key=lambda t: cmndf[t])
            if cmndf[best_t] < threshold * 1.4:
                chosen_tau = best_t

        if chosen_tau is None:
            out_midi.append(None)
            out_probs.append(0.0)
            continue

        # Parabolic interpolation around chosen_tau
        refined = float(chosen_tau)
        if 1 < chosen_tau < tau_max:
            y0, y1, y2 = cmndf[chosen_tau - 1], cmndf[chosen_tau], cmndf[chosen_tau + 1]
            denom = y0 - 2.0 * y1 + y2
            if abs(denom) > 1e-9:
                refined = chosen_tau + max(-0.5, min(0.5, 0.5 * (y0 - y2) / denom))

        hz = sample_rate / refined
        out_midi.append(69.0 + 12.0 * math.log2(hz / 440.0))
        out_probs.append(max(0.0, min(1.0, 1.0 - cmndf[chosen_tau])))

    return out_times, out_midi, out_probs, out_rms


def extract_vocal_notes(
    samples: Sequence[float],
    sample_rate: int,
    backend: str = "auto",  # "auto", "pyin", "yin"
    min_note_sec: float = 0.09,
    pitch_change_semitones: float = 0.72,
    prob_threshold: float = 0.20,
    fmin_hz: float = 130.81,
    fmax_hz: float = 1046.50,
) -> Tuple[List[VocalNoteEvent], str]:
    """Track monophonic vocal F0 and segment into discrete sung notes (vibrato-averaged)."""
    use_pyin = backend == "pyin" or (backend == "auto" and has_librosa())
    hop = 256 if sample_rate >= 16000 else 128

    if use_pyin:
        times, raw_midi, probs, rms_vals = _track_f0_pyin(
            samples, sample_rate, fmin_hz=fmin_hz, fmax_hz=fmax_hz, hop_length=hop
        )
        used = "pyin"
    else:
        times, raw_midi, probs, rms_vals = _track_f0_yin_pure(
            samples, sample_rate, fmin_hz=fmin_hz, fmax_hz=fmax_hz, hop_length=hop
        )
        used = "yin"

    if not times:
        return [], used

    peak_rms = max(rms_vals) if rms_vals else 1.0
    rms_floor = max(0.006, peak_rms * 0.045)  # ~ -27 dB noise gate for clean vocal phrasing
    dt = (times[1] - times[0]) if len(times) > 1 else (hop / float(sample_rate))

    # Gate unvoiced / quiet frames
    gated: List[Optional[float]] = []
    for m, p, r in zip(raw_midi, probs, rms_vals):
        if m is not None and p >= prob_threshold and r >= rms_floor:
            gated.append(m)
        else:
            gated.append(None)

    # 5-frame median filter over voiced pitch trajectory to remove transient glitch frames
    smoothed: List[Optional[float]] = list(gated)
    n = len(gated)
    for i in range(n):
        if gated[i] is None:
            continue
        nbrs = [gated[j] for j in range(max(0, i - 2), min(n, i + 3)) if gated[j] is not None]
        if len(nbrs) >= 3:
            smoothed[i] = _median(nbrs)

    # Detect local vocal energy re-attacks (for repeated notes on the same pitch!)
    reattack = [False] * n
    for i in range(3, n - 2):
        prev_min = min(rms_vals[i - 3 : i])
        cur_max = max(rms_vals[i : i + 3])
        if prev_min > 1e-6 and cur_max > rms_floor * 2.0 and cur_max / prev_min >= 2.15:
            # Avoid firing twice within 140ms
            if not any(reattack[max(0, i - int(0.14 / max(dt, 1e-4))) : i]):
                reattack[i] = True

    # Segment continuous F0 contour into discrete notes
    notes: List[VocalNoteEvent] = []
    seg_start: Optional[int] = None
    seg_pitches: List[float] = []
    seg_probs: List[float] = []
    seg_rms: List[float] = []
    gap_frames = 0
    max_gap_frames = max(1, int(round(0.055 / max(dt, 1e-4))))

    def flush(end_idx: int) -> None:
        nonlocal seg_start, seg_pitches, seg_probs, seg_rms
        if seg_start is None or not seg_pitches:
            seg_start = None
            seg_pitches = []
            seg_probs = []
            seg_rms = []
            return
        t0 = times[seg_start]
        t1 = times[min(n - 1, end_idx)] + dt
        if t1 - t0 >= min_note_sec:
            midi_int = _trimmed_median_pitch(seg_pitches)
            if 45 <= midi_int <= 96:
                norm_amp = min(1.0, max(seg_rms) / max(1e-6, peak_rms))
                vel = int(round(52 + 58 * math.sqrt(norm_amp)))
                notes.append(
                    VocalNoteEvent(
                        pitch=midi_int,
                        start_sec=t0,
                        end_sec=t1,
                        velocity=max(46, min(114, vel)),
                        confidence=round(sum(seg_probs) / len(seg_probs), 3),
                    )
                )
        seg_start = None
        seg_pitches = []
        seg_probs = []
        seg_rms = []

    for i in range(n):
        m = smoothed[i]
        if m is None:
            if seg_start is not None:
                gap_frames += 1
                if gap_frames > max_gap_frames:
                    flush(i - gap_frames)
                    gap_frames = 0
            continue

        gap_frames = 0
        if seg_start is None:
            seg_start = i
            seg_pitches = [m]
            seg_probs = [probs[i]]
            seg_rms = [rms_vals[i]]
            continue

        cur_med = _median(seg_pitches[-8:])
        pitch_jumped = abs(m - cur_med) >= pitch_change_semitones
        same_pitch_reattack = reattack[i] and (times[i] - times[seg_start]) >= 0.16

        if pitch_jumped or same_pitch_reattack:
            flush(i - 1)
            seg_start = i
            seg_pitches = [m]
            seg_probs = [probs[i]]
            seg_rms = [rms_vals[i]]
        else:
            seg_pitches.append(m)
            seg_probs.append(probs[i])
            seg_rms.append(rms_vals[i])

    if seg_start is not None:
        flush(n - 1)

    return notes, used


def quantize_vocal_notes_to_measures(
    notes: Sequence[VocalNoteEvent],
    tempo_bpm: float,
    first_beat_sec: float,
    measure_quarters: float,
    num_measures: int,
    quantize_grid: float = 0.25,
) -> Dict[int, List[MelodyNote]]:
    """Quantize continuous-time VocalNoteEvents onto 1-indexed measure grids cleanly."""
    sec_per_q = 60.0 / max(30.0, tempo_bpm)
    by_measure: Dict[int, List[MelodyNote]] = {m: [] for m in range(1, num_measures + 1)}

    def snap(q: float) -> float:
        return round(round(q / quantize_grid) * quantize_grid, 4)

    for ev in notes:
        q_start = snap((ev.start_sec - first_beat_sec) / sec_per_q)
        q_end = snap((ev.end_sec - first_beat_sec) / sec_per_q)
        if q_end <= 0.0:
            continue
        q_start = max(0.0, q_start)
        if q_end <= q_start:
            q_end = round(q_start + quantize_grid, 4)

        # Split cleanly across barlines
        cur = q_start
        while cur < q_end - 1e-4:
            m_idx = int((cur + 1e-6) // measure_quarters) + 1
            if m_idx > num_measures:
                break
            bar_start = (m_idx - 1) * measure_quarters
            bar_end = m_idx * measure_quarters
            seg_end = min(q_end, bar_end)
            off = round(cur - bar_start, 4)
            dur = round(seg_end - cur, 4)
            if dur >= quantize_grid * 0.5:
                by_measure[m_idx].append(
                    MelodyNote(pitch=ev.pitch, offset=off, duration=dur, velocity=ev.velocity)
                )
            cur = seg_end

    # Resolve any tiny quantized overlaps within each bar so every measure is cleanly monophonic
    for m_idx, m_notes in by_measure.items():
        if not m_notes:
            continue
        m_notes.sort(key=lambda x: (x.offset, -x.duration))
        cleaned: List[MelodyNote] = []
        for cur in m_notes:
            if not cleaned:
                cleaned.append(cur)
                continue
            prev = cleaned[-1]
            if abs(cur.offset - prev.offset) < 1e-3:
                # Keep longer / stronger note at identical onset
                if cur.duration > prev.duration:
                    cleaned[-1] = cur
                continue
            if prev.offset + prev.duration > cur.offset + 1e-3:
                prev.duration = round(max(quantize_grid, cur.offset - prev.offset), 4)
            if prev.offset + prev.duration <= cur.offset + 1e-3:
                cleaned.append(cur)
        # Clamp final note to measure boundary
        for item in cleaned:
            item.duration = round(min(item.duration, measure_quarters - item.offset), 4)
        by_measure[m_idx] = [item for item in cleaned if item.duration >= quantize_grid * 0.5]

    return by_measure
