"""Solo piano arranging toolkit with MuseScore-compatible MusicXML output."""

__version__ = "0.2.0"

from .models import (
    ArrangedMeasure,
    ArrangementPlan,
    ArrangementSpec,
    ChordEvent,
    CritiqueIssue,
    CritiqueReport,
    LeadSheet,
    MeasureLead,
    MelodyNote,
    PianoEvent,
    SectionPlan,
    TimeSignature,
)

__all__ = [
    "__version__",
    "ArrangedMeasure",
    "ArrangementPlan",
    "ArrangementSpec",
    "ChordEvent",
    "CritiqueIssue",
    "CritiqueReport",
    "LeadSheet",
    "MeasureLead",
    "MelodyNote",
    "PianoEvent",
    "SectionPlan",
    "TimeSignature",
]
