"""Unit tests for vocal_critic.shape_atlas_viz (SVG and interactive HTML atlas rendering)."""

from __future__ import annotations

import json
import re

import pytest

from vocal_critic.shape_atlas_viz import (
    _clamp,
    _json_for_html_script,
    _polyline,
    render_interactive_atlas_html,
    render_shape_atlas_svg,
)
from vocal_critic.shape_profiler import BreathEvent, VocalShapeProfile


def _make_profile(
    *,
    recording_id: str = "rec_1",
    title: str = "Human Studio Ref",
    tier: str = "tier1_full_physics",
    gate_a_verdict: str = "PASS",
    score: float = 88.4,
    flags: list[str] | None = None,
    with_breaths: bool = False,
    with_bloom: bool = True,
) -> VocalShapeProfile:
    phi_grid = [0.0, 12.0, 24.0, 36.0, 48.0]
    grid_curves = {
        "delta_f0_cents": [-15.0, 0.0, 8.0, -4.0, 2.0],
        "vib_extent_cents": [5.0, 24.0, 32.0, 28.0, 14.0],
        "rms_vowel_rel_db": [-14.0, -8.0, -2.0, -6.0, -10.0],
        "alpha_tilt_db": [-18.0, -14.0, -9.0, -12.0, -16.0],
        "rubato_ratio": [0.95, 1.10, 1.35, 1.18, 1.02],
    }
    phase_portraits = {
        "rms_vs_alpha_scatter": [(-20.0, -22.0), (-10.0, -12.0), (-3.0, -5.0)],
        "vibrato_bloom_arch_pct": [float(i * 2.5) for i in range(21)] if with_bloom else [10.0, 20.0],
    }
    breaths = (
        [
            BreathEvent(
                before_phrase_idx=2,
                start_sec=6.0,
                end_sec=6.25,
                duration_ms=250.0,
                level_rel_vowel_db=-24.0,
                closure_gap_ms=70.0,
                centroid_hz=3200.0,
            ),
            BreathEvent(
                before_phrase_idx=3,
                start_sec=12.0,
                end_sec=12.30,
                duration_ms=300.0,
                level_rel_vowel_db=-25.0,
                closure_gap_ms=65.0,
                centroid_hz=3100.0,
            ),
        ]
        if with_breaths
        else []
    )
    return VocalShapeProfile(
        recording_id=recording_id,
        title=title,
        tier=tier,
        license="CC BY 4.0",
        median_beat_sec=0.65,
        gate_a_verdict=gate_a_verdict,
        gate_b_verdict=gate_a_verdict,
        overall_human_score_0_100=score,
        flags=flags or [],
        summary_metrics={
            "rms_alpha_corr": 0.72,
            "mean_vib_extent_holds_c": 26.5,
            "cadence_rubato_stretch": 1.34,
            "intra_note_pitch_std_c": 11.4,
            "phrase3_swell_db": 3.8,
            "breath_count": len(breaths),
        },
        phi_grid=phi_grid,
        grid_curves=grid_curves,
        phase_portraits=phase_portraits,
        breaths=breaths,
    )


def test_clamp_bounds() -> None:
    assert _clamp(-5.0, 0.0, 10.0) == 0.0
    assert _clamp(4.2, 0.0, 10.0) == 4.2
    assert _clamp(25.0, 0.0, 10.0) == 10.0


def test_json_for_html_script_escapes_script_hazards() -> None:
    payload = {"note": "</script>&<img src=x>\u2028\u2029"}
    encoded = _json_for_html_script(payload)
    assert "<" not in encoded
    assert ">" not in encoded
    assert "&" not in encoded
    assert "\u2028" not in encoded
    assert "\u2029" not in encoded
    assert json.loads(encoded) == payload


def test_polyline_handles_empty_mismatch_and_clamping() -> None:
    assert _polyline([], [], 0.0, 100.0, 0.0, 50.0, 0.0, 10.0) == ""
    assert _polyline([0.0, 1.0], [1.0], 0.0, 100.0, 0.0, 50.0, 0.0, 10.0) == ""

    # Clamps y below vmin and above vmax; maps x linearly from x0 to x1
    pts = _polyline([0.0, 5.0, 10.0], [-10.0, 5.0, 99.0], 10.0, 110.0, 20.0, 120.0, 0.0, 10.0)
    assert pts == "10.0,120.0 60.0,70.0 110.0,20.0"

    # Degenerate constant x / v spans do not divide by zero
    flat_pts = _polyline([2.0, 2.0], [5.0, 5.0], 0.0, 100.0, 0.0, 50.0, 5.0, 5.0)
    assert flat_pts == "0.0,50.0 0.0,50.0"


def test_render_shape_atlas_svg_covers_tier1_tier2_and_synthetic_profiles() -> None:
    p_t1 = _make_profile(
        recording_id="t1",
        title="Tier-1 Human <Studio>",
        tier="tier1_full_physics",
        gate_a_verdict="PASS",
        score=91.0,
        with_breaths=True,
    )
    p_t2 = _make_profile(
        recording_id="t2",
        title="Tier-2 Archival Field",
        tier="tier2_pitch_rubato",
        gate_a_verdict="WARN",
        score=76.0,
        flags=["BANDLIMITED_SOURCE"],
    )
    p_syn = _make_profile(
        recording_id="syn",
        title="Synthetic SVS Baseline",
        tier="synthetic_render",
        gate_a_verdict="FAIL",
        score=42.0,
        flags=["FLAT_RMS_TILT", "TOP_HAT_VIBRATO", "THIRD_FLAG_TRUNCATED"],
        with_bloom=False,
    )
    # Also include 4 extra profiles to exercise the [:6] display cap cleanly
    extras = [_make_profile(recording_id=f"ex_{i}", title=f"Extra {i}") for i in range(4)]

    svg = render_shape_atlas_svg([p_t1, p_t2, p_syn, *extras], title="Atlas <Test> & Review")

    assert svg.startswith("<svg ")
    assert svg.strip().endswith("</svg>")
    assert "Atlas &lt;Test&gt; &amp; Review" in svg
    assert "Tier-1 Human &lt;Studio&gt;" in svg
    # Synthetic profiles get dashed strokes
    assert 'stroke-dasharray="6,4"' in svg
    # Tier-2 scorecard reports N/A(T2) for RMS-vs-alpha correlation and omits Tier-2 scatter circles
    assert "N/A(T2)" in svg
    # Gate A colors: PASS (#22c55e), WARN (#f59e0b), FAIL (#ef4444)
    assert 'fill="#22c55e"' in svg
    assert 'fill="#f59e0b"' in svg
    assert 'fill="#ef4444"' in svg
    # Flags rendered (capped to first 2)
    assert "FLAT_RMS_TILT, TOP_HAT_VIBRATO" in svg
    assert "THIRD_FLAG_TRUNCATED" not in svg
    # Breath boxes rendered on Track 4 for Tier-1 profile with breaths
    assert 'fill-opacity="0.32"' in svg
    # Only first 6 profiles appear in the legend / scorecard
    assert "Extra 2" in svg
    assert "Extra 3" not in svg
    # Tier-2 profile is excluded from Portrait A scatter (color PALETTE[1] = #059669 has no scatter circles)
    assert '<circle cx=' in svg
    assert 'r="3.1" fill="#059669"' not in svg


def test_render_interactive_atlas_html_embeds_audio_svg_and_safe_json() -> None:
    p_t1 = _make_profile(
        recording_id="hum_01",
        title="Human </script> Singer",
        tier="tier1_full_physics",
        with_breaths=True,
    )
    p_syn = _make_profile(
        recording_id="svs_01",
        title="SVS Render",
        tier="synthetic_render",
        gate_a_verdict="FAIL",
        score=49.5,
    )
    svg = render_shape_atlas_svg([p_t1, p_syn])

    doc = render_interactive_atlas_html(
        [p_t1, p_syn],
        svg,
        audio_rel_paths={"hum_01": "media/hum_01.wav"},
    )

    assert "<!doctype html>" in doc
    assert "Human &lt;/script&gt; Singer" in doc
    assert '<audio controls preload="none" src="media/hum_01.wav"' in doc
    # Only hum_01 has an audio path; svs_01 should not render an audio tag
    assert doc.count("<audio ") == 1
    assert '<div class="svg-wrap"><svg ' in doc

    m = re.search(
        r'<script id="vocal-shape-telemetry" type="application/json">(.*?)</script>',
        doc,
        flags=re.DOTALL,
    )
    assert m is not None
    parsed = json.loads(m.group(1))
    assert len(parsed) == 2
    assert parsed[0]["recording_id"] == "hum_01"
    assert parsed[1]["recording_id"] == "svs_01"

    # Without audio_rel_paths, zero <audio> tags are emitted
    doc_no_audio = render_interactive_atlas_html([p_syn], svg)
    assert "<audio " not in doc_no_audio
