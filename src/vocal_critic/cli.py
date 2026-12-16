"""CLI entrypoint for vocal-critic (`python -m vocal_critic preflight|audit ...`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .critic import audit_vocal_performance
from .lever_ledger import append_sheet_diff_to_ledger, summarize_lever_ledger
from .preflight import audit_score_preflight
from .sheet_diff import run_sheet_diff_audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vocal-critic",
        description="5-Pillar Eyes + Ears Music Craft Critic for open-source vocal & jazz synthesis.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pre = sub.add_parser("preflight", help="Run Pre-GPU melodic singability, composition craft & harmony check on a score JSON.")
    p_pre.add_argument("--score", type=Path, required=True, help="Path to score JSON file.")

    p_sh = sub.add_parser("sheet-diff", help="Transcribe dry vocal stem and engrave 3-staff Intended-vs-Performed sheet music.")
    p_sh.add_argument("--vocal", type=Path, required=True, help="Dry isolated vocal WAV path.")
    p_sh.add_argument("--score", type=Path, required=True, help="Intended score JSON path.")
    p_sh.add_argument("--out-dir", type=Path, required=True, help="Output directory for MusicXML, SVG, PNG, timemap & diff JSON.")
    p_sh.add_argument("--stem", type=str, default="audit_sheet", help="Output filename stem.")
    p_sh.add_argument("--singer", type=str, default=None, help="Optional singer filter.")
    p_sh.add_argument("--no-basic-pitch", action="store_true", help="Use pure-NumPy F0 note segmenter instead of Basic Pitch ONNX.")
    p_sh.add_argument("--no-fcpe", action="store_true", help="Force pure-NumPy YIN pitch tracker.")
    p_sh.add_argument("--no-png", action="store_true", help="Skip PNG rasterization (MusicXML + SVG only).")
    p_sh.add_argument("--ledger", type=Path, default=None, help="Optional lever_matrix.json path to append empirical note telemetry.")
    p_sh.add_argument("--track-id", type=str, default=None, help="Track ID for lever ledger entry.")

    p_aud = sub.add_parser("audit", help="Run 5-pillar acoustic, visual-flow, and optional local Ear/Eye audit.")
    p_aud.add_argument("--vocal", type=Path, required=True, help="Isolated vocal WAV path.")
    p_aud.add_argument("--backing", type=Path, default=None, help="Backing/instrumental WAV path for CQT consonance.")
    p_aud.add_argument("--mix", type=Path, default=None, help="Full mixed WAV path for local Ear models.")
    p_aud.add_argument("--score", type=Path, default=None, help="Optional score JSON for uncorrected A4=440 pitch audit.")
    p_aud.add_argument("--singer", type=str, default=None, help="Filter score phrases by singer name (e.g. solomon/celeste).")
    p_aud.add_argument("--window", type=str, default=None, help="Optional start:end window in seconds (e.g. 10:56).")
    p_aud.add_argument("--svg", type=Path, default=None, help="Optional output path for Visual Pitch-vs-Harmony SVG.")
    p_aud.add_argument("--png", type=Path, default=None, help="Optional output path for Visual Pitch-vs-Harmony PNG.")
    p_aud.add_argument("--ears", action="store_true", help="Enable local Apache-2.0 Ear models (Qwen2.5-Omni-7B + CLAP).")
    p_aud.add_argument("--eye", action="store_true", help="Enable local Ollama Vision Eye (qwen3-vl:8b-instruct on PNG).")
    p_aud.add_argument("--reference-mix", type=Path, default=None, help="Reference champion mix WAV for Pairwise A/B Ear mode.")
    p_aud.add_argument("--no-fcpe", action="store_true", help="Force pure-NumPy YIN pitch tracker (CPU-only mode).")
    p_aud.add_argument("--per", type=float, default=None, help="Optional externally measured assembled Whisper PER percent.")
    p_aud.add_argument("--title", type=str, default=None, help="Optional report title.")
    p_aud.add_argument("--out-json", type=Path, default=None, help="Optional path to save full JSON report.")

    args = parser.parse_args(argv)
    if args.cmd == "preflight":
        sc = json.loads(args.score.read_text(encoding="utf-8"))
        rep = audit_score_preflight(sc)
        print(json.dumps(rep.to_dict(), indent=2))
        return 0 if rep.verdict != "FAIL" else 1

    if args.cmd == "sheet-diff":
        sc = json.loads(args.score.read_text(encoding="utf-8"))
        rep = run_sheet_diff_audit(
            vocal_wav=args.vocal,
            score=sc,
            out_dir=args.out_dir,
            stem=args.stem,
            singer_filter=args.singer,
            use_basic_pitch=not args.no_basic_pitch,
            use_fcpe=not args.no_fcpe,
            render_png=not args.no_png,
        )
        if args.ledger:
            ledger = append_sheet_diff_to_ledger(
                args.ledger, rep, track_id=args.track_id or args.stem,
            )
            summary = summarize_lever_ledger(ledger)
            (args.ledger.parent / "lever_summary.json").write_text(
                json.dumps(summary, indent=2) + "\n", encoding="utf-8",
            )
        print(json.dumps(rep.to_dict(), indent=2))
        return 0 if rep.verdict != "FAIL" else 1

    win = None
    if args.window:
        sep = ":" if ":" in args.window else ("," if "," in args.window else None)
        if sep is None:
            parser.error(f"Invalid --window '{args.window}': expected START:END or START,END in seconds.")
        a_s, b_s = args.window.split(sep, 1)
        try:
            win = (float(a_s), float(b_s))
        except ValueError:
            parser.error(f"Invalid --window '{args.window}': start and end must be numbers.")
        if win[1] <= win[0]:
            parser.error(f"Invalid --window '{args.window}': end must be greater than start.")
    sc = json.loads(args.score.read_text(encoding="utf-8")) if args.score else None
    rep = audit_vocal_performance(
        vocal_wav=args.vocal,
        backing_wav=args.backing,
        mix_wav=args.mix,
        score=sc,
        singer_filter=args.singer,
        window_sec=win,
        out_svg=args.svg,
        out_png=args.png,
        enable_ears=args.ears,
        enable_eye=args.eye,
        reference_mix_wav=args.reference_mix,
        use_fcpe=not args.no_fcpe,
        assembled_per_pct=args.per,
        title=args.title,
    )
    payload = json.dumps(rep.to_dict(), indent=2)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if rep.verdict != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
