"""Stage-4 rubato-aware metrical quantization, chord-aware alignment & phase-drift auditing.

Solves BOTH fine-grained rubato jitter AND half-beat / one-beat phase drift:

1. Vocal lag estimation & compensation (global + gentle local phrase centering)
2. Vocal pitch scoop / glide absorption (< 0.22 beats stepping into a longer target)
3. Chord-aware, metrically weighted 1D Viterbi (DP) onset quantization — uses chord
   changes as harmonic magnets so beat-1 chord tones anticipated by -0.25q or dragged
   by +0.20q snap cleanly onto beat 1 instead of drifting half a beat off
4. Harmonic-downbeat & cross-section motif phase-drift auditor (`audit_phase_alignment`)
   + optional automatic phrase phase correction (`--fix-phase`)
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from ..models import ChordEvent, LeadSheet, MeasureLead, MelodyNote
from ..theory import ParsedChord, parse_chord
from .transcription import RawNote, RawTranscription


def _median(vals: Sequence[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    return s[mid] if n % 2 == 1 else 0.5 * (s[mid - 1] + s[mid])


def _percentile(vals: Sequence[float], pct: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, int(round((len(s) - 1) * pct))))
    return s[idx]


def _is_offbeat_sixteenth(q: float) -> bool:
    """True when q sits on an odd 16th-note subdivision (0.25, 0.75, 1.25, ...)."""
    rem = abs((q * 2.0) - round(q * 2.0))
    return rem > 0.15


def _metrical_slot_penalty(
    g: float,
    raw_dur: float,
    penalty_16th: float,
    penalty_16th_short: float,
    short_16th_threshold: float,
    penalty_eighth: float,
) -> float:
    """Lower penalty = stronger metrical position (beat < eighth < off-eighth 16th)."""
    if abs(g - round(g)) < 1e-3:
        return 0.0
    if abs(g * 2.0 - round(g * 2.0)) < 1e-3:
        return penalty_eighth
    return penalty_16th_short if raw_dur <= short_16th_threshold else penalty_16th


def _chord_tone_fit(
    pitch: int,
    chord: Optional[ParsedChord],
    prev_chord: Optional[ParsedChord] = None,
) -> float:
    """Score how well a melody pitch fits a downbeat chord (higher = better)."""
    if chord is None:
        return 0.0
    pc = pitch % 12
    if pc in chord.pitch_classes:
        # Newly introduced defining tone (e.g. B on Abm, A on Gbdim7, Bb on Bb7) gets extra weight!
        is_fresh = prev_chord is not None and pc not in prev_chord.pitch_classes
        return 3.0 if is_fresh else 2.0

    # Gentle jazz/romantic tensions: major 9th (+2) and major 13th (+9) on non-diminished chords
    iv = (pc - chord.root_pc) % 12
    if chord.quality not in ("dim", "dim7", "hdim7") and iv in (2, 9):
        return 0.4

    # Harsh semitone clash against chord root or 3rd (e.g. A natural on Bb7, F on Gbdim7)
    clash_pcs = {
        (chord.root_pc - 1) % 12,
        (chord.root_pc + 1) % 12,
    }
    if pc in clash_pcs:
        return -2.6
    return -1.8


@dataclass
class PhaseIssue:
    """A detected half-beat or full-beat rhythmic phase drift in a bar or phrase."""

    measure: int  # 1-indexed start bar
    end_measure: int  # 1-indexed end bar (inclusive)
    code: str  # "DOWNBEAT_PHASE_SHIFT" or "MOTIF_PHASE_MISMATCH"
    suggested_shift_beats: float  # Shift to apply to melody onsets (e.g. -0.5 or -1.0)
    confidence: float  # 0.0..1.0
    message: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass
class QuantizeOptions:
    """Configuration for Stage-4 rubato-aware quantization."""

    mode: str = "smart"  # "smart", "strict", "nearest"
    fine_grid: float = 0.25  # Smallest allowed subdivision in beats (0.5 in strict mode)
    vocal_lag_mode: str = "auto"  # "auto", "none", or numeric string/float in beats
    local_lag_window_bars: int = 8  # Window size for gentle local phrase lag centering
    scoop_max_beats: float = 0.22  # Absorb brief vocal scoops <= this duration
    min_note_beats: float = 0.25  # Drop sub-threshold F0 blips after scoop cleanup
    legato_fill_gap: float = 0.25  # Close tiny consonant/breath gaps inside phrases
    metrical_penalty_16th: Optional[float] = None  # None = auto-adapt to song's rhythmic density
    metrical_penalty_16th_short: float = 0.07
    short_16th_threshold: float = 0.30
    metrical_penalty_eighth: float = 0.025
    align_harmony: bool = True  # Use chord changes as harmonic magnets during Viterbi snapping
    auto_fix_phase: bool = False  # Automatically apply high-confidence phrase/motif half-beat shifts
    preserve_rubato_tempo: bool = False  # Write section-level rubato BPM markers onto MeasureLead


@dataclass
class QuantizeReport:
    """Audit metrics showing exactly what Stage-4 quantization fixed and any remaining phase warnings."""

    mode: str
    effective_grid: float
    estimated_global_lag_beats: float
    estimated_global_lag_ms: float
    scoops_absorbed: int
    micro_glitches_dropped: int
    offbeat_sixteenths_before: int
    offbeat_sixteenths_after: int
    mean_onset_shift_beats: float
    mean_onset_shift_ms: float
    total_notes: int
    phase_fixes_applied: int = 0
    phase_issues: List[PhaseIssue] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass
class QuantizeResult:
    """Output of Stage-4 quantization: clean LeadSheet + diagnostic report."""

    leadsheet: LeadSheet
    report: QuantizeReport


def _build_chord_lookup(
    chords_by_bar: Dict[int, List[ChordEvent]],
    measure_quarters: float,
) -> Callable[[float], Tuple[Optional[ParsedChord], Optional[ParsedChord]]]:
    """Return a fast lookup(q) -> (active_chord, prev_bar_chord) for chord-aware snapping."""
    parsed_by_bar: Dict[int, List[Tuple[float, ParsedChord]]] = {}
    for m_idx, clist in chords_by_bar.items():
        if not clist:
            continue
        parsed_by_bar[m_idx] = sorted(
            [(c.offset, parse_chord(c.symbol)) for c in clist],
            key=lambda x: x[0],
        )

    def lookup(q: float) -> Tuple[Optional[ParsedChord], Optional[ParsedChord]]:
        if q < 0.0:
            return None, None
        m_idx = int((q + 1e-6) // measure_quarters) + 1
        off = q - (m_idx - 1) * measure_quarters
        bar_chords = parsed_by_bar.get(m_idx)
        if not bar_chords:
            return None, None
        active = bar_chords[0][1]
        for c_off, pc in bar_chords:
            if c_off <= off + 1e-3:
                active = pc
        prev_bar = parsed_by_bar.get(m_idx - 1)
        prev_c = prev_bar[-1][1] if prev_bar else None
        return active, prev_c

    return lookup


def _absorb_vocal_scoops(
    notes: Sequence[RawNote],
    scoop_max_beats: float,
    min_note_beats: float,
) -> Tuple[List[RawNote], int, int]:
    """Absorb brief vocal pitch scoops/slides stepping 1-2 semitones into a longer note."""
    if not notes:
        return [], 0, 0

    ordered = sorted(notes, key=lambda n: (n.start_q, n.end_q))
    cleaned: List[RawNote] = []
    scoops = 0
    dropped = 0
    i = 0
    n = len(ordered)

    while i < n:
        cur = ordered[i]
        cur_dur = cur.duration_q
        if i + 1 < n and cur_dur <= scoop_max_beats:
            nxt = ordered[i + 1]
            gap = nxt.start_q - cur.end_q
            step = abs(nxt.pitch - cur.pitch)
            if 1 <= step <= 2 and gap <= 0.10 and nxt.duration_q >= max(0.42, cur_dur * 2.0):
                merged = RawNote(
                    pitch=nxt.pitch,
                    start_sec=cur.start_sec,
                    end_sec=nxt.end_sec,
                    start_q=cur.start_q,
                    end_q=nxt.end_q,
                    velocity=max(cur.velocity, nxt.velocity),
                    confidence=nxt.confidence,
                    source=nxt.source,
                )
                ordered[i + 1] = merged
                scoops += 1
                i += 1
                continue

        if cur_dur < min_note_beats * 0.65:
            dropped += 1
            i += 1
            continue

        cleaned.append(cur)
        i += 1

    return cleaned, scoops, dropped


def _estimate_vocal_lag_beats(
    notes: Sequence[RawNote],
    mode: str,
    window_beats: float,
) -> Tuple[float, List[float]]:
    """Estimate global + gentle per-note local vocal lag (beats) relative to the eighth-note grid."""
    if not notes or mode == "none":
        return 0.0, [0.0] * len(notes)

    if mode != "auto":
        try:
            fixed = float(mode)
            return round(fixed, 4), [fixed] * len(notes)
        except ValueError:
            return 0.0, [0.0] * len(notes)

    residuals: List[Tuple[float, float]] = []
    for n in notes:
        if n.duration_q >= 0.35:
            res = ((n.start_q + 0.25) % 0.5) - 0.25
            if abs(abs(res) - 0.25) > 0.015:
                residuals.append((n.start_q, res))

    if len(residuals) < 4:
        return 0.0, [0.0] * len(notes)

    raw_global = _median([r for _, r in residuals])
    global_lag = max(-0.12, min(0.20, raw_global * 0.85))
    if abs(global_lag) < 0.025:
        global_lag = 0.0

    per_note_lags: List[float] = []
    half_w = max(4.0, window_beats * 0.5)
    for n in notes:
        local_res = [r for q, r in residuals if abs(q - n.start_q) <= half_w]
        if len(local_res) >= 5:
            loc = _median(local_res) * 0.80
            loc = max(global_lag - 0.09, min(global_lag + 0.09, loc))
            loc = max(-0.14, min(0.22, loc))
            per_note_lags.append(loc)
        else:
            per_note_lags.append(global_lag)

    return round(global_lag, 4), per_note_lags


def _viterbi_quantize_phrase(
    phrase: Sequence[Tuple[RawNote, float]],
    grid: float,
    mode: str,
    penalty_16th: float,
    penalty_16th_short: float,
    short_16th_threshold: float,
    penalty_eighth: float,
    measure_quarters: float = 4.0,
    chord_lookup: Optional[Callable[[float], Tuple[Optional[ParsedChord], Optional[ParsedChord]]]] = None,
) -> List[float]:
    """Jointly snap note onsets in a phrase using chord-aware, metrically weighted 1D Viterbi DP."""
    m = len(phrase)
    if m == 0:
        return []

    def snap_simple(q: float, step: float) -> float:
        return max(0.0, round(round(q / step) * step, 4))

    if mode == "nearest":
        return [snap_simple(adj_q, grid) for _, adj_q in phrase]

    step = max(0.5, grid) if mode == "strict" else grid
    search_radius = max(0.38, step * 1.5)

    def harmonic_bonus(note: RawNote, g: float) -> float:
        if chord_lookup is None:
            return 0.0
        # Apply harmonic magnet right at barline downbeats (offset 0.0)
        rem = g % measure_quarters
        is_downbeat = rem < 1e-3 or abs(rem - measure_quarters) < 1e-3
        if not is_downbeat:
            return 0.0
        active_c, prev_c = chord_lookup(g)
        if active_c is None:
            return 0.0
        fit = _chord_tone_fit(note.pitch, active_c, prev_c)
        if fit >= 2.8:
            return -0.17  # Strong pull: newly introduced chord-defining tone belongs on beat 1!
        if fit >= 1.8:
            return -0.07
        if fit <= -2.2:
            return 0.14  # Discourage snapping a harsh semitone clash onto beat 1
        if fit < 0.0:
            return 0.08
        return 0.0

    candidates: List[List[float]] = []
    for note, adj_q in phrase:
        lo_k = max(0, int(math.floor((adj_q - search_radius) / step)))
        hi_k = max(lo_k, int(math.ceil((adj_q + search_radius) / step)))
        cands = [round(k * step, 4) for k in range(lo_k, hi_k + 1)]
        if not cands:
            cands = [snap_simple(adj_q, step)]
        candidates.append(cands)

    dp: List[List[float]] = []
    back: List[List[int]] = []

    n0, q0 = phrase[0]
    row0: List[float] = []
    for g in candidates[0]:
        u = (
            abs(q0 - g)
            + _metrical_slot_penalty(
                g,
                n0.duration_q,
                penalty_16th=penalty_16th,
                penalty_16th_short=penalty_16th_short,
                short_16th_threshold=short_16th_threshold,
                penalty_eighth=penalty_eighth,
            )
            + harmonic_bonus(n0, g)
        )
        row0.append(u)
    dp.append(row0)
    back.append([-1] * len(candidates[0]))

    for i in range(1, m):
        ni, qi = phrase[i]
        _, q_prev = phrase[i - 1]
        raw_ioi = max(0.0, qi - q_prev)
        row: List[float] = []
        brow: List[int] = []

        for g in candidates[i]:
            u = (
                abs(qi - g)
                + _metrical_slot_penalty(
                    g,
                    ni.duration_q,
                    penalty_16th=penalty_16th,
                    penalty_16th_short=penalty_16th_short,
                    short_16th_threshold=short_16th_threshold,
                    penalty_eighth=penalty_eighth,
                )
                + harmonic_bonus(ni, g)
            )
            g_off16 = _is_offbeat_sixteenth(g)
            best_c = 1e18
            best_p = 0
            for pj, g_prev in enumerate(candidates[i - 1]):
                ioi = g - g_prev
                if ioi <= 1e-4:
                    trans = 8.0 + abs(ioi)
                else:
                    trans = 0.28 * abs(ioi - raw_ioi)
                    if ioi < 0.35 and raw_ioi >= 0.38:
                        trans += 0.24
                    if g_off16 and _is_offbeat_sixteenth(g_prev) and ni.duration_q > short_16th_threshold:
                        trans += 0.16
                    if g_off16 and not _is_offbeat_sixteenth(g_prev) and abs(ioi - 0.75) < 1e-3 and ni.duration_q <= 0.35:
                        if raw_ioi < 0.68:
                            trans += 0.18
                tot = dp[i - 1][pj] + u + trans
                if tot < best_c:
                    best_c = tot
                    best_p = pj
            row.append(best_c)
            brow.append(best_p)
        dp.append(row)
        back.append(brow)

    best_last = min(range(len(dp[-1])), key=lambda j: dp[-1][j])
    chosen = [0.0] * m
    idx = best_last
    for i in range(m - 1, -1, -1):
        chosen[i] = candidates[i][idx]
        idx = back[i][idx]
    return chosen


def _split_events_to_measures(
    events: Sequence[Tuple[int, float, float, int]],  # (pitch, q_start, q_end, velocity)
    measure_quarters: float,
    num_measures: int,
    eff_grid: float,
) -> Tuple[Dict[int, List[MelodyNote]], int]:
    """Split continuous-beat events across barlines and enforce clean monophony inside each bar."""
    by_measure: Dict[int, List[MelodyNote]] = {m: [] for m in range(1, num_measures + 1)}
    min_seg = eff_grid * 0.5

    for pitch, q_start, q_end, vel in events:
        if q_end <= 0.0:
            continue
        cur = max(0.0, q_start)
        while cur < q_end - 1e-4:
            m_idx = int((cur + 1e-6) // measure_quarters) + 1
            if m_idx > num_measures:
                break
            bar_start = (m_idx - 1) * measure_quarters
            bar_end = m_idx * measure_quarters
            seg_end = min(q_end, bar_end)
            off = round(cur - bar_start, 4)
            dur = round(seg_end - cur, 4)
            if dur >= min_seg:
                by_measure[m_idx].append(
                    MelodyNote(pitch=pitch, offset=off, duration=dur, velocity=vel)
                )
            cur = seg_end

    total_notes = 0
    for m_idx, m_notes in by_measure.items():
        if not m_notes:
            continue
        m_notes.sort(key=lambda x: (x.offset, -x.duration))
        cleaned_bar: List[MelodyNote] = []
        for cur in m_notes:
            if not cleaned_bar:
                cleaned_bar.append(cur)
                continue
            prev = cleaned_bar[-1]
            if abs(cur.offset - prev.offset) < 1e-3:
                if cur.duration > prev.duration:
                    cleaned_bar[-1] = cur
                continue
            if prev.offset + prev.duration > cur.offset + 1e-3:
                prev.duration = round(max(eff_grid, cur.offset - prev.offset), 4)
            if prev.offset + prev.duration <= cur.offset + 1e-3:
                cleaned_bar.append(cur)
        for item in cleaned_bar:
            item.duration = round(min(item.duration, measure_quarters - item.offset), 4)
        final_bar = [item for item in cleaned_bar if item.duration >= min_seg]
        by_measure[m_idx] = final_bar
        total_notes += len(final_bar)

    return by_measure, total_notes


def audit_phase_alignment(lead: LeadSheet) -> List[PhaseIssue]:
    """Detect half-beat (+-0.5q) and full-beat (+-1.0q) phase shifts in a LeadSheet.

    Uses two complementary musical signals:
    1. Downbeat harmonic fit: flags bars/phrases where beat 1 lands on a non-chord
       tone while shifting by +-0.5 or +-1.0 beats aligns chord-defining tones onto beat 1.
    2. Cross-section motif phase consistency: finds repeating 4+ note melodic contours
       across sections and flags when one occurrence is shifted by +-0.5 / +-1.0 beats
       relative to the canonical motif phase.
    """
    issues: List[PhaseIssue] = []
    mq = lead.time_signature.measure_quarters
    n_bars = len(lead.measures)
    if n_bars == 0:
        return issues

    # Build flat continuous-beat melody list (pitch, start_q, end_q, bar_num) and parsed bar chords
    flat: List[Tuple[int, float, float, int]] = []
    bar_chords: Dict[int, ParsedChord] = {}
    for idx, m in enumerate(lead.measures, start=1):
        bar_q = (idx - 1) * mq
        if m.chords:
            bar_chords[idx] = parse_chord(m.chords[0].symbol)
        for n in m.melody:
            if n.pitch is None:
                continue
            flat.append((n.pitch, round(bar_q + n.offset, 4), round(bar_q + n.offset + n.duration, 4), idx))

    if not flat:
        return issues

    def note_at_beat(target_q: float, shift: float, run_start: int = 1, run_end: int = n_bars) -> Optional[Tuple[int, float]]:
        """Return (pitch, duration) sounding at target_q when only bars in [run_start..run_end] shift."""
        best_sustained: Optional[Tuple[int, float]] = None
        for p, q0, q1, b_num in flat:
            eff_shift = shift if (run_start <= b_num <= run_end) else 0.0
            sq0 = q0 + eff_shift
            sq1 = q1 + eff_shift
            if abs(sq0 - target_q) <= 0.08:
                return p, (q1 - q0)
            if sq0 < target_q - 0.08 and sq1 > target_q + 0.08:
                best_sustained = (p, q1 - q0)
        return best_sustained

    def bar_downbeat_score(bar_num: int, shift: float, run_start: int = 1, run_end: int = n_bars) -> float:
        ch = bar_chords.get(bar_num)
        if ch is None:
            return 0.0
        hit = note_at_beat((bar_num - 1) * mq, shift, run_start=run_start, run_end=run_end)
        if hit is None:
            return -0.6
        p, dur = hit
        sc = _chord_tone_fit(p, ch, bar_chords.get(bar_num - 1))
        if sc > 0.0 and dur >= 1.0:
            sc += 0.4  # Sustained chord tones make stronger downbeat anchors than brief passing eighths
        return sc

    # --- Check 1: Contiguous harmonic mismatch runs (phrase-level & harsh single-bar) ---
    flagged_bars: set[int] = set()
    i = 1
    while i <= n_bars:
        base_sc = bar_downbeat_score(i, 0.0)
        # Only trigger on real non-chord-tone clashes (<= -1.0), not intentional pickup breath rests (-0.6)
        if base_sc <= -1.0:
            run_start = i
            run_end = i
            j = i + 1
            while j <= min(n_bars, run_start + 7):
                if bar_downbeat_score(j, 0.0) < 0.5:
                    run_end = j
                    j += 1
                else:
                    break
            run_len = run_end - run_start + 1

            base_total = sum(bar_downbeat_score(b, 0.0, run_start, run_end) for b in range(run_start, run_end + 1))
            best_shift = 0.0
            best_gain = 0.0
            for cand in (-1.0, -0.5, 0.5, 1.0):
                sc = sum(bar_downbeat_score(b, cand, run_start, run_end) for b in range(run_start, run_end + 1))
                gain = (sc - base_total) - 0.35 * abs(cand)
                if gain > best_gain:
                    best_gain = gain
                    best_shift = cand

            per_bar_gain = best_gain / max(1, run_len)
            threshold = 2.6 if run_len == 1 else 1.7
            if best_shift != 0.0 and per_bar_gain >= threshold:
                conf = round(min(0.98, 0.55 + 0.12 * per_bar_gain), 2)
                bar_label = f"Bar {run_start}" if run_len == 1 else f"Bars {run_start}-{run_end}"
                issues.append(
                    PhaseIssue(
                        measure=run_start,
                        end_measure=run_end,
                        code="DOWNBEAT_PHASE_SHIFT",
                        suggested_shift_beats=best_shift,
                        confidence=conf,
                        message=(
                            f"{bar_label}: downbeat lands on non-chord tone(s); shifting melody by "
                            f"{best_shift:+.1f} beat(s) improves chord-tone downbeat alignment (+{best_gain:.1f})."
                        ),
                    )
                )
                for b in range(run_start, run_end + 1):
                    flagged_bars.add(b)
            i = run_end + 1
        else:
            i += 1

    # --- Check 2: Cross-section repeating motif phase consistency ---
    # Extract 4-note pitch-class contour signatures (e.g. Eb-F-G-F inside a bar) and compare
    # where the anchor note lands in each bar across the entire piece!
    motif_occurrences: Dict[Tuple[int, ...], List[Tuple[int, float, float]]] = defaultdict(list)
    for idx, m in enumerate(lead.measures, start=1):
        pitched = [n for n in m.melody if n.pitch is not None]
        if len(pitched) < 4:
            continue
        pcs = [n.pitch % 12 for n in pitched]
        offs = [round(n.offset, 2) for n in pitched]
        db_score = bar_downbeat_score(idx, 0.0)
        for k in range(len(pcs) - 3):
            sig = tuple(pcs[k : k + 4])
            # Ignore flat repeated-note cells (require >= 3 distinct pitch classes)
            if len(set(sig)) >= 3:
                motif_occurrences[sig].append((idx, offs[k], db_score))

    # Pick the canonical phase for each recurring motif (appearing >= 3 times)
    bar_motif_votes: Dict[int, List[Tuple[float, float]]] = defaultdict(list)
    for sig, occs in motif_occurrences.items():
        if len(occs) < 3:
            continue
        # Score each observed offset phase by count + harmonic downbeat quality
        phase_weight: Dict[float, float] = defaultdict(float)
        for _, off, db_sc in occs:
            phase_weight[off] += 1.0 + max(0.0, db_sc) * 0.4
        canonical_off = max(phase_weight.items(), key=lambda kv: kv[1])[0]
        canonical_count = sum(1 for _, off, _ in occs if abs(off - canonical_off) < 0.05)
        if canonical_count < 2:
            continue

        for bar_num, off, _ in occs:
            diff = round(canonical_off - off, 2)
            if abs(diff) in (0.5, 1.0) and bar_num not in flagged_bars:
                bar_motif_votes[bar_num].append((diff, canonical_count / float(len(occs))))

    # Group adjacent motif-mismatched bars with identical suggested shift
    motif_bars = sorted(bar_motif_votes.keys())
    idx_m = 0
    while idx_m < len(motif_bars):
        b0 = motif_bars[idx_m]
        shifts = Counter(s for s, _ in bar_motif_votes[b0])
        top_shift = shifts.most_common(1)[0][0]
        b1 = b0
        while idx_m + 1 < len(motif_bars) and motif_bars[idx_m + 1] == b1 + 1:
            nxt_b = motif_bars[idx_m + 1]
            nxt_shift = Counter(s for s, _ in bar_motif_votes[nxt_b]).most_common(1)[0][0]
            if nxt_shift == top_shift:
                b1 = nxt_b
                idx_m += 1
            else:
                break
        label = f"Bar {b0}" if b0 == b1 else f"Bars {b0}-{b1}"
        issues.append(
            PhaseIssue(
                measure=b0,
                end_measure=b1,
                code="MOTIF_PHASE_MISMATCH",
                suggested_shift_beats=top_shift,
                confidence=0.82,
                message=(
                    f"{label}: recurring melodic motif is shifted by {-top_shift:+.1f} beat(s) "
                    f"relative to its canonical phrase position; suggested fix: {top_shift:+.1f} beat(s)."
                ),
            )
        )
        idx_m += 1

    issues.sort(key=lambda x: (x.measure, x.code))
    return issues


def _apply_phase_fixes(
    lead: LeadSheet,
    issues: Sequence[PhaseIssue],
    eff_grid: float,
    min_confidence: float = 0.72,
) -> Tuple[LeadSheet, int]:
    """Shift continuous melody events inside high-confidence phase-drifted bar ranges and re-bar cleanly."""
    mq = lead.time_signature.measure_quarters
    n_bars = len(lead.measures)
    actionable = [iss for iss in issues if iss.confidence >= min_confidence and abs(iss.suggested_shift_beats) in (0.5, 1.0)]
    if not actionable:
        return lead, 0

    # Map each bar to its shift (if multiple, prefer DOWNBEAT_PHASE_SHIFT)
    bar_shift: Dict[int, float] = {}
    for iss in sorted(actionable, key=lambda x: (0 if x.code == "DOWNBEAT_PHASE_SHIFT" else 1, -x.confidence)):
        for b in range(iss.measure, iss.end_measure + 1):
            bar_shift.setdefault(b, iss.suggested_shift_beats)

    events: List[Tuple[int, float, float, int]] = []
    for idx, m in enumerate(lead.measures, start=1):
        bar_q = (idx - 1) * mq
        shift = bar_shift.get(idx, 0.0)
        for n in m.melody:
            if n.pitch is None:
                continue
            q0 = max(0.0, round(bar_q + n.offset + shift, 4))
            q1 = max(q0 + eff_grid, round(bar_q + n.offset + n.duration + shift, 4))
            events.append((n.pitch, q0, q1, n.velocity))

    # Sort and clamp any boundary overlap created when shifting an adjacent phrase earlier/later
    events.sort(key=lambda e: (e[1], -e[2]))
    resolved: List[Tuple[int, float, float, int]] = []
    for p, q0, q1, vel in events:
        if resolved:
            pp, pq0, pq1, pvel = resolved[-1]
            if abs(q0 - pq0) < 1e-3:
                # Keep the shifted (incoming) phrase note on collision
                resolved[-1] = (p, q0, q1, vel)
                continue
            if pq1 > q0 + 1e-3:
                resolved[-1] = (pp, pq0, q0, pvel)
        resolved.append((p, q0, q1, vel))

    by_bar, _ = _split_events_to_measures(resolved, measure_quarters=mq, num_measures=n_bars, eff_grid=eff_grid)
    new_measures = [
        MeasureLead(
            number=m.number,
            chords=list(m.chords),
            melody=by_bar.get(idx, []),
            section=m.section,
            tempo_bpm=m.tempo_bpm,
            time_signature=m.time_signature,
            key=m.key,
        )
        for idx, m in enumerate(lead.measures, start=1)
    ]
    fixed = LeadSheet(
        title=lead.title,
        key=lead.key,
        tempo_bpm=lead.tempo_bpm,
        time_signature=lead.time_signature,
        measures=new_measures,
        composer=lead.composer,
        source=lead.source,
    )
    return fixed, len(actionable)


def _quantize_note_stream(
    notes: Sequence[RawNote],
    measure_quarters: float,
    num_measures: int,
    tempo_bpm: float,
    options: QuantizeOptions,
    apply_vocal_cleanup: bool = True,
    chord_lookup: Optional[Callable[[float], Tuple[Optional[ParsedChord], Optional[ParsedChord]]]] = None,
) -> Tuple[Dict[int, List[MelodyNote]], QuantizeReport]:
    """Quantize a continuous-beat RawNote stream into clean 1-indexed measure melodies."""
    by_measure: Dict[int, List[MelodyNote]] = {m: [] for m in range(1, num_measures + 1)}
    eff_grid = max(0.5, options.fine_grid) if options.mode == "strict" else options.fine_grid
    sec_per_q = 60.0 / max(30.0, tempo_bpm)

    if not notes:
        return by_measure, QuantizeReport(
            mode=options.mode,
            effective_grid=eff_grid,
            estimated_global_lag_beats=0.0,
            estimated_global_lag_ms=0.0,
            scoops_absorbed=0,
            micro_glitches_dropped=0,
            offbeat_sixteenths_before=0,
            offbeat_sixteenths_after=0,
            mean_onset_shift_beats=0.0,
            mean_onset_shift_ms=0.0,
            total_notes=0,
        )

    before_off16 = sum(1 for n in notes if _is_offbeat_sixteenth(round(n.start_q / 0.25) * 0.25))

    scoops = 0
    dropped = 0
    working = sorted(notes, key=lambda n: (n.start_q, n.end_q))
    if apply_vocal_cleanup and options.mode != "nearest":
        working, scoops, dropped = _absorb_vocal_scoops(
            working,
            scoop_max_beats=options.scoop_max_beats,
            min_note_beats=options.min_note_beats,
        )

    if not working:
        return by_measure, QuantizeReport(
            mode=options.mode,
            effective_grid=eff_grid,
            estimated_global_lag_beats=0.0,
            estimated_global_lag_ms=0.0,
            scoops_absorbed=scoops,
            micro_glitches_dropped=dropped,
            offbeat_sixteenths_before=before_off16,
            offbeat_sixteenths_after=0,
            mean_onset_shift_beats=0.0,
            mean_onset_shift_ms=0.0,
            total_notes=0,
        )

    lag_mode = "none" if (not apply_vocal_cleanup or options.mode == "nearest") else options.vocal_lag_mode
    global_lag, per_note_lags = _estimate_vocal_lag_beats(
        working,
        mode=lag_mode,
        window_beats=options.local_lag_window_bars * measure_quarters,
    )

    if options.metrical_penalty_16th is not None:
        pen_16 = options.metrical_penalty_16th
    else:
        iois = [
            working[i].start_q - working[i - 1].start_q
            for i in range(1, len(working))
            if working[i].start_q - working[i - 1].start_q > 0.05
        ]
        p10_ioi = _percentile(iois, 0.12) if iois else 0.5
        pen_16 = 0.29 if p10_ioi >= 0.36 else 0.14

    phrases: List[List[Tuple[RawNote, float]]] = []
    cur_phrase: List[Tuple[RawNote, float]] = []
    for note, lag in zip(working, per_note_lags):
        adj_q = max(0.0, note.start_q - lag)
        if cur_phrase and (adj_q - max(0.0, cur_phrase[-1][0].end_q - lag)) >= 1.5:
            phrases.append(cur_phrase)
            cur_phrase = []
        cur_phrase.append((note, adj_q))
    if cur_phrase:
        phrases.append(cur_phrase)

    snapped_events: List[Tuple[int, float, float, int]] = []
    onset_shifts: List[float] = []

    def snap_end_slot(raw_end_q: float, min_end: float, raw_dur: float) -> float:
        step = max(0.5, eff_grid) if options.mode == "strict" else eff_grid
        if options.mode == "nearest":
            cand = round(round(raw_end_q / step) * step, 4)
            return max(min_end, cand)
        lo_k = int(math.floor((raw_end_q - 0.30) / step))
        hi_k = int(math.ceil((raw_end_q + 0.30) / step))
        best_e = max(min_end, round(round(raw_end_q / step) * step, 4))
        best_cost = 1e18
        for k in range(lo_k, hi_k + 1):
            e = round(k * step, 4)
            if e < min_end - 1e-4:
                continue
            cost = abs(raw_end_q - e) + _metrical_slot_penalty(
                e,
                raw_dur,
                penalty_16th=pen_16,
                penalty_16th_short=options.metrical_penalty_16th_short,
                short_16th_threshold=options.short_16th_threshold,
                penalty_eighth=options.metrical_penalty_eighth,
            )
            if cost < best_cost:
                best_cost = cost
                best_e = e
        return best_e

    active_lookup = chord_lookup if options.align_harmony else None
    for phrase in phrases:
        q_starts = _viterbi_quantize_phrase(
            phrase,
            grid=eff_grid,
            mode=options.mode,
            penalty_16th=pen_16,
            penalty_16th_short=options.metrical_penalty_16th_short,
            short_16th_threshold=options.short_16th_threshold,
            penalty_eighth=options.metrical_penalty_eighth,
            measure_quarters=measure_quarters,
            chord_lookup=active_lookup,
        )
        for idx, ((note, _), qs) in enumerate(zip(phrase, q_starts)):
            onset_shifts.append(abs(qs - note.start_q))
            raw_dur = note.duration_q
            raw_end = qs + raw_dur
            min_end = round(qs + eff_grid, 4)
            qe = snap_end_slot(raw_end, min_end=min_end, raw_dur=raw_dur)

            if idx + 1 < len(phrase):
                next_qs = q_starts[idx + 1]
                if next_qs <= qs + 1e-4:
                    continue
                if qe > next_qs:
                    qe = next_qs
                elif options.mode != "nearest" and 0.0 < (next_qs - qe) <= options.legato_fill_gap:
                    qe = next_qs

            if qe > qs + 1e-4:
                snapped_events.append((note.pitch, qs, qe, note.velocity))

    after_off16 = sum(1 for _, qs, _, _ in snapped_events if _is_offbeat_sixteenth(qs))
    by_measure, total_notes = _split_events_to_measures(
        snapped_events, measure_quarters=measure_quarters, num_measures=num_measures, eff_grid=eff_grid
    )

    mean_shift = (sum(onset_shifts) / len(onset_shifts)) if onset_shifts else 0.0
    report = QuantizeReport(
        mode=options.mode,
        effective_grid=eff_grid,
        estimated_global_lag_beats=round(global_lag, 4),
        estimated_global_lag_ms=round(global_lag * sec_per_q * 1000.0, 1),
        scoops_absorbed=scoops,
        micro_glitches_dropped=dropped,
        offbeat_sixteenths_before=before_off16,
        offbeat_sixteenths_after=after_off16,
        mean_onset_shift_beats=round(mean_shift, 4),
        mean_onset_shift_ms=round(mean_shift * sec_per_q * 1000.0, 1),
        total_notes=total_notes,
    )
    return by_measure, report


def quantize_transcription(
    raw: RawTranscription,
    options: Optional[QuantizeOptions] = None,
) -> QuantizeResult:
    """Stage 4: Convert an unquantized RawTranscription into a clean, chord-aligned LeadSheet."""
    opts = options or QuantizeOptions()
    measure_q = raw.time_signature.measure_quarters
    num_measures = max(1, raw.num_measures)
    tempo_bpm = raw.beat_grid.tempo_bpm

    chords_by_bar: Dict[int, List[ChordEvent]] = {m: [] for m in range(1, num_measures + 1)}
    for ch in raw.chords:
        if 1 <= ch.measure <= num_measures:
            chords_by_bar[ch.measure].append(ChordEvent(symbol=ch.symbol, offset=ch.offset_q))
    chord_lookup = _build_chord_lookup(chords_by_bar, measure_q)

    vocal_by_bar, vocal_report = _quantize_note_stream(
        raw.vocal_notes,
        measure_quarters=measure_q,
        num_measures=num_measures,
        tempo_bpm=tempo_bpm,
        options=opts,
        apply_vocal_cleanup=True,
        chord_lookup=chord_lookup,
    )

    inst_by_bar, inst_report = _quantize_note_stream(
        raw.instrumental_notes,
        measure_quarters=measure_q,
        num_measures=num_measures,
        tempo_bpm=tempo_bpm,
        options=opts,
        apply_vocal_cleanup=False,
        chord_lookup=chord_lookup,
    )

    measures: List[MeasureLead] = []
    last_tempo_marker = tempo_bpm
    for m_idx in range(1, num_measures + 1):
        mel = vocal_by_bar.get(m_idx) or inst_by_bar.get(m_idx) or []
        chords = chords_by_bar.get(m_idx) or [ChordEvent(symbol="C", offset=0.0)]

        m_tempo: Optional[float] = None
        if opts.preserve_rubato_tempo:
            local_t = raw.beat_grid.measure_tempo_bpm(m_idx, measure_q)
            if abs(local_t - last_tempo_marker) >= 6.0:
                m_tempo = local_t
                last_tempo_marker = local_t

        measures.append(MeasureLead(number=m_idx, chords=chords, melody=mel, tempo_bpm=m_tempo))

    lead = LeadSheet(
        title=raw.title,
        key=raw.key,
        tempo_bpm=round(tempo_bpm, 2),
        time_signature=raw.time_signature,
        measures=measures,
        composer=raw.composer,
        source=raw.source,
    )

    report = vocal_report if raw.vocal_notes else inst_report
    issues = audit_phase_alignment(lead)
    if opts.auto_fix_phase and issues:
        lead, fixes = _apply_phase_fixes(lead, issues, eff_grid=report.effective_grid)
        report.phase_fixes_applied = fixes
        issues = audit_phase_alignment(lead)
    report.phase_issues = issues
    return QuantizeResult(leadsheet=lead, report=report)


def quantize_leadsheet(
    lead: LeadSheet,
    options: Optional[QuantizeOptions] = None,
) -> QuantizeResult:
    """Re-quantize an existing LeadSheet (rubato MIDI or JSON), auditing & optionally fixing half-beat drift."""
    opts = options or QuantizeOptions()
    measure_q = lead.time_signature.measure_quarters
    num_measures = len(lead.measures)
    sec_per_q = 60.0 / max(30.0, lead.tempo_bpm)

    chords_by_bar: Dict[int, List[ChordEvent]] = {
        idx: list(m.chords) for idx, m in enumerate(lead.measures, start=1)
    }
    chord_lookup = _build_chord_lookup(chords_by_bar, measure_q)

    raw_notes: List[RawNote] = []
    for idx, m in enumerate(lead.measures):
        bar_q = idx * measure_q
        for n in m.melody:
            if n.pitch is None:
                continue
            q0 = bar_q + n.offset
            q1 = q0 + n.duration
            raw_notes.append(
                RawNote(
                    pitch=n.pitch,
                    start_sec=round(q0 * sec_per_q, 4),
                    end_sec=round(q1 * sec_per_q, 4),
                    start_q=round(q0, 4),
                    end_q=round(q1, 4),
                    velocity=n.velocity,
                    confidence=1.0,
                    source="vocal",
                )
            )

    eff_opts = QuantizeOptions(
        mode=opts.mode,
        fine_grid=opts.fine_grid,
        vocal_lag_mode="none" if opts.vocal_lag_mode == "auto" else opts.vocal_lag_mode,
        local_lag_window_bars=opts.local_lag_window_bars,
        scoop_max_beats=opts.scoop_max_beats,
        min_note_beats=opts.min_note_beats,
        legato_fill_gap=opts.legato_fill_gap,
        metrical_penalty_16th=opts.metrical_penalty_16th,
        metrical_penalty_16th_short=opts.metrical_penalty_16th_short,
        short_16th_threshold=opts.short_16th_threshold,
        metrical_penalty_eighth=opts.metrical_penalty_eighth,
        align_harmony=opts.align_harmony,
        auto_fix_phase=opts.auto_fix_phase,
        preserve_rubato_tempo=opts.preserve_rubato_tempo,
    )

    by_bar, report = _quantize_note_stream(
        raw_notes,
        measure_quarters=measure_q,
        num_measures=num_measures,
        tempo_bpm=lead.tempo_bpm,
        options=eff_opts,
        apply_vocal_cleanup=True,
        chord_lookup=chord_lookup,
    )

    new_measures: List[MeasureLead] = []
    for idx, m in enumerate(lead.measures, start=1):
        new_measures.append(
            MeasureLead(
                number=m.number,
                chords=list(m.chords),
                melody=by_bar.get(idx, []),
                section=m.section,
                tempo_bpm=m.tempo_bpm,
                time_signature=m.time_signature,
                key=m.key,
            )
        )

    cleaned = LeadSheet(
        title=lead.title,
        key=lead.key,
        tempo_bpm=lead.tempo_bpm,
        time_signature=lead.time_signature,
        measures=new_measures,
        composer=lead.composer,
        source=lead.source,
    )

    issues = audit_phase_alignment(cleaned)
    if opts.auto_fix_phase and issues:
        cleaned, fixes = _apply_phase_fixes(cleaned, issues, eff_grid=report.effective_grid)
        report.phase_fixes_applied = fixes
        issues = audit_phase_alignment(cleaned)
    report.phase_issues = issues
    return QuantizeResult(leadsheet=cleaned, report=report)
