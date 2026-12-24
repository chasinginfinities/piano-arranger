"""Staged Audio Ingestion Pipeline: Acquire -> Stems + Elastic Beats -> Raw Extract -> Smart Quantize -> LeadSheet."""

from .beats import BeatGrid, track_elastic_beats
from .pipeline import (
    AudioExtractResult,
    AudioIngestOptions,
    AudioIngestResult,
    AudioToolStatus,
    extract_audio_transcription,
    get_audio_tool_status,
    ingest_audio,
)
from .quantize import (
    QuantizeOptions,
    QuantizeReport,
    QuantizeResult,
    quantize_leadsheet,
    quantize_transcription,
)
from .transcription import RawChordSegment, RawNote, RawTranscription, extract_raw_transcription

__all__ = [
    "AudioExtractResult",
    "AudioIngestOptions",
    "AudioIngestResult",
    "AudioToolStatus",
    "BeatGrid",
    "QuantizeOptions",
    "QuantizeReport",
    "QuantizeResult",
    "RawChordSegment",
    "RawNote",
    "RawTranscription",
    "extract_audio_transcription",
    "extract_raw_transcription",
    "get_audio_tool_status",
    "ingest_audio",
    "quantize_leadsheet",
    "quantize_transcription",
    "track_elastic_beats",
]
