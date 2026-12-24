"""Stage-4 rubato-aware metrical quantization & melodic cleanup (`RawTranscription` / `LeadSheet` -> `LeadSheet`).

Solves the classic transcription problem where natural singer rubato (behind-the-beat
phrasing, breath pauses, pitch scoops) gets frozen into jagged 16th-note stutters
by naive nearest-tick snapping:

1. Vocal lag estimation & compensation (global + gentle local phrase centering)
2. Vocal pitch scoop / glide absorption (< 0.22 beats stepping into a longer target)
3. Metrically weighted 1D Viterbi (DP) onset quantization across phrases — strongly
   preferring beats and eighth notes over off-eighth 16ths unless genuinely fast
4. Legato consonant-gap closure and clean barline splitting
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from ..models import ChordEvent, LeadSheet, MeasureLead, MelodyNote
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
    # Exact quarter beat (0.0, 1.0, 2.0, ...)
    if abs(g - round(g)) < 1e-3:
        return 0.0
    # Exact eighth beat (0.5, 1.5, 2.5, ...)
    if abs(g * 2.0 - round(g * 2.0)) < 1e-3:
        return penalty_eighth
    # Off-eighth 16th (0.25, 0.75, ...) or finer
    return penalty_16th_short if raw_dur <= short_16th_threshold else penalty_16th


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
    preserve_rubato_tempo: bool = False  # Write section-level rubato BPM markers onto MeasureLead


@dataclass
class QuantizeReport:
    """Audit metrics showing exactly what Stage-4 quantization fixed."""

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

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass
class QuantizeResult:
    """Output of Stage-4 quantization: clean LeadSheet + diagnostic report."""

    leadsheet: LeadSheet
    report: QuantizeReport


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
            # Classic vocal scoop: short 1-2 semitone slide directly into a longer target note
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

    # Measure signed residual relative to nearest 0.5-beat (eighth-note) slot for substantial notes
    residuals: List[Tuple[float, float]] = []
    for n in notes:
        if n.duration_q >= 0.35:
            # Signed phase in (-0.25, +0.25] relative to 0.5-beat grid
            res = ((n.start_q + 0.25) % 0.5) - 0.25
            # Ignore exact half-way ambiguous 0.25 values when estimating continuous lag
            if abs(abs(res) - 0.25) > 0.015:
                residuals.append((n.start_q, res))

    if len(residuals) < 4:
        return 0.0, [0.0] * len(notes)

    raw_global = _median([r for _, r in residuals])
    # Damp slightly (0.85) and clamp to realistic human rubato lag [-0.12, +0.20] beats
    global_lag = max(-0.12, min(0.20, raw_global * 0.85))
    if abs(global_lag) < 0.025:
        global_lag = 0.0

    per_note_lags: List[float] = []
    half_w = max(4.0, window_beats * 0.5)
    for n in notes:
        local_res = [r for q, r in residuals if abs(q - n.start_q) <= half_w]
        if len(local_res) >= 5:
            loc = _median(local_res) * 0.80
            # Keep local adjustment gently within +-0.09 beats of global lag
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
) -> List[float]:
    """Jointly snap note onsets in a phrase using metrically weighted 1D Viterbi DP."""
    m = len(phrase)
    if m == 0:
        return []

    def snap_simple(q: float, step: float) -> float:
        return max(0.0, round(round(q / step) * step, 4))

    if mode == "nearest":
        return [snap_simple(adj_q, grid) for _, adj_q in phrase]

    step = max(0.5, grid) if mode == "strict" else grid
    search_radius = max(0.36, step * 1.5)

    # Build candidate grid slots for each note in the phrase
    candidates: List[List[float]] = []
    for note, adj_q in phrase:
        lo_k = max(0, int(math.floor((adj_q - search_radius) / step)))
        hi_k = max(lo_k, int(math.ceil((adj_q + search_radius) / step)))
        cands = [round(k * step, 4) for k in range(lo_k, hi_k + 1)]
        if not cands:
            cands = [snap_simple(adj_q, step)]
        candidates.append(cands)

    # DP tables: cost[i][j] = minimum total cost ending at note i placed at candidates[i][j]
    dp: List[List[float]] = []
    back: List[List[int]] = []

    # Initial note
    n0, q0 = phrase[0]
    row0: List[float] = []
    for g in candidates[0]:
        u = abs(q0 - g) + _metrical_slot_penalty(
            g,
            n0.duration_q,
            penalty_16th=penalty_16th,
            penalty_16th_short=penalty_16th_short,
            short_16th_threshold=short_16th_threshold,
            penalty_eighth=penalty_eighth,
        )
        row0.append(u)
    dp.append(row0)
    back.append([-1] * len(candidates[0]))

    for i in range(1, m):
        ni, qi = phrase[i]
        n_prev, q_prev = phrase[i - 1]
        raw_ioi = max(0.0, qi - q_prev)
        row: List[float] = []
        brow: List[int] = []

        for g in candidates[i]:
            u = abs(qi - g) + _metrical_slot_penalty(
                g,
                ni.duration_q,
                penalty_16th=penalty_16th,
                penalty_16th_short=penalty_16th_short,
                short_16th_threshold=short_16th_threshold,
                penalty_eighth=penalty_eighth,
            )
            g_off16 = _is_offbeat_sixteenth(g)
            best_c = 1e18
            best_p = 0
            for pj, g_prev in enumerate(candidates[i - 1]):
                ioi = g - g_prev
                if ioi <= 1e-4:
                    # Strongly prevent collapsing two distinct sung notes onto the exact same instant
                    trans = 8.0 + abs(ioi)
                else:
                    # Preserve relative rhythmic proportions across the phrase
                    trans = 0.28 * abs(ioi - raw_ioi)
                    # Penalize creating an artificial 16th-note stutter from an eighth-note interval
                    if ioi < 0.35 and raw_ioi >= 0.38:
                        trans += 0.24
                    # Penalize sustained consecutive off-eighth 16th syncopation chains (classic rubato lag!)
                    if g_off16 and _is_offbeat_sixteenth(g_prev) and ni.duration_q > short_16th_threshold:
                        trans += 0.16
                    # Gentle penalty against accidental dotted-8th + 16th stutter when raw notes were nearly even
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

    # Backtrack optimal onset sequence
    best_last = min(range(len(dp[-1])), key=lambda j: dp[-1][j])
    chosen = [0.0] * m
    idx = best_last
    for i in range(m - 1, -1, -1):
        chosen[i] = candidates[i][idx]
        idx = back[i][idx]
    return chosen


def _quantize_note_stream(
    notes: Sequence[RawNote],
    measure_quarters: float,
    num_measures: int,
    tempo_bpm: float,
    options: QuantizeOptions,
    apply_vocal_cleanup: bool = True,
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

    # Count how many off-eighth 16ths naive nearest-0.25 snapping would have produced
    before_off16 = sum(1 for n in notes if _is_offbeat_sixteenth(round(n.start_q / 0.25) * 0.25))

    # 1. Absorb vocal pitch scoops & microscopic glitches (skip in legacy "nearest" mode)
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

    # 2. Estimate & remove vocal rubato lag
    lag_mode = "none" if (not apply_vocal_cleanup or options.mode == "nearest") else options.vocal_lag_mode
    global_lag, per_note_lags = _estimate_vocal_lag_beats(
        working,
        mode=lag_mode,
        window_beats=options.local_lag_window_bars * measure_quarters,
    )

    # 3. Auto-adapt 16th-note metrical penalty to song's natural rhythmic density
    if options.metrical_penalty_16th is not None:
        pen_16 = options.metrical_penalty_16th
    else:
        iois = [
            working[i].start_q - working[i - 1].start_q
            for i in range(1, len(working))
            if working[i].start_q - working[i - 1].start_q > 0.05
        ]
        p10_ioi = _percentile(iois, 0.12) if iois else 0.5
        # Lyrical songs/waltzes (90%+ notes >= 0.36 beats): strongly suppress rubato 16th-note stutters!
        pen_16 = 0.29 if p10_ioi >= 0.36 else 0.14

    # 4. Split stream into contiguous musical phrases (gap >= 1.5 beats starts a new phrase)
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

    # 5. Run metrically weighted Viterbi DP over each phrase and determine clean durations
    snapped_events: List[Tuple[RawNote, float, float]] = []  # (note, q_start, q_end)
    onset_shifts: List[float] = []

    def snap_end_slot(raw_end_q: float, min_end: float, raw_dur: float) -> float:
        step = max(0.5, eff_grid) if options.mode == "strict" else eff_grid
        if options.mode == "nearest":
            cand = round(round(raw_end_q / step) * step, 4)
            return max(min_end, cand)
        # Prefer eighth/quarter release boundaries too!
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

    for phrase in phrases:
        q_starts = _viterbi_quantize_phrase(
            phrase,
            grid=eff_grid,
            mode=options.mode,
            penalty_16th=pen_16,
            penalty_16th_short=options.metrical_penalty_16th_short,
            short_16th_threshold=options.short_16th_threshold,
            penalty_eighth=options.metrical_penalty_eighth,
        )
        for idx, ((note, adj_q), qs) in enumerate(zip(phrase, q_starts)):
            onset_shifts.append(abs(qs - note.start_q))
            raw_dur = note.duration_q
            raw_end = qs + raw_dur  # Preserve note's felt length from its snapped onset
            min_end = round(qs + eff_grid, 4)
            qe = snap_end_slot(raw_end, min_end=min_end, raw_dur=raw_dur)

            if idx + 1 < len(phrase):
                next_qs = q_starts[idx + 1]
                if next_qs <= qs + 1e-4:
                    # Rare tie: drop weaker duplicate onset
                    continue
                if qe > next_qs:
                    qe = next_qs
                elif options.mode != "nearest" and 0.0 < (next_qs - qe) <= options.legato_fill_gap:
                    # Legato consonant-gap closure: connect note cleanly to next syllable
                    qe = next_qs

            if qe > qs + 1e-4:
                snapped_events.append((note, qs, qe))

    after_off16 = sum(1 for _, qs, _ in snapped_events if _is_offbeat_sixteenth(qs))

    # 6. Split cleanly across barlines into 1-indexed measures
    min_seg = eff_grid * 0.5
    for note, q_start, q_end in snapped_events:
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
                    MelodyNote(pitch=note.pitch, offset=off, duration=dur, velocity=note.velocity)
                )
            cur = seg_end

    # 7. Guarantee strict monophony & measure boundary cleanliness inside every bar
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
    """Stage 4: Convert an unquantized RawTranscription into a clean, beat-aligned LeadSheet."""
    opts = options or QuantizeOptions()
    measure_q = raw.time_signature.measure_quarters
    num_measures = max(1, raw.num_measures)
    tempo_bpm = raw.beat_grid.tempo_bpm

    # Quantize vocal stem notes (with full vocal rubato lag + scoop cleanup)
    vocal_by_bar, vocal_report = _quantize_note_stream(
        raw.vocal_notes,
        measure_quarters=measure_q,
        num_measures=num_measures,
        tempo_bpm=tempo_bpm,
        options=opts,
        apply_vocal_cleanup=True,
    )

    # Quantize instrumental fallback notes (without vocal lag shift)
    inst_by_bar, inst_report = _quantize_note_stream(
        raw.instrumental_notes,
        measure_quarters=measure_q,
        num_measures=num_measures,
        tempo_bpm=tempo_bpm,
        options=opts,
        apply_vocal_cleanup=False,
    )

    # Group chords by measure
    chords_by_bar: Dict[int, List[ChordEvent]] = {m: [] for m in range(1, num_measures + 1)}
    for ch in raw.chords:
        if 1 <= ch.measure <= num_measures:
            chords_by_bar[ch.measure].append(ChordEvent(symbol=ch.symbol, offset=ch.offset_q))

    measures: List[MeasureLead] = []
    last_tempo_marker = tempo_bpm
    for m_idx in range(1, num_measures + 1):
        # Vocal-first melody: use isolated singer melody whenever active; fall back to instrumental
        mel = vocal_by_bar.get(m_idx) or inst_by_bar.get(m_idx) or []
        chords = chords_by_bar.get(m_idx) or [ChordEvent(symbol="C", offset=0.0)]

        # Optional rubato tempo preservation (emit marker when local tempo shifts noticeably >= 6 BPM)
        m_tempo: Optional[float] = None
        if opts.preserve_rubato_tempo:
            local_t = raw.beat_grid.measure_tempo_bpm(m_idx, measure_q)
            if abs(local_t - last_tempo_marker) >= 6.0:
                m_tempo = local_t
                last_tempo_marker = local_t

        measures.append(
            MeasureLead(
                number=m_idx,
                chords=chords,
                melody=mel,
                tempo_bpm=m_tempo,
            )
        )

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
    return QuantizeResult(leadsheet=lead, report=report)


def quantize_leadsheet(
    lead: LeadSheet,
    options: Optional[QuantizeOptions] = None,
) -> QuantizeResult:
    """Re-quantize an existing LeadSheet (e.g., rubato MIDI or noisy JSON) in place without losing chords/sections."""
    opts = options or QuantizeOptions()
    measure_q = lead.time_signature.measure_quarters
    num_measures = len(lead.measures)
    sec_per_q = 60.0 / max(30.0, lead.tempo_bpm)

    # Flatten LeadSheet melody into continuous beat-relative RawNotes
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

    # Preserve intentional downbeat placement on already-structured LeadSheets:
    # disable global lag shift unless explicitly requested as a numeric value!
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
        preserve_rubato_tempo=opts.preserve_rubato_tempo,
    )

    by_bar, report = _quantize_note_stream(
        raw_notes,
        measure_quarters=measure_q,
        num_measures=num_measures,
        tempo_bpm=lead.tempo_bpm,
        options=eff_opts,
        apply_vocal_cleanup=True,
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
    return QuantizeResult(leadsheet=cleaned, report=report)
