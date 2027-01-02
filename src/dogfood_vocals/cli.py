"""CLI entrypoint for dogfood-vocals: list, preflight, engrave, and $0 preview drills & PD standards."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .originals import compile_original_song_score, load_original_song_spec


def _resolve_item_id(raw_id: str, catalog: dict | None = None) -> str | None:
    if catalog is None:
        from .drills import DRILL_CATALOG
        from .standards import STANDARDS_CATALOG

        catalog = {**DRILL_CATALOG, **STANDARDS_CATALOG}
    q = raw_id.strip().lower()
    for key in catalog:
        if key.lower() == q or key.split("_", 1)[0].lower() == q:
            return key
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dogfood-vocals",
        description="Standardized vocal mechanics drills, worldwide PD song benchmarks, originals compiler & $0 bare previews.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List all vocal mechanics drills (M01-M07) and PD standards (S01-S04).")
    p_list.add_argument("--json", action="store_true", help="Emit JSON catalog.")

    p_orig = sub.add_parser("originals", help="Compile declarative original song JSON specs with zero NumPy/SciPy.")
    orig_sub = p_orig.add_subparsers(dest="originals_cmd", required=True)
    p_orig_c = orig_sub.add_parser("compile", help="Compile a declarative song spec JSON into score.json + craft_preflight.")
    p_orig_c.add_argument("spec_json", type=Path, help="Input OriginalSongSpec JSON file.")
    p_orig_c.add_argument("--out-score", type=Path, default=None, help="Optional output score.json path.")
    p_orig_c.add_argument("--prompt-low", type=int, default=52, help="Prompt tessitura low MIDI (default 52).")
    p_orig_c.add_argument("--prompt-high", type=int, default=64, help="Prompt tessitura high MIDI (default 64).")
    p_orig_c.add_argument("--vibrato-style", default="ballad", choices=["ballad", "intimate", "gospel_climax"])
    p_orig_c.add_argument(
        "--elastic-rubato",
        action="store_true",
        help="Apply zero-drift PAT-028 intra-phrase elastic syllable rubato to compiled phrases.",
    )
    p_orig_c.add_argument("--json", action="store_true", help="Emit compiled score JSON to stdout.")

    p_stud = sub.add_parser("studies", help="Run multi-recording reference study analysis.")
    stud_sub = p_stud.add_subparsers(dest="studies_cmd", required=True)
    p_stud_a = stud_sub.add_parser(
        "analyze",
        help="Profile >=2 WAVs from a manifest, extract consensus candidates, write report, and optionally import to Pattern DB.",
    )
    p_stud_a.add_argument("--study-id", required=True, help="Reference study ID (e.g. REF-003).")
    p_stud_a.add_argument("--manifest", type=Path, required=True, help="JSON manifest containing recordings list.")
    p_stud_a.add_argument("--out-dir", type=Path, required=True, help="Output directory for contours.json, candidates.json, and comparison_report.md.")
    p_stud_a.add_argument("--db", type=Path, default=None, help="Optional SQLite patterns.db path for candidate import.")
    p_stud_a.add_argument("--promote-proven", action="store_true", help="Promote imported candidates to PROVEN status.")
    p_stud_a.add_argument("--json", action="store_true", help="Emit study summary JSON to stdout.")

    p_prev = sub.add_parser("preview", help="Compile score, run vocal-critic v3 preflight, engrave sheet, and render $0 bare WAV.")
    p_prev.add_argument("item_id", help="Catalog ID (e.g. M01_vowel_sustain, S01_amazing_grace) or 'all'.")
    p_prev.add_argument(
        "--singer",
        type=str.lower,
        choices=["celeste", "solomon"],
        default="solomon",
        help="Target singer sweet spot (solomon | celeste).",
    )
    p_prev.add_argument("--out-dir", type=Path, required=True, help="Output directory for score JSON, MusicXML/SVG/PNG, and WAV.")
    p_prev.add_argument("--backing-only", action="store_true", help="Omit guide piano melody (clean backing track only).")
    p_prev.add_argument("--no-png", action="store_true", help="Skip PNG rasterization.")
    p_prev.add_argument("--no-salamander", action="store_true", help="Force pure-NumPy piano fallback (fast CI mode).")
    p_prev.add_argument(
        "--style",
        choices=[
            "default",
            "piano_ballad",
            "arpeggio_68",
            "drone_and_guide",
            "studio_piano_bass",
            "swung_jazz_blues",
        ],
        default="default",
        help="Override score accompaniment_style before rendering audio.",
    )
    p_prev.add_argument(
        "--arrangement-arc",
        choices=["pyramid", "homecoming_ballad"],
        default="pyramid",
        help="Dynamic arrangement arc for accompaniment rendering (pyramid | homecoming_ballad).",
    )

    args = parser.parse_args(argv)
    if args.cmd == "originals" and args.originals_cmd == "compile":
        try:
            spec = load_original_song_spec(args.spec_json)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, KeyError) as exc:
            print(f"Error: failed to load song spec '{args.spec_json}': {exc}", file=sys.stderr)
            return 2
        compiled = compile_original_song_score(
            spec,
            prompt_low_midi=args.prompt_low,
            prompt_high_midi=args.prompt_high,
            vibrato_style=args.vibrato_style,
        )
        if args.elastic_rubato:
            from vocal_composer.song_craft import apply_intra_phrase_elastic_rubato

            for ph in compiled.get("phrases", []):
                sylls = ph.get("syllables", [])
                if not sylls:
                    continue
                rubato_sylls = apply_intra_phrase_elastic_rubato(
                    sylls,
                    anchor_stretch=1.18,
                    function_compress=0.86,
                    min_note_sec=0.22,
                )
                ph["syllables"] = rubato_sylls
                sb_notes = ph.get("sembridge_notes", [])
                sung_sb = [
                    sb for sb in sb_notes
                    if int(sb.get("pitch", 0)) > 0 and str(sb.get("text", "")) != "<SP>"
                ]
                if len(sung_sb) == len(rubato_sylls):
                    t_cur = float(ph.get("start_sec", 0.0))
                    sy_iter = iter(rubato_sylls)
                    for sb in sb_notes:
                        is_sung = int(sb.get("pitch", 0)) > 0 and str(sb.get("text", "")) != "<SP>"
                        if is_sung:
                            sy = next(sy_iter)
                            dur = float(sy.get("duration_sec", sb.get("duration", 0.0)))
                            sb["duration"] = dur
                            sb["start_sec"] = round(t_cur, 4)
                            sy["start_sec"] = round(t_cur, 4)
                        else:
                            dur = float(sb.get("duration", 0.0))
                            sb["start_sec"] = round(t_cur, 4)
                        t_cur += dur
        if args.out_score:
            args.out_score.parent.mkdir(parents=True, exist_ok=True)
            args.out_score.write_text(json.dumps(compiled, indent=2) + "\n", encoding="utf-8")
        if args.json:
            print(json.dumps(compiled, indent=2))
        else:
            cp = compiled["craft_preflight"]
            tess = cp["tessitura"]
            print(f"Compiled: {compiled['title']} ({compiled['song_id']})")
            print(f"  Duration:        {compiled['total_sec']:.2f}s ({compiled['meter']} @ {compiled['bpm']:.0f} BPM, key {compiled['key']})")
            print(f"  Tessitura:       {tess['verdict']} (MIDI {tess['song_low_midi']}-{tess['song_high_midi']}, shift {tess['recommended_transpose_semitones']:+d} st)")
            print(f"  Out-of-Scale:    {cp['out_of_scale_count']}")
            print(f"  Micro-Rests:     {cp['micro_rests_inserted']}")
            print(f"  Hazards Fixed:   {cp['diction_hazards_sanitized']}")
            print(f"  Vibrato Arc:     {len(cp['vibrato_plan'])} phrase(s)")
            if args.out_score:
                print(f"  Output Score:    {args.out_score}")
        return 0

    if args.cmd == "studies" and args.studies_cmd == "analyze":
        from .study_runner import run_reference_study

        try:
            manifest_raw = json.loads(args.manifest.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            print(f"Error: failed to read manifest JSON '{args.manifest}': {exc}", file=sys.stderr)
            return 2
        if isinstance(manifest_raw, list):
            recordings = manifest_raw
            song_title = None
            license_class = "Public Domain"
        elif isinstance(manifest_raw, dict):
            recordings = manifest_raw.get("recordings", [])
            song_title = manifest_raw.get("song_title") or manifest_raw.get("title")
            license_class = str(manifest_raw.get("license_class", "Public Domain"))
        else:
            parser.error("Manifest JSON must be an object with 'recordings' or a list of recording entries.")
        result = run_reference_study(
            args.study_id,
            recordings,
            args.out_dir,
            db_path=args.db,
            promote_proven=args.promote_proven,
            song_title=song_title,
            license_class=license_class,
            base_dir=args.manifest.parent,
        )
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"Reference Study: {result['study_id']} ({result['song_title']})")
            print(f"  Recordings:      {result['n_recordings']}")
            print(f"  Candidates:      {result['n_candidates']}")
            print(f"  Imported to DB:  {result['imported_count']}")
            print(f"  Contours JSON:   {result['contours_path']}")
            print(f"  Candidates JSON: {result['candidates_path']}")
            print(f"  Report MD:       {result['report_path']}")
        return 0

    from . import ALL_CATALOG, DRILL_CATALOG, STANDARDS_CATALOG, render_clean_vocal_guide
    from vocal_critic.preflight import audit_score_preflight
    from vocal_critic.sheet_diff import build_diff_musicxml, engrave_musicxml

    if args.cmd == "list":
        rows = []
        for k, meta in DRILL_CATALOG.items():
            rows.append({"id": k, "kind": "drill", "title": meta.title, "lever": meta.lever, "pedagogy": meta.pedagogy})
        for k, meta in STANDARDS_CATALOG.items():
            rows.append({"id": k, "kind": "standard", "title": meta.title, "meter": meta.meter, "origin": meta.origin, "stress_test": meta.stress_test})
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                print(f"[{r['kind']:8s}] {r['id']:28s} | {r['title']}")
        return 0

    if args.item_id.strip().lower() == "all":
        item_ids = list(ALL_CATALOG.keys())
    else:
        resolved = _resolve_item_id(args.item_id, ALL_CATALOG)
        if resolved is None:
            parser.error(f"Unknown catalog item '{args.item_id}'. Run `dogfood-vocals list` to see available IDs.")
        item_ids = [resolved]
    results = []
    for iid in item_ids:
        meta = ALL_CATALOG[iid]
        ir = meta.builder(args.singer)
        compiled = ir.compile_score()
        if args.style != "default":
            compiled["accompaniment_style"] = args.style
        pf = audit_score_preflight(compiled)

        sub_dir = args.out_dir / f"{iid}_{args.singer}"
        sub_dir.mkdir(parents=True, exist_ok=True)
        sc_path = sub_dir / "score.json"
        sc_path.write_text(json.dumps(compiled, indent=2) + "\n", encoding="utf-8")

        mxml = build_diff_musicxml(compiled, diff_report=None)
        m = pf.metrics
        subtitle = (
            f"Preflight: {pf.verdict} {pf.score_0_100:.1f}/100 | Key: {compiled['key']} | "
            f"Meter: {compiled['time_signature']} @ {int(round(compiled['bpm']))} BPM | "
            f"step={m['stepwise_pct']}% | onGrid={m['on_grid_pct']}% | clashes={m['chord_clashes']}"
        )
        eng = engrave_musicxml(
            mxml, sub_dir, stem=f"{iid}_{args.singer}",
            title=compiled["title"], subtitle=subtitle, render_png=not args.no_png,
        )
        wav_p = sub_dir / ("backing.wav" if args.backing_only else "bare_preview.wav")
        aud = render_clean_vocal_guide(
            compiled, wav_p,
            include_guide_melody=not args.backing_only,
            use_salamander=not args.no_salamander,
            arrangement_arc=args.arrangement_arc,
        )
        results.append({
            "id": iid,
            "singer": args.singer,
            "preflight_verdict": pf.verdict,
            "preflight_score": pf.score_0_100,
            "issues": [f"{i.severity}:{i.code}" for i in pf.issues],
            "score_path": str(sc_path),
            "musicxml_path": eng["musicxml_path"],
            "svg_paths": eng["svg_paths"],
            "png_paths": eng["png_paths"],
            "timemap_path": eng["timemap_path"],
            "wav_path": aud["wav_path"],
            "accompaniment_style": compiled.get("accompaniment_style", "piano_ballad"),
            "arrangement_arc": args.arrangement_arc,
            "engine": aud["engine"],
            "duration_sec": aud["duration_sec"],
            "rms_dbfs": aud["rms_dbfs"],
            "peak_dbfs": aud["peak_dbfs"],
        })

    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
