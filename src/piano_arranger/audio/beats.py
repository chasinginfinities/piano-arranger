"""Elastic beat tracking and rubato tempo-curve modeling (`beats.json`).

Maps continuous wall-clock audio timestamps (seconds) into elastic beat-relative
quarter-note coordinates so natural singer/pianist rubato and tempo drift are
absorbed *before* symbolic quantization.

Uses `librosa.beat.beat_track` when installed, and falls back to a pure-Python
Ellis (2007) dynamic programming beat tracker so the zero-dependency stdlib path
also tracks real tempo fluctuations.
"""

from __future__ import annotations

import bisect
import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .dsp import compute_onset_envelope, estimate_tempo_and_beat_offset
from .vocal import has_librosa


def _median(vals: Sequence[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    return s[mid] if n % 2 == 1 else 0.5 * (s[mid - 1] + s[mid])


@dataclass
class BeatGrid:
    """Elastic sequence of quarter-note beat timestamps covering an audio recording."""

    beat_times: List[float]  # Seconds for quarter-note beat 0, 1, 2, ... (beat 0 = start of measure 1)
    tempo_bpm: float  # Representative global/median BPM
    beat_quarters: float = 1.0  # Quarter-note duration per beat step (1.0 for x/4, 0.5 or 1.0)
    tracker_used: str = "dsp_dp"  # "librosa", "dsp_dp", or "uniform"
    local_tempos: List[float] = field(default_factory=list)  # Smoothed local BPM per beat

    @property
    def first_beat_sec(self) -> float:
        return self.beat_times[0] if self.beat_times else 0.0

    @property
    def sec_per_quarter(self) -> float:
        return 60.0 / max(30.0, self.tempo_bpm)

    def sec_to_quarter(self, t_sec: float) -> float:
        """Convert wall-clock seconds to continuous beat-relative quarter notes (0.0 = bar 1 beat 1)."""
        bt = self.beat_times
        bq = self.beat_quarters
        if len(bt) < 2:
            t0 = bt[0] if bt else 0.0
            return (t_sec - t0) / self.sec_per_quarter

        if t_sec <= bt[0]:
            dt0 = max(1e-4, bt[1] - bt[0])
            return ((t_sec - bt[0]) / dt0) * bq

        if t_sec >= bt[-1]:
            dtn = max(1e-4, bt[-1] - bt[-2])
            return (len(bt) - 1) * bq + ((t_sec - bt[-1]) / dtn) * bq

        idx = bisect.bisect_right(bt, t_sec) - 1
        idx = max(0, min(len(bt) - 2, idx))
        dt = max(1e-4, bt[idx + 1] - bt[idx])
        frac = (t_sec - bt[idx]) / dt
        return (idx + frac) * bq

    def quarter_to_sec(self, q: float) -> float:
        """Convert continuous quarter-note beat position back to wall-clock seconds."""
        bt = self.beat_times
        bq = self.beat_quarters
        if len(bt) < 2:
            t0 = bt[0] if bt else 0.0
            return t0 + q * self.sec_per_quarter

        bf = q / bq
        if bf <= 0.0:
            dt0 = max(1e-4, bt[1] - bt[0])
            return bt[0] + bf * dt0
        if bf >= len(bt) - 1:
            dtn = max(1e-4, bt[-1] - bt[-2])
            return bt[-1] + (bf - (len(bt) - 1)) * dtn

        idx = int(math.floor(bf))
        frac = bf - idx
        return bt[idx] + frac * (bt[idx + 1] - bt[idx])

    def measure_window_sec(self, measure_num: int, measure_quarters: float) -> Tuple[float, float]:
        """Return (start_sec, end_sec) for 1-indexed measure_num along the elastic grid."""
        q0 = (measure_num - 1) * measure_quarters
        q1 = measure_num * measure_quarters
        return self.quarter_to_sec(q0), self.quarter_to_sec(q1)

    def measure_tempo_bpm(self, measure_num: int, measure_quarters: float) -> float:
        """Return effective local BPM across 1-indexed measure_num."""
        t0, t1 = self.measure_window_sec(measure_num, measure_quarters)
        dt = max(1e-3, t1 - t0)
        return round(measure_quarters * 60.0 / dt, 1)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BeatGrid":
        return cls(
            beat_times=[float(x) for x in data.get("beat_times", [])],
            tempo_bpm=float(data.get("tempo_bpm", 100.0)),
            beat_quarters=float(data.get("beat_quarters", 1.0)),
            tracker_used=str(data.get("tracker_used", "uniform")),
            local_tempos=[float(x) for x in data.get("local_tempos", [])],
        )

    def save_json(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return p

    @classmethod
    def load_json(cls, path: str | Path) -> "BeatGrid":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def uniform(
        cls,
        tempo_bpm: float,
        duration_sec: float,
        first_beat_sec: float = 0.0,
        beat_quarters: float = 1.0,
    ) -> "BeatGrid":
        """Construct a constant-tempo BeatGrid."""
        spb = (60.0 / max(30.0, tempo_bpm)) * beat_quarters
        beats: List[float] = []
        t = max(0.0, first_beat_sec)
        while t <= duration_sec + spb * 0.5:
            beats.append(round(t, 4))
            t += spb
        if len(beats) < 2:
            beats = [round(first_beat_sec, 4), round(first_beat_sec + spb, 4)]
        return cls(
            beat_times=beats,
            tempo_bpm=round(float(tempo_bpm), 2),
            beat_quarters=beat_quarters,
            tracker_used="uniform",
            local_tempos=[round(float(tempo_bpm), 1)] * len(beats),
        )


def _compute_local_tempos(beat_times: Sequence[float], beat_quarters: float, fallback_bpm: float) -> List[float]:
    n = len(beat_times)
    if n < 2:
        return [round(fallback_bpm, 1)] * n
    raw: List[float] = []
    for i in range(n - 1):
        dt = max(1e-3, beat_times[i + 1] - beat_times[i])
        bpm = (60.0 * beat_quarters) / dt
        raw.append(max(30.0, min(240.0, bpm)))
    raw.append(raw[-1])
    # 5-beat moving median for smooth, musically usable rubato tempo curve
    smoothed: List[float] = []
    for i in range(n):
        lo = max(0, i - 2)
        hi = min(n, i + 3)
        smoothed.append(round(_median(raw[lo:hi]), 1))
    return smoothed


def _regularize_beat_times(
    raw_beats: Sequence[float],
    target_bpm: float,
    first_active_sec: float,
    total_sec: float,
) -> Tuple[List[float], float]:
    """Clean raw beat timestamps: fill dropped beats, remove double-triggers, cover full track."""
    spb = 60.0 / max(30.0, target_bpm)
    cleaned = sorted(t for t in raw_beats if 0.0 <= t <= total_sec + spb)
    if len(cleaned) < 2:
        grid = BeatGrid.uniform(target_bpm, total_sec, first_beat_sec=first_active_sec)
        return grid.beat_times, target_bpm

    # Filter double-triggers (< 0.55 * spb) and interpolate dropped beats (> 1.55 * spb)
    merged: List[float] = [cleaned[0]]
    for t in cleaned[1:]:
        gap = t - merged[-1]
        if gap < spb * 0.55:
            continue
        if gap > spb * 1.55:
            steps = max(2, int(round(gap / spb)))
            for k in range(1, steps):
                merged.append(merged[-1] + gap / steps)
        merged.append(t)

    # Recompute median beat spacing from real tracked intervals
    diffs = [merged[i + 1] - merged[i] for i in range(len(merged) - 1) if spb * 0.6 <= (merged[i + 1] - merged[i]) <= spb * 1.45]
    med_spb = _median(diffs) if diffs else spb
    est_bpm = round(60.0 / max(1e-4, med_spb), 2)

    # Trim leading silent beats way before the first active musical sound
    while len(merged) > 2 and merged[0] + med_spb * 0.65 < first_active_sec:
        merged.pop(0)

    # Extrapolate backward if tracking started after first_active_sec
    while merged[0] - med_spb * 0.65 >= max(0.0, first_active_sec):
        prev_t = merged[0] - med_spb
        if prev_t < 0.0:
            break
        merged.insert(0, prev_t)

    # Extrapolate forward to cover tail / fading outro cleanly
    while merged[-1] + med_spb * 0.65 < total_sec:
        merged.append(merged[-1] + med_spb)

    return [round(t, 4) for t in merged], est_bpm


def _track_beats_librosa(
    samples: Sequence[float],
    sample_rate: int,
    tempo_override: Optional[float],
    min_bpm: float,
    max_bpm: float,
) -> Tuple[List[float], float]:
    """Run librosa spectral-flux onset strength + DP elastic beat tracker."""
    import librosa
    import numpy as np

    y = np.asarray(samples, dtype=np.float32)
    hop = 256 if sample_rate <= 16000 else 512
    onset_env = librosa.onset.onset_strength(y=y, sr=sample_rate, hop_length=hop)
    if onset_env.size < 8 or float(np.max(onset_env)) <= 1e-6:
        return [], tempo_override or 100.0

    # Use mild tightness (80) so real romantic/vocal rubato is followed smoothly!
    kwargs: Dict[str, Any] = {
        "onset_envelope": onset_env,
        "sr": sample_rate,
        "hop_length": hop,
        "tightness": 80,
        "trim": False,
        "units": "time",
    }
    if tempo_override is not None:
        kwargs["bpm"] = float(tempo_override)
    else:
        kwargs["start_bpm"] = 104.0

    tempo_raw, beat_times = librosa.beat.beat_track(**kwargs)
    tempo_arr = np.asarray(tempo_raw, dtype=float).ravel()
    bpm = float(tempo_arr[0]) if tempo_arr.size > 0 and not math.isnan(float(tempo_arr[0])) else (tempo_override or 100.0)

    # Fold octave tempo ambiguities into [min_bpm, max_bpm] when tempo isn't explicitly forced
    if tempo_override is None:
        while bpm < min_bpm and bpm * 2.0 <= max_bpm * 1.1:
            bpm *= 2.0
        while bpm > max_bpm and bpm * 0.5 >= min_bpm * 0.9:
            bpm *= 0.5
        if abs(bpm - (float(tempo_arr[0]) if tempo_arr.size else bpm)) > 1.0:
            kwargs["bpm"] = bpm
            _, beat_times = librosa.beat.beat_track(**kwargs)

    return [float(t) for t in beat_times], round(bpm, 2)


def _track_beats_dp_pure(
    samples: Sequence[float],
    sample_rate: int,
    tempo_override: Optional[float],
    min_bpm: float,
    max_bpm: float,
    tightness: float = 120.0,
) -> Tuple[List[float], float]:
    """Zero-dependency pure-Python Ellis (2007) dynamic programming elastic beat tracker."""
    onset, fps = compute_onset_envelope(samples, sample_rate, hop=256)
    n = len(onset)
    est_bpm, first_beat_sec = estimate_tempo_and_beat_offset(
        samples, sample_rate, min_bpm=min_bpm, max_bpm=max_bpm
    )
    bpm = float(tempo_override) if tempo_override is not None else est_bpm
    if n < 16 or max(onset) <= 1e-6:
        return [first_beat_sec], bpm

    period = fps * (60.0 / max(30.0, bpm))
    lo_lag = max(2, int(round(period * 0.55)))
    hi_lag = max(lo_lag + 1, int(round(period * 1.75)))

    # Normalize onset envelope for balanced penalty scaling
    peak_o = max(onset)
    norm_onset = [o / peak_o for o in onset]

    # Precompute log-Gaussian transition penalty table
    penalties = {
        lag: -tightness * (math.log(lag / period) ** 2)
        for lag in range(lo_lag, hi_lag + 1)
    }

    score = [0.0] * n
    back = [-1] * n
    for t in range(n):
        best_prev = 0.0
        best_idx = -1
        for lag in range(lo_lag, min(t, hi_lag) + 1):
            p = t - lag
            cand = score[p] + penalties[lag]
            if best_idx == -1 or cand > best_prev:
                best_prev = cand
                best_idx = p
        score[t] = norm_onset[t] + (best_prev if best_idx != -1 else 0.0)
        back[t] = best_idx

    # Backtrack from strongest end beat in final 2 beat periods
    tail_start = max(0, n - int(round(period * 2.0)))
    cur = max(range(tail_start, n), key=lambda i: score[i])
    frames: List[int] = []
    while cur >= 0:
        frames.append(cur)
        cur = back[cur]
    frames.reverse()
    beat_times = [f / fps for f in frames]
    return beat_times, round(bpm, 2)


def track_elastic_beats(
    samples: Sequence[float],
    sample_rate: int,
    tempo_override: Optional[float] = None,
    min_bpm: float = 64.0,
    max_bpm: float = 156.0,
    backend: str = "auto",  # "auto", "librosa", "dsp_dp", "uniform"
) -> BeatGrid:
    """Track an elastic quarter-note BeatGrid from accompaniment/mix audio."""
    total_sec = len(samples) / float(sample_rate) if samples and sample_rate > 0 else 0.0
    if not samples or total_sec < 0.2:
        return BeatGrid.uniform(tempo_override or 100.0, max(1.0, total_sec))

    # Locate first strong musical onset so intro silence isn't counted as phantom bars
    onset, fps = compute_onset_envelope(samples, sample_rate, hop=256)
    peak_o = max(onset) if onset else 0.0
    first_active_sec = 0.0
    if peak_o > 1e-6:
        for i, v in enumerate(onset):
            if v >= peak_o * 0.22:
                first_active_sec = round(i / fps, 4)
                break

    if backend == "uniform":
        est_bpm, fb = estimate_tempo_and_beat_offset(samples, sample_rate, min_bpm=min_bpm, max_bpm=max_bpm)
        bpm = float(tempo_override) if tempo_override is not None else est_bpm
        return BeatGrid.uniform(bpm, total_sec, first_beat_sec=first_active_sec if tempo_override else fb)

    use_librosa = backend == "librosa" or (backend == "auto" and has_librosa())
    if use_librosa:
        raw_beats, bpm = _track_beats_librosa(
            samples, sample_rate, tempo_override=tempo_override, min_bpm=min_bpm, max_bpm=max_bpm
        )
        tracker_used = "librosa"
    else:
        raw_beats, bpm = _track_beats_dp_pure(
            samples, sample_rate, tempo_override=tempo_override, min_bpm=min_bpm, max_bpm=max_bpm
        )
        tracker_used = "dsp_dp"

    target_bpm = float(tempo_override) if tempo_override is not None else bpm
    beat_times, refined_bpm = _regularize_beat_times(
        raw_beats, target_bpm=target_bpm, first_active_sec=first_active_sec, total_sec=total_sec
    )
    final_bpm = round(float(tempo_override), 2) if tempo_override is not None else refined_bpm
    local_tempos = _compute_local_tempos(beat_times, beat_quarters=1.0, fallback_bpm=final_bpm)

    return BeatGrid(
        beat_times=beat_times,
        tempo_bpm=final_bpm,
        beat_quarters=1.0,
        tracker_used=tracker_used,
        local_tempos=local_tempos,
    )


def align_beat_grid_to_downbeats(
    grid: BeatGrid,
    harmony_feats: Sequence[Any],
    measure_quarters: float,
    min_bars: int = 8,
    min_flux_ratio: float = 1.35,
) -> Tuple[BeatGrid, float]:
    """Align BeatGrid barline phase (0.0, 0.5, 1.0, ...) to accompaniment harmonic-change flux.

    Detects when an elastic beat tracker locked half a beat off (+0.5q) or onto a
    non-downbeat beat (e.g. beat 2 or 3 in 3/4) by comparing chroma cosine-distance
    across candidate barline boundaries. Returns (aligned_grid, applied_shift_quarters).
    """
    if len(grid.beat_times) < int(measure_quarters * min_bars) or len(harmony_feats) < 16:
        return grid, 0.0

    feat_times = [f.time_sec for f in harmony_feats]

    def chroma_flux_at(t_sec: float) -> float:
        idx = bisect.bisect_left(feat_times, t_sec)
        lo = max(0, idx - 4)
        hi = min(len(harmony_feats), idx + 4)
        if idx - lo < 2 or hi - idx < 2:
            return 0.0
        before = [0.0] * 12
        after = [0.0] * 12
        for f in harmony_feats[lo:idx]:
            for pc in range(12):
                before[pc] += f.chroma[pc]
        for f in harmony_feats[idx:hi]:
            for pc in range(12):
                after[pc] += f.chroma[pc]
        nb = math.sqrt(sum(x * x for x in before))
        na = math.sqrt(sum(x * x for x in after))
        if nb <= 1e-8 or na <= 1e-8:
            return 0.0
        cos_sim = sum(x * y for x, y in zip(before, after)) / (nb * na)
        return max(0.0, 1.0 - cos_sim)

    num_bars = min(64, int((len(grid.beat_times) - 1) * grid.beat_quarters // measure_quarters))
    if num_bars < min_bars:
        return grid, 0.0

    steps = max(2, int(round(measure_quarters * 2)))  # 0.5-beat resolution across 1 measure
    flux_by_phase: Dict[float, float] = {}
    for s in range(steps):
        delta_q = round(s * 0.5, 2)
        vals = [chroma_flux_at(grid.quarter_to_sec(b * measure_quarters + delta_q)) for b in range(num_bars)]
        flux_by_phase[delta_q] = sum(vals) / max(1, len(vals))

    base_flux = flux_by_phase.get(0.0, 0.0)
    best_delta, best_flux = max(flux_by_phase.items(), key=lambda kv: kv[1])
    if best_delta == 0.0 or best_flux < max(0.015, base_flux * min_flux_ratio):
        return grid, 0.0

    # Shift every beat timestamp forward by best_delta quarter-notes along the elastic curve
    total_q = (len(grid.beat_times) - 1) * grid.beat_quarters
    shifted_times: List[float] = []
    q = best_delta
    while q <= total_q + 1e-4:
        shifted_times.append(round(grid.quarter_to_sec(q), 4))
        q += grid.beat_quarters

    if len(shifted_times) < 2:
        return grid, 0.0

    local_tempos = _compute_local_tempos(shifted_times, grid.beat_quarters, grid.tempo_bpm)
    aligned = BeatGrid(
        beat_times=shifted_times,
        tempo_bpm=grid.tempo_bpm,
        beat_quarters=grid.beat_quarters,
        tracker_used=grid.tracker_used,
        local_tempos=local_tempos,
    )
    return aligned, best_delta

