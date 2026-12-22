"""Core data structures for lead sheets, arrangement plans, piano scores, and critiques."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class TimeSignature:
    beats: int = 4
    beat_type: int = 4

    @property
    def measure_quarters(self) -> float:
        """Length of one measure in quarter-note beats."""
        return self.beats * (4.0 / self.beat_type)

    def __str__(self) -> str:
        return f"{self.beats}/{self.beat_type}"

    @classmethod
    def parse(cls, value: str) -> "TimeSignature":
        parts = value.strip().split("/")
        if len(parts) != 2:
            raise ValueError(f"Invalid time signature: {value!r}")
        return cls(beats=int(parts[0]), beat_type=int(parts[1]))


@dataclass
class MelodyNote:
    """A single note (or rest when pitch is None) in a lead sheet measure."""

    pitch: Optional[int]  # MIDI pitch 0..127, None for rest
    offset: float  # Offset from start of measure in quarter notes
    duration: float  # Duration in quarter notes
    velocity: int = 80
    lyric: Optional[str] = None


@dataclass
class ChordEvent:
    """A harmonic chord symbol anchored at a beat offset within a measure."""

    symbol: str  # e.g. "Gm", "D7/F#", "Ab", "Cm7"
    offset: float = 0.0  # Quarter-note offset inside the measure


@dataclass
class MeasureLead:
    """Symbolic content of one measure of a lead sheet."""

    number: int  # 1-indexed
    chords: List[ChordEvent] = field(default_factory=list)
    melody: List[MelodyNote] = field(default_factory=list)
    section: Optional[str] = None  # e.g. "Intro", "Verse", "Chorus", "Bridge", "Outro"
    tempo_bpm: Optional[float] = None
    time_signature: Optional[TimeSignature] = None
    key: Optional[str] = None


@dataclass
class LeadSheet:
    """Canonical symbolic input representation shared by MIDI, MusicXML, and JSON sources."""

    title: str
    key: str = "G minor"  # e.g. "C major", "G minor", "Eb major"
    tempo_bpm: float = 96.0
    time_signature: TimeSignature = field(default_factory=TimeSignature)
    measures: List[MeasureLead] = field(default_factory=list)
    composer: Optional[str] = None
    source: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LeadSheet":
        ts_raw = data.get("time_signature", {"beats": 4, "beat_type": 4})
        if isinstance(ts_raw, str):
            ts = TimeSignature.parse(ts_raw)
        else:
            ts = TimeSignature(beats=int(ts_raw["beats"]), beat_type=int(ts_raw["beat_type"]))

        measures: List[MeasureLead] = []
        for idx, m in enumerate(data.get("measures", []), start=1):
            chords = [
                ChordEvent(symbol=c["symbol"], offset=float(c.get("offset", 0.0)))
                if isinstance(c, dict)
                else ChordEvent(symbol=str(c), offset=0.0)
                for c in m.get("chords", [])
            ]
            melody = [
                MelodyNote(
                    pitch=int(n["pitch"]) if n.get("pitch") is not None else None,
                    offset=float(n["offset"]),
                    duration=float(n["duration"]),
                    velocity=int(n.get("velocity", 80)),
                    lyric=n.get("lyric"),
                )
                for n in m.get("melody", [])
            ]
            m_ts = None
            if m.get("time_signature"):
                mts = m["time_signature"]
                m_ts = (
                    TimeSignature.parse(mts)
                    if isinstance(mts, str)
                    else TimeSignature(int(mts["beats"]), int(mts["beat_type"]))
                )
            measures.append(
                MeasureLead(
                    number=int(m.get("number", idx)),
                    chords=chords,
                    melody=melody,
                    section=m.get("section"),
                    tempo_bpm=float(m["tempo_bpm"]) if m.get("tempo_bpm") is not None else None,
                    time_signature=m_ts,
                    key=m.get("key"),
                )
            )

        return cls(
            title=str(data.get("title", "Untitled")),
            key=str(data.get("key", "C major")),
            tempo_bpm=float(data.get("tempo_bpm", 100.0)),
            time_signature=ts,
            measures=measures,
            composer=data.get("composer"),
            source=data.get("source"),
        )


@dataclass
class PianoEvent:
    """A single note, chord, or rest event in one hand/voice within a measure."""

    pitches: Tuple[int, ...]  # Empty tuple () means rest; sorted low->high for chords
    offset: float  # Quarter-note offset inside the measure
    duration: float  # Duration in quarter notes
    velocity: int = 76
    voice: int = 1
    articulations: Tuple[str, ...] = ()  # e.g. ("accent", "tenuto", "staccato", "arpeggiate")
    slur_start: bool = False
    slur_stop: bool = False
    grace: bool = False

    @property
    def is_rest(self) -> bool:
        return len(self.pitches) == 0


@dataclass
class ArrangedMeasure:
    """Fully realized two-staff piano measure ready for critique and export."""

    number: int
    time_signature: TimeSignature
    key: str
    right_hand: List[PianoEvent] = field(default_factory=list)
    left_hand: List[PianoEvent] = field(default_factory=list)
    chord_symbols: List[ChordEvent] = field(default_factory=list)
    tempo_bpm: Optional[float] = None
    dynamics: Optional[str] = None  # "pp", "p", "mp", "mf", "f", "ff"
    expression: Optional[str] = None  # "Largo", "espressivo", "agitato", "Presto con fuoco"
    rehearsal: Optional[str] = None  # Section label displayed above measure
    pedal: str = "measure"  # "measure", "half_measure", "none"
    texture: str = ""
    section: Optional[str] = None


@dataclass
class SectionPlan:
    """Arrangement plan for a contiguous range of measures."""

    name: str
    start_measure: int  # 1-indexed inclusive
    end_measure: int  # 1-indexed inclusive
    texture: str  # Texture preset name
    rh_style: str  # "solo_melody", "bel_canto", "sixth_harmony", "chord_voicing", "octaves"
    dynamics: str = "mp"
    expression: Optional[str] = None
    tempo_scale: float = 1.0
    pedal: str = "measure"
    octave_shift_rh: int = 0
    reharmonize: str = "none"  # "none", "romantic_color", "neapolitan_cadence", "dramatic"
    notes: str = ""  # Human-readable rationale for the arranger/user


@dataclass
class ArrangementPlan:
    """High-level musical plan produced before note realization."""

    title: str
    style_id: str
    target_key: str
    target_time_signature: TimeSignature
    base_tempo_bpm: float
    difficulty: str = "advanced"  # "intermediate", "advanced", "virtuoso"
    add_chopin_intro: bool = False
    add_coda: bool = False
    sections: List[SectionPlan] = field(default_factory=list)
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ArrangementPlan":
        ts_raw = data.get("target_time_signature", {"beats": 6, "beat_type": 4})
        ts = (
            TimeSignature.parse(ts_raw)
            if isinstance(ts_raw, str)
            else TimeSignature(int(ts_raw["beats"]), int(ts_raw["beat_type"]))
        )
        sections = [SectionPlan(**s) for s in data.get("sections", [])]
        return cls(
            title=str(data["title"]),
            style_id=str(data["style_id"]),
            target_key=str(data["target_key"]),
            target_time_signature=ts,
            base_tempo_bpm=float(data["base_tempo_bpm"]),
            difficulty=str(data.get("difficulty", "advanced")),
            add_chopin_intro=bool(data.get("add_chopin_intro", False)),
            add_coda=bool(data.get("add_coda", False)),
            sections=sections,
            rationale=str(data.get("rationale", "")),
        )


@dataclass
class ArrangementSpec:
    """Full arrangement blueprint: high-level plan + optional per-measure overrides."""

    plan: ArrangementPlan
    # Optional custom overrides keyed by 1-indexed measure number (as str in JSON)
    # Allows an AI agent or human to override chords, texture, dynamics, or exact RH/LH note events.
    measure_overrides: Dict[int, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan": self.plan.to_dict(),
            "measure_overrides": {str(k): v for k, v in self.measure_overrides.items()},
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ArrangementSpec":
        plan = ArrangementPlan.from_dict(data["plan"])
        overrides = {int(k): v for k, v in data.get("measure_overrides", {}).items()}
        return cls(plan=plan, measure_overrides=overrides)


@dataclass
class ArrangedScore:
    """Complete arranged solo piano score."""

    title: str
    arranger: str
    style_id: str
    key: str
    time_signature: TimeSignature
    tempo_bpm: float
    measures: List[ArrangedMeasure] = field(default_factory=list)
    composer: Optional[str] = None
    plan: Optional[ArrangementPlan] = None


@dataclass
class CritiqueIssue:
    """A single validation or playability finding on an arranged score."""

    severity: str  # "error", "warning", "info"
    code: str  # e.g. "DURATION_MISMATCH", "HAND_SPAN", "MUDDY_BASS", "FAST_LEAP"
    measure: int  # 0 for score-level
    hand: str  # "RH", "LH", "BOTH"
    message: str
    suggestion: str = ""


@dataclass
class CritiqueReport:
    """Structured report produced by the deterministic playability & theory critic."""

    passed: bool
    score: float  # 0..100 quality heuristic
    summary: str
    issues: List[CritiqueIssue] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
