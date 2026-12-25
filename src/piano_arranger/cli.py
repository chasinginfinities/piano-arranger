"""Command-line interface for piano-arranger."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .arranger import create_arrangement_plan, realize_arrangement
from .audio.pipeline import (
    AudioIngestOptions,
    extract_audio_transcription,
    get_audio_tool_status,
    ingest_audio,
)
from .audio.quantize import (
    QuantizeOptions,
    _apply_phase_fixes,
    audit_phase_alignment,
    quantize_leadsheet,
    quantize_transcription,
)
from .audio.sources import is_audio_source
from .audio.transcription import RawTranscription
from .critic import critique_score
from .midi_io import load_midi_leadsheet, write_leadsheet_midi, write_score_midi
from .models import ArrangementSpec, LeadSheet, TimeSignature
from .musescore import get_musescore_status, render_with_musescore
from .musicxml_io import load_musicxml_leadsheet, write_musicxml
from .preview import build_leadsheet_preview_score
from .styles import list_styles
from .theory import midi_to_note_name, parse_key


def load_leadsheet(
    source: str | Path,
    audio_options: Optional[AudioIngestOptions] = None,
) -> LeadSheet:
    """Load a LeadSheet from `.json`, `.mid`, `.musicxml`/`.mxl`, local audio, YouTube, or Spotify URL."""
    src_str = str(source)
    if is_audio_source(src_str):
        return ingest_audio(src_str, options=audio_options).leadsheet

    p = Path(src_str)
    ext = p.suffix.lower()
    if ext == ".json":
        return LeadSheet.from_dict(json.loads(p.read_text(encoding="utf-8")))
    if ext in (".mid", ".midi"):
        return load_midi_leadsheet(p)
    if ext in (".musicxml", ".xml", ".mxl"):
        return load_musicxml_leadsheet(p)
    raise ValueError(
        f"Unsupported input {src_str!r}. Use .json, .mid, .musicxml/.mxl, "
        "local audio (.mp3/.m4a/.wav/.flac), or a YouTube/Spotify URL."
    )


def _audio_opts_from_args(args: argparse.Namespace) -> AudioIngestOptions:
    meter_raw = getattr(args, "source_meter", None)
    stems_flag = getattr(args, "stems", None)
    use_stems = "auto" if stems_flag is None else ("always" if stems_flag else "never")
    return AudioIngestOptions(
        start_sec=float(getattr(args, "start", 0.0) or 0.0),
        duration_sec=getattr(args, "duration", None),
        time_signature=TimeSignature.parse(meter_raw) if meter_raw else None,
        tempo_bpm=getattr(args, "tempo", None),
        key=getattr(args, "source_key", None),
        quantize_grid=float(getattr(args, "grid", 0.25) or 0.25),
        quantize_mode=str(getattr(args, "quantize_mode", "smart") or "smart"),
        vocal_lag=str(getattr(args, "vocal_lag", "auto") or "auto"),
        beat_backend=str(getattr(args, "beat_backend", "auto") or "auto"),
        preserve_rubato_tempo=bool(getattr(args, "preserve_rubato", False)),
        backend=str(getattr(args, "backend", "auto") or "auto"),
        use_stems=use_stems,
        vocal_tracker=str(getattr(args, "vocal_tracker", "auto") or "auto"),
        stems_dir=getattr(args, "stems_dir", None),
        raw_out=getattr(args, "save_raw", None),
        beats_out=getattr(args, "save_beats", None),
        title=getattr(args, "title", None),
    )


def _cmd_styles(args: argparse.Namespace) -> int:
    styles = list_styles()
    if args.json:
        payload = [
            {
                "id": s.id,
                "name": s.name,
                "school": s.school,
                "reference_work": s.reference_work,
                "description": s.description,
                "preferred_meter": list(s.preferred_meter) if s.preferred_meter else None,
                "harmonic_idioms": list(s.harmonic_idioms),
                "agent_prompt_guidance": s.agent_prompt_guidance,
            }
            for s in styles
        ]
        print(json.dumps(payload, indent=2))
        return 0

    for s in styles:
        print(f"- {s.id} [{s.school}]: {s.name}")
        print(f"  Ref: {s.reference_work}")
        print(f"  {s.description}")
    return 0


def _cmd_audio_status(args: argparse.Namespace) -> int:
    st = get_audio_tool_status()
    if args.json:
        print(json.dumps(st.to_dict(), indent=2))
        return 0
    print(f"Local audio decoding: {'READY' if st.can_decode_local_audio else 'MISSING'} "
          f"(afconvert={st.afconvert or 'no'}, ffmpeg={st.ffmpeg or 'no'})")
    print(f"YouTube / Spotify:    {'READY' if st.can_ingest_youtube else 'NEEDS yt-dlp'} "
          f"(yt-dlp={st.yt_dlp or 'no'})")
    print(f"Neural stems (Demucs): {st.demucs or 'not installed (using built-in DSP)'}")
    print(f"Vocal F0 (pYIN):       {'READY (librosa)' if st.librosa_pyin else 'built-in YIN (install librosa for pYIN)'}")
    print(f"Basic Pitch neural:    {st.basic_pitch or 'not installed (using built-in DSP)'}")
    if st.recommended_next_install:
        print("Optional upgrades:")
        for tip in st.recommended_next_install:
            print(f"  - {tip}")
    return 0


def _cmd_extract(args: argparse.Namespace) -> int:
    opts = _audio_opts_from_args(args)
    opts.raw_out = args.output
    opts.beats_out = args.beats_out
    result = extract_audio_transcription(args.source, options=opts)
    raw = result.raw

    if args.json:
        print(
            json.dumps(
                {
                    "output": args.output,
                    "beats_out": args.beats_out,
                    "source_kind": result.source_kind,
                    "stems_used": result.stems_used,
                    "vocal_tracker_used": result.vocal_tracker_used,
                    "beat_tracker_used": raw.beat_grid.tracker_used,
                    "duration_sec": result.duration_sec,
                    "vocal_notes_count": len(raw.vocal_notes),
                    "instrumental_notes_count": len(raw.instrumental_notes),
                    "measures": raw.num_measures,
                    "tempo_bpm": raw.beat_grid.tempo_bpm,
                    "key": raw.key,
                    "notes": result.notes,
                },
                indent=2,
            )
        )
        return 0

    for note in result.notes:
        print(f"[extract] {note}")
    if args.output:
        print(f"RawTranscription JSON: {args.output}")
    if args.beats_out:
        print(f"Elastic BeatGrid JSON: {args.beats_out}")
    print(
        f"Summary: {raw.title} | {raw.key} | {raw.time_signature} | "
        f"{raw.beat_grid.tempo_bpm:.1f} BPM ({raw.beat_grid.tracker_used}) | "
        f"{raw.num_measures} bars | {len(raw.vocal_notes)} vocal notes"
    )
    return 0


def _cmd_quantize(args: argparse.Namespace) -> int:
    src_path = Path(args.input)
    q_opts = QuantizeOptions(
        mode=args.mode,
        fine_grid=float(args.grid),
        vocal_lag_mode=str(args.vocal_lag),
        scoop_max_beats=float(args.scoop_max),
        legato_fill_gap=float(args.legato_gap),
        align_harmony=not bool(args.no_align_harmony),
        auto_fix_phase=bool(args.fix_phase),
        preserve_rubato_tempo=bool(args.preserve_rubato),
    )

    ext = src_path.suffix.lower()
    if ext == ".json":
        payload = json.loads(src_path.read_text(encoding="utf-8"))
        if payload.get("kind") == "raw_transcription" or "beat_grid" in payload:
            raw = RawTranscription.from_dict(payload)
            q_res = quantize_transcription(raw, options=q_opts)
            input_kind = "raw_transcription"
        else:
            lead_in = LeadSheet.from_dict(payload)
            q_res = quantize_leadsheet(lead_in, options=q_opts)
            input_kind = "leadsheet"
    elif ext in (".mid", ".midi"):
        lead_in = load_midi_leadsheet(src_path, quantize_grid=0.125)
        q_res = quantize_leadsheet(lead_in, options=q_opts)
        input_kind = "midi"
    elif ext in (".musicxml", ".xml", ".mxl"):
        lead_in = load_musicxml_leadsheet(src_path)
        q_res = quantize_leadsheet(lead_in, options=q_opts)
        input_kind = "musicxml"
    else:
        raise ValueError(f"Unsupported quantize input {args.input!r}. Pass raw_transcription.json, leadsheet.json, .mid, or .musicxml.")

    lead = q_res.leadsheet
    rep = q_res.report

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(lead.to_dict(), indent=2), encoding="utf-8")

    if args.save_midi:
        write_leadsheet_midi(lead, args.save_midi)

    if args.json:
        print(
            json.dumps(
                {
                    "input_kind": input_kind,
                    "output": args.output,
                    "midi": args.save_midi,
                    "quantize_report": rep.to_dict(),
                    "leadsheet": lead.to_dict(),
                },
                indent=2,
            )
        )
        return 0

    print(
        f"[quantize] mode={rep.mode} grid={rep.effective_grid:g} | "
        f"lag={rep.estimated_global_lag_beats:+.3f}q ({rep.estimated_global_lag_ms:+.0f}ms) | "
        f"scoops_absorbed={rep.scoops_absorbed} | "
        f"offbeat_16ths={rep.offbeat_sixteenths_before}->{rep.offbeat_sixteenths_after} | "
        f"avg_shift={rep.mean_onset_shift_ms:.0f}ms | phase_fixes={rep.phase_fixes_applied} | notes={rep.total_notes}"
    )
    if rep.phase_issues:
        print(f"Phase alignment warnings ({len(rep.phase_issues)}):")
        for pi in rep.phase_issues:
            print(f"  [{pi.code}] conf={pi.confidence:.2f} | {pi.message}")
    if args.output:
        print(f"Clean LeadSheet JSON: {args.output}")
    if args.save_midi:
        print(f"Quantized MIDI:       {args.save_midi}")
    return 0


def _cmd_audit_phase(args: argparse.Namespace) -> int:
    lead = load_leadsheet(args.input, audio_options=_audio_opts_from_args(args))
    issues = audit_phase_alignment(lead)
    fixes_applied = 0
    if args.fix and issues:
        lead, fixes_applied = _apply_phase_fixes(lead, issues, eff_grid=float(args.grid))
        issues = audit_phase_alignment(lead)
        if args.output:
            out = Path(args.output)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(lead.to_dict(), indent=2), encoding="utf-8")

    if args.json:
        print(
            json.dumps(
                {
                    "input": args.input,
                    "output": args.output if args.fix else None,
                    "fixes_applied": fixes_applied,
                    "issues_count": len(issues),
                    "issues": [i.to_dict() for i in issues],
                },
                indent=2,
            )
        )
        return 0

    if fixes_applied:
        print(f"[audit-phase] Applied {fixes_applied} high-confidence phase fix(es).")
        if args.output:
            print(f"Fixed LeadSheet JSON: {args.output}")
    if not issues:
        print("[audit-phase] PASS: 0 half-beat / beat phase drift issues detected.")
    else:
        print(f"[audit-phase] Found {len(issues)} potential phase shift(s):")
        for pi in issues:
            print(f"  [{pi.code}] conf={pi.confidence:.2f} | {pi.message}")
    return 0


def _cmd_preview(args: argparse.Namespace) -> int:
    lead = load_leadsheet(args.input, audio_options=_audio_opts_from_args(args))
    score = build_leadsheet_preview_score(lead)

    out_xml = Path(args.output)
    write_musicxml(score, out_xml, include_chord_symbols=True)
    actual_midi = Path(args.midi) if args.midi else out_xml.with_suffix(".mid")
    write_score_midi(score, actual_midi)

    render_exts = [e for e in (args.render or "").split(",") if e.strip()]
    rendered: List[str] = []
    render_warnings: List[str] = []
    for ext in render_exts:
        clean_ext = ext.strip().lstrip(".")
        if not clean_ext:
            continue
        target = out_xml.with_suffix(f".{clean_ext}")
        try:
            render_with_musescore(out_xml, target)
            rendered.append(str(target))
        except Exception as exc:
            render_warnings.append(f"{clean_ext}: {exc}")

    if args.json:
        print(
            json.dumps(
                {
                    "musicxml": str(out_xml),
                    "midi": str(actual_midi),
                    "rendered": rendered,
                    "render_warnings": render_warnings,
                    "measures": len(score.measures),
                    "key": score.key,
                    "tempo_bpm": score.tempo_bpm,
                },
                indent=2,
            )
        )
        return 0

    print(f"Lead Sheet Preview MusicXML: {out_xml}")
    print(f"Lead Sheet Preview MIDI:     {actual_midi}")
    for r in rendered:
        print(f"Rendered:                    {r}")
    for w in render_warnings:
        print(f"Render note:                 {w}")
    return 0


def _cmd_ingest(args: argparse.Namespace) -> int:
    opts = _audio_opts_from_args(args)
    result = ingest_audio(args.source, options=opts)
    lead = result.leadsheet

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(lead.to_dict(), indent=2), encoding="utf-8")

    if args.save_midi:
        write_leadsheet_midi(lead, args.save_midi)

    if args.json:
        print(
            json.dumps(
                {
                    "output": args.output,
                    "midi": args.save_midi,
                    "raw_out": opts.raw_out,
                    "beats_out": opts.beats_out,
                    "source_kind": result.source_kind,
                    "backend_used": result.backend_used,
                    "stems_used": result.stems_used,
                    "duration_sec": result.duration_sec,
                    "quantize_report": result.quantize_report.to_dict() if result.quantize_report else None,
                    "notes": result.notes,
                    "leadsheet": lead.to_dict(),
                },
                indent=2,
            )
        )
        return 0

    for note in result.notes:
        print(f"[ingest] {note}")
    if args.output:
        print(f"LeadSheet JSON: {args.output}")
    if args.save_midi:
        print(f"Extracted MIDI: {args.save_midi}")
    print(f"Summary: {lead.title} | {lead.key} | {lead.time_signature} | {lead.tempo_bpm:.1f} BPM | {len(lead.measures)} bars")
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    lead = load_leadsheet(args.input, audio_options=_audio_opts_from_args(args))
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(lead.to_dict(), indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(lead.to_dict(), indent=2))
        return 0

    key_info = parse_key(lead.key)
    all_pitches = [n.pitch for m in lead.measures for n in m.melody if n.pitch is not None]
    range_str = (
        f"{midi_to_note_name(min(all_pitches), key_info)} .. {midi_to_note_name(max(all_pitches), key_info)}"
        if all_pitches
        else "none"
    )
    print(f"Title:      {lead.title}")
    print(f"Key:        {lead.key}")
    print(f"Meter:      {lead.time_signature}")
    print(f"Tempo:      {lead.tempo_bpm:.1f} BPM")
    print(f"Measures:   {len(lead.measures)}")
    print(f"Mel. range: {range_str}")
    print("Progression:")
    for m in lead.measures:
        chords = ", ".join(c.symbol for c in m.chords) or "-"
        sec = f" [{m.section}]" if m.section else ""
        mel_str = " ".join(
            f"{midi_to_note_name(n.pitch, key_info)}({n.duration:g})"
            for n in m.melody
            if n.pitch is not None
        )
        print(f"  Bar {m.number:2d}{sec}: {chords:14s} | {mel_str}")
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    lead = load_leadsheet(args.input, audio_options=_audio_opts_from_args(args))
    plan = create_arrangement_plan(
        lead,
        style_id=args.style,
        target_key=args.key,
        target_meter=args.meter,
        difficulty=args.difficulty,
        add_intro=args.intro,
        add_coda=args.coda,
    )
    spec = ArrangementSpec(plan=plan)
    text = json.dumps(spec.to_dict(), indent=2)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"Wrote arrangement spec to {out}")
    else:
        print(text)
    return 0


def _export_and_report(
    lead: LeadSheet,
    spec: ArrangementSpec,
    output_musicxml: Path,
    midi_path: Optional[Path],
    render_exts: List[str],
    include_chords: bool,
    json_out: bool,
    expected_duration_sec: Optional[float] = None,
) -> int:
    score = realize_arrangement(lead, spec)
    report = critique_score(score, expected_duration_sec=expected_duration_sec)

    write_musicxml(score, output_musicxml, include_chord_symbols=include_chords)
    actual_midi = midi_path or output_musicxml.with_suffix(".mid")
    write_score_midi(score, actual_midi)

    rendered: List[str] = []
    render_warnings: List[str] = []
    for ext in render_exts:
        clean_ext = ext.strip().lstrip(".")
        if not clean_ext:
            continue
        target = output_musicxml.with_suffix(f".{clean_ext}")
        try:
            render_with_musescore(output_musicxml, target)
            rendered.append(str(target))
        except Exception as exc:
            render_warnings.append(f"{clean_ext}: {exc}")

    if json_out:
        print(
            json.dumps(
                {
                    "musicxml": str(output_musicxml),
                    "midi": str(actual_midi),
                    "rendered": rendered,
                    "render_warnings": render_warnings,
                    "critique": report.to_dict(),
                },
                indent=2,
            )
        )
    else:
        print(f"MusicXML: {output_musicxml}")
        print(f"MIDI:     {actual_midi}")
        for r in rendered:
            print(f"Rendered: {r}")
        for w in render_warnings:
            print(f"Render note: {w}")
        print(f"Critic:   {report.summary}")
        for issue in report.issues[:10]:
            print(f"  [{issue.severity.upper()}] bar {issue.measure} ({issue.hand}) {issue.code}: {issue.message}")
    return 0 if report.passed else 2


def _cmd_build(args: argparse.Namespace) -> int:
    lead = load_leadsheet(args.input, audio_options=_audio_opts_from_args(args))
    spec_data = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    spec = ArrangementSpec.from_dict(spec_data)
    render_exts = [e for e in (args.render or "").split(",") if e.strip()]
    return _export_and_report(
        lead=lead,
        spec=spec,
        output_musicxml=Path(args.output),
        midi_path=Path(args.midi) if args.midi else None,
        render_exts=render_exts,
        include_chords=args.include_chords,
        json_out=args.json,
        expected_duration_sec=getattr(args, "expected_duration", None),
    )


def _cmd_arrange(args: argparse.Namespace) -> int:
    lead = load_leadsheet(args.input, audio_options=_audio_opts_from_args(args))
    if args.save_leadsheet:
        lp = Path(args.save_leadsheet)
        lp.parent.mkdir(parents=True, exist_ok=True)
        lp.write_text(json.dumps(lead.to_dict(), indent=2), encoding="utf-8")

    if args.api:
        from .llm_gemini import generate_spec_with_gemini

        spec = generate_spec_with_gemini(
            lead=lead,
            style_id=args.style,
            prompt=args.prompt,
            model=args.model,
            target_key=args.key,
            target_meter=args.meter,
            difficulty=args.difficulty,
        )
    else:
        plan = create_arrangement_plan(
            lead,
            style_id=args.style,
            target_key=args.key,
            target_meter=args.meter,
            difficulty=args.difficulty,
            add_intro=args.intro,
            add_coda=args.coda,
        )
        spec = ArrangementSpec(plan=plan)

    if args.save_spec:
        sp = Path(args.save_spec)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(spec.to_dict(), indent=2), encoding="utf-8")

    render_exts = [e for e in (args.render or "").split(",") if e.strip()]
    return _export_and_report(
        lead=lead,
        spec=spec,
        output_musicxml=Path(args.output),
        midi_path=Path(args.midi) if args.midi else None,
        render_exts=render_exts,
        include_chords=args.include_chords,
        json_out=args.json,
        expected_duration_sec=getattr(args, "expected_duration", None),
    )


def _cmd_validate(args: argparse.Namespace) -> int:
    lead = load_leadsheet(args.input, audio_options=_audio_opts_from_args(args))
    if args.spec:
        spec = ArrangementSpec.from_dict(json.loads(Path(args.spec).read_text(encoding="utf-8")))
    else:
        spec = ArrangementSpec(plan=create_arrangement_plan(lead, style_id=args.style))
    score = realize_arrangement(lead, spec)
    report = critique_score(score, max_hand_span=args.max_span)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.summary)
        for issue in report.issues:
            print(f"  [{issue.severity.upper()}] bar {issue.measure} ({issue.hand}) {issue.code}: {issue.message}")
            if issue.suggestion:
                print(f"     -> {issue.suggestion}")
    return 0 if report.passed else 2


def _cmd_musescore_status(args: argparse.Namespace) -> int:
    st = get_musescore_status()
    if args.json:
        print(json.dumps(st.__dict__, indent=2))
    else:
        print(st.message)
    return 0 if st.available else 1


def _cmd_render(args: argparse.Namespace) -> int:
    out = render_with_musescore(args.input, args.output)
    print(f"Rendered {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="piano-arranger",
        description="Solo piano arranging toolkit & MuseScore 4 MusicXML generator.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    def add_audio_flags(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--start", type=float, default=0.0, help="Audio clip start offset in seconds")
        sp.add_argument("--duration", type=float, default=None, help="Audio clip max duration in seconds")
        sp.add_argument("--tempo", type=float, default=None, help="Optional known source tempo override (BPM)")
        sp.add_argument("--source-key", default=None, help="Optional known source key override for audio")
        sp.add_argument("--source-meter", default=None, help="Optional source meter for audio (default: 4/4)")
        sp.add_argument("--grid", type=float, default=0.25, help="Audio melody quantization grid in beats (default: 0.25)")
        sp.add_argument("--quantize-mode", default="smart", choices=["smart", "strict", "nearest"], help="Rubato quantization mode (default: smart)")
        sp.add_argument("--vocal-lag", default="auto", help="Vocal lag compensation in beats: auto, none, or float (default: auto)")
        sp.add_argument("--beat-backend", default="auto", choices=["auto", "librosa", "dsp_dp", "uniform"], help="Elastic beat tracking backend")
        sp.add_argument("--preserve-rubato", action="store_true", help="Write local rubato tempo markers onto measures")
        sp.add_argument("--backend", default="auto", choices=["auto", "dsp", "basic-pitch"])
        sp.add_argument("--vocal-tracker", default="auto", choices=["auto", "pyin", "yin", "skyline"])
        sp.add_argument("--stems", dest="stems", action="store_true", default=None, help="Force Demucs stem separation")
        sp.add_argument("--no-stems", dest="stems", action="store_false", help="Disable Demucs stem separation")
        sp.add_argument("--stems-dir", default=None, help="Directory to save/reuse separated Demucs stems")
        sp.add_argument("--title", default=None, help="Optional song title override")

    s_styles = sub.add_parser("styles", help="List available piano arrangement styles.")
    s_styles.add_argument("--json", action="store_true")
    s_styles.set_defaults(func=_cmd_styles)

    s_ast = sub.add_parser("audio-status", help="Check available audio decoding, YouTube, and neural MIR tools.")
    s_ast.add_argument("--json", action="store_true")
    s_ast.set_defaults(func=_cmd_audio_status)

    s_ext = sub.add_parser("extract", help="Stages 1-3: Acquire audio, separate stems, track elastic beats, and save unquantized RawTranscription JSON.")
    s_ext.add_argument("source", help="Local audio (.mp3/.m4a/.wav/.flac), YouTube URL, or Spotify track URL")
    s_ext.add_argument("-o", "--output", required=True, help="Write Stage-3 raw_transcription.json")
    s_ext.add_argument("--beats-out", default=None, help="Also save Stage-2 elastic BeatGrid JSON (beats.json)")
    add_audio_flags(s_ext)
    s_ext.add_argument("--json", action="store_true")
    s_ext.set_defaults(func=_cmd_extract)

    s_q = sub.add_parser("quantize", help="Stage 4: Rubato-aware smart quantization (raw_transcription.json or leadsheet.json -> clean LeadSheet JSON).")
    s_q.add_argument("input", help="Path to raw_transcription.json, leadsheet.json, .mid, or .musicxml")
    s_q.add_argument("-o", "--output", required=True, help="Write clean LeadSheet JSON")
    s_q.add_argument("--mode", default="smart", choices=["smart", "strict", "nearest"], help="Quantization mode (default: smart)")
    s_q.add_argument("--grid", type=float, default=0.25, help="Finest allowed grid in beats (0.25 for smart, 0.5 for strict)")
    s_q.add_argument("--vocal-lag", default="auto", help="Vocal lag compensation: auto, none, or numeric beats")
    s_q.add_argument("--scoop-max", type=float, default=0.22, help="Max beats for vocal scoop absorption (default: 0.22)")
    s_q.add_argument("--legato-gap", type=float, default=0.25, help="Max gap in beats closed inside phrases (default: 0.25)")
    s_q.add_argument("--no-align-harmony", action="store_true", help="Disable chord-tone downbeat attraction during snapping")
    s_q.add_argument("--fix-phase", action="store_true", help="Auto-apply high-confidence half-beat/beat phrase phase fixes")
    s_q.add_argument("--preserve-rubato", action="store_true", help="Attach local rubato tempo changes to measures")
    s_q.add_argument("--save-midi", default=None, help="Also save quantized LeadSheet as MIDI")
    s_q.add_argument("--json", action="store_true")
    s_q.set_defaults(func=_cmd_quantize)

    s_ap = sub.add_parser("audit-phase", help="Detect (and optionally fix) half-beat / beat phase shifts in a LeadSheet.")
    s_ap.add_argument("input", help="Lead sheet (.json, .mid, .musicxml, .mxl)")
    s_ap.add_argument("--fix", action="store_true", help="Auto-apply high-confidence phase shift fixes")
    s_ap.add_argument("-o", "--output", default=None, help="Output path for fixed LeadSheet JSON (used with --fix)")
    add_audio_flags(s_ap)
    s_ap.add_argument("--json", action="store_true")
    s_ap.set_defaults(func=_cmd_audit_phase)

    s_prev = sub.add_parser("preview", help="Stage 4 Checkpoint: Render a bare Lead Sheet preview (exact melody + simple quiet block chords + chord symbols).")
    s_prev.add_argument("input", help="Lead sheet (.json, .mid, .musicxml, .mxl), audio file, or URL")
    s_prev.add_argument("-o", "--output", required=True, help="Output preview .musicxml path")
    s_prev.add_argument("--midi", default=None, help="Optional output .mid path")
    s_prev.add_argument("--render", default=None, help="Comma-separated MuseScore outputs e.g. pdf,mp3,mscz")
    add_audio_flags(s_prev)
    s_prev.add_argument("--json", action="store_true")
    s_prev.set_defaults(func=_cmd_preview)

    s_ing = sub.add_parser("ingest", help="Convenience Stages 1-4: Extract & smart-quantize a symbolic LeadSheet JSON from audio or URL.")
    s_ing.add_argument("source", help="Local audio (.mp3/.m4a/.wav/.flac), YouTube URL, or Spotify track URL")
    s_ing.add_argument("-o", "--output", help="Write extracted LeadSheet JSON to file")
    s_ing.add_argument("--save-raw", default=None, help="Also save Stage-3 unquantized raw_transcription.json")
    s_ing.add_argument("--save-beats", default=None, help="Also save Stage-2 elastic BeatGrid JSON (beats.json)")
    s_ing.add_argument("--save-midi", default=None, help="Also save extracted LeadSheet as MIDI")
    add_audio_flags(s_ing)
    s_ing.add_argument("--json", action="store_true")
    s_ing.set_defaults(func=_cmd_ingest)

    s_inspect = sub.add_parser("inspect", help="Inspect a MIDI, MusicXML, JSON, audio file, or YouTube/Spotify URL.")
    s_inspect.add_argument("input", help="Path to .mid, .musicxml, .mxl, .json, audio file, or URL")
    s_inspect.add_argument("-o", "--output", help="Optionally write canonical LeadSheet JSON")
    add_audio_flags(s_inspect)
    s_inspect.add_argument("--json", action="store_true")
    s_inspect.set_defaults(func=_cmd_inspect)

    def add_plan_flags(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--style", default="chopin-ballade-1", help="Style id (default: chopin-ballade-1)")
        sp.add_argument("--key", default=None, help="Target key override (e.g. 'G minor')")
        sp.add_argument("--meter", default=None, help="Target meter override (e.g. '6/4' or '4/4')")
        sp.add_argument("--difficulty", default="advanced", choices=["intermediate", "advanced", "virtuoso"])
        sp.add_argument("--intro", dest="intro", action="store_true", default=None)
        sp.add_argument("--no-intro", dest="intro", action="store_false")
        sp.add_argument("--coda", dest="coda", action="store_true", default=None)
        sp.add_argument("--no-coda", dest="coda", action="store_false")

    s_plan = sub.add_parser("plan", help="Generate an editable ArrangementSpec JSON plan.")
    s_plan.add_argument("input", help="Lead sheet (.json, .mid, .musicxml, .mxl), audio file, or URL")
    add_plan_flags(s_plan)
    add_audio_flags(s_plan)
    s_plan.add_argument("-o", "--output", help="Write spec JSON to file")
    s_plan.set_defaults(func=_cmd_plan)

    s_build = sub.add_parser("build", help="Realize an ArrangementSpec JSON into MusicXML + MIDI.")
    s_build.add_argument("input", help="Lead sheet (.json, .mid, .musicxml, .mxl), audio file, or URL")
    s_build.add_argument("--spec", required=True, help="Path to ArrangementSpec JSON")
    s_build.add_argument("-o", "--output", required=True, help="Output .musicxml or .mxl path")
    s_build.add_argument("--midi", default=None, help="Optional output .mid path")
    s_build.add_argument("--render", default=None, help="Comma-separated MuseScore outputs e.g. mscz,pdf,mp3")
    s_build.add_argument("--include-chords", action="store_true")
    s_build.add_argument("--expected-duration", type=float, default=None, help="Expected source song duration (seconds) for pacing audit")
    add_audio_flags(s_build)
    s_build.add_argument("--json", action="store_true")
    s_build.set_defaults(func=_cmd_build)

    s_arr = sub.add_parser("arrange", help="One-shot ingest/plan/build/validate and export MusicXML + MIDI.")
    s_arr.add_argument("input", help="Lead sheet (.json, .mid, .musicxml, .mxl), audio file, or URL")
    add_plan_flags(s_arr)
    add_audio_flags(s_arr)
    s_arr.add_argument("-o", "--output", required=True, help="Output .musicxml or .mxl path")
    s_arr.add_argument("--midi", default=None, help="Optional output .mid path")
    s_arr.add_argument("--save-leadsheet", default=None, help="Save extracted LeadSheet JSON (recommended for audio)")
    s_arr.add_argument("--save-spec", default=None, help="Save the generated ArrangementSpec JSON")
    s_arr.add_argument("--render", default=None, help="Comma-separated MuseScore outputs e.g. mscz,pdf,mp3")
    s_arr.add_argument("--include-chords", action="store_true")
    s_arr.add_argument("--api", action="store_true", help="Use standalone Gemini API (requires GEMINI_API_KEY)")
    s_arr.add_argument("--prompt", default="", help="Extra arrangement instruction for --api mode")
    s_arr.add_argument("--model", default="gemini-2.5-pro", help="Gemini model name for --api mode")
    s_arr.add_argument("--json", action="store_true")
    s_arr.set_defaults(func=_cmd_arrange)

    s_val = sub.add_parser("validate", help="Run the playability & theory critic on an arrangement.")
    s_val.add_argument("input", help="Lead sheet (.json, .mid, .musicxml, .mxl), audio file, or URL")
    s_val.add_argument("--spec", default=None, help="ArrangementSpec JSON to evaluate")
    s_val.add_argument("--style", default="chopin-ballade-1")
    s_val.add_argument("--max-span", type=int, default=12)
    add_audio_flags(s_val)
    s_val.add_argument("--json", action="store_true")
    s_val.set_defaults(func=_cmd_validate)

    s_ms = sub.add_parser("musescore-status", help="Check whether MuseScore 4 CLI is available.")
    s_ms.add_argument("--json", action="store_true")
    s_ms.set_defaults(func=_cmd_musescore_status)

    s_ren = sub.add_parser("render", help="Render a MusicXML file via MuseScore 4 CLI.")
    s_ren.add_argument("input", help="Input .musicxml or .mxl")
    s_ren.add_argument("-o", "--output", required=True, help="Target .mscz, .pdf, .png, .mp3, or .wav")
    s_ren.set_defaults(func=_cmd_render)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
