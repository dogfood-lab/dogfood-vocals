"""Unified 3-Engine Studio Vocal Scorecard (`vocal-critic scorecard`).

Orchestrates all three shipped white-box DSP engines in a single pure NumPy/SciPy
call (zero GPU, zero network):

1. ``audit_vocal_glitches`` — 5-Gate Glitch Forensics (health score, verdict, fail/warn counts)
2. ``audit_vocal_expressiveness`` — Clarity + Expressiveness (dynamic range, swell, glare, CPPS)
3. ``audit_vocal_vibrato`` — Vibrato Mastery (rate, extent, delayed bloom, wobble/flat defects)

Combines the three pillars into a deterministic ``composite_score_0_100``
(``0.45 * glitch_health + 0.30 * vibrato_score + 0.25 * expression_score``,
hard-capped at ``<= 49.0`` when glitch forensics returns ``FAIL``), assigns
``overall_verdict`` (``"STUDIO_READY"`` | ``"NEEDS_POLISH"`` | ``"FAIL"``), and
emits targeted Wave 19 remediation ``action_items``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .expression import (
    ExpressivenessReport,
    audit_cry_warmth,
    audit_mix_vocal_pocket,
    audit_synthetic_breath_swooshes,
    audit_vocal_expressiveness,
)
from .glitch_forensics import GlitchForensicsReport, audit_vocal_glitches
from .physics import AudioFeatureBundle, read_wav_mono
from .vibrato import VibratoReport, audit_vocal_vibrato

_WEIGHT_GLITCH = 0.45
_WEIGHT_VIBRATO = 0.30
_WEIGHT_EXPRESSION = 0.25
_FAIL_SCORE_CAP = 49.0
_STUDIO_READY_MIN_SCORE = 75.0
_HIGH_GLARE_THRESHOLD_DB = -10.0
_OVER_PERIODIC_CPPS_DB = 20.0


@dataclass
class StudioVocalScorecard:
    """Unified 3-engine studio vocal scorecard report."""

    wav_path: str
    overall_verdict: str  # "STUDIO_READY" | "NEEDS_POLISH" | "FAIL"
    composite_score_0_100: float
    glitch_health_0_100: float
    vibrato_score_0_100: float
    expression_score_0_100: float
    glitch: dict[str, Any]
    expression: dict[str, Any]
    vibrato: dict[str, Any]
    action_items: list[str] = field(default_factory=list)
    cry_warmth: dict[str, Any] | None = None
    mix_pocket: dict[str, Any] | None = None
    breath_swoosh: dict[str, Any] | None = None
    scat_groove: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "vocal-critic-scorecard/v1",
            "wav_path": self.wav_path,
            "overall_verdict": self.overall_verdict,
            "composite_score_0_100": round(float(self.composite_score_0_100), 1),
            "glitch_health_0_100": round(float(self.glitch_health_0_100), 1),
            "vibrato_score_0_100": round(float(self.vibrato_score_0_100), 1),
            "expression_score_0_100": round(float(self.expression_score_0_100), 1),
            "glitch": dict(self.glitch),
            "expression": dict(self.expression),
            "vibrato": dict(self.vibrato),
            "cry_warmth": None if self.cry_warmth is None else dict(self.cry_warmth),
            "mix_pocket": None if self.mix_pocket is None else dict(self.mix_pocket),
            "breath_swoosh": None if self.breath_swoosh is None else dict(self.breath_swoosh),
            "scat_groove": None if self.scat_groove is None else dict(self.scat_groove),
            "action_items": list(self.action_items),
        }


def _compute_expression_score(report: ExpressivenessReport) -> float:
    """Compute a deterministic 0-100 score from glare, dynamics, CPPS, and verdict."""
    # Warmth / anti-glare (0..35 pts): <= -16 dB full points, >= -4 dB zero points.
    glare_pts = 35.0 * float(np.clip((-4.0 - float(report.glare_to_warmth_db)) / 12.0, 0.0, 1.0))

    # Phrase dynamic range (0..25 pts): >= 6 dB full points.
    range_pts = 25.0 * float(np.clip(float(report.phrase_rms_range_db) / 6.0, 0.0, 1.0))

    # CPPS periodicity / clarity (0..20 pts): sweet spot 8.5..18.0 dB.
    if report.cpps_median_db is None:
        cpps_pts = 10.0
    else:
        cpps = float(report.cpps_median_db)
        if cpps < 8.5:
            cpps_pts = 20.0 * float(np.clip((cpps - 4.0) / 4.5, 0.0, 1.0))
        elif cpps <= 18.0:
            cpps_pts = 20.0
        else:
            cpps_pts = 20.0 * float(np.clip(1.0 - (cpps - 18.0) / 10.0, 0.0, 1.0))

    # Verdict alignment anchor (0..20 pts).
    if report.verdict == "EXPRESSIVE":
        verdict_pts = 20.0
    elif report.verdict == "MODERATE":
        verdict_pts = 12.0
    else:
        verdict_pts = 0.0

    total = glare_pts + range_pts + cpps_pts + verdict_pts
    max_step = float(getattr(report, "max_adjacent_rms_step_db", 0.0))
    if max_step > 5.5:
        cliff_pen = min(25.0, (max_step - 5.5) * 4.0)
        total -= cliff_pen
    return round(float(np.clip(total, 0.0, 100.0)), 1)


def _build_action_items(
    glitch: GlitchForensicsReport,
    expression: ExpressivenessReport,
    vibrato: VibratoReport,
    *,
    cry_warmth: dict[str, Any] | None = None,
    mix_pocket: dict[str, Any] | None = None,
    breath_swoosh: dict[str, Any] | None = None,
    scat_groove: dict[str, Any] | None = None,
) -> list[str]:
    """Generate targeted Wave 19 remediation guidance from all engine reports."""
    items: list[str] = []
    fail_count = int(glitch.counts.get("fail_events", 0))
    warn_count = int(glitch.counts.get("warn_events", 0))

    if glitch.verdict == "FAIL" or fail_count > 0:
        fail_events = [e for e in glitch.events if e.severity == "FAIL"]
        if fail_events:
            examples = ", ".join(f"{e.kind} @ {e.time_sec:.2f}s" for e in fail_events[:4])
            items.append(
                f"Glitch Forensics FAIL ({fail_count} event(s)): inspect failing gate timestamps "
                f"({examples}) and re-render, de-click, or crossfade affected splices."
            )
        else:
            items.append(
                f"Glitch Forensics FAIL ({fail_count} event(s)): inspect failing gate timestamps "
                "and re-render or crossfade affected splices."
            )
    elif warn_count > 0:
        warn_events = [e for e in glitch.events if e.severity == "WARN"]
        examples = ", ".join(f"{e.kind} @ {e.time_sec:.2f}s" for e in warn_events[:3])
        suffix = f" ({examples})" if examples else ""
        items.append(
            f"Glitch Forensics WARN ({warn_count} event(s)): review borderline timestamps{suffix} "
            "before final master."
        )

    if vibrato.excessive_wobble_count > 0 or vibrato.verdict == "TOO_WIDE_WOBBLE":
        items.append(
            f"Excessive vibrato wobble ({vibrato.excessive_wobble_count} hold(s)): switch to a "
            "Straight->Vibrato hybrid prompt to keep modulation within 4.8-6.2 Hz and <= 38c."
        )
    if vibrato.dead_flat_count > 0 or vibrato.verdict == "STRAIGHT_FLAT":
        items.append(
            f"Dead-flat sustained hold(s) ({vibrato.dead_flat_count}): use a real human reference "
            "prompt (Wave 19 Law X) to restore natural delayed vibrato bloom."
        )
    if (
        vibrato.verdict == "IRREGULAR"
        and vibrato.excessive_wobble_count == 0
        and vibrato.dead_flat_count == 0
    ):
        items.append(
            "Irregular vibrato bloom: guide sustained holds toward delayed onset "
            "(4.8-6.2 Hz, 16-38c extent)."
        )

    if expression.glare_to_warmth_db > _HIGH_GLARE_THRESHOLD_DB:
        items.append(
            f"High upper-mid glare ({expression.glare_to_warmth_db:+.1f} dB > -10.0 dB): verify "
            "Zero-IMD settings (second_harmonic_mix=0.0, Wave 19 Law IX) and spectral tilt."
        )
    if expression.verdict == "FLAT_OR_METALLIC":
        items.append(
            "Flat or metallic phrasing: shape messa di voce vowel swells and widen phrase dynamic "
            "range (aim for >= 3-6 dB across the stanza)."
        )
    if expression.cpps_median_db is not None and expression.cpps_median_db > _OVER_PERIODIC_CPPS_DB:
        items.append(
            f"Over-periodic CPPS ({expression.cpps_median_db:.1f} dB): add subtle physiological "
            "breath/micro-perturbation or use a real human reference prompt (Wave 19 Law X)."
        )
    max_step = float(getattr(expression, "max_adjacent_rms_step_db", 0.0))
    if max_step > 5.5:
        items.append(
            f"Abrupt adjacent-phrase RMS cliff ({max_step:.2f} dB > 5.5 dB; PAT-032): "
            "run level_phrases_rms_before_contour across multi-tier prompts before applying dynamic contour."
        )

    if cry_warmth is not None and cry_warmth.get("verdict") == "PRESSED_STRAIN":
        items.append(
            f"Pressed vocal strain detected (PAT-027, H1-H2={cry_warmth['h1_minus_h2_db']:+.1f} dB, "
            f"glare={cry_warmth['glare_2p5_3p5_ratio_db']:+.1f} dB): tilt thyroid / soften onset toward "
            "WARM_SOB or BALANCED cry quality and tame 2.5-3.5 kHz glare."
        )
    if mix_pocket is not None:
        mp_verdict = mix_pocket.get("verdict")
        mp_delta = float(mix_pocket["mid_pocket_delta_db"])
        if mp_verdict == "TOO_HOT_MASKING":
            items.append(
                f"Vocal sits too hot over backing (PAT-030, delta={mp_delta:+.2f} dB > +7.0 dB): "
                "pull vocal level down or add shared chamber glue into the +3.5..+7.0 dB pocket."
            )
        elif mp_verdict == "BURIED_VOCAL":
            items.append(
                f"Vocal buried in backing midrange (PAT-030, delta={mp_delta:+.2f} dB < +3.5 dB): "
                "carve 200-3000 Hz backing energy or raise vocal presence into the +3.5..+7.0 dB pocket."
            )
    if breath_swoosh is not None and breath_swoosh.get("verdict") == "SYNTHETIC_SWOOSH_EXPOSED":
        items.append(
            f"Exposed synthetic breath swooshes in inter-phrase gaps (PAT-035, "
            f"{breath_swoosh['flagged_gap_count']}/{breath_swoosh['total_gaps_checked']} gap(s), "
            f"max={breath_swoosh['max_gap_rms_db']:.1f} dBFS): lower synthetic breath level <= -48.0 dBFS "
            "or leave clean dry gaps."
        )
    if scat_groove is not None and scat_groove.get("verdict") == "UNPITCHED_SPEECH_PATTER":
        items.append(
            f"Unpitched speech patter detected in scat/swing groove check (PAT-038, "
            f"voiced_pitch_lock_ratio={float(scat_groove['voiced_pitch_lock_ratio']):.3f}): "
            "strengthen pitched target articulation across swung syllables."
        )

    return items


def audit_vocal_scorecard(
    wav_path: str | Path,
    *,
    score: dict[str, Any] | None = None,
    backing_wav: str | Path | None = None,
    use_fcpe: bool = False,
    max_rubato_lag_ms: float = 0.0,
    include_scat_groove: bool = False,
) -> StudioVocalScorecard:
    """Run all three white-box vocal DSP engines (+ PAT-027 / optional PAT-030) and return a unified StudioVocalScorecard."""
    path = Path(wav_path)
    audio, sr = read_wav_mono(path)
    features = AudioFeatureBundle(audio=audio, sr=sr)

    glitch = audit_vocal_glitches(
        audio,
        sr=sr,
        score=score,
        use_fcpe=use_fcpe,
        max_rubato_lag_ms=max_rubato_lag_ms,
        features=features,
    )
    expression = audit_vocal_expressiveness(audio, sr=sr, score=score, features=features)
    vibrato = audit_vocal_vibrato(audio, sr=sr, score=score, features=features)
    cry_warmth = audit_cry_warmth(audio, sr, features=features)

    mix_pocket: dict[str, Any] | None = None
    if backing_wav is not None:
        backing_audio, b_sr = read_wav_mono(Path(backing_wav))
        if b_sr != sr:
            raise ValueError(
                f"Sample rate mismatch: vocal={sr} Hz vs backing={b_sr} Hz"
            )
        mix_pocket = audit_mix_vocal_pocket(audio, backing_audio, sr)

    breath_swoosh: dict[str, Any] | None = None
    if score is not None:
        breath_swoosh = audit_synthetic_breath_swooshes(audio, score, sr)

    auto_scat = score is not None and (
        float(score.get("swing_ratio", 1.0) or 1.0) >= 1.20
        or str(score.get("accompaniment_style", "")).lower() == "swung_jazz_blues"
    )
    scat_groove: dict[str, Any] | None = None
    if include_scat_groove or auto_scat:
        from .shape_profiler import profile_acapella_scat_shape

        scat_groove = profile_acapella_scat_shape(
            audio, sr=sr, use_fcpe=use_fcpe, features=features
        )

    glitch_health = round(float(glitch.clean_score_0_100), 1)
    vibrato_score = round(float(vibrato.vibrato_score_0_100), 1)
    expression_score = _compute_expression_score(expression)

    fail_count = int(glitch.counts.get("fail_events", 0))
    warn_count = int(glitch.counts.get("warn_events", 0))
    glitch_failed = glitch.verdict == "FAIL" or fail_count > 0

    raw_composite = (
        _WEIGHT_GLITCH * glitch_health
        + _WEIGHT_VIBRATO * vibrato_score
        + _WEIGHT_EXPRESSION * expression_score
    )
    if glitch_failed:
        composite = round(min(raw_composite, _FAIL_SCORE_CAP), 1)
    else:
        composite = round(float(np.clip(raw_composite, 0.0, 100.0)), 1)

    if glitch_failed or composite < 50.0:
        overall_verdict = "FAIL"
    elif (
        fail_count == 0
        and composite >= _STUDIO_READY_MIN_SCORE
        and vibrato.verdict == "CONTROLLED_BLOOM"
        and expression.verdict in ("EXPRESSIVE", "MODERATE")
    ):
        overall_verdict = "STUDIO_READY"
    else:
        overall_verdict = "NEEDS_POLISH"

    if breath_swoosh is not None and breath_swoosh.get("verdict") == "SYNTHETIC_SWOOSH_EXPOSED":
        composite = round(max(0.0, composite - 18.0), 1)
        if overall_verdict == "STUDIO_READY":
            overall_verdict = "NEEDS_POLISH"

    glitch_summary: dict[str, Any] = {
        "verdict": glitch.verdict,
        "health_score_0_100": glitch_health,
        "fail_count": fail_count,
        "warn_count": warn_count,
        "flags": list(glitch.flags),
        "cpps_median_db": glitch.cpps_median_db,
        "events": [
            {
                "kind": e.kind,
                "severity": e.severity,
                "time_sec": e.time_sec,
                "duration_ms": e.duration_ms,
                "magnitude": e.magnitude,
                "unit": e.unit,
                "detail": e.detail,
            }
            for e in glitch.events
        ],
    }

    expression_summary: dict[str, Any] = {
        "verdict": expression.verdict,
        "expression_score_0_100": expression_score,
        "phrase_rms_range_db": round(float(expression.phrase_rms_range_db), 3),
        "climax_lift_db": None if expression.climax_lift_db is None else round(float(expression.climax_lift_db), 3),
        "mean_swell_db": None if expression.mean_swell_db is None else round(float(expression.mean_swell_db), 3),
        "glare_to_warmth_db": round(float(expression.glare_to_warmth_db), 3),
        "cpps_median_db": None if expression.cpps_median_db is None else round(float(expression.cpps_median_db), 3),
        "max_adjacent_rms_step_db": round(float(getattr(expression, "max_adjacent_rms_step_db", 0.0)), 3),
        "notes": list(expression.notes),
    }

    vibrato_summary: dict[str, Any] = {
        "verdict": vibrato.verdict,
        "vibrato_score_0_100": vibrato_score,
        "hold_count": int(vibrato.hold_count),
        "median_rate_hz": None if vibrato.median_rate_hz is None else round(float(vibrato.median_rate_hz), 3),
        "median_extent_cents": round(float(vibrato.median_extent_cents), 3),
        "p90_extent_cents": round(float(vibrato.p90_extent_cents), 3),
        "delayed_onset_ratio": (
            None if vibrato.delayed_onset_ratio is None else round(float(vibrato.delayed_onset_ratio), 3)
        ),
        "excessive_wobble_count": int(vibrato.excessive_wobble_count),
        "dead_flat_count": int(vibrato.dead_flat_count),
        "notes": list(vibrato.notes),
    }

    action_items = _build_action_items(
        glitch,
        expression,
        vibrato,
        cry_warmth=cry_warmth,
        mix_pocket=mix_pocket,
        breath_swoosh=breath_swoosh,
        scat_groove=scat_groove,
    )

    return StudioVocalScorecard(
        wav_path=str(path),
        overall_verdict=overall_verdict,
        composite_score_0_100=composite,
        glitch_health_0_100=glitch_health,
        vibrato_score_0_100=vibrato_score,
        expression_score_0_100=expression_score,
        glitch=glitch_summary,
        expression=expression_summary,
        vibrato=vibrato_summary,
        action_items=action_items,
        cry_warmth=cry_warmth,
        mix_pocket=mix_pocket,
        breath_swoosh=breath_swoosh,
        scat_groove=scat_groove,
    )


def render_scorecard_markdown(report: StudioVocalScorecard) -> str:
    """Render a StudioVocalScorecard as a clean GitHub-ready Markdown summary."""
    g = report.glitch
    e = report.expression
    v = report.vibrato

    climax_s = f"{e['climax_lift_db']:+.2f} dB" if e.get("climax_lift_db") is not None else "n/a"
    swell_s = f"{e['mean_swell_db']:+.2f} dB" if e.get("mean_swell_db") is not None else "n/a"
    cpps_s = f"{e['cpps_median_db']:.2f} dB" if e.get("cpps_median_db") is not None else "n/a"
    rate_s = f"{v['median_rate_hz']:.2f} Hz" if v.get("median_rate_hz") is not None else "n/a"
    bloom_s = f"{v['delayed_onset_ratio']:.2f}x" if v.get("delayed_onset_ratio") is not None else "n/a"

    glitch_metrics = f"fail={g['fail_count']}, warn={g['warn_count']}"
    if g.get("flags"):
        glitch_metrics += f", flags={','.join(g['flags'])}"
    expr_metrics = (
        f"range={e['phrase_rms_range_db']:.2f} dB, climax={climax_s}, "
        f"swell={swell_s}, glare={e['glare_to_warmth_db']:+.2f} dB, cpps={cpps_s}"
    )
    vib_metrics = (
        f"rate={rate_s}, extent={v['median_extent_cents']:.1f}c "
        f"(p90 {v['p90_extent_cents']:.1f}c), bloom={bloom_s}, "
        f"wobble={v['excessive_wobble_count']}, flat={v['dead_flat_count']}"
    )

    lines = [
        f"### Studio Vocal Scorecard: `{report.wav_path}`",
        "",
        f"**Overall Verdict:** `{report.overall_verdict}`  |  **Composite Score:** `{report.composite_score_0_100:.1f} / 100`",
        "",
        "| Pillar | Verdict | Score | Key Metrics |",
        "| :--- | :--- | ---: | :--- |",
        f"| Glitch Forensics (5-Gate) | `{g['verdict']}` | {report.glitch_health_0_100:.1f} | {glitch_metrics} |",
        f"| Vibrato Mastery | `{v['verdict']}` | {report.vibrato_score_0_100:.1f} | {vib_metrics} |",
        f"| Clarity & Expressiveness | `{e['verdict']}` | {report.expression_score_0_100:.1f} | {expr_metrics} |",
    ]
    if report.cry_warmth is not None:
        cw = report.cry_warmth
        f0_s = f"{cw['f0_hz']:.1f} Hz" if cw.get("f0_hz") is not None else "n/a"
        cw_metrics = (
            f"H1-H2={cw['h1_minus_h2_db']:+.2f} dB (f0 {f0_s}), "
            f"tilt={cw['low_to_high_tilt_db']:+.2f} dB, "
            f"glare={cw['glare_2p5_3p5_ratio_db']:+.2f} dB"
        )
        lines.append(f"| Cry/Sob Warmth (PAT-027) | `{cw['verdict']}` | — | {cw_metrics} |")
    if report.mix_pocket is not None:
        mp = report.mix_pocket
        mp_metrics = (
            f"delta={mp['mid_pocket_delta_db']:+.2f} dB, "
            f"vocal_mid={mp['vocal_mid_db']:.2f} dBFS, "
            f"backing_mid={mp['backing_mid_db']:.2f} dBFS, "
            f"sub_55_130={mp['backing_sub_55_130_db']:.2f} dBFS"
        )
        lines.append(f"| Mix Vocal Pocket (PAT-030) | `{mp['verdict']}` | — | {mp_metrics} |")
    if report.breath_swoosh is not None:
        bs = report.breath_swoosh
        bs_metrics = (
            f"flagged={bs['flagged_gap_count']}/{bs['total_gaps_checked']}, "
            f"max_gap={bs['max_gap_rms_db']:.1f} dBFS, "
            f"threshold={bs['threshold_db']:.1f} dBFS"
        )
        lines.append(f"| Breath Swoosh (PAT-035) | `{bs['verdict']}` | — | {bs_metrics} |")
    if report.scat_groove is not None:
        sg = report.scat_groove
        sg_metrics = (
            f"bounce={sg['swing_bounce_ratio']:.3f}x, "
            f"pocket={sg['staccato_pocket_ratio']:.3f}, "
            f"crest={sg['percussive_crest_db']:.2f} dB, "
            f"voiced={sg['voiced_pitch_lock_ratio']:.3f}"
        )
        lines.append(f"| Scat/Swing Groove (PAT-038..041) | `{sg['verdict']}` | — | {sg_metrics} |")
    lines.extend(["", "#### Action Items"])
    if report.action_items:
        for item in report.action_items:
            lines.append(f"- {item}")
    else:
        lines.append("- None required — vocal meets studio-ready thresholds across all three engines.")
    return "\n".join(lines) + "\n"
