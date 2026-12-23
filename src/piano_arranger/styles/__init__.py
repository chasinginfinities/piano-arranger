"""Style profile definitions and registry spanning schools and individual composers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class StyleProfile:
    """Musical DNA of a solo piano arrangement style (school or composer)."""

    id: str
    name: str
    school: str  # e.g. "romantic-school", "russian-romantic", "french-impressionism", "cool-jazz"
    reference_work: str
    description: str
    preferred_mode: Optional[str]  # "minor", "major", or None (preserve source)
    signature_key: Optional[str]
    preferred_meter: Optional[Tuple[int, int]]  # None preserves source meter (recommended default)
    default_tempo_range: Tuple[float, float]
    intro_recommended: bool = False
    coda_recommended: bool = False
    max_hand_span_semitones: int = 12
    harmonic_idioms: Tuple[str, ...] = ()
    texture_arc: Tuple[Dict[str, object], ...] = field(default_factory=tuple)
    agent_prompt_guidance: str = ""


from .presets import ALL_STYLE_PROFILES

STYLE_REGISTRY: Dict[str, StyleProfile] = {p.id: p for p in ALL_STYLE_PROFILES}


def get_style(style_id: str) -> StyleProfile:
    key = style_id.strip().lower().replace("_", "-")
    if key in STYLE_REGISTRY:
        return STYLE_REGISTRY[key]
    aliases = {
        "chopin": "chopin-waltz",
        "chopin-ballade": "chopin-ballade-1",
        "ballade": "chopin-ballade-1",
        "ballade-1": "chopin-ballade-1",
        "op23": "chopin-ballade-1",
        "nocturne": "chopin-nocturne",
        "waltz": "chopin-waltz",
        "ravel": "ravel-impressionist",
        "debussy": "french-impressionism",
        "impressionism": "french-impressionism",
        "impressionist": "french-impressionism",
        "bill-evans": "bill-evans-jazz",
        "evans": "bill-evans-jazz",
        "jazz": "cool-jazz",
        "jazz-waltz": "bill-evans-jazz",
        "rachmaninoff": "rachmaninoff-romantic",
        "rachmaninov": "rachmaninoff-romantic",
        "russian": "russian-romantic",
        "romantic": "romantic-school",
        "cinematic": "romantic-cinematic",
    }
    if key in aliases:
        return STYLE_REGISTRY[aliases[key]]
    available = ", ".join(sorted(STYLE_REGISTRY.keys()))
    raise ValueError(f"Unknown style {style_id!r}. Available styles: {available}")


def list_styles() -> List[StyleProfile]:
    return [STYLE_REGISTRY[k] for k in sorted(STYLE_REGISTRY.keys())]
