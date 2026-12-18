"""CLI entrypoint for dogfood-vocals: list, preflight, engrave, and $0 preview drills & PD standards."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from . import ALL_CATALOG, DRILL_CATALOG, STANDARDS_CATALOG, render_clean_vocal_guide
from vocal_critic.preflight import SINGER_SWEET_SPOTS, audit_score_preflight
from vocal_critic.sheet_diff import build_diff_musicxml, engrave_musicxml


def _resolve_item_id(raw_id: str) -> str | None:
    q = raw_id.strip().lower()
    for key in ALL_CATALOG:
        if key.lower() == q or key.split("_", 1)[0].lower() == q:
            return key
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dogfood-vocals",
        description="Standardized vocal mechanics drills, worldwide PD song benchmarks, and $0 bare previews.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List all vocal mechanics drills (M01-M07) and PD standards (S01-S04).")
    p_list.add_argument("--json", action="store_true", help="Emit JSON catalog.")

    p_prev = sub.add_parser("preview", help="Compile score, run vocal-critic v3 preflight, engrave sheet, and render $0 bare WAV.")
    p_prev.add_argument("item_id", help="Catalog ID (e.g. M01_vowel_sustain, S01_amazing_grace) or 'all'.")
    p_prev.add_argument(
        "--singer",
        type=str.lower,
        choices=sorted(SINGER_SWEET_SPOTS.keys()),
        default="solomon",
        help="Target singer sweet spot (solomon | celeste).",
    )
    p_prev.add_argument("--out-dir", type=Path, required=True, help="Output directory for score JSON, MusicXML/SVG/PNG, and WAV.")
    p_prev.add_argument("--backing-only", action="store_true", help="Omit guide piano melody (clean backing track only).")
    p_prev.add_argument("--no-png", action="store_true", help="Skip PNG rasterization.")
    p_prev.add_argument("--no-salamander", action="store_true", help="Force pure-NumPy piano fallback (fast CI mode).")
    p_prev.add_argument(
        "--style",
        choices=["default", "piano_ballad", "arpeggio_68", "drone_and_guide", "studio_piano_bass"],
        default="default",
        help="Override score accompaniment_style before rendering audio.",
    )

    args = parser.parse_args(argv)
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
        resolved = _resolve_item_id(args.item_id)
        if resolved is None:
            parser.error(f"Unknown catalog item '{args.item_id}'. Run `dogfood-vocals list` to see available IDs.")
        item_ids = [resolved]
    results = []
    for iid in item_ids:
        meta = ALL_CATALOG[iid]
        ir = meta.builder(args.singer)
        compiled = ir.compile_score()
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
        if args.style != "default":
            compiled["accompaniment_style"] = args.style
        wav_p = sub_dir / ("backing.wav" if args.backing_only else "bare_preview.wav")
        aud = render_clean_vocal_guide(
            compiled, wav_p,
            include_guide_melody=not args.backing_only,
            use_salamander=not args.no_salamander,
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
            "engine": aud["engine"],
            "duration_sec": aud["duration_sec"],
            "rms_dbfs": aud["rms_dbfs"],
            "peak_dbfs": aud["peak_dbfs"],
        })

    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
