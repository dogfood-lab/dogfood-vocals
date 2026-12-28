"""End-to-end Multi-Recording Reference Study Runner.

Closes the Reference Study Flywheel into a single programmatic API and CLI path:
1. Profile two or more mono WAV recordings into ``RecordingContourSummary`` objects
   (vibrato via ``vocal_critic.vibrato``, dynamics via ``vocal_critic.expression``,
   pitch stability/scoop via ``vocal_critic.physics``, and breath pocket markers).
2. Compute cross-version consensus and ``vocal-patterns/v1`` candidates via
   ``vocal_critic.shape_patterns.extract_shape_patterns``.
3. Write ``contours.json``, ``candidates.json``, and ``comparison_report.md`` to
   ``out_dir`` and optionally import candidates into ``PatternDatabase``.
"""

from __future__ import annotations

import importlib.resources
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from vocal_critic.expression import _rms_db
from vocal_critic.physics import extract_f0_10ms, read_wav_mono
from vocal_critic.shape_patterns import (
    MIN_RECORDINGS,
    PhraseContourSummary,
    RecordingContourSummary,
    extract_shape_patterns,
    render_comparison_report,
)
from vocal_critic.vibrato import audit_vocal_vibrato


def _segment_phrases(
    mono: np.ndarray,
    sr: int,
    n_phrases: int,
) -> list[tuple[int, int]]:
    """Split ``mono`` into ``n_phrases`` contiguous sample spans.

    Prefers low-energy silence gaps when they yield at least ``n_phrases`` clean
    voiced regions; otherwise falls back to equal-length contiguous slices.
    """
    total = int(len(mono))
    if n_phrases < 1:
        raise ValueError(f"n_phrases must be >= 1; got {n_phrases}.")
    if total == 0:
        return [(0, 0)] * n_phrases
    if n_phrases == 1:
        return [(0, total)]

    win = max(1, int(round(0.05 * sr)))
    n_win = total // win
    if n_win >= n_phrases * 2:
        trimmed = mono[: n_win * win].reshape(n_win, win)
        win_rms = np.sqrt(np.mean(trimmed * trimmed, axis=1) + 1e-18)
        peak_rms = float(np.max(win_rms))
        if peak_rms > 1e-6:
            thresh = peak_rms * 0.08
            voiced = win_rms >= thresh
            spans: list[tuple[int, int]] = []
            in_seg = False
            seg_start = 0
            for idx, is_v in enumerate(voiced):
                if is_v and not in_seg:
                    seg_start = idx * win
                    in_seg = True
                elif not is_v and in_seg:
                    seg_end = idx * win
                    if seg_end - seg_start >= win * 2:
                        spans.append((seg_start, seg_end))
                    in_seg = False
            if in_seg:
                seg_end = total
                if seg_end - seg_start >= win * 2:
                    spans.append((seg_start, seg_end))
            if len(spans) == n_phrases:
                return spans
            if len(spans) > n_phrases:
                merged = list(spans)
                while len(merged) > n_phrases:
                    best_i = min(
                        range(len(merged) - 1),
                        key=lambda i: merged[i + 1][0] - merged[i][1],
                    )
                    merged[best_i : best_i + 2] = [(merged[best_i][0], merged[best_i + 1][1])]
                return merged

    edges = np.linspace(0, total, n_phrases + 1, dtype=int)
    return [(int(edges[i]), int(edges[i + 1])) for i in range(n_phrases)]


def _compute_pitch_stability_and_scoop(f0_seg: np.ndarray) -> tuple[float, float]:
    """Return note-plateau-relative ``(pitch_scoop_cents, pitch_mae_cents)``."""
    arr = np.asarray(f0_seg, dtype=np.float64)
    plateaus: list[np.ndarray] = []
    cur: list[float] = []
    unvoiced_run = 0
    prev_voiced: float | None = None

    for val in arr:
        is_voiced = bool(np.isfinite(val) and val > 40.0)
        if not is_voiced:
            unvoiced_run += 1
            if unvoiced_run >= 5 and cur:
                plateaus.append(np.asarray(cur, dtype=np.float64))
                cur = []
                prev_voiced = None
            continue

        unvoiced_run = 0
        f_val = float(val)
        if prev_voiced is not None:
            jump_cents = abs(1200.0 * math.log2(f_val / max(prev_voiced, 1e-6)))
            if jump_cents > 80.0 and cur:
                plateaus.append(np.asarray(cur, dtype=np.float64))
                cur = []
        cur.append(f_val)
        prev_voiced = f_val

    if cur:
        plateaus.append(np.asarray(cur, dtype=np.float64))

    valid_plateaus = [p for p in plateaus if len(p) >= 8]
    if valid_plateaus:
        weighted_abs_sum = 0.0
        total_frames = 0
        scoops: list[float] = []
        for p in valid_plateaus:
            med_hz = float(np.median(p))
            cents = 1200.0 * np.log2(p / max(med_hz, 1e-6))
            weighted_abs_sum += float(np.sum(np.abs(cents)))
            total_frames += len(p)
            onset_n = min(8, max(2, len(p) // 4))
            onset_scoop = float(np.median(cents[:onset_n]))
            scoops.append(max(-150.0, min(150.0, onset_scoop)))
        mae_cents = weighted_abs_sum / float(max(total_frames, 1))
        scoop_cents = float(np.median(np.asarray(scoops, dtype=np.float64)))
        return scoop_cents, mae_cents

    voiced = arr[np.isfinite(arr) & (arr > 40.0)]
    if len(voiced) < 4:
        return 0.0, 0.0

    ref_hz = float(np.median(voiced))
    cents = 1200.0 * np.log2(voiced / max(ref_hz, 1e-6))
    mae_cents = float(np.mean(np.abs(cents)))

    onset_n = min(15, max(2, len(voiced) // 4))
    onset_med_cents = float(np.median(cents[:onset_n]))
    return onset_med_cents, mae_cents


def _compute_dynamic_swell_db(seg: np.ndarray, sr: int) -> tuple[float, float]:
    """Return ``(phrase_rms_db, rms_swell_db)`` across 100 ms windows."""
    base_db = _rms_db(seg)
    win = max(1, int(round(0.10 * sr)))
    if len(seg) < win * 2:
        return base_db, 0.0

    n_win = len(seg) // win
    chunks = seg[: n_win * win].reshape(n_win, win)
    dbs = np.array([_rms_db(c) for c in chunks], dtype=np.float64)
    active = dbs[dbs > -60.0]
    if len(active) < 2:
        return base_db, 0.0

    swell = max(0.0, float(np.percentile(active, 90.0) - np.percentile(active, 20.0)))
    return base_db, swell


def _detect_breath_markers(seg: np.ndarray, sr: int) -> tuple[int, tuple[float, ...]]:
    """Detect quiet inter-syllable breath-like energy pockets inside ``seg``."""
    total = len(seg)
    win = max(1, int(round(0.04 * sr)))
    n_win = total // win
    if n_win < 4:
        return 0, ()

    chunks = seg[: n_win * win].reshape(n_win, win)
    rms = np.sqrt(np.mean(chunks * chunks, axis=1) + 1e-18)
    dbs = 20.0 * np.log10(np.maximum(rms, 1e-9))
    peak_db = float(np.max(dbs))
    if peak_db < -50.0:
        return 0, ()

    # Breath-like pockets sit well below vocal core but above digital silence.
    lo_db = peak_db - 42.0
    hi_db = peak_db - 18.0
    is_breath = (dbs >= lo_db) & (dbs <= hi_db)

    timings: list[float] = []
    in_run = False
    run_start = 0
    for idx, flag in enumerate(is_breath):
        if flag and not in_run:
            run_start = idx
            in_run = True
        elif not flag and in_run:
            run_len = idx - run_start
            if 2 <= run_len <= 10:
                center = (run_start + idx) * 0.5 / float(n_win)
                timings.append(round(min(1.0, max(0.0, center)), 4))
            in_run = False
    if in_run:
        run_len = n_win - run_start
        if 2 <= run_len <= 10:
            center = (run_start + n_win) * 0.5 / float(n_win)
            timings.append(round(min(1.0, max(0.0, center)), 4))
    return len(timings), tuple(timings)


def _phrase_summary_to_dict(p: PhraseContourSummary) -> dict[str, Any]:
    return {
        "phrase_index": p.phrase_index,
        "label": p.label,
        "vibrato_extent_cents": round(float(p.vibrato_extent_cents), 4),
        "vibrato_rate_hz": round(float(p.vibrato_rate_hz), 4),
        "vibrato_bloom_ratio": round(float(p.vibrato_bloom_ratio), 4),
        "rms_swell_db": round(float(p.rms_swell_db), 4),
        "rubato_stretch_ratio": round(float(p.rubato_stretch_ratio), 4),
        "pitch_scoop_cents": round(float(p.pitch_scoop_cents), 4),
        "pitch_mae_cents": round(float(p.pitch_mae_cents), 4),
        "breath_count": int(p.breath_count),
        "breath_timings_norm": list(p.breath_timings_norm),
    }


def _recording_summary_to_dict(rec: RecordingContourSummary) -> dict[str, Any]:
    return {
        "recording_id": rec.recording_id,
        "performer": rec.performer,
        "license_tag": rec.license_tag,
        "source_ref": rec.source_ref,
        "phrases": [_phrase_summary_to_dict(p) for p in rec.phrases],
    }


def profile_wav_to_contour_summary(
    wav_path: str | Path,
    *,
    recording_id: str,
    title: str,
    license_tag: str = "Public Domain",
    n_phrases: int = 4,
    performer: str | None = None,
    source_ref: str = "",
) -> RecordingContourSummary:
    """Profile a mono WAV recording into a ``RecordingContourSummary``.

    Uses ``vocal_critic.physics`` for mono WAV loading and YIN f0 extraction,
    ``vocal_critic.vibrato.audit_vocal_vibrato`` for per-phrase vibrato metrics,
    and ``vocal_critic.expression._rms_db`` for dynamic swell measurement.
    """
    path = Path(wav_path)
    mono, sr = read_wav_mono(path)
    spans = _segment_phrases(mono, sr, n_phrases)

    # Full-track f0 extraction once, sliced per phrase for consistency.
    f0_full = extract_f0_10ms(mono, sr, use_fcpe=False)
    total_dur = len(mono) / float(max(sr, 1))
    mean_phrase_dur = max(1e-6, total_dur / float(max(len(spans), 1)))

    phrases: list[PhraseContourSummary] = []
    for idx, (s0, s1) in enumerate(spans):
        seg = mono[s0:s1]
        i0 = int(round((s0 / float(max(sr, 1))) * 100.0))
        i1 = int(round((s1 / float(max(sr, 1))) * 100.0))
        seg_f0 = f0_full[max(0, i0) : max(i0 + 1, i1)]

        vib_extent = 0.0
        vib_rate = 0.0
        vib_bloom = 1.0
        if len(seg) > int(0.35 * sr) and len(seg_f0) >= 20:
            vib = audit_vocal_vibrato(seg, sr, score=None, f0_10ms=seg_f0)
            vib_extent = float(vib.median_extent_cents)
            vib_rate = float(vib.median_rate_hz) if vib.median_rate_hz is not None else 0.0
            vib_bloom = float(vib.delayed_onset_ratio) if vib.delayed_onset_ratio is not None else 1.0

        _, swell_db = _compute_dynamic_swell_db(seg, sr)
        scoop_cents, mae_cents = _compute_pitch_stability_and_scoop(seg_f0)
        breath_count, breath_timings = _detect_breath_markers(seg, sr)
        seg_dur = (s1 - s0) / float(max(sr, 1))
        rubato_ratio = round(seg_dur / mean_phrase_dur, 4) if math.isfinite(seg_dur) else 1.0

        phrases.append(
            PhraseContourSummary(
                phrase_index=idx,
                label=f"phrase_{idx + 1}",
                vibrato_extent_cents=round(vib_extent, 4),
                vibrato_rate_hz=round(vib_rate, 4),
                vibrato_bloom_ratio=round(vib_bloom, 4),
                rms_swell_db=round(swell_db, 4),
                rubato_stretch_ratio=rubato_ratio,
                pitch_scoop_cents=round(scoop_cents, 4),
                pitch_mae_cents=round(mae_cents, 4),
                breath_count=breath_count,
                breath_timings_norm=breath_timings,
            )
        )

    return RecordingContourSummary(
        recording_id=recording_id,
        performer=performer or title,
        phrases=tuple(phrases),
        license_tag=license_tag,
        source_ref=source_ref or str(path),
    )


def _load_reference_studies_payload() -> dict[str, Any] | None:
    """Load ``reference_studies.json`` from package data, falling back to repo ``catalog/``."""
    try:
        resource = importlib.resources.files("dogfood_vocals").joinpath("data", "reference_studies.json")
        if resource.is_file():
            payload = json.loads(resource.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                return payload
    except (FileNotFoundError, ModuleNotFoundError, OSError, TypeError, json.JSONDecodeError):
        pass

    catalog_path = Path(__file__).resolve().parents[2] / "catalog" / "reference_studies.json"
    if not catalog_path.exists():
        return None
    try:
        payload = json.loads(catalog_path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _resolve_catalog_study_title(study_id: str) -> str | None:
    """Look up a study's title in ``catalog/reference_studies.json`` if present."""
    payload = _load_reference_studies_payload()
    if payload is None:
        return None
    target = study_id.strip().lower()
    for entry in payload.get("studies", []):
        if str(entry.get("study_id", "")).strip().lower() == target:
            title = str(entry.get("title", "")).strip()
            return title or None
    return None


def _resolve_manifest_path(raw_path: str | Path, base_dir: Path | None) -> Path:
    """Resolve relative manifest paths against ``base_dir``, leaving absolute paths unchanged."""
    path = Path(raw_path)
    if path.is_absolute() or base_dir is None:
        return path
    return base_dir / path


def run_reference_study(
    study_id: str,
    recordings: Sequence[RecordingContourSummary | Mapping[str, Any]],
    out_dir: str | Path,
    *,
    db_path: str | Path | None = None,
    promote_proven: bool = False,
    song_title: str | None = None,
    license_class: str = "Public Domain",
    min_agreement: float = 0.45,
    base_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Run an end-to-end multi-recording reference study and persist outputs.

    Writes ``contours.json``, ``candidates.json``, and ``comparison_report.md``
    into ``out_dir``, and optionally imports candidates into ``PatternDatabase``.
    """
    if len(recordings) < MIN_RECORDINGS:
        raise ValueError(
            f"Reference study '{study_id}' requires at least {MIN_RECORDINGS} recordings; "
            f"got {len(recordings)}."
        )

    resolved_base_dir = Path(base_dir) if base_dir is not None else None
    summaries: list[RecordingContourSummary] = []
    for entry in recordings:
        if isinstance(entry, RecordingContourSummary):
            summaries.append(entry)
        elif isinstance(entry, Mapping):
            wav_path = _resolve_manifest_path(entry["wav_path"], resolved_base_dir)
            summaries.append(
                profile_wav_to_contour_summary(
                    wav_path,
                    recording_id=str(entry["recording_id"]),
                    title=str(entry.get("title") or entry.get("performer") or entry["recording_id"]),
                    license_tag=str(entry.get("license_tag", license_class)),
                    n_phrases=int(entry.get("n_phrases", 4)),
                    performer=str(entry["performer"]) if entry.get("performer") else None,
                    source_ref=str(entry.get("source_ref", "")),
                )
            )
        else:
            raise ValueError(
                "Each recording must be a RecordingContourSummary or a manifest mapping."
            )

    resolved_title = song_title or _resolve_catalog_study_title(study_id) or study_id
    bundle = extract_shape_patterns(
        resolved_title,
        summaries,
        license_class=license_class,
        wave=f"Reference Study {study_id}",
        min_agreement=min_agreement,
    )
    report_md = render_comparison_report(bundle.consensus, bundle.patterns)

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    contours_path = out_path / "contours.json"
    candidates_path = out_path / "candidates.json"
    report_path = out_path / "comparison_report.md"

    contours_payload = {
        "study_id": study_id,
        "song_title": resolved_title,
        "license_class": license_class,
        "recordings": [_recording_summary_to_dict(s) for s in summaries],
    }
    candidates_payload = bundle.to_dict()

    contours_path.write_text(json.dumps(contours_payload, indent=2) + "\n", encoding="utf-8")
    candidates_path.write_text(json.dumps(candidates_payload, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(report_md, encoding="utf-8")

    imported_count = 0
    if db_path is not None:
        from vocal_critic.pattern_db import PatternDatabase

        db = PatternDatabase(db_path)
        try:
            imported_count = db.import_candidates(
                candidates_payload,
                promote_status="PROVEN" if promote_proven else None,
            )
        finally:
            db.close()

    return {
        "study_id": study_id,
        "song_title": resolved_title,
        "n_recordings": len(summaries),
        "n_candidates": len(bundle.patterns),
        "imported_count": imported_count,
        "contours_path": str(contours_path),
        "candidates_path": str(candidates_path),
        "report_path": str(report_path),
        "db_path": str(db_path) if db_path is not None else None,
        "candidates": [dict(p) for p in bundle.patterns],
    }
