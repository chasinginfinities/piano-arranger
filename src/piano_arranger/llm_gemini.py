"""Optional standalone Gemini API backend (`google-genai`) for headless CLI usage.

Inside Antigravity, you do NOT need this module or a separate GEMINI_API_KEY:
use the bundled Antigravity plugin (`antigravity-plugin/`) so Antigravity's own
agent acts as the arranger using your Antigravity session quota.
"""

from __future__ import annotations

import json
import os
from typing import Optional

from .arranger import create_arrangement_plan
from .models import ArrangementSpec, LeadSheet
from .styles import get_style


def build_arranger_prompt(
    lead: LeadSheet,
    style_id: str,
    user_prompt: str,
    baseline_spec: ArrangementSpec,
) -> str:
    style = get_style(style_id)
    return (
        "You are a concert pianist and solo piano arranger.\n"
        f"Target Style: {style.name} ({style.reference_work})\n"
        f"Style Guidance: {style.agent_prompt_guidance}\n"
        f"Harmonic Idioms: {'; '.join(style.harmonic_idioms)}\n"
        f"User Request: {user_prompt or f'Arrange this piece in the style of {style.name}.'}\n\n"
        "Input LeadSheet JSON:\n"
        f"{json.dumps(lead.to_dict(), indent=2)}\n\n"
        "Baseline ArrangementSpec JSON (refine sections, dynamics, expressions, reharmonizations, "
        "and optional measure_overrides using valid textures: "
        "'chopin_waltz_lh', 'nocturne_arpeggio', 'agitato_surge', 'chordal_climax', "
        "and rh_styles: 'solo_melody', 'bel_canto', 'sixth_harmony', 'chord_voicing', 'octaves'):\n"
        f"{json.dumps(baseline_spec.to_dict(), indent=2)}\n\n"
        "Return ONLY valid JSON matching the ArrangementSpec schema (`plan` and `measure_overrides`)."
    )


def generate_spec_with_gemini(
    lead: LeadSheet,
    style_id: str = "chopin-ballade-1",
    prompt: str = "",
    model: str = "gemini-2.5-pro",
    target_key: Optional[str] = None,
    target_meter: Optional[str] = None,
    difficulty: str = "advanced",
) -> ArrangementSpec:
    """Ask Gemini Developer API to craft an ArrangementSpec JSON for `lead`."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. To run without an API key using your Antigravity quota, "
            "run without `--api` or use the bundled Antigravity plugin (`antigravity-plugin/`)."
        )

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError(
            "Standalone `--api` mode requires `pip install 'piano-arranger[gemini]'` (google-genai)."
        ) from exc

    baseline = ArrangementSpec(
        plan=create_arrangement_plan(
            lead=lead,
            style_id=style_id,
            target_key=target_key,
            target_meter=target_meter,
            difficulty=difficulty,
        )
    )
    full_prompt = build_arranger_prompt(lead, style_id, prompt, baseline)

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=full_prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.6,
        ),
    )
    raw_text = (response.text or "").strip()
    if not raw_text:
        return baseline
    return ArrangementSpec.from_dict(json.loads(raw_text))
