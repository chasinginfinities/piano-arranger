"""Style profile definitions and registry for solo piano arrangement."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class StyleProfile:
    """Musical DNA of a classical or modern solo piano arrangement style."""

    id: str
    name: str
    reference_work: str
    description: str
    preferred_mode: Optional[str]  # "minor", "major", or None (keep source)
    signature_key: Optional[str]  # e.g. "G minor" for Ballade No. 1
    preferred_meter: Optional[Tuple[int, int]]  # e.g. (6, 4) or None to preserve
    default_tempo_range: Tuple[float, float]
    intro_recommended: bool = False
    coda_recommended: bool = False
    max_hand_span_semitones: int = 12
    harmonic_idioms: Tuple[str, ...] = ()
    texture_arc: Tuple[Dict[str, object], ...] = field(default_factory=tuple)
    agent_prompt_guidance: str = ""


from .chopin_ballade_1 import CHOPIN_BALLADE_1, CHOPIN_NOCTURNE, ROMANTIC_CINEMATIC

STYLE_REGISTRY: Dict[str, StyleProfile] = {
    CHOPIN_BALLADE_1.id: CHOPIN_BALLADE_1,
    CHOPIN_NOCTURNE.id: CHOPIN_NOCTURNE,
    ROMANTIC_CINEMATIC.id: ROMANTIC_CINEMATIC,
}


def get_style(style_id: str) -> StyleProfile:
    key = style_id.strip().lower().replace("_", "-")
    if key in STYLE_REGISTRY:
        return STYLE_REGISTRY[key]
    # Fuzzy match aliases
    aliases = {
        "chopin": "chopin-ballade-1",
        "ballade": "chopin-ballade-1",
        "ballade-1": "chopin-ballade-1",
        "chopin-ballade": "chopin-ballade-1",
        "op23": "chopin-ballade-1",
        "nocturne": "chopin-nocturne",
        "romantic": "romantic-cinematic",
        "cinematic": "romantic-cinematic",
    }
    if key in aliases:
        return STYLE_REGISTRY[aliases[key]]
    available = ", ".join(sorted(STYLE_REGISTRY.keys()))
    raise ValueError(f"Unknown style {style_id!r}. Available styles: {available}")


def list_styles() -> List[StyleProfile]:
    return [STYLE_REGISTRY[k] for k in sorted(STYLE_REGISTRY.keys())]
