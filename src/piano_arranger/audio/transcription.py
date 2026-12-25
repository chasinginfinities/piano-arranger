"""Stage-3 unquantized transcription artifact (`raw_transcription.json`).

Captures continuous-time vocal F0 notes, instrumental fallback notes, elastic
beat-relative coordinates, and beat-synced chord detections *before* rhythmic
quantization. Keeping Stage 3 separate from Stage 4 (`quantize.py`) lets you
tune quantization (smart vs. strict vs. vocal lag) in milliseconds without
re-running Demucs or audio analysis.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from ..models import TimeSignature
from ..theory import estimate_key_from_pitches, parse_key
from .beats import BeatGrid, align_beat_grid_to_downbeats, track_elastic_beats
from .dsp import (
    FrameFeatures,
    _cosine_similarity,
    _infer_chord_from_chroma,
    compute_onset_envelope,
    extract_stft_features,
)
from .vocal import VocalNoteEvent, extract_vocal_notes, has_librosa


@dataclass
class RawNote:
    """An unquantized note event carrying both wall-clock seconds and elastic beat coordinates."""

    pitch: int  # MIDI pitch 0..127
    start_sec: float
    end_sec: float
    start_q: float  # Continuous quarter-note offset along BeatGrid (not rounded!)
    end_q: float
    velocity: int = 80
    confidence: float = 1.0
    source: str = "vocal"  # "vocal" or "instrumental"

    @property
    def duration_q(self) -> float:
        return max(0.0, self.end_q - self.start_q)


@dataclass
class RawChordSegment:
    """A beat-synced harmonic chord detection inside a 1-indexed measure."""

    measure: int  # 1-indexed
    offset_q: float = 0.0  # Quarter-note offset inside measure
    symbol: str = "C"
    bass_pc: Optional[int] = None
    confidence: float = 1.0


@dataclass
class RawTranscription:
    """Complete Stage-3 unquantized audio transcription ready for Stage-4 quantization."""

    title: str
    key: str
    time_signature: TimeSignature
    duration_sec: float
    beat_grid: BeatGrid
    vocal_notes: List[RawNote] = field(default_factory=list)
    instrumental_notes: List[RawNote] = field(default_factory=list)
    chords: List[RawChordSegment] = field(default_factory=list)
    num_measures: int = 0
    composer: Optional[str] = None
    source: Optional[str] = None
    stems_used: bool = False
    vocal_tracker_used: str = "skyline"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": 1,
            "kind": "raw_transcription",
            "title": self.title,
            "composer": self.composer,
            "source": self.source,
            "key": self.key,
            "time_signature": asdict(self.time_signature),
            "duration_sec": self.duration_sec,
            "num_measures": self.num_measures,
            "stems_used": self.stems_used,
            "vocal_tracker_used": self.vocal_tracker_used,
            "beat_grid": self.beat_grid.to_dict(),
            "vocal_notes": [asdict(n) for n in self.vocal_notes],
            "instrumental_notes": [asdict(n) for n in self.instrumental_notes],
            "chords": [asdict(c) for c in self.chords],
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RawTranscription":
        ts_raw = data.get("time_signature", {"beats": 4, "beat_type": 4})
        ts = (
            TimeSignature.parse(ts_raw)
            if isinstance(ts_raw, str)
            else TimeSignature(int(ts_raw["beats"]), int(ts_raw["beat_type"]))
        )
        bg = BeatGrid.from_dict(data["beat_grid"])
        v_notes = [RawNote(**n) for n in data.get("vocal_notes", [])]
        i_notes = [RawNote(**n) for n in data.get("instrumental_notes", [])]
        chords = [RawChordSegment(**c) for c in data.get("chords", [])]
        return cls(
            title=str(data.get("title", "Untitled")),
            composer=data.get("composer"),
            source=data.get("source"),
            key=str(data.get("key", "C major")),
            time_signature=ts,
            duration_sec=float(data.get("duration_sec", 0.0)),
            num_measures=int(data.get("num_measures", 0)),
            beat_grid=bg,
            vocal_notes=v_notes,
            instrumental_notes=i_notes,
            chords=chords,
            stems_used=bool(data.get("stems_used", False)),
            vocal_tracker_used=str(data.get("vocal_tracker_used", "skyline")),
            metadata=dict(data.get("metadata", {})),
        )

    def save_json(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return p

    @classmethod
    def load_json(cls, path: str | Path) -> "RawTranscription":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def _sum_chroma_window(feats: Sequence[FrameFeatures], t0: float, t1: float, use_bass: bool = False) -> List[float]:
    acc = [0.0] * 12
    for f in feats:
        if t0 <= f.time_sec < t1:
            src_vec = f.bass_chroma if use_bass else f.chroma
            for pc in range(12):
                acc[pc] += src_vec[pc]
    return acc


def _extract_instrumental_skyline_notes(
    mel_feats: Sequence[FrameFeatures],
    onset_env: Sequence[float],
    onset_fps: float,
    beat_grid: BeatGrid,
    num_measures: int,
    measure_q: float,
    slot_q: float = 0.25,
) -> List[RawNote]:
    """Extract continuous-beat instrumental skyline notes for vocal-free sections (intros/outros)."""
    onset_peak = max(onset_env) if onset_env else 1.0

    def pick_pitch(t0: float, t1: float, prev_pitch: Optional[int]) -> Optional[int]:
        agg: Dict[int, float] = {}
        rms_max = 0.0
        for f in mel_feats:
            if t0 <= f.time_sec < t1:
                rms_max = max(rms_max, f.rms)
                for p, s in f.melody_salience.items():
                    agg[p] = agg.get(p, 0.0) + s
        if rms_max < 0.012 or not agg:
            return None
        top_sal = max(agg.values())
        if top_sal <= 1e-6:
            return None
        threshold = top_sal * 0.55
        best_p: Optional[int] = None
        best_score = -1e9
        for p, s in agg.items():
            if s < threshold:
                continue
            skyline_bonus = 1.0 + 0.018 * max(0, p - 60)
            if p > 86:
                skyline_bonus *= 0.80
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
            sc = s * skyline_bonus * continuity
            if sc > best_score:
                best_score = sc
                best_p = p
        return best_p

    def has_fresh_onset(t_sec: float) -> bool:
        idx = int(round(t_sec * onset_fps))
        lo = max(0, idx - 2)
        hi = min(len(onset_env), idx + 3)
        if lo >= hi:
            return False
        return max(onset_env[lo:hi]) >= onset_peak * 0.28

    total_slots = max(1, int(round((num_measures * measure_q) / slot_q)))
    slot_pitches: List[Optional[int]] = []
    slot_onsets: List[bool] = []
    prev_p: Optional[int] = None

    for s_idx in range(total_slots):
        q0 = s_idx * slot_q
        q1 = (s_idx + 1) * slot_q
        t0 = beat_grid.quarter_to_sec(q0)
        t1 = beat_grid.quarter_to_sec(q1)
        p = pick_pitch(t0, t1, prev_p)
        slot_pitches.append(p)
        slot_onsets.append(has_fresh_onset(t0))
        if p is not None:
            prev_p = p

    raw_notes: List[RawNote] = []
    i = 0
    while i < len(slot_pitches):
        p = slot_pitches[i]
        if p is None:
            i += 1
            continue
        j = i + 1
        while j < len(slot_pitches) and slot_pitches[j] == p and not slot_onsets[j]:
            j += 1
        q0 = round(i * slot_q, 4)
        q1 = round(j * slot_q, 4)
        raw_notes.append(
            RawNote(
                pitch=p,
                start_sec=round(beat_grid.quarter_to_sec(q0), 4),
                end_sec=round(beat_grid.quarter_to_sec(q1), 4),
                start_q=q0,
                end_q=q1,
                velocity=80,
                confidence=0.72,
                source="instrumental",
            )
        )
        i = j
    return raw_notes


def extract_raw_transcription(
    samples: Sequence[float],
    sample_rate: int,
    title: str,
    composer: Optional[str] = None,
    source: Optional[str] = None,
    time_signature: Optional[TimeSignature] = None,
    tempo_override: Optional[float] = None,
    key_override: Optional[str] = None,
    melody_samples: Optional[Sequence[float]] = None,
    melody_sample_rate: Optional[int] = None,
    bass_samples: Optional[Sequence[float]] = None,
    vocal_tracker: str = "auto",  # "auto", "pyin", "yin", "skyline"
    beat_backend: str = "auto",  # "auto", "librosa", "dsp_dp", "uniform"
    stems_used: bool = False,
) -> RawTranscription:
    """Stage 3: Track elastic beats, unquantized vocal F0 notes, instrumental fallback, and chords."""
    ts = time_signature or TimeSignature(4, 4)
    total_sec = round(len(samples) / float(sample_rate), 3) if samples and sample_rate > 0 else 0.0
    if not samples:
        bg = BeatGrid.uniform(tempo_override or 100.0, 1.0)
        return RawTranscription(
            title=title,
            composer=composer,
            source=source,
            key=key_override or "C major",
            time_signature=ts,
            duration_sec=0.0,
            num_measures=0,
            beat_grid=bg,
            stems_used=stems_used,
            vocal_tracker_used="skyline",
        )

    # 1. Elastic beat grid (tracks real rubato!)
    beat_grid = track_elastic_beats(
        samples, sample_rate, tempo_override=tempo_override, backend=beat_backend
    )

    # 2. Spectral features for key, harmonic-flux downbeat alignment, chords, and skyline fallback
    harmony_feats = extract_stft_features(samples, sample_rate)
    bass_feats = extract_stft_features(bass_samples, sample_rate) if bass_samples is not None else harmony_feats
    inst_feats = harmony_feats

    measure_q = ts.measure_quarters
    beat_grid, downbeat_shift_q = align_beat_grid_to_downbeats(
        beat_grid, harmony_feats, measure_quarters=measure_q
    )

    if key_override:
        key_info = parse_key(key_override)
    else:
        global_chroma = [0.0] * 12
        for f in harmony_feats:
            for pc in range(12):
                global_chroma[pc] += f.chroma[pc]
        key_info = estimate_key_from_pitches([(60 + pc, w) for pc, w in enumerate(global_chroma) if w > 0])

    # Trim trailing silent audio
    active_end_sec = total_sec
    for f in reversed(harmony_feats):
        if f.rms > 0.012:
            active_end_sec = min(total_sec, f.time_sec + 0.35)
            break

    active_end_q = max(measure_q * 0.5, beat_grid.sec_to_quarter(active_end_sec))
    num_measures = max(1, int(round(active_end_q / measure_q)))

    # 3. Unquantized vocal F0 extraction (mapped to continuous elastic beat coordinates!)
    vocal_raw: List[RawNote] = []
    used_tracker = "skyline"
    if melody_samples is not None and vocal_tracker != "skyline":
        v_sr = melody_sample_rate or sample_rate
        events: List[VocalNoteEvent]
        events, used_tracker = extract_vocal_notes(
            melody_samples,
            sample_rate=v_sr,
            backend=vocal_tracker,
        )
        for ev in events:
            q0 = beat_grid.sec_to_quarter(ev.start_sec)
            q1 = beat_grid.sec_to_quarter(ev.end_sec)
            if q1 <= 0.0 or q0 >= num_measures * measure_q + 0.5:
                continue
            vocal_raw.append(
                RawNote(
                    pitch=ev.pitch,
                    start_sec=round(ev.start_sec, 4),
                    end_sec=round(ev.end_sec, 4),
                    start_q=round(q0, 4),
                    end_q=round(max(q0 + 0.02, q1), 4),
                    velocity=ev.velocity,
                    confidence=ev.confidence,
                    source="vocal",
                )
            )
    elif melody_samples is None:
        used_tracker = "skyline"

    # 4. Instrumental skyline fallback (for intros, interludes, piano outros, or no-stem runs)
    onset_env, onset_fps = compute_onset_envelope(samples, sample_rate, hop=256)
    inst_raw = _extract_instrumental_skyline_notes(
        inst_feats,
        onset_env=onset_env,
        onset_fps=onset_fps,
        beat_grid=beat_grid,
        num_measures=num_measures,
        measure_q=measure_q,
        slot_q=0.25,
    )

    # 5. Beat-synced measure-by-measure chord extraction along the elastic beat grid!
    chords: List[RawChordSegment] = []
    last_chord = _infer_chord_from_chroma(
        [1.0 if i == key_info.tonic_pc else 0.0 for i in range(12)], [0.0] * 12, key_info
    )
    for m_idx in range(1, num_measures + 1):
        m_t0, m_t1 = beat_grid.measure_window_sec(m_idx, measure_q)
        m_mid = beat_grid.quarter_to_sec((m_idx - 0.5) * measure_q)

        c_full = _sum_chroma_window(harmony_feats, m_t0, m_t1)
        b_full = _sum_chroma_window(bass_feats, m_t0, m_t1, use_bass=True)
        c1 = _sum_chroma_window(harmony_feats, m_t0, m_mid)
        c2 = _sum_chroma_window(harmony_feats, m_mid, m_t1)
        b1 = _sum_chroma_window(bass_feats, m_t0, m_mid, use_bass=True)
        b2 = _sum_chroma_window(bass_feats, m_mid, m_t1, use_bass=True)

        bass_peak = max(b_full) if b_full else 0.0
        bass_pc = b_full.index(bass_peak) if bass_peak > 1e-6 else None

        if sum(c_full) <= 1e-6:
            chords.append(RawChordSegment(measure=m_idx, offset_q=0.0, symbol=last_chord, bass_pc=bass_pc, confidence=0.4))
            continue

        sim = _cosine_similarity(c1, c2)
        sym_full = _infer_chord_from_chroma(c_full, b_full, key_info)
        if sim < 0.78 and sum(c1) > 1e-5 and sum(c2) > 1e-5:
            sym1 = _infer_chord_from_chroma(c1, b1, key_info)
            sym2 = _infer_chord_from_chroma(c2, b2, key_info)
            if sym1 != sym2:
                b1_pc = b1.index(max(b1)) if max(b1) > 1e-6 else bass_pc
                b2_pc = b2.index(max(b2)) if max(b2) > 1e-6 else bass_pc
                chords.append(RawChordSegment(measure=m_idx, offset_q=0.0, symbol=sym1, bass_pc=b1_pc, confidence=0.8))
                chords.append(
                    RawChordSegment(
                        measure=m_idx,
                        offset_q=round(measure_q * 0.5, 4),
                        symbol=sym2,
                        bass_pc=b2_pc,
                        confidence=0.8,
                    )
                )
                last_chord = sym2
                continue

        chords.append(RawChordSegment(measure=m_idx, offset_q=0.0, symbol=sym_full, bass_pc=bass_pc, confidence=0.85))
        last_chord = sym_full

    return RawTranscription(
        title=title,
        composer=composer,
        source=source,
        key=key_info.name,
        time_signature=ts,
        duration_sec=total_sec,
        num_measures=num_measures,
        beat_grid=beat_grid,
        vocal_notes=vocal_raw,
        instrumental_notes=inst_raw,
        chords=chords,
        stems_used=stems_used,
        vocal_tracker_used=used_tracker if (melody_samples is not None and vocal_tracker != "skyline") else (
            "pyin" if has_librosa() and vocal_tracker == "pyin" else "skyline"
        ),
        metadata={
            "beat_tracker": beat_grid.tracker_used,
            "beat_count": len(beat_grid.beat_times),
            "tempo_bpm": beat_grid.tempo_bpm,
            "downbeat_flux_shift_q": downbeat_shift_q,
        },
    )
