"""Empirical Synthesis Lever Discovery Ledger for vocal-critic.

Aggregates per-note Intended-vs-Performed sheet-diff telemetry across studio songs so
composers and autonomous agents can see WHICH melodic intervals, durations, registers,
and singers SemBridge (or any SVS engine) executes cleanly vs. fractures into warbles.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .sheet_diff import SheetDiffReport


def _interval_bucket(abs_iv: int) -> str:
    if abs_iv == 0:
        return "0_unison"
    if abs_iv <= 2:
        return "1_step_1_2st"
    if abs_iv <= 4:
        return "2_third_3_4st"
    if abs_iv <= 7:
        return "3_fourth_fifth_5_7st"
    return "4_wide_leap_8plus"


def _duration_bucket(dur_sec: float) -> str:
    if dur_sec < 0.38:
        return "0_short_lt038s"
    if dur_sec < 0.88:
        return "1_medium_038_088s"
    return "2_long_ge088s"


def append_sheet_diff_to_ledger(
    ledger_path: Path | str,
    report: SheetDiffReport,
    *,
    track_id: str,
    human_verdict: str | None = None,
) -> dict[str, Any]:
    """Append (or replace by track_id) per-note records from a SheetDiffReport into lever_matrix.json."""
    lp = Path(ledger_path)
    if lp.exists():
        data = json.loads(lp.read_text(encoding="utf-8"))
    else:
        data = {"schema_version": "vocal-lever-ledger/v1", "tracks": {}}

    rows = []
    for d in report.note_diffs:
        rows.append({
            "phrase_id": d.phrase_id,
            "singer": d.singer,
            "word": d.word,
            "bar": d.bar,
            "beat": d.beat,
            "target_midi": d.target_midi,
            "interval_in_st": d.interval_in_st,
            "abs_interval_st": abs(d.interval_in_st),
            "interval_bucket": _interval_bucket(abs(d.interval_in_st)),
            "duration_sec": d.duration_sec,
            "duration_beats": d.duration_beats,
            "duration_bucket": _duration_bucket(d.duration_sec),
            "performed_midi": d.performed_midi,
            "err_cents": d.err_cents,
            "abs_err_cents": abs(d.err_cents) if d.err_cents is not None else None,
            "timing_err_ms": d.timing_err_ms,
            "scoop_ms": d.scoop_ms,
            "overlap_count": d.overlap_count,
            "status": d.status,
            "pitch_match": d.status in ("OK", "WARN_PITCH"),
        })

    data["tracks"][track_id] = {
        "title": report.title,
        "bpm": report.bpm,
        "human_verdict": human_verdict,
        "sheet_verdict": report.verdict,
        "summary": report.metrics,
        "notes": rows,
    }
    lp.parent.mkdir(parents=True, exist_ok=True)
    lp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def summarize_lever_ledger(ledger: dict[str, Any]) -> dict[str, Any]:
    """Compute empirical execution accuracy by interval bucket, duration bucket, and singer."""
    all_notes: list[dict[str, Any]] = []
    for tr in (ledger.get("tracks") or {}).values():
        all_notes.extend(tr.get("notes") or [])

    def group_stats(key: str) -> dict[str, dict[str, Any]]:
        buckets: dict[str, list[dict[str, Any]]] = {}
        for r in all_notes:
            buckets.setdefault(str(r.get(key, "unknown")), []).append(r)
        out: dict[str, dict[str, Any]] = {}
        for k in sorted(buckets):
            grp = buckets[k]
            n = len(grp)
            cents = [float(r["abs_err_cents"]) for r in grp if r.get("abs_err_cents") is not None]
            scoops = [float(r["scoop_ms"]) for r in grp if r.get("scoop_ms") is not None]
            timings = [abs(float(r["timing_err_ms"])) for r in grp if r.get("timing_err_ms") is not None]
            matches = sum(1 for r in grp if r.get("pitch_match"))
            wrongs = sum(1 for r in grp if r.get("status") == "WRONG_PITCH")
            splits = sum(1 for r in grp if int(r.get("overlap_count", 0)) >= 2)
            out[k] = {
                "n_notes": n,
                "pitch_match_pct": round(100.0 * matches / max(1, n), 1),
                "wrong_pitch_pct": round(100.0 * wrongs / max(1, n), 1),
                "multi_note_split_pct": round(100.0 * splits / max(1, n), 1),
                "median_abs_cents": round(float(np.median(cents)), 1) if cents else None,
                "median_scoop_ms": round(float(np.median(scoops)), 1) if scoops else None,
                "mean_abs_timing_ms": round(float(np.mean(timings)), 1) if timings else None,
            }
        return out

    return {
        "n_tracks": len(ledger.get("tracks") or {}),
        "n_total_notes": len(all_notes),
        "by_interval": group_stats("interval_bucket"),
        "by_duration": group_stats("duration_bucket"),
        "by_singer": group_stats("singer"),
    }
