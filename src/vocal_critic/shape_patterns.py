"""Cross-version vocal shape consensus and Pattern DB candidate extractor.

Accepts two or more empirical recording contour summaries for a reference song
(public-domain, CC-licensed, or commercial summary-only study data), computes
robust cross-version consensus curves (p25, median, p75, IQR, agreement score),
synthesizes deterministic ``vocal-patterns/v1`` ``CANDIDATE`` pattern records
compatible with ``PatternDatabase``, and renders a Markdown comparison report
for Director and AI Studio critique.

Dependencies: Python stdlib + ``numpy`` only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from typing import Any, Mapping, Sequence

import numpy as np


SCHEMA_VERSION = "vocal-patterns/v1"
CANDIDATE_STATUS = "CANDIDATE"
MIN_RECORDINGS = 2

_SLUG_RE = re.compile(r"[^a-z0-9]+")

# Domain tolerance scales for normalized IQR agreement scoring:
# agreement = 1.0 / (1.0 + iqr / scale)  in (0.0, 1.0]
_SCALE_VIBRATO_EXTENT_CENTS = 20.0
_SCALE_VIBRATO_RATE_HZ = 0.8
_SCALE_VIBRATO_BLOOM = 0.5
_SCALE_DYNAMIC_SWELL_DB = 3.0
_SCALE_RUBATO_RATIO = 0.15
_SCALE_PITCH_SCOOP_CENTS = 15.0
_SCALE_PITCH_MAE_CENTS = 10.0
_SCALE_BREATH_COUNT = 1.0
_SCALE_TOTAL_BREATHS = 2.0
_SCALE_BREATH_TIMING = 0.2


def _slugify(value: str) -> str:
    slug = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    return slug or "untitled-song"


def _deterministic_candidate_id(
    song_slug: str,
    recording_ids: Sequence[str],
    dimension_code: str,
) -> str:
    canonical = f"{song_slug}|{'|'.join(sorted(recording_ids))}|{dimension_code.upper()}"
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8].upper()
    return f"PAT-CAND-{digest}-{dimension_code.upper()}"


@dataclass(frozen=True)
class PhraseContourSummary:
    """Per-phrase empirical vocal contour metrics for one recording."""

    phrase_index: int
    label: str = ""
    vibrato_extent_cents: float = 0.0
    vibrato_rate_hz: float = 0.0
    vibrato_bloom_ratio: float = 1.0
    rms_swell_db: float = 0.0
    rubato_stretch_ratio: float = 1.0
    pitch_scoop_cents: float = 0.0
    pitch_mae_cents: float = 0.0
    breath_count: int = 0
    breath_timings_norm: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        if self.phrase_index < 0:
            raise ValueError(f"phrase_index must be >= 0; got {self.phrase_index}.")
        if self.breath_count < 0:
            raise ValueError(f"breath_count must be >= 0; got {self.breath_count}.")
        for timing in self.breath_timings_norm:
            if not (0.0 <= float(timing) <= 1.0):
                raise ValueError(
                    f"breath_timings_norm values must lie in [0.0, 1.0]; got {timing}."
                )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PhraseContourSummary":
        """Construct a ``PhraseContourSummary`` from a plain mapping."""
        timings = tuple(float(t) for t in data.get("breath_timings_norm", ()))
        return cls(
            phrase_index=int(data["phrase_index"]),
            label=str(data.get("label", "")),
            vibrato_extent_cents=float(data.get("vibrato_extent_cents", 0.0)),
            vibrato_rate_hz=float(data.get("vibrato_rate_hz", 0.0)),
            vibrato_bloom_ratio=float(data.get("vibrato_bloom_ratio", 1.0)),
            rms_swell_db=float(data.get("rms_swell_db", 0.0)),
            rubato_stretch_ratio=float(data.get("rubato_stretch_ratio", 1.0)),
            pitch_scoop_cents=float(data.get("pitch_scoop_cents", 0.0)),
            pitch_mae_cents=float(data.get("pitch_mae_cents", 0.0)),
            breath_count=int(data.get("breath_count", 0)),
            breath_timings_norm=timings,
        )


@dataclass(frozen=True)
class RecordingContourSummary:
    """Empirical contour summary across all phrases of one reference recording."""

    recording_id: str
    performer: str
    phrases: tuple[PhraseContourSummary, ...]
    license_tag: str = "public-domain"
    source_ref: str = ""

    def __post_init__(self) -> None:
        if not self.recording_id.strip():
            raise ValueError("recording_id must be a non-empty string.")
        if not self.performer.strip():
            raise ValueError("performer must be a non-empty string.")
        if not self.phrases:
            raise ValueError(
                f"Recording '{self.recording_id}' must contain at least one phrase summary."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RecordingContourSummary":
        """Construct a ``RecordingContourSummary`` from a plain mapping."""
        phrases = tuple(
            p if isinstance(p, PhraseContourSummary) else PhraseContourSummary.from_dict(p)
            for p in data.get("phrases", ())
        )
        return cls(
            recording_id=str(data["recording_id"]),
            performer=str(data["performer"]),
            phrases=phrases,
            license_tag=str(data.get("license_tag", "public-domain")),
            source_ref=str(data.get("source_ref", "")),
        )


@dataclass(frozen=True)
class RobustStats:
    """Robust distribution summary using quartiles and normalized IQR agreement."""

    p25: float
    median: float
    p75: float
    iqr: float
    agreement_score: float
    n_recordings: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "p25": round(self.p25, 4),
            "median": round(self.median, 4),
            "p75": round(self.p75, 4),
            "iqr": round(self.iqr, 4),
            "agreement_score": round(self.agreement_score, 4),
            "n_recordings": self.n_recordings,
        }


@dataclass(frozen=True)
class ConsensusCurvePoint:
    """Single phrase-aligned robust consensus point."""

    phrase_index: int
    label: str
    stats: RobustStats

    def to_dict(self) -> dict[str, Any]:
        return {
            "phrase_index": self.phrase_index,
            "label": self.label,
            "stats": self.stats.to_dict(),
        }


@dataclass(frozen=True)
class CrossVersionConsensus:
    """Aggregated cross-version vocal shape consensus across 2+ recordings."""

    song_title: str
    song_slug: str
    license_class: str
    recording_ids: tuple[str, ...]
    performers: tuple[str, ...]
    n_recordings: int
    n_phrases: int
    vibrato_extent_arc: tuple[ConsensusCurvePoint, ...]
    vibrato_rate_arc: tuple[ConsensusCurvePoint, ...]
    vibrato_bloom_arc: tuple[ConsensusCurvePoint, ...]
    dynamic_swell_arc_db: tuple[ConsensusCurvePoint, ...]
    rubato_ratio_arc: tuple[ConsensusCurvePoint, ...]
    pitch_scoop_arc_cents: tuple[ConsensusCurvePoint, ...]
    pitch_mae_arc_cents: tuple[ConsensusCurvePoint, ...]
    breath_count_arc: tuple[ConsensusCurvePoint, ...]
    breath_timing_summary: RobustStats
    total_breath_count_summary: RobustStats
    overall_bloom_ratio_summary: RobustStats
    cadence_rubato_summary: RobustStats
    peak_swell_db_summary: RobustStats

    def to_dict(self) -> dict[str, Any]:
        return {
            "song_title": self.song_title,
            "song_slug": self.song_slug,
            "license_class": self.license_class,
            "recording_ids": list(self.recording_ids),
            "performers": list(self.performers),
            "n_recordings": self.n_recordings,
            "n_phrases": self.n_phrases,
            "vibrato_extent_arc": [pt.to_dict() for pt in self.vibrato_extent_arc],
            "vibrato_rate_arc": [pt.to_dict() for pt in self.vibrato_rate_arc],
            "vibrato_bloom_arc": [pt.to_dict() for pt in self.vibrato_bloom_arc],
            "dynamic_swell_arc_db": [pt.to_dict() for pt in self.dynamic_swell_arc_db],
            "rubato_ratio_arc": [pt.to_dict() for pt in self.rubato_ratio_arc],
            "pitch_scoop_arc_cents": [pt.to_dict() for pt in self.pitch_scoop_arc_cents],
            "pitch_mae_arc_cents": [pt.to_dict() for pt in self.pitch_mae_arc_cents],
            "breath_count_arc": [pt.to_dict() for pt in self.breath_count_arc],
            "breath_timing_summary": self.breath_timing_summary.to_dict(),
            "total_breath_count_summary": self.total_breath_count_summary.to_dict(),
            "overall_bloom_ratio_summary": self.overall_bloom_ratio_summary.to_dict(),
            "cadence_rubato_summary": self.cadence_rubato_summary.to_dict(),
            "peak_swell_db_summary": self.peak_swell_db_summary.to_dict(),
        }


@dataclass(frozen=True)
class PatternCandidateBundle:
    """``vocal-patterns/v1`` bundle containing extracted candidate records."""

    schema_version: str = SCHEMA_VERSION
    description: str = ""
    song_title: str = ""
    recording_ids: tuple[str, ...] = ()
    consensus: CrossVersionConsensus | None = None
    patterns: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable ``vocal-patterns/v1`` payload."""
        return {
            "schema_version": self.schema_version,
            "description": self.description,
            "song_title": self.song_title,
            "recording_ids": list(self.recording_ids),
            "patterns": [dict(p) for p in self.patterns],
        }


def robust_stats(values: Sequence[float], scale: float) -> RobustStats:
    """Compute p25, median, p75, IQR, and bounded agreement score for ``values``."""
    if not values:
        raise ValueError("Cannot compute robust statistics on an empty sequence.")
    if scale <= 0.0:
        raise ValueError(f"scale must be > 0.0; got {scale}.")

    arr = np.asarray(values, dtype=np.float64)
    p25, med, p75 = (float(x) for x in np.percentile(arr, [25.0, 50.0, 75.0]))
    iqr = max(0.0, p75 - p25)
    agreement = float(1.0 / (1.0 + (iqr / float(scale))))
    return RobustStats(
        p25=p25,
        median=med,
        p75=p75,
        iqr=iqr,
        agreement_score=agreement,
        n_recordings=int(arr.size),
    )


def _mean_agreement(points: Sequence[ConsensusCurvePoint]) -> float:
    return float(np.mean([pt.stats.agreement_score for pt in points]))


def compute_cross_version_consensus(
    song_title: str,
    recordings: Sequence[RecordingContourSummary],
    *,
    license_class: str = "public-domain",
) -> CrossVersionConsensus:
    """Compute cross-version robust consensus curves across 2+ recordings."""
    if not song_title.strip():
        raise ValueError("song_title must be a non-empty string.")
    if len(recordings) < MIN_RECORDINGS:
        raise ValueError(
            f"At least {MIN_RECORDINGS} recordings are required to extract cross-version "
            f"vocal shape consensus; got {len(recordings)}."
        )

    phrase_maps: list[dict[int, PhraseContourSummary]] = [
        {p.phrase_index: p for p in rec.phrases} for rec in recordings
    ]
    common_indices = sorted(set.intersection(*(set(m.keys()) for m in phrase_maps)))
    if not common_indices:
        raise ValueError(
            "Recordings share no common phrase_index values for alignment."
        )

    def _build_arc(attr: str, scale: float) -> tuple[ConsensusCurvePoint, ...]:
        pts: list[ConsensusCurvePoint] = []
        for idx in common_indices:
            label = next((m[idx].label for m in phrase_maps if m[idx].label), f"P{idx + 1}")
            vals = [float(getattr(m[idx], attr)) for m in phrase_maps]
            pts.append(
                ConsensusCurvePoint(
                    phrase_index=idx,
                    label=label,
                    stats=robust_stats(vals, scale=scale),
                )
            )
        return tuple(pts)

    vibrato_extent_arc = _build_arc("vibrato_extent_cents", _SCALE_VIBRATO_EXTENT_CENTS)
    vibrato_rate_arc = _build_arc("vibrato_rate_hz", _SCALE_VIBRATO_RATE_HZ)
    vibrato_bloom_arc = _build_arc("vibrato_bloom_ratio", _SCALE_VIBRATO_BLOOM)
    dynamic_swell_arc_db = _build_arc("rms_swell_db", _SCALE_DYNAMIC_SWELL_DB)
    rubato_ratio_arc = _build_arc("rubato_stretch_ratio", _SCALE_RUBATO_RATIO)
    pitch_scoop_arc_cents = _build_arc("pitch_scoop_cents", _SCALE_PITCH_SCOOP_CENTS)
    pitch_mae_arc_cents = _build_arc("pitch_mae_cents", _SCALE_PITCH_MAE_CENTS)
    breath_count_arc = _build_arc("breath_count", _SCALE_BREATH_COUNT)

    total_breaths = [
        float(sum(m[idx].breath_count for idx in common_indices)) for m in phrase_maps
    ]
    total_breath_count_summary = robust_stats(total_breaths, scale=_SCALE_TOTAL_BREATHS)

    per_rec_breath_timings: list[float] = []
    for m in phrase_maps:
        timings = [t for idx in common_indices for t in m[idx].breath_timings_norm]
        if timings:
            per_rec_breath_timings.append(float(np.median(np.asarray(timings, dtype=np.float64))))
    if per_rec_breath_timings:
        breath_timing_summary = robust_stats(per_rec_breath_timings, scale=_SCALE_BREATH_TIMING)
    else:
        breath_timing_summary = RobustStats(
            p25=0.0, median=0.0, p75=0.0, iqr=0.0, agreement_score=0.0, n_recordings=0
        )

    per_rec_bloom = [
        float(np.median([m[idx].vibrato_bloom_ratio for idx in common_indices]))
        for m in phrase_maps
    ]
    overall_bloom_ratio_summary = robust_stats(per_rec_bloom, scale=_SCALE_VIBRATO_BLOOM)

    cadence_idx = common_indices[-1]
    cadence_rubato_vals = [m[cadence_idx].rubato_stretch_ratio for m in phrase_maps]
    cadence_rubato_summary = robust_stats(cadence_rubato_vals, scale=_SCALE_RUBATO_RATIO)

    peak_swell_vals = [
        float(max(m[idx].rms_swell_db for idx in common_indices)) for m in phrase_maps
    ]
    peak_swell_db_summary = robust_stats(peak_swell_vals, scale=_SCALE_DYNAMIC_SWELL_DB)

    return CrossVersionConsensus(
        song_title=song_title.strip(),
        song_slug=_slugify(song_title),
        license_class=license_class.strip() or "public-domain",
        recording_ids=tuple(r.recording_id for r in recordings),
        performers=tuple(r.performer for r in recordings),
        n_recordings=len(recordings),
        n_phrases=len(common_indices),
        vibrato_extent_arc=vibrato_extent_arc,
        vibrato_rate_arc=vibrato_rate_arc,
        vibrato_bloom_arc=vibrato_bloom_arc,
        dynamic_swell_arc_db=dynamic_swell_arc_db,
        rubato_ratio_arc=rubato_ratio_arc,
        pitch_scoop_arc_cents=pitch_scoop_arc_cents,
        pitch_mae_arc_cents=pitch_mae_arc_cents,
        breath_count_arc=breath_count_arc,
        breath_timing_summary=breath_timing_summary,
        total_breath_count_summary=total_breath_count_summary,
        overall_bloom_ratio_summary=overall_bloom_ratio_summary,
        cadence_rubato_summary=cadence_rubato_summary,
        peak_swell_db_summary=peak_swell_db_summary,
    )


def synthesize_pattern_candidates(
    consensus: CrossVersionConsensus,
    *,
    wave: str = "Reference Study Flywheel",
    min_agreement: float = 0.45,
) -> list[dict[str, Any]]:
    """Synthesize deterministic ``vocal-patterns/v1`` ``CANDIDATE`` pattern dicts."""
    provenance = {
        "song_title": consensus.song_title,
        "song_slug": consensus.song_slug,
        "license_class": consensus.license_class,
        "recording_ids": list(consensus.recording_ids),
        "performers": list(consensus.performers),
        "n_recordings": consensus.n_recordings,
        "n_phrases": consensus.n_phrases,
    }

    opening_vib = consensus.vibrato_extent_arc[0].stats
    peak_vib = max(consensus.vibrato_extent_arc, key=lambda p: p.stats.median).stats
    bloom = consensus.overall_bloom_ratio_summary
    vib_agreement = float(
        np.mean(
            [
                _mean_agreement(consensus.vibrato_extent_arc),
                _mean_agreement(consensus.vibrato_bloom_arc),
            ]
        )
    )

    peak_swell = consensus.peak_swell_db_summary
    swell_agreement = _mean_agreement(consensus.dynamic_swell_arc_db)

    cadence_rubato = consensus.cadence_rubato_summary
    rubato_agreement = _mean_agreement(consensus.rubato_ratio_arc)

    total_breaths = consensus.total_breath_count_summary
    breath_timing = consensus.breath_timing_summary
    breath_agreement = float(
        np.mean(
            [
                _mean_agreement(consensus.breath_count_arc),
                breath_timing.agreement_score if breath_timing.n_recordings > 0 else 0.0,
            ]
        )
    )

    def _make_record(
        code: str,
        title: str,
        domain: str,
        summary: str,
        evidence: str,
        actionable_rule: str,
        tags: list[str],
        agreement: float,
        thresholds: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "pattern_id": _deterministic_candidate_id(
                consensus.song_slug, consensus.recording_ids, code
            ),
            "title": title,
            "domain": domain,
            "status": CANDIDATE_STATUS,
            "wave": wave,
            "summary": summary,
            "evidence": evidence,
            "actionable_rule": actionable_rule,
            "tags": tags,
            "applies_to_original_songs": True,
            "agreement_score": round(agreement, 4),
            "meets_agreement_threshold": bool(agreement >= min_agreement),
            "thresholds": thresholds,
            "provenance": dict(provenance),
        }

    return [
        _make_record(
            code="VIB",
            title=f"{consensus.song_title} — Cross-Version Vibrato Arc & Bloom",
            domain="vibrato",
            summary=(
                f"Across {consensus.n_recordings} recordings, vibrato opens at "
                f"{opening_vib.median:.1f}c (IQR {opening_vib.iqr:.1f}c), peaks at "
                f"{peak_vib.median:.1f}c (IQR {peak_vib.iqr:.1f}c), and shows "
                f"{bloom.median:.2f}x median bloom ratio."
            ),
            evidence=(
                f"Consensus across {consensus.n_recordings} recordings "
                f"({', '.join(consensus.performers)}) over {consensus.n_phrases} aligned phrases "
                f"yielded vibrato agreement {vib_agreement:.2f}."
            ),
            actionable_rule=(
                f"Target opening vibrato {opening_vib.p25:.1f}-{opening_vib.p75:.1f}c, "
                f"peak vibrato {peak_vib.p25:.1f}-{peak_vib.p75:.1f}c, and "
                f"bloom ratio {bloom.p25:.2f}-{bloom.p75:.2f}x."
            ),
            tags=["candidate", "vibrato", "bloom", "consensus", consensus.song_slug],
            agreement=vib_agreement,
            thresholds={
                "opening_extent_cents": opening_vib.to_dict(),
                "peak_extent_cents": peak_vib.to_dict(),
                "bloom_ratio": bloom.to_dict(),
            },
        ),
        _make_record(
            code="DYN",
            title=f"{consensus.song_title} — Macro-Dynamic Swell Arc",
            domain="dynamics",
            summary=(
                f"Peak phrase RMS swell reached {peak_swell.median:.1f} dB "
                f"(p25-p75: {peak_swell.p25:.1f}-{peak_swell.p75:.1f} dB) across "
                f"{consensus.n_recordings} aligned performances."
            ),
            evidence=(
                f"Cross-version dynamic swell arc agreement scored {swell_agreement:.2f} "
                f"across {consensus.n_phrases} aligned phrases."
            ),
            actionable_rule=(
                f"Shape peak macro-dynamic swell within {peak_swell.p25:.1f}-{peak_swell.p75:.1f} dB "
                f"above phrase baseline without forcing clipped crests."
            ),
            tags=["candidate", "dynamics", "swell", "consensus", consensus.song_slug],
            agreement=swell_agreement,
            thresholds={
                "peak_swell_db": peak_swell.to_dict(),
            },
        ),
        _make_record(
            code="RUB",
            title=f"{consensus.song_title} — Rubato & Cadence Deceleration",
            domain="timing",
            summary=(
                f"Cadence phrase stretch ratio centers at {cadence_rubato.median:.2f}x "
                f"(p25-p75: {cadence_rubato.p25:.2f}-{cadence_rubato.p75:.2f}x) across "
                f"{consensus.n_recordings} recordings."
            ),
            evidence=(
                f"Rubato deceleration agreement scored {rubato_agreement:.2f} across "
                f"{consensus.n_phrases} aligned phrases."
            ),
            actionable_rule=(
                f"Apply final-cadence deceleration between {cadence_rubato.p25:.2f}x and "
                f"{cadence_rubato.p75:.2f}x relative to steady phrase tempo."
            ),
            tags=["candidate", "rubato", "cadence", "timing", "consensus", consensus.song_slug],
            agreement=rubato_agreement,
            thresholds={
                "cadence_stretch_ratio": cadence_rubato.to_dict(),
            },
        ),
        _make_record(
            code="BRH",
            title=f"{consensus.song_title} — Breath Placement & Count Discipline",
            domain="phrasing",
            summary=(
                f"Recordings average a median of {total_breaths.median:.1f} breaths "
                f"(p25-p75: {total_breaths.p25:.1f}-{total_breaths.p75:.1f}) over "
                f"{consensus.n_phrases} aligned phrases, centered at normalized position "
                f"{breath_timing.median:.2f}."
            ),
            evidence=(
                f"Breath placement agreement scored {breath_agreement:.2f} across "
                f"{consensus.n_recordings} recordings."
            ),
            actionable_rule=(
                f"Plan {total_breaths.p25:.1f}-{total_breaths.p75:.1f} natural breaths across "
                f"this phrase span, anchored near normalized timing "
                f"{breath_timing.p25:.2f}-{breath_timing.p75:.2f}."
            ),
            tags=["candidate", "breath", "phrasing", "consensus", consensus.song_slug],
            agreement=breath_agreement,
            thresholds={
                "total_breaths": total_breaths.to_dict(),
                "breath_timing_norm": breath_timing.to_dict(),
            },
        ),
    ]


def extract_shape_patterns(
    song_title: str,
    recordings: Sequence[RecordingContourSummary],
    *,
    license_class: str = "public-domain",
    wave: str = "Reference Study Flywheel",
    min_agreement: float = 0.45,
) -> PatternCandidateBundle:
    """End-to-end helper returning a ``vocal-patterns/v1`` candidate bundle."""
    consensus = compute_cross_version_consensus(
        song_title, recordings, license_class=license_class
    )
    candidates = synthesize_pattern_candidates(
        consensus, wave=wave, min_agreement=min_agreement
    )
    return PatternCandidateBundle(
        schema_version=SCHEMA_VERSION,
        description=(
            f"Candidate vocal craft patterns extracted from {consensus.n_recordings} "
            f"recordings of '{consensus.song_title}'."
        ),
        song_title=consensus.song_title,
        recording_ids=consensus.recording_ids,
        consensus=consensus,
        patterns=tuple(candidates),
    )


def render_comparison_report(
    consensus: CrossVersionConsensus,
    candidates: Sequence[Mapping[str, Any]] | None = None,
) -> str:
    """Render a Markdown Reference Shape Comparison Report for AI Studio & Director review."""
    lines: list[str] = [
        f"# Reference Shape Comparison Report — {consensus.song_title}",
        "",
        f"- **License Class:** `{consensus.license_class}`",
        f"- **Recordings ({consensus.n_recordings}):** {', '.join(consensus.performers)}",
        f"- **Recording IDs:** {', '.join(f'`{rid}`' for rid in consensus.recording_ids)}",
        f"- **Aligned Phrases:** {consensus.n_phrases}",
        "",
        "## Cross-Version Summary Metrics",
        "",
        "| Metric | p25 | Median | p75 | IQR | Agreement |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        (
            f"| Overall Vibrato Bloom Ratio (x) | {consensus.overall_bloom_ratio_summary.p25:.2f} | "
            f"{consensus.overall_bloom_ratio_summary.median:.2f} | "
            f"{consensus.overall_bloom_ratio_summary.p75:.2f} | "
            f"{consensus.overall_bloom_ratio_summary.iqr:.2f} | "
            f"{consensus.overall_bloom_ratio_summary.agreement_score:.2f} |"
        ),
        (
            f"| Peak Dynamic Swell (dB) | {consensus.peak_swell_db_summary.p25:.2f} | "
            f"{consensus.peak_swell_db_summary.median:.2f} | "
            f"{consensus.peak_swell_db_summary.p75:.2f} | "
            f"{consensus.peak_swell_db_summary.iqr:.2f} | "
            f"{consensus.peak_swell_db_summary.agreement_score:.2f} |"
        ),
        (
            f"| Cadence Rubato Ratio (x) | {consensus.cadence_rubato_summary.p25:.2f} | "
            f"{consensus.cadence_rubato_summary.median:.2f} | "
            f"{consensus.cadence_rubato_summary.p75:.2f} | "
            f"{consensus.cadence_rubato_summary.iqr:.2f} | "
            f"{consensus.cadence_rubato_summary.agreement_score:.2f} |"
        ),
        (
            f"| Total Breath Count | {consensus.total_breath_count_summary.p25:.2f} | "
            f"{consensus.total_breath_count_summary.median:.2f} | "
            f"{consensus.total_breath_count_summary.p75:.2f} | "
            f"{consensus.total_breath_count_summary.iqr:.2f} | "
            f"{consensus.total_breath_count_summary.agreement_score:.2f} |"
        ),
        (
            f"| Breath Timing (norm 0-1) | {consensus.breath_timing_summary.p25:.2f} | "
            f"{consensus.breath_timing_summary.median:.2f} | "
            f"{consensus.breath_timing_summary.p75:.2f} | "
            f"{consensus.breath_timing_summary.iqr:.2f} | "
            f"{consensus.breath_timing_summary.agreement_score:.2f} |"
        ),
        "",
        "## Per-Phrase Consensus Arc",
        "",
        "| Phrase | Vibrato (c) | Bloom (x) | Swell (dB) | Rubato (x) | Scoop (c) | MAE (c) | Breaths |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for i in range(consensus.n_phrases):
        vib = consensus.vibrato_extent_arc[i]
        bloom = consensus.vibrato_bloom_arc[i].stats
        swell = consensus.dynamic_swell_arc_db[i].stats
        rub = consensus.rubato_ratio_arc[i].stats
        scoop = consensus.pitch_scoop_arc_cents[i].stats
        mae = consensus.pitch_mae_arc_cents[i].stats
        brh = consensus.breath_count_arc[i].stats
        lines.append(
            f"| {vib.label} | {vib.stats.median:.1f} (IQR {vib.stats.iqr:.1f}) | "
            f"{bloom.median:.2f} | {swell.median:.1f} | {rub.median:.2f} | "
            f"{scoop.median:.1f} | {mae.median:.1f} | {brh.median:.1f} |"
        )

    if candidates:
        lines.extend(
            [
                "",
                "## Synthesized Candidate Patterns (`vocal-patterns/v1`)",
                "",
                "| ID | Domain | Status | Agreement | Gate | Actionable Rule |",
                "| --- | --- | --- | ---: | --- | --- |",
            ]
        )
        for cand in candidates:
            gate = "PASS" if cand.get("meets_agreement_threshold", False) else "REVIEW"
            lines.append(
                f"| `{cand['pattern_id']}` | {cand['domain']} | {cand['status']} | "
                f"{float(cand.get('agreement_score', 0.0)):.2f} | {gate} | "
                f"{cand['actionable_rule']} |"
            )

    lines.extend(
        [
            "",
            "> Status note: All synthesized entries are `CANDIDATE` records awaiting "
            "Director and AI Studio critique before promotion to `PROVEN` in "
            "`catalog/patterns.json`.",
            "",
        ]
    )
    return "\n".join(lines)
