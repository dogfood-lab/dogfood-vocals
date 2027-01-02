"""CLI entrypoint for vocal-critic (`python -m vocal_critic preflight|audit ...`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import uuid

from .pattern_db import CritiqueRecord, PatternDatabase


class _CLIInputError(Exception):
    """Structured user-input error rendered cleanly to stderr with exit code 2."""


def _load_json_file(path: Path, label: str = "JSON file"):
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _CLIInputError(f"Error: cannot read {label} '{path}': {exc}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise _CLIInputError(f"Error: invalid JSON in {label} '{path}': {exc}") from exc


def _parse_json_str(raw: str, label: str = "JSON argument"):
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise _CLIInputError(f"Error: invalid JSON for {label}: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vocal-critic",
        description="5-Pillar Eyes + Ears Music Craft Critic for open-source vocal & jazz synthesis.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pre = sub.add_parser("preflight", help="Run Pre-GPU melodic singability, composition craft & harmony check on a score JSON.")
    p_pre.add_argument("--score", type=Path, required=True, help="Path to score JSON file.")

    p_ex = sub.add_parser("expression-scan", help="Audit vocal expressiveness (phrase dynamic range, swell, glare-to-warmth, CPPS) on a dry vocal WAV.")
    p_ex.add_argument("wav", type=Path, help="Dry isolated vocal WAV path.")
    p_ex.add_argument("--score", type=Path, default=None, help="Optional intended score JSON path.")
    p_ex.add_argument("--json", action="store_true", help="Emit ExpressivenessReport JSON to stdout.")

    p_vib = sub.add_parser("vibrato-scan", help="Audit vocal vibrato rate, extent, delayed bloom, and wobble/flat defects on a dry vocal WAV.")
    p_vib.add_argument("wav", type=Path, help="Dry isolated vocal WAV path.")
    p_vib.add_argument("--score", type=Path, default=None, help="Optional intended score JSON path.")
    p_vib.add_argument("--json", action="store_true", help="Emit VibratoReport JSON to stdout.")

    p_sc = sub.add_parser("scorecard", help="Run unified 3-engine studio vocal scorecard (glitch + expressiveness + vibrato) on a dry vocal WAV.")
    p_sc.add_argument("wav", type=Path, help="Dry isolated vocal WAV path.")
    p_sc.add_argument("--score", type=Path, default=None, help="Optional intended score JSON path.")
    p_sc.add_argument("--backing", type=Path, default=None, help="Optional backing/instrumental WAV path for PAT-030 mix vocal pocket audit.")
    fmt_grp = p_sc.add_mutually_exclusive_group()
    fmt_grp.add_argument("--json", action="store_true", help="Emit StudioVocalScorecard JSON to stdout.")
    fmt_grp.add_argument("--markdown", action="store_true", help="Emit GitHub-ready Markdown scorecard table to stdout.")
    p_sc.add_argument("--out-json", type=Path, default=None, help="Optional path to save full JSON scorecard report.")
    p_sc.add_argument("--no-fcpe", action="store_true", help="Use pure-NumPy YIN pitch tracker (default, CPU-only mode).")
    p_sc.add_argument("--fcpe", action="store_true", help="Enable FCPE pitch tracker if installed.")
    p_sc.add_argument("--max-rubato-lag-ms", type=float, default=0.0, help="Max PAT-028 rubato onset lag tolerance in ms (0..250).")
    p_sc.add_argument("--scat-groove", action="store_true", help="Run PAT-038..041 a cappella & scat groove profiler.")

    p_pock = sub.add_parser("pocket-scan", help="Audit PAT-030 vocal-to-backing midrange pocket separation on dry vocal + backing WAVs.")
    p_pock.add_argument("--vocal", type=Path, required=True, help="Dry isolated vocal WAV path.")
    p_pock.add_argument("--backing", type=Path, required=True, help="Backing/instrumental WAV path.")
    p_pock.add_argument("--json", action="store_true", help="Emit audit_mix_vocal_pocket JSON to stdout.")

    p_cry = sub.add_parser("cry-scan", help="Audit PAT-027 cry/sob warmth vs pressed strain on a dry vocal WAV.")
    p_cry.add_argument("wav", type=Path, help="Dry isolated vocal WAV path.")
    p_cry.add_argument("--f0", type=float, default=None, help="Optional fixed F0 in Hz (single-note slice mode).")
    p_cry.add_argument("--json", action="store_true", help="Emit audit_cry_warmth JSON to stdout.")

    p_scat = sub.add_parser("scat-scan", help="Profile a cappella & scat groove, swing bounce, blue scoops, and fall-offs on a dry vocal WAV.")
    p_scat.add_argument("wav", type=Path, help="Dry isolated vocal WAV path.")
    p_scat.add_argument("--no-fcpe", action="store_true", help="Use pure-NumPy YIN pitch tracker (CPU-only mode).")
    p_scat.add_argument("--no-archival-bandlimit", action="store_true", help="Disable 110-3000 Hz archival 78rpm bandpass filter.")
    p_scat.add_argument("--json", action="store_true", help="Emit profile_acapella_scat_shape JSON to stdout.")

    p_gl = sub.add_parser("glitch-scan", help="Run 5-gate white-box hiccup, LPC-12 click, pre-chirp, voicing-flicker, and CPPS periodicity/octave-jump forensics on a dry vocal WAV.")
    p_gl.add_argument("--vocal", type=Path, required=True, help="Dry isolated vocal WAV path.")
    p_gl.add_argument("--score", type=Path, default=None, help="Optional intended score JSON path.")
    p_gl.add_argument("--no-fcpe", action="store_true", help="Use pure-NumPy YIN pitch tracker (CPU-only mode).")
    p_gl.add_argument("--out-json", type=Path, default=None, help="Optional path to save full JSON forensics report.")
    p_gl.add_argument("--max-rubato-lag-ms", type=float, default=0.0, help="Max PAT-028 rubato onset lag tolerance in ms (0..250).")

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

    p_at = sub.add_parser("shape-atlas", help="Extract 10-variable P-center Vocal Shape Profiles & render Two-View Atlas SVG/PNG/HTML.")
    p_at.add_argument("--manifest", type=Path, default=None, help="JSON list of {id, wav, title, tier, style_archetype, license, score?, melody_template?, audio_rel?}.")
    p_at.add_argument("--vocal", type=Path, default=None, help="Single isolated vocal WAV path (alternative to --manifest).")
    p_at.add_argument("--score", type=Path, default=None, help="Optional intended score JSON for single --vocal.")
    p_at.add_argument("--tier", type=str, default="tier1_full_physics", choices=["tier1_full_physics", "tier2_pitch_rubato", "synthetic_render"])
    p_at.add_argument("--style", type=str, default="gospel_soul", choices=["folk_hymn", "gospel_soul", "lyric_classical"])
    p_at.add_argument("--melody-template", type=str, default="new_britain", choices=["new_britain", "calibration_notes"])
    p_at.add_argument("--title", type=str, default=None, help="Title for single --vocal or atlas header.")
    p_at.add_argument("--out-dir", type=Path, required=True, help="Output directory for shape_profiles.json, vocal_shape_atlas.svg/png/html.")
    p_at.add_argument("--no-fcpe", action="store_true", help="Force pure-NumPy YIN pitch tracker (CPU-only mode).")
    p_at.add_argument("--no-png", action="store_true", help="Skip PNG rasterization.")

    p_pat = sub.add_parser("patterns", help="Query, search, export briefs, and record critiques in the SQLite FTS5 pattern DB.")
    pat_sub = p_pat.add_subparsers(dest="patterns_cmd", required=True)

    p_pat_list = pat_sub.add_parser("list", help="List empirical patterns from the database.")
    p_pat_list.add_argument("--db", type=Path, default=None, help="Optional SQLite DB path (defaults to in-memory seeded catalog).")
    p_pat_list.add_argument("--domain", type=str, default=None, help="Filter by domain.")
    p_pat_list.add_argument("--status", choices=["PROVEN", "FALSIFIED", "CANDIDATE"], default=None, help="Filter by status.")
    p_pat_list.add_argument("--json", action="store_true", help="Emit JSON array to stdout.")

    p_pat_search = pat_sub.add_parser("search", help="Full-text search empirical patterns via SQLite FTS5.")
    p_pat_search.add_argument("query", type=str, help="Search query text.")
    p_pat_search.add_argument("--db", type=Path, default=None, help="Optional SQLite DB path (defaults to in-memory seeded catalog).")
    p_pat_search.add_argument("--json", action="store_true", help="Emit JSON array to stdout.")

    p_pat_brief = pat_sub.add_parser("brief", help="Export a Markdown songwriting brief from the pattern DB.")
    p_pat_brief.add_argument("--db", type=Path, default=None, help="Optional SQLite DB path (defaults to in-memory seeded catalog).")
    p_pat_brief.add_argument("--genre", type=str, default="ballad", help="Target genre heading.")
    p_pat_brief.add_argument("--out", type=Path, default=None, help="Optional output Markdown file path.")

    p_pat_crit = pat_sub.add_parser("record-critique", help="Record a song critique linked to pattern IDs.")
    p_pat_crit.add_argument("--db", type=Path, required=True, help="SQLite DB path.")
    p_pat_crit.add_argument("--song-id", type=str, required=True, help="Song identifier.")
    p_pat_crit.add_argument("--song-kind", choices=["original", "reference", "standard"], required=True, help="Kind of song.")
    p_pat_crit.add_argument("--reviewer", choices=["director", "ai_studio", "gemini_agent", "white_box"], required=True, help="Reviewer source.")
    p_pat_crit.add_argument("--summary", type=str, required=True, help="Concise critique summary.")
    p_pat_crit.add_argument("--patterns", type=str, default="", help="Comma-separated linked pattern IDs (e.g. PAT-001,PAT-007).")
    p_pat_crit.add_argument("--scores-json", type=str, default="{}", help="Optional JSON object of scores.")
    p_pat_crit.add_argument("--json", action="store_true", help="Emit recorded critique JSON to stdout.")

    p_pat_ext = pat_sub.add_parser("extract-shape", help="Extract cross-version vocal shape candidates from 2+ recording contour JSONs.")
    p_pat_ext.add_argument("--in-json", type=Path, required=True, help="Input contours JSON file.")
    p_pat_ext.add_argument("--out-json", type=Path, required=True, help="Output vocal-patterns/v1 candidates JSON path.")
    p_pat_ext.add_argument("--report-md", type=Path, default=None, help="Optional output Markdown comparison report path.")
    p_pat_ext.add_argument("--json", action="store_true", help="Emit extracted bundle JSON to stdout.")

    p_pat_imp = pat_sub.add_parser("import-candidates", help="Import extracted vocal-patterns/v1 candidate records into SQLite FTS5 DB.")
    p_pat_imp.add_argument("--db", type=Path, required=True, help="SQLite DB path.")
    p_pat_imp.add_argument("--in-json", type=Path, required=True, help="Input candidates JSON file.")
    p_pat_imp.add_argument("--promote-proven", action="store_true", help="Promote imported records to PROVEN status.")
    p_pat_imp.add_argument("--json", action="store_true", help="Emit import summary JSON to stdout.")

    p_pat_prom = pat_sub.add_parser("promote", help="Update a pattern's lifecycle status and refresh FTS5 index.")
    p_pat_prom.add_argument("pattern_id", type=str, help="Pattern ID (e.g. PAT-020).")
    p_pat_prom.add_argument("--status", choices=["PROVEN", "FALSIFIED", "CANDIDATE"], required=True, help="New status.")
    p_pat_prom.add_argument("--evidence", type=str, default=None, help="Optional evidence note to append.")
    p_pat_prom.add_argument("--rule", type=str, default=None, help="Optional replacement actionable_rule.")
    p_pat_prom.add_argument("--db", type=Path, required=True, help="SQLite DB path.")
    p_pat_prom.add_argument("--json", action="store_true", help="Emit updated pattern JSON to stdout.")

    p_pat_crits = pat_sub.add_parser("critiques", help="List recorded song critiques newest-first.")
    p_pat_crits.add_argument("--song-id", type=str, default=None, help="Filter by song ID.")
    p_pat_crits.add_argument("--song-kind", choices=["original", "reference", "standard"], default=None, help="Filter by song kind.")
    p_pat_crits.add_argument("--reviewer", choices=["director", "ai_studio", "gemini_agent", "white_box"], default=None, help="Filter by reviewer.")
    p_pat_crits.add_argument("--limit", type=int, default=50, help="Maximum critiques to return (default: 50).")
    p_pat_crits.add_argument("--db", type=Path, required=True, help="SQLite DB path.")
    p_pat_crits.add_argument("--json", action="store_true", help="Emit critiques JSON array to stdout.")

    p_pat_stats = pat_sub.add_parser("stats", help="Show aggregate pattern and critique counts.")
    p_pat_stats.add_argument("--db", type=Path, default=None, help="Optional SQLite DB path (defaults to in-memory seeded catalog).")
    p_pat_stats.add_argument("--json", action="store_true", help="Emit stats JSON object to stdout.")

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
    try:
        return _dispatch(args, parser)
    except _CLIInputError as exc:
        print(str(exc), file=sys.stderr)
        return 2


def _dispatch(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if args.cmd == "patterns":
        if args.patterns_cmd == "extract-shape":
            from .shape_patterns import (
                RecordingContourSummary,
                extract_shape_patterns,
                render_comparison_report,
            )

            raw_in = _load_json_file(args.in_json, "input JSON")
            if isinstance(raw_in, list):
                song_title = args.in_json.stem
                rec_dicts = raw_in
                license_class = "public-domain"
                wave = "Reference Study Flywheel"
                min_agreement = 0.45
            else:
                song_title = str(raw_in.get("song_title", args.in_json.stem))
                rec_dicts = raw_in.get("recordings", [])
                license_class = str(raw_in.get("license_class", "public-domain"))
                wave = str(raw_in.get("wave", "Reference Study Flywheel"))
                min_agreement = float(raw_in.get("min_agreement", 0.45))
            recordings = [RecordingContourSummary.from_dict(r) for r in rec_dicts]
            bundle = extract_shape_patterns(
                song_title,
                recordings,
                license_class=license_class,
                wave=wave,
                min_agreement=min_agreement,
            )
            payload = bundle.to_dict()
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            if args.report_md and bundle.consensus is not None:
                report_md = render_comparison_report(bundle.consensus, bundle.patterns)
                args.report_md.parent.mkdir(parents=True, exist_ok=True)
                args.report_md.write_text(report_md, encoding="utf-8")
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                print(f"Extracted {len(bundle.patterns)} candidates for '{bundle.song_title}' -> {args.out_json}")
            return 0
        existing_db_cmds = {"list", "search", "brief", "critiques", "stats", "promote"}
        if (
            args.patterns_cmd in existing_db_cmds
            and args.db is not None
            and str(args.db) != ":memory:"
            and not args.db.exists()
        ):
            print(f"Error: pattern database not found: {args.db}", file=sys.stderr)
            return 2
        with PatternDatabase(args.db) as db:
            if args.db is None or not db.list_patterns():
                db.load_seed()
            if args.patterns_cmd == "list":
                rows = db.list_patterns(domain=args.domain, status=args.status)
                if args.json:
                    print(json.dumps([r.to_dict() for r in rows], indent=2))
                else:
                    for r in rows:
                        print(f"{r.pattern_id} [{r.status}] ({r.domain}) {r.title}")
                return 0
            if args.patterns_cmd == "search":
                rows = db.search(args.query)
                if args.json:
                    print(json.dumps([r.to_dict() for r in rows], indent=2))
                else:
                    for r in rows:
                        print(f"{r.pattern_id} [{r.status}] ({r.domain}) {r.title} — {r.summary}")
                return 0
            if args.patterns_cmd == "brief":
                brief = db.export_songwriting_brief(genre=args.genre)
                if args.out:
                    args.out.parent.mkdir(parents=True, exist_ok=True)
                    args.out.write_text(brief, encoding="utf-8")
                else:
                    print(brief, end="")
                return 0
            if args.patterns_cmd == "record-critique":
                linked = [p.strip() for p in args.patterns.split(",") if p.strip()]
                scores = _parse_json_str(args.scores_json, "--scores-json") if args.scores_json else {}
                crit = CritiqueRecord(
                    critique_id=f"crit_{uuid.uuid4().hex[:12]}",
                    song_id=args.song_id,
                    song_kind=args.song_kind,
                    reviewer=args.reviewer,
                    scores=scores,
                    summary=args.summary,
                    linked_pattern_ids=linked,
                )
                db.record_critique(crit)
                if args.json:
                    print(json.dumps(crit.to_dict(), indent=2))
                else:
                    print(f"Recorded critique {crit.critique_id} for {crit.song_id} ({crit.reviewer})")
                return 0
            if args.patterns_cmd == "import-candidates":
                cand_payload = _load_json_file(args.in_json, "candidates JSON")
                promote_status = "PROVEN" if args.promote_proven else None
                imported_count = db.import_candidates(
                    cand_payload, promote_status=promote_status
                )
                summary = {
                    "imported": imported_count,
                    "db": str(args.db),
                    "promote_status": promote_status,
                }
                if args.json:
                    print(json.dumps(summary, indent=2))
                else:
                    print(f"Imported {imported_count} pattern(s) into {args.db}")
                return 0
            if args.patterns_cmd == "promote":
                try:
                    updated = db.promote_pattern(
                        args.pattern_id,
                        args.status,
                        evidence_note=args.evidence,
                        actionable_rule=args.rule,
                    )
                except KeyError as exc:
                    print(str(exc), file=sys.stderr)
                    return 2
                if args.json:
                    print(json.dumps(updated.to_dict(), indent=2))
                else:
                    print(f"{updated.pattern_id} -> {updated.status} ({updated.domain}) {updated.title}")
                return 0
            if args.patterns_cmd == "critiques":
                crits = db.list_critiques(
                    song_id=args.song_id,
                    song_kind=args.song_kind,
                    reviewer=args.reviewer,
                    limit=args.limit,
                )
                if args.json:
                    print(json.dumps([c.to_dict() for c in crits], indent=2))
                else:
                    for c in crits:
                        print(f"{c.critique_id} [{c.reviewer}] ({c.song_kind}) {c.song_id} — {c.summary}")
                return 0
            if args.patterns_cmd == "stats":
                st = db.stats()
                if args.json:
                    print(json.dumps(st, indent=2))
                else:
                    bs = st["by_status"]
                    print(
                        f"Patterns: {st['total_patterns']} "
                        f"(PROVEN={bs['PROVEN']}, FALSIFIED={bs['FALSIFIED']}, CANDIDATE={bs['CANDIDATE']}) | "
                        f"Critiques: {st['total_critiques']} across {st['unique_songs_audited']} song(s)"
                    )
                return 0

    if args.cmd == "preflight":
        from .preflight import audit_score_preflight

        sc = _load_json_file(args.score, "score JSON")
        rep = audit_score_preflight(sc)
        print(json.dumps(rep.to_dict(), indent=2))
        return 0 if rep.verdict != "FAIL" else 1

    from .critic import audit_vocal_performance
    from .expression import (
        audit_cry_warmth,
        audit_mix_vocal_pocket,
        audit_vocal_expressiveness,
    )
    from .glitch_forensics import audit_vocal_glitches
    from .lever_ledger import append_sheet_diff_to_ledger, summarize_lever_ledger
    from .physics import read_wav_mono
    from .scorecard import audit_vocal_scorecard, render_scorecard_markdown
    from .shape_atlas_viz import render_interactive_atlas_html, render_shape_atlas_svg
    from .shape_profiler import profile_vocal_recording
    from .sheet_diff import _validate_output_stem, run_sheet_diff_audit
    from .vibrato import audit_vocal_vibrato

    if args.cmd == "expression-scan":
        audio, sr = read_wav_mono(args.wav)
        sc = _load_json_file(args.score, "score JSON") if args.score else None
        rep = audit_vocal_expressiveness(audio, sr=sr, score=sc)
        if args.json:
            print(json.dumps(rep.to_dict(), indent=2))
        else:
            climax = f"{rep.climax_lift_db:+.2f} dB" if rep.climax_lift_db is not None else "n/a"
            swell = f"{rep.mean_swell_db:+.2f} dB" if rep.mean_swell_db is not None else "n/a"
            cpps = f"{rep.cpps_median_db:.2f} dB" if rep.cpps_median_db is not None else "n/a"
            print(f"Expression Scan: {args.wav}")
            print(f"  Verdict:           {rep.verdict}")
            print(f"  Phrase Range:      {rep.phrase_rms_range_db:.2f} dB")
            print(f"  Max Adj RMS Step:  {rep.max_adjacent_rms_step_db:.2f} dB")
            print(f"  Climax Lift (P3):  {climax}")
            print(f"  Mean Vowel Swell:  {swell}")
            print(f"  Glare / Warmth:    {rep.glare_to_warmth_db:+.2f} dB")
            print(f"  CPPS Median:       {cpps}")
            for note in rep.notes:
                print(f"  Note: {note}")
        return 0 if rep.verdict in ("EXPRESSIVE", "MODERATE") else 1

    if args.cmd == "vibrato-scan":
        audio, sr = read_wav_mono(args.wav)
        sc = _load_json_file(args.score, "score JSON") if args.score else None
        rep = audit_vocal_vibrato(audio, sr=sr, score=sc)
        if args.json:
            print(json.dumps(rep.to_dict(), indent=2))
        else:
            rate_s = f"{rep.median_rate_hz:.2f} Hz" if rep.median_rate_hz is not None else "n/a"
            ratio_s = f"{rep.delayed_onset_ratio:.2f}x" if rep.delayed_onset_ratio is not None else "n/a"
            print(f"Vibrato Scan: {args.wav}")
            print(f"  Verdict:           {rep.verdict}")
            print(f"  Score (0-100):     {rep.vibrato_score_0_100:.1f}")
            print(f"  Holds Analyzed:    {rep.hold_count}")
            print(f"  Median Rate:       {rate_s}")
            print(f"  Median Extent:     {rep.median_extent_cents:.1f} c (p90 {rep.p90_extent_cents:.1f} c)")
            print(f"  Delayed Bloom:     {ratio_s}")
            print(f"  Wobble / Flat:     {rep.excessive_wobble_count} / {rep.dead_flat_count}")
            for note in rep.notes:
                print(f"  Note: {note}")
        return 0 if rep.verdict == "CONTROLLED_BLOOM" else 1

    if args.cmd == "scorecard":
        sc = _load_json_file(args.score, "score JSON") if args.score else None
        use_fcpe = bool(args.fcpe and not args.no_fcpe)
        rep = audit_vocal_scorecard(
            args.wav,
            score=sc,
            backing_wav=args.backing,
            use_fcpe=use_fcpe,
            max_rubato_lag_ms=args.max_rubato_lag_ms,
            include_scat_groove=bool(args.scat_groove),
        )
        payload = json.dumps(rep.to_dict(), indent=2)
        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(payload + "\n", encoding="utf-8")
        if args.json:
            print(payload)
        elif args.markdown:
            print(render_scorecard_markdown(rep), end="")
        else:
            print(f"Studio Vocal Scorecard: {args.wav}")
            print(f"  Overall Verdict:   {rep.overall_verdict}")
            print(f"  Composite Score:   {rep.composite_score_0_100:.1f} / 100")
            print(f"  Glitch Health:     {rep.glitch_health_0_100:.1f} ({rep.glitch['verdict']})")
            print(f"  Vibrato Mastery:   {rep.vibrato_score_0_100:.1f} ({rep.vibrato['verdict']})")
            print(f"  Expressiveness:    {rep.expression_score_0_100:.1f} ({rep.expression['verdict']})")
            if rep.cry_warmth is not None:
                cw = rep.cry_warmth
                print(
                    f"  Cry/Sob Warmth:    {cw['verdict']} "
                    f"(H1-H2 {cw['h1_minus_h2_db']:+.2f} dB, glare {cw['glare_2p5_3p5_ratio_db']:+.2f} dB)"
                )
            if rep.mix_pocket is not None:
                mp = rep.mix_pocket
                print(
                    f"  Mix Vocal Pocket:  {mp['verdict']} "
                    f"(delta {mp['mid_pocket_delta_db']:+.2f} dB)"
                )
            if rep.breath_swoosh is not None:
                bs = rep.breath_swoosh
                print(
                    f"  Breath Swoosh:     {bs['verdict']} "
                    f"({bs['flagged_gap_count']}/{bs['total_gaps_checked']} flagged, max {bs['max_gap_rms_db']:.1f} dBFS)"
                )
            if rep.scat_groove is not None:
                sg = rep.scat_groove
                print(
                    f"  Scat/Swing Groove: {sg['verdict']} "
                    f"(bounce {sg['swing_bounce_ratio']:.3f}x, voiced {sg['voiced_pitch_lock_ratio']:.3f})"
                )
            for item in rep.action_items:
                print(f"  Action: {item}")
        return 0 if rep.overall_verdict != "FAIL" else 1

    if args.cmd == "pocket-scan":
        v_audio, v_sr = read_wav_mono(args.vocal)
        b_audio, b_sr = read_wav_mono(args.backing)
        if v_sr != b_sr:
            print(f"Sample rate mismatch: vocal={v_sr} Hz vs backing={b_sr} Hz", file=sys.stderr)
            return 2
        res = audit_mix_vocal_pocket(v_audio, b_audio, v_sr)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Mix Vocal Pocket Scan (PAT-030): {args.vocal} vs {args.backing}")
            print(f"  Verdict:           {res['verdict']}")
            print(f"  Mid Pocket Delta:  {res['mid_pocket_delta_db']:+.2f} dB")
            print(f"  Vocal Mid (200-3k): {res['vocal_mid_db']:.2f} dBFS")
            print(f"  Backing Mid:       {res['backing_mid_db']:.2f} dBFS")
            print(f"  Backing Sub 55-130:{res['backing_sub_55_130_db']: .2f} dBFS")
        return 0 if res["verdict"] == "PASS" else 1

    if args.cmd == "cry-scan":
        audio, sr = read_wav_mono(args.wav)
        res = audit_cry_warmth(audio, sr, f0_hz=args.f0)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            f0_s = f"{res['f0_hz']:.1f} Hz" if res["f0_hz"] is not None else "n/a"
            print(f"Cry/Sob Warmth Scan (PAT-027): {args.wav}")
            print(f"  Verdict:           {res['verdict']}")
            print(f"  H1 - H2:           {res['h1_minus_h2_db']:+.2f} dB (f0 {f0_s})")
            print(f"  Low-to-High Tilt:  {res['low_to_high_tilt_db']:+.2f} dB")
            print(f"  Glare 2.5-3.5 kHz: {res['glare_2p5_3p5_ratio_db']:+.2f} dB")
        return 0 if res["verdict"] in ("WARM_SOB", "BALANCED") else 1

    if args.cmd == "scat-scan":
        from .shape_profiler import profile_acapella_scat_shape

        res = profile_acapella_scat_shape(
            args.wav,
            use_fcpe=not args.no_fcpe,
            archival_bandlimit=not args.no_archival_bandlimit,
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"A Cappella & Scat Groove Scan: {args.wav}")
            print(f"  Verdict:           {res['verdict']}")
            print(f"  Onsets / Rate:     {res['onset_count']} ({res['syllable_rate_hz']:.3f} Hz, median IOI {res['median_ioi_sec']:.3f} s)")
            print(f"  Swing Bounce:      {res['swing_bounce_ratio']:.3f}x | Staccato Pocket: {res['staccato_pocket_ratio']:.3f}")
            print(f"  Percussive Crest:  {res['percussive_crest_db']:.2f} dB | Voiced Lock: {res['voiced_pitch_lock_ratio']:.3f}")
            print(f"  Blue Scoops:       {res['blue_scoop_count']} (median {res['median_blue_scoop_cents']:.1f} c)")
            print(f"  Jazz Fall-offs:    {res['falloff_count']} (median {res['median_falloff_cents']:.1f} c)")
            print(f"  Catch Breaths:     {res['catch_breath_count']} (median {res['median_catch_breath_sec']:.3f} s)")
        return 0 if res["verdict"] in ("SWING_SCAT_GROOVE", "LYRIC_A_CAPPELLA") else 1

    if args.cmd == "glitch-scan":
        sc = _load_json_file(args.score, "score JSON") if args.score else None
        rep = audit_vocal_glitches(
            args.vocal,
            score=sc,
            use_fcpe=not args.no_fcpe,
            max_rubato_lag_ms=args.max_rubato_lag_ms,
        )
        payload = json.dumps(rep.to_dict(), indent=2)
        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(payload + "\n", encoding="utf-8")
        print(payload)
        return 0 if rep.verdict != "FAIL" else 1

    if args.cmd == "shape-atlas":
        if not args.manifest and not args.vocal:
            parser.error("shape-atlas requires either --manifest or --vocal.")
        args.out_dir.mkdir(parents=True, exist_ok=True)
        manifest_dir: Path | None = None
        items = []
        if args.manifest:
            manifest_dir = args.manifest.parent
            items = _load_json_file(args.manifest, "manifest JSON")
        else:
            items = [{
                "id": args.vocal.stem,
                "wav": str(args.vocal),
                "title": args.title or args.vocal.stem,
                "tier": args.tier,
                "style_archetype": args.style,
                "license": "Local",
                "score": str(args.score) if args.score else None,
                "melody_template": args.melody_template,
            }]
        profiles = []
        audio_map: dict[str, str] = {}
        for it in items:
            raw_wav = Path(it["wav"])
            wav_path = raw_wav if (raw_wav.is_absolute() or manifest_dir is None) else (manifest_dir / raw_wav)
            sc_obj = None
            if it.get("score"):
                raw_score = Path(it["score"])
                score_path = raw_score if (raw_score.is_absolute() or manifest_dir is None) else (manifest_dir / raw_score)
                sc_obj = _load_json_file(score_path, "score JSON")
            prof = profile_vocal_recording(
                wav_path,
                recording_id=str(it.get("id", wav_path.stem)),
                title=str(it.get("title", wav_path.stem)),
                tier=str(it.get("tier", "tier1_full_physics")),
                style_archetype=str(it.get("style_archetype", "gospel_soul")),
                license_tag=str(it.get("license", "Public Domain")),
                score=sc_obj,
                melody_template=str(it.get("melody_template", "new_britain")),
                use_fcpe=not args.no_fcpe,
            )
            profiles.append(prof)
            if it.get("audio_rel"):
                audio_map[prof.recording_id] = str(it["audio_rel"])

        svg_str = render_shape_atlas_svg(
            profiles,
            title=args.title or "Empirical Vocal Shape Atlas — Real Human A Cappella vs. Open-Source SVS (Amazing Grace / New Britain)",
        )
        svg_p = args.out_dir / "vocal_shape_atlas.svg"
        html_p = args.out_dir / "vocal_shape_atlas.html"
        json_p = args.out_dir / "shape_profiles.json"
        svg_p.write_text(svg_str, encoding="utf-8")
        html_p.write_text(render_interactive_atlas_html(profiles, svg_str, audio_map), encoding="utf-8")
        payload_d = {
            "schema_version": "vocal-shape-atlas/v1",
            "svg_path": str(svg_p),
            "html_path": str(html_p),
            "png_path": None,
            "profiles": [p.to_dict() for p in profiles],
        }
        if not args.no_png:
            try:
                import resvg_py
            except ImportError:
                resvg_py = None
            if resvg_py is not None:
                png_p = args.out_dir / "vocal_shape_atlas.png"
                try:
                    png_p.write_bytes(bytes(resvg_py.svg_to_bytes(svg_str)))
                except Exception as exc:
                    print(
                        f"Error: failed to rasterize or write shape-atlas PNG '{png_p}': {exc}",
                        file=sys.stderr,
                    )
                    return 1
                payload_d["png_path"] = str(png_p)
        json_p.write_text(json.dumps(payload_d, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "schema_version": payload_d["schema_version"],
            "svg_path": payload_d["svg_path"],
            "png_path": payload_d["png_path"],
            "html_path": payload_d["html_path"],
            "summary": [
                {
                    "id": p.recording_id,
                    "title": p.title,
                    "tier": p.tier,
                    "gate_a": p.gate_a_verdict,
                    "gate_b": p.gate_b_verdict,
                    "human_score": p.overall_human_score_0_100,
                    "flags": p.flags,
                    "metrics": p.summary_metrics,
                }
                for p in profiles
            ],
        }, indent=2))
        return 0 if all(p.gate_a_verdict != "FAIL" for p in profiles) else 1

    if args.cmd == "sheet-diff":
        try:
            _validate_output_stem(args.stem)
        except ValueError as exc:
            parser.error(f"Invalid --stem {args.stem!r}: {exc}")
        sc = _load_json_file(args.score, "score JSON")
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
    sc = _load_json_file(args.score, "score JSON") if args.score else None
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
