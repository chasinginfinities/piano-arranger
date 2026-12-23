# Adding New School & Composer Style Skills (Progressive Disclosure)

The `piano-arranger` plugin uses a **two-tier progressive-disclosure skill model** so you can scale to dozens of composers and musical schools without bloating agent context:

1. **Tier 1 — Broad School / Genre Skills** (`skills/style-<school>/SKILL.md`)
   Examples: `style-romantic-school`, `style-russian-romantic`, `style-french-impressionism`, `style-cool-jazz`, `style-modern-cinematic`.
   - Defines overarching voicing principles, pedaling aesthetics, harmonic color palette, dynamic philosophy, and default `piano_arranger` texture primitives.
2. **Tier 2 — Composer-Specific Skills** (`skills/style-<composer>/SKILL.md` + optional `references/<genre>.md`)
   Examples: `style-chopin`, `style-ravel`, `style-bill-evans`, `style-rachmaninoff`, `style-debussy`, `style-joe-hisaishi`.
   - Keep `SKILL.md` focused (~60–120 lines): composer's core piano philosophy, harmonic fingerprints, and a **genre/work routing table** pointing to `references/<substyle>.md` (Level-2 progressive disclosure!) so the agent loads only the specific sub-idiom requested.

## Template for a New Style Skill

Create `antigravity-plugin/skills/style-<name>/SKILL.md`:

```markdown
---
name: style-<name>
description: >-
  Solo piano arrangement guide for <Composer or School>: <3-5 concrete musical
  fingerprints>. Load alongside arrange-piano when arranging in <name> style.
---

# <Composer / School> — Solo Piano Idiom

## Core Aesthetic & Meter Guidance
- How this style treats meter, rubato, texture density, and silence.

## Harmonic Fingerprints
- Signature chord voicings, substitutions, modal colors, and cadences.

## Mapping to `piano-arranger` Primitives
- Recommended `texture` values per section (`waltz_3_4`, `jazz_waltz_comp`,
  `impressionist_shimmer`, `rachmaninoff_surge`, `sustained_pad`, etc.)
- Recommended `rh_style` values (`bel_canto`, `jazz_melody_shells`,
  `impressionist_planing`, `russian_cantabile`, `sixth_harmony`, `octaves`)
- `measure_overrides` patterns for signature intros, fills, and endings.

## Deeper References (Load Only When Needed)
- [references/<substyle>.md](references/<substyle>.md)
```

## Optional Python Engine Extension

If a new style needs a bespoke accompaniment pattern not yet in `arranger.py`:
1. Add a clean preset to `src/piano_arranger/styles/presets.py` (already includes starter presets for `ravel-impressionist`, `bill-evans-jazz`, `rachmaninoff-romantic`, `cool-jazz`, `russian-romantic`, `french-impressionism`).
2. Add any new LH/RH pattern generator branch in `src/piano_arranger/arranger.py`.
3. Add a unit test in `tests/test_arranger_critic_cli.py` ensuring the new texture passes `critique_score` cleanly.
4. Sync `antigravity-plugin/` to `~/.gemini/config/plugins/piano-arranger/` so Antigravity discovers the new skill immediately.
