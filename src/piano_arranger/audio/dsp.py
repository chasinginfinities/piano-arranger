"""Pure-Python Musical DSP Analyzer (stdlib only): FFT, tempo/beat tracking, key, chords, and melody.

Designed to work with zero external dependencies on Python 3.9+, while also
supporting separated stems (vocals/bass/other) when Demucs is installed.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from ..models import ChordEvent, LeadSheet, MeasureLead, MelodyNote, TimeSignature
from ..theory import KeyInfo, estimate_key_from_pitches, infer_chord_from_pitches, parse_key

_FFT_CACHE: Dict[int, Tuple[List[int], List[complex], List[float]]] = {}


def _get_fft_tables(n: int) -> Tuple[List[int], List[complex], List[float]]:
    if n in _FFT_CACHE:
        return _FFT_CACHE[n]
    bits = n.bit_length() - 1
    if (1 << bits) != n:
        raise ValueError(f"FFT size must be a power of 2, got {n}")
    bitrev = [0] * n
    for i in range(n):
        rev = 0
        x = i
        for _ in range(bits):
            rev = (rev << 1) | (x & 1)
            x >>= 1
        bitrev[i] = rev
    twiddles = [cmath.exp(-2j * math.pi * k / n) for k in range(n // 2)]
    hann = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (n - 1)) for i in range(n)]
    _FFT_CACHE[n] = (bitrev, twiddles, hann)
    return bitrev, twiddles, hann


def rfft_magnitudes(frame: Sequence[float], n_fft: int = 2048) -> List[float]:
    """Compute magnitude spectrum of a real audio frame using iterative radix-2 FFT."""
    bitrev, twiddles, hann = _get_fft_tables(n_fft)
    a = [0j] * n_fft
    flen = min(len(frame), n_fft)
    for i in range(flen):
        a[bitrev[i]] = complex(frame[i] * hann[i], 0.0)

    size = 2
    while size <= n_fft:
        half = size >> 1
        step = n_fft // size
        for start in range(0, n_fft, size):
            for k in range(half):
                u = a[start + k]
                v = a[start + k + half] * twiddles[k * step]
                a[start + k] = u + v
                a[start + k + half] = u - v
        size <<= 1

    return [abs(a[k]) for k in range(n_fft // 2 + 1)]


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _bin_energy(mags: Sequence[float], hz: float, bin_hz: float) -> float:
    idx_f = hz / bin_hz
    idx = int(round(idx_f))
    n = len(mags)
    if idx <= 0 or idx >= n - 1:
        return 0.0
    # Local 3-bin peak gives robustness to slight tuning/vibrato drift
    return max(mags[idx - 1], mags[idx], mags[idx + 1])


@dataclass
class FrameFeatures:
    time_sec: float
    rms: float
    chroma: List[float]  # 12 pitch classes
    bass_chroma: List[float]  # 12 pitch classes (A1..G3)
    melody_salience: Dict[int, float]  # MIDI 57..91 -> harmonic salience


def compute_onset_envelope(
    samples: Sequence[float],
    sample_rate: int,
    hop: int = 256,
) -> Tuple[List[float], float]:
    """Compute a fast onset strength curve and its frame rate (fps)."""
    if len(samples) < hop * 2:
        return [0.0], sample_rate / float(hop)

    win = hop * 2
    rms_vals: List[float] = []
    n = len(samples)
    for pos in range(0, n - win + 1, hop):
        acc = 0.0
        for s in samples[pos : pos + win]:
            acc += s * s
        rms_vals.append(math.sqrt(acc / win))

    # Positive log-energy flux (emphasizes note attacks, including an attack right at t=0)
    onset = [0.0] * len(rms_vals)
    onset[0] = math.log1p(rms_vals[0] * 40.0)
    for i in range(1, len(rms_vals)):
        prev_e = math.log1p(rms_vals[i - 1] * 40.0)
        cur_e = math.log1p(rms_vals[i] * 40.0)
        diff = cur_e - prev_e
        onset[i] = diff if diff > 0.0 else 0.0

    # Subtract local moving average to sharpen note attacks
    radius = 6
    sharpened = [0.0] * len(onset)
    for i in range(len(onset)):
        lo = max(0, i - radius)
        hi = min(len(onset), i + radius + 1)
        avg = sum(onset[lo:hi]) / (hi - lo)
        val = onset[i] - avg * 0.75
        sharpened[i] = val if val > 0.0 else 0.0

    return sharpened, sample_rate / float(hop)


def estimate_tempo_and_beat_offset(
    samples: Sequence[float],
    sample_rate: int,
    min_bpm: float = 64.0,
    max_bpm: float = 156.0,
) -> Tuple[float, float]:
    """Estimate tempo (BPM) and first-beat phase offset (seconds) from onset autocorrelation."""
    onset, fps = compute_onset_envelope(samples, sample_rate, hop=256)
    n = len(onset)
    if n < 32 or max(onset) <= 1e-6:
        return 100.0, 0.0

    lag_min = max(4, int(round(fps * 60.0 / max_bpm)))
    lag_max = min(n // 2, int(round(fps * 60.0 / min_bpm)))
    if lag_max <= lag_min:
        return 100.0, 0.0

    # Autocorrelation with gentle log-Gaussian tempo prior centered near 102 BPM
    scores: Dict[int, float] = {}
    best_lag = lag_min
    best_score = -1.0
    for lag in range(lag_min, lag_max + 1):
        acc = 0.0
        limit = n - lag
        for i in range(limit):
            acc += onset[i] * onset[i + lag]
        norm_corr = acc / max(1, limit)
        # Add mild harmonic reinforcement (2x beat = half-note/bar alignment)
        if lag * 2 < n:
            acc2 = 0.0
            lim2 = n - lag * 2
            for i in range(lim2):
                acc2 += onset[i] * onset[i + lag * 2]
            norm_corr += 0.35 * (acc2 / max(1, lim2))

        bpm = 60.0 * fps / lag
        prior = math.exp(-0.5 * ((math.log2(bpm / 102.0)) / 0.55) ** 2)
        weighted = norm_corr * (0.65 + 0.35 * prior)
        scores[lag] = weighted
        if weighted > best_score:
            best_score = weighted
            best_lag = lag

    # Parabolic interpolation around best_lag
    refined_lag = float(best_lag)
    if best_lag - 1 in scores and best_lag + 1 in scores:
        y0, y1, y2 = scores[best_lag - 1], scores[best_lag], scores[best_lag + 1]
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-9:
            delta = 0.5 * (y0 - y2) / denom
            refined_lag = best_lag + max(-0.5, min(0.5, delta))

    bpm = round(max(min_bpm, min(max_bpm, 60.0 * fps / refined_lag)), 1)

    # Find first sounding onset to anchor beat-0 phase cleanly
    peak_onset = max(onset)
    first_active_frame = 0
    for i, v in enumerate(onset):
        if v >= peak_onset * 0.22:
            first_active_frame = i
            break

    period_frames = fps * (60.0 / bpm)
    best_phase = float(first_active_frame) % period_frames
    best_phase_score = -1.0
    steps = max(12, int(round(period_frames)))
    for s in range(steps):
        phase = s * (period_frames / steps)
        total = 0.0
        k = 0
        while True:
            idx = int(round(phase + k * period_frames))
            if idx >= n:
                break
            total += onset[idx]
            if idx > 0:
                total += 0.4 * onset[idx - 1]
            if idx + 1 < n:
                total += 0.4 * onset[idx + 1]
            k += 1
        if total > best_phase_score:
            best_phase_score = total
            best_phase = phase

    # Advance phase near first_active_frame so we skip long intro silence
    beat_offset_frames = best_phase
    while beat_offset_frames + period_frames * 0.65 < first_active_frame:
        beat_offset_frames += period_frames
    first_beat_sec = max(0.0, round(beat_offset_frames / fps, 4))
    return bpm, first_beat_sec


def extract_stft_features(
    samples: Sequence[float],
    sample_rate: int,
    n_fft: int = 2048,
    hop: Optional[int] = None,
) -> List[FrameFeatures]:
    """Compute harmonic pitch salience, bass chroma, and full chroma across audio frames."""
    n = len(samples)
    if n == 0:
        return []

    duration_sec = n / float(sample_rate)
    if hop is None:
        # 512 hop (~46ms at 11025Hz) for <= 75s clips; 1024 hop (~93ms) for longer tracks
        hop = 512 if duration_sec <= 75.0 else 1024

    bin_hz = sample_rate / float(n_fft)
    nyquist = sample_rate / 2.0

    # Precompute MIDI pitch fundamental and harmonic frequencies (MIDI 33..91)
    midi_freqs: Dict[int, Tuple[float, float, float, float]] = {
        p: (_midi_to_hz(p), _midi_to_hz(p) * 2.0, _midi_to_hz(p) * 3.0, _midi_to_hz(p) * 4.0)
        for p in range(33, 92)
    }

    features: List[FrameFeatures] = []
    # Pad tail so short clips still produce frames
    padded = list(samples)
    if len(padded) < n_fft:
        padded.extend([0.0] * (n_fft - len(padded)))

    for pos in range(0, len(padded) - n_fft + 1, hop):
        frame = padded[pos : pos + n_fft]
        rms = math.sqrt(sum(x * x for x in frame) / n_fft)
        time_sec = (pos + n_fft * 0.25) / float(sample_rate)

        chroma = [0.0] * 12
        bass_chroma = [0.0] * 12
        mel_sal: Dict[int, float] = {}

        if rms > 0.004:
            mags = rfft_magnitudes(frame, n_fft=n_fft)
            for p, (f1, f2, f3, f4) in midi_freqs.items():
                e1 = _bin_energy(mags, f1, bin_hz)
                if e1 <= 1e-6:
                    continue
                # Clamped harmonic summation: prevents sub-harmonic ghosts when f1 is weak
                e2 = _bin_energy(mags, f2, bin_hz) if f2 < nyquist else 0.0
                e3 = _bin_energy(mags, f3, bin_hz) if f3 < nyquist else 0.0
                e4 = _bin_energy(mags, f4, bin_hz) if f4 < nyquist else 0.0
                sal = e1 + 0.48 * min(e1 * 2.2, e2) + 0.26 * min(e1 * 2.0, e3) + 0.14 * min(e1 * 1.8, e4)

                pc = p % 12
                if 36 <= p <= 83:
                    chroma[pc] += sal
                if 33 <= p <= 55:
                    bass_chroma[pc] += sal
                if 57 <= p <= 91:
                    mel_sal[p] = sal

        features.append(
            FrameFeatures(
                time_sec=time_sec,
                rms=rms,
                chroma=chroma,
                bass_chroma=bass_chroma,
                melody_salience=mel_sal,
            )
        )
    return features


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    da = math.sqrt(sum(x * x for x in a))
    db = math.sqrt(sum(y * y for y in b))
    if da <= 1e-9 or db <= 1e-9:
        return 1.0
    return num / (da * db)


def _infer_chord_from_chroma(
    chroma: Sequence[float],
    bass_chroma: Sequence[float],
    key: KeyInfo,
) -> str:
    """Convert 12-bin chroma + bass chroma into weighted pitches for theory.infer_chord_from_pitches."""
    total = sum(chroma)
    if total <= 1e-6:
        return infer_chord_from_pitches([], key)
    max_c = max(chroma)
    # Suppress low noise floor (< 18% of dominant pitch class) so overtones don't confuse triads
    weighted: List[Tuple[int, float]] = []
    bass_peak = max(bass_chroma) if bass_chroma else 0.0
    bass_pc = bass_chroma.index(bass_peak) if bass_peak > 1e-6 else -1
    for pc, w in enumerate(chroma):
        if w >= max_c * 0.22:
            # Put detected bass PC in octave 3 so infer_chord_from_pitches sees it as lowest pitch
            midi_p = (48 + pc) if pc == bass_pc else (60 + pc)
            boost = w + (0.35 * bass_chroma[pc] if pc == bass_pc else 0.0)
            weighted.append((midi_p, boost))
    return infer_chord_from_pitches(weighted, key)


def analyze_audio_to_leadsheet(
    samples: Sequence[float],
    sample_rate: int,
    title: str,
    composer: Optional[str] = None,
    source: Optional[str] = None,
    time_signature: Optional[TimeSignature] = None,
    tempo_override: Optional[float] = None,
    key_override: Optional[str] = None,
    quantize_grid: float = 0.5,
    melody_samples: Optional[Sequence[float]] = None,
    melody_sample_rate: Optional[int] = None,
    bass_samples: Optional[Sequence[float]] = None,
    vocal_tracker: str = "auto",  # "auto", "pyin", "yin", "skyline"
) -> LeadSheet:
    """Extract a structured LeadSheet (tempo, key, measure chords, vocal-first melody) from audio.

    When an isolated vocal stem (`melody_samples`, e.g. from Demucs) is supplied,
    uses dedicated monophonic vocal F0 tracking (`pYIN` via librosa or built-in `YIN`)
    for every measure where the singer is active, and automatically falls back to
    the instrumental skyline melody during purely instrumental measures (intros/outros).
    """
    ts = time_signature or TimeSignature(4, 4)
    if not samples:
        return LeadSheet(
            title=title,
            key=key_override or "C major",
            tempo_bpm=tempo_override or 100.0,
            time_signature=ts,
            measures=[],
            composer=composer,
            source=source,
        )

    est_bpm, first_beat_sec = estimate_tempo_and_beat_offset(samples, sample_rate)
    bpm = float(tempo_override) if tempo_override is not None else est_bpm
    if tempo_override is not None:
        # Still align beat phase to first strong sound
        onset, fps = compute_onset_envelope(samples, sample_rate, hop=256)
        peak_o = max(onset) if onset else 0.0
        first_beat_sec = 0.0
        for i, v in enumerate(onset):
            if v >= peak_o * 0.25:
                first_beat_sec = round(i / fps, 4)
                break

    harmony_feats = extract_stft_features(samples, sample_rate)
    mel_feats = extract_stft_features(melody_samples, sample_rate) if melody_samples is not None else harmony_feats
    bass_feats = extract_stft_features(bass_samples, sample_rate) if bass_samples is not None else harmony_feats

    onset_env, onset_fps = compute_onset_envelope(
        melody_samples if melody_samples is not None else samples,
        sample_rate,
        hop=256,
    )
    onset_peak = max(onset_env) if onset_env else 1.0

    # Global key estimation from summed chroma
    if key_override:
        key_info = parse_key(key_override)
    else:
        global_chroma = [0.0] * 12
        for f in harmony_feats:
            for pc in range(12):
                global_chroma[pc] += f.chroma[pc]
        key_info = estimate_key_from_pitches([(60 + pc, w) for pc, w in enumerate(global_chroma) if w > 0])

    sec_per_beat = 60.0 / max(30.0, bpm)
    measure_q = ts.measure_quarters
    measure_sec = measure_q * sec_per_beat
    total_sec = len(samples) / float(sample_rate)

    # Trim trailing silent measures
    active_end_sec = total_sec
    for f in reversed(harmony_feats):
        if f.rms > 0.012:
            active_end_sec = min(total_sec, f.time_sec + 0.35)
            break

    usable_sec = max(measure_sec * 0.5, active_end_sec - first_beat_sec)
    num_measures = max(1, int(round(usable_sec / measure_sec)))

    # Vocal-first monophonic F0 melody extraction when an isolated vocal stem is provided
    vocal_by_measure: Optional[Dict[int, List[MelodyNote]]] = None
    if melody_samples is not None and vocal_tracker != "skyline":
        from .vocal import extract_vocal_notes, quantize_vocal_notes_to_measures

        v_sr = melody_sample_rate or sample_rate
        vocal_events, _used_tracker = extract_vocal_notes(
            melody_samples,
            sample_rate=v_sr,
            backend=vocal_tracker,
        )
        vocal_by_measure = quantize_vocal_notes_to_measures(
            vocal_events,
            tempo_bpm=bpm,
            first_beat_sec=first_beat_sec,
            measure_quarters=measure_q,
            num_measures=num_measures,
            quantize_grid=quantize_grid,
        )

    def sum_chroma_window(feats: Sequence[FrameFeatures], t0: float, t1: float, use_bass: bool = False) -> List[float]:
        acc = [0.0] * 12
        for f in feats:
            if t0 <= f.time_sec < t1:
                src_vec = f.bass_chroma if use_bass else f.chroma
                for pc in range(12):
                    acc[pc] += src_vec[pc]
        return acc

    def pick_melody_pitch(t0: float, t1: float, prev_pitch: Optional[int]) -> Optional[int]:
        agg: Dict[int, float] = {}
        rms_max = 0.0
        for f in mel_feats:
            if t0 <= f.time_sec < t1:
                rms_max = max(rms_max, f.rms)
                for p, s in f.melody_salience.items():
                    agg[p] = agg.get(p, 0.0) + s
        if rms_max < 0.012 or not agg:
            return None

        # Only consider candidates with substantial salience (>= 55% of strongest pitch in slot)
        top_sal = max(agg.values())
        if top_sal <= 1e-6:
            return None
        threshold = top_sal * 0.55

        # Prefer singing / piano skyline register (C4..C6) with smooth melodic continuity
        best_p: Optional[int] = None
        best_score = -1e9
        for p, s in agg.items():
            if s < threshold:
                continue
            # Slight skyline lift for higher melody notes above inner accompaniment
            skyline_bonus = 1.0 + 0.018 * max(0, p - 60)
            # Gentle penalty for extreme low/high overtones
            if p > 86:
                skyline_bonus *= 0.80
            # Penalize harmonic overtone octave (if p-12 is significantly stronger, p is likely 2nd harmonic)
            if (p - 12) in agg and agg[p - 12] > s * 1.15:
                skyline_bonus *= 0.60
            continuity = 1.0
            if prev_pitch is not None:
                dist = abs(p - prev_pitch)
                if dist <= 5:
                    continuity = 1.12
                elif dist <= 10:
                    continuity = 1.02
                elif dist >= 14:
                    continuity = 0.84
            score = s * skyline_bonus * continuity
            if score > best_score:
                best_score = score
                best_p = p
        return best_p

    def has_fresh_onset(t_sec: float) -> bool:
        idx = int(round(t_sec * onset_fps))
        lo = max(0, idx - 2)
        hi = min(len(onset_env), idx + 3)
        if lo >= hi:
            return False
        return max(onset_env[lo:hi]) >= onset_peak * 0.28

    measures: List[MeasureLead] = []
    prev_mel_pitch: Optional[int] = None
    last_chord = _infer_chord_from_chroma([1.0 if i == key_info.tonic_pc else 0.0 for i in range(12)], [0.0] * 12, key_info)

    steps_per_bar = max(1, int(round(measure_q / quantize_grid)))
    step_q = measure_q / steps_per_bar

    for m_idx in range(1, num_measures + 1):
        m_t0 = first_beat_sec + (m_idx - 1) * measure_sec
        m_t1 = m_t0 + measure_sec
        m_mid = m_t0 + measure_sec * 0.5

        c_full = sum_chroma_window(harmony_feats, m_t0, m_t1)
        b_full = sum_chroma_window(bass_feats, m_t0, m_t1, use_bass=True)
        c1 = sum_chroma_window(harmony_feats, m_t0, m_mid)
        c2 = sum_chroma_window(harmony_feats, m_mid, m_t1)
        b1 = sum_chroma_window(bass_feats, m_t0, m_mid, use_bass=True)
        b2 = sum_chroma_window(bass_feats, m_mid, m_t1, use_bass=True)

        if sum(c_full) <= 1e-6:
            chords = [ChordEvent(symbol=last_chord, offset=0.0)]
        else:
            sim = _cosine_similarity(c1, c2)
            sym_full = _infer_chord_from_chroma(c_full, b_full, key_info)
            if sim < 0.78 and sum(c1) > 1e-5 and sum(c2) > 1e-5:
                sym1 = _infer_chord_from_chroma(c1, b1, key_info)
                sym2 = _infer_chord_from_chroma(c2, b2, key_info)
                if sym1 != sym2:
                    chords = [
                        ChordEvent(symbol=sym1, offset=0.0),
                        ChordEvent(symbol=sym2, offset=round(measure_q * 0.5, 4)),
                    ]
                    last_chord = sym2
                else:
                    chords = [ChordEvent(symbol=sym_full, offset=0.0)]
                    last_chord = sym_full
            else:
                chords = [ChordEvent(symbol=sym_full, offset=0.0)]
                last_chord = sym_full

        # Vocal-first melody: use isolated singer F0 notes whenever active; fall back to instrumental skyline
        if vocal_by_measure is not None and vocal_by_measure.get(m_idx):
            melody = vocal_by_measure[m_idx]
            prev_mel_pitch = melody[-1].pitch
        else:
            slot_pitches: List[Optional[int]] = []
            slot_onsets: List[bool] = []
            for s_idx in range(steps_per_bar):
                st0 = m_t0 + s_idx * step_q * sec_per_beat
                st1 = m_t0 + (s_idx + 1) * step_q * sec_per_beat
                p = pick_melody_pitch(st0, st1, prev_mel_pitch)
                slot_pitches.append(p)
                slot_onsets.append(has_fresh_onset(st0))
                if p is not None:
                    prev_mel_pitch = p

            melody = []
            i = 0
            while i < len(slot_pitches):
                p = slot_pitches[i]
                if p is None:
                    i += 1
                    continue
                j = i + 1
                while j < len(slot_pitches) and slot_pitches[j] == p and not slot_onsets[j]:
                    j += 1
                off_q = round(i * step_q, 4)
                dur_q = round((j - i) * step_q, 4)
                melody.append(MelodyNote(pitch=p, offset=off_q, duration=dur_q, velocity=82))
                i = j

        measures.append(MeasureLead(number=m_idx, chords=chords, melody=melody))

    return LeadSheet(
        title=title,
        key=key_info.name,
        tempo_bpm=bpm,
        time_signature=ts,
        measures=measures,
        composer=composer,
        source=source,
    )


def synthesize_leadsheet_samples(
    lead: LeadSheet,
    sample_rate: int = 11025,
) -> List[float]:
    """Synthesize a warm harmonic piano-like audio waveform from a LeadSheet (great for demos & tests)."""
    from ..theory import choose_bass_pitch, parse_chord, voice_lead_chord

    sec_per_q = 60.0 / max(30.0, lead.tempo_bpm)
    measure_q = lead.time_signature.measure_quarters
    total_sec = len(lead.measures) * measure_q * sec_per_q + 0.6
    total_samples = max(1, int(round(total_sec * sample_rate)))
    buf = [0.0] * total_samples

    def add_piano_note(midi_p: int, start_sec: float, dur_sec: float, amp: float) -> None:
        freq = _midi_to_hz(midi_p)
        s0 = max(0, int(round(start_sec * sample_rate)))
        n_samp = max(1, int(round((dur_sec + 0.08) * sample_rate)))
        s1 = min(total_samples, s0 + n_samp)
        attack = max(1, int(0.012 * sample_rate))
        decay_rate = 3.2 / max(0.15, dur_sec)
        two_pi_f = 2.0 * math.pi * freq / sample_rate
        nyq = sample_rate * 0.48
        has_h2 = freq * 2.0 < nyq
        has_h3 = freq * 3.0 < nyq
        for idx in range(s0, s1):
            k = idx - s0
            t = k / float(sample_rate)
            env = (k / float(attack)) if k < attack else math.exp(-decay_rate * t)
            if idx > s1 - attack:
                env *= (s1 - idx) / float(attack)
            phase = two_pi_f * k
            val = math.sin(phase)
            if has_h2:
                val += 0.35 * math.sin(phase * 2.0)
            if has_h3:
                val += 0.15 * math.sin(phase * 3.0)
            buf[idx] += amp * env * val

    prev_voicing: Optional[Sequence[int]] = None
    for m_idx, m in enumerate(lead.measures):
        m_start = m_idx * measure_q * sec_per_q
        # Melody (brighter, stronger amplitude)
        for n in m.melody:
            if n.pitch is None:
                continue
            add_piano_note(n.pitch, m_start + n.offset * sec_per_q, n.duration * sec_per_q, amp=0.34)

        # Accompaniment chords (warm tenor + bass root)
        sorted_chords = sorted(m.chords, key=lambda c: c.offset)
        for c_idx, c in enumerate(sorted_chords):
            parsed = parse_chord(c.symbol)
            next_off = sorted_chords[c_idx + 1].offset if c_idx + 1 < len(sorted_chords) else measure_q
            dur_s = max(0.1, (next_off - c.offset) * sec_per_q)
            c_start = m_start + c.offset * sec_per_q
            bass = choose_bass_pitch(parsed.bass_pc, low=36, high=47)
            voicing = voice_lead_chord(parsed, center_midi=54, max_span=9, num_voices=3, prev_voicing=prev_voicing, min_midi=48, max_midi=62)
            prev_voicing = voicing
            add_piano_note(bass, c_start, dur_s, amp=0.18)
            for vp in voicing:
                add_piano_note(vp, c_start, dur_s, amp=0.11)

    # Normalize gently to -1 dBFS
    peak = max((abs(x) for x in buf), default=1.0)
    if peak > 0.9:
        scale = 0.88 / peak
        buf = [x * scale for x in buf]
    return buf
