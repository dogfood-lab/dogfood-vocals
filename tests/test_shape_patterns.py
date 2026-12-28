"""Deterministic unit tests for ``vocal_critic.shape_patterns``."""

from __future__ import annotations

import json
import pytest

from vocal_critic.shape_patterns import (
    CANDIDATE_STATUS,
    SCHEMA_VERSION,
    PhraseContourSummary,
    RecordingContourSummary,
    compute_cross_version_consensus,
    extract_shape_patterns,
    render_comparison_report,
    robust_stats,
    synthesize_pattern_candidates,
)


def _sample_recordings() -> list[RecordingContourSummary]:
    """Return 4 deterministic reference recordings with progressive ballad arcs."""
    return [
        RecordingContourSummary(
            recording_id="rec-a",
            performer="Singer A",
            license_tag="public-domain",
            source_ref="pd://archive/rec-a",
            phrases=(
                PhraseContourSummary(
                    phrase_index=0,
                    label="Verse 1",
                    vibrato_extent_cents=22.0,
                    vibrato_rate_hz=5.2,
                    vibrato_bloom_ratio=1.3,
                    rms_swell_db=3.0,
                    rubato_stretch_ratio=1.02,
                    pitch_scoop_cents=18.0,
                    pitch_mae_cents=11.0,
                    breath_count=1,
                    breath_timings_norm=(0.05,),
                ),
                PhraseContourSummary(
                    phrase_index=1,
                    label="Climax",
                    vibrato_extent_cents=44.0,
                    vibrato_rate_hz=5.6,
                    vibrato_bloom_ratio=2.0,
                    rms_swell_db=7.5,
                    rubato_stretch_ratio=1.08,
                    pitch_scoop_cents=24.0,
                    pitch_mae_cents=14.0,
                    breath_count=1,
                    breath_timings_norm=(0.04,),
                ),
                PhraseContourSummary(
                    phrase_index=2,
                    label="Cadence",
                    vibrato_extent_cents=28.0,
                    vibrato_rate_hz=5.3,
                    vibrato_bloom_ratio=1.5,
                    rms_swell_db=4.2,
                    rubato_stretch_ratio=1.22,
                    pitch_scoop_cents=12.0,
                    pitch_mae_cents=9.0,
                    breath_count=1,
                    breath_timings_norm=(0.08,),
                ),
            ),
        ),
        RecordingContourSummary(
            recording_id="rec-b",
            performer="Singer B",
            license_tag="public-domain",
            source_ref="pd://archive/rec-b",
            phrases=(
                PhraseContourSummary(
                    phrase_index=0,
                    label="Verse 1",
                    vibrato_extent_cents=24.0,
                    vibrato_rate_hz=5.4,
                    vibrato_bloom_ratio=1.4,
                    rms_swell_db=3.5,
                    rubato_stretch_ratio=1.00,
                    pitch_scoop_cents=20.0,
                    pitch_mae_cents=10.5,
                    breath_count=1,
                    breath_timings_norm=(0.06,),
                ),
                PhraseContourSummary(
                    phrase_index=1,
                    label="Climax",
                    vibrato_extent_cents=46.0,
                    vibrato_rate_hz=5.7,
                    vibrato_bloom_ratio=2.1,
                    rms_swell_db=8.0,
                    rubato_stretch_ratio=1.10,
                    pitch_scoop_cents=22.0,
                    pitch_mae_cents=13.5,
                    breath_count=2,
                    breath_timings_norm=(0.03, 0.52),
                ),
                PhraseContourSummary(
                    phrase_index=2,
                    label="Cadence",
                    vibrato_extent_cents=26.0,
                    vibrato_rate_hz=5.4,
                    vibrato_bloom_ratio=1.45,
                    rms_swell_db=4.0,
                    rubato_stretch_ratio=1.25,
                    pitch_scoop_cents=14.0,
                    pitch_mae_cents=9.5,
                    breath_count=1,
                    breath_timings_norm=(0.07,),
                ),
            ),
        ),
        RecordingContourSummary(
            recording_id="rec-c",
            performer="Singer C",
            license_tag="cc-by-4.0",
            source_ref="cc://archive/rec-c",
            phrases=(
                PhraseContourSummary(
                    phrase_index=0,
                    label="Verse 1",
                    vibrato_extent_cents=25.0,
                    vibrato_rate_hz=5.3,
                    vibrato_bloom_ratio=1.35,
                    rms_swell_db=3.2,
                    rubato_stretch_ratio=1.01,
                    pitch_scoop_cents=19.0,
                    pitch_mae_cents=11.5,
                    breath_count=1,
                    breath_timings_norm=(0.05,),
                ),
                PhraseContourSummary(
                    phrase_index=1,
                    label="Climax",
                    vibrato_extent_cents=45.0,
                    vibrato_rate_hz=5.5,
                    vibrato_bloom_ratio=1.95,
                    rms_swell_db=7.8,
                    rubato_stretch_ratio=1.09,
                    pitch_scoop_cents=25.0,
                    pitch_mae_cents=14.2,
                    breath_count=1,
                    breath_timings_norm=(0.05,),
                ),
                PhraseContourSummary(
                    phrase_index=2,
                    label="Cadence",
                    vibrato_extent_cents=27.0,
                    vibrato_rate_hz=5.2,
                    vibrato_bloom_ratio=1.55,
                    rms_swell_db=4.4,
                    rubato_stretch_ratio=1.24,
                    pitch_scoop_cents=13.0,
                    pitch_mae_cents=8.8,
                    breath_count=1,
                    breath_timings_norm=(0.06,),
                ),
            ),
        ),
        RecordingContourSummary(
            recording_id="rec-d",
            performer="Singer D",
            license_tag="cc-by-4.0",
            source_ref="cc://archive/rec-d",
            phrases=(
                PhraseContourSummary(
                    phrase_index=0,
                    label="Verse 1",
                    vibrato_extent_cents=23.0,
                    vibrato_rate_hz=5.5,
                    vibrato_bloom_ratio=1.45,
                    rms_swell_db=3.4,
                    rubato_stretch_ratio=1.03,
                    pitch_scoop_cents=21.0,
                    pitch_mae_cents=12.0,
                    breath_count=1,
                    breath_timings_norm=(0.04,),
                ),
                PhraseContourSummary(
                    phrase_index=1,
                    label="Climax",
                    vibrato_extent_cents=47.0,
                    vibrato_rate_hz=5.8,
                    vibrato_bloom_ratio=2.05,
                    rms_swell_db=8.2,
                    rubato_stretch_ratio=1.11,
                    pitch_scoop_cents=26.0,
                    pitch_mae_cents=15.0,
                    breath_count=1,
                    breath_timings_norm=(0.06,),
                ),
                PhraseContourSummary(
                    phrase_index=2,
                    label="Cadence",
                    vibrato_extent_cents=29.0,
                    vibrato_rate_hz=5.4,
                    vibrato_bloom_ratio=1.6,
                    rms_swell_db=4.1,
                    rubato_stretch_ratio=1.20,
                    pitch_scoop_cents=11.0,
                    pitch_mae_cents=9.2,
                    breath_count=1,
                    breath_timings_norm=(0.09,),
                ),
            ),
        ),
    ]


def test_robust_stats_math_and_agreement() -> None:
    identical = robust_stats([10.0, 10.0, 10.0], scale=5.0)
    assert identical.p25 == pytest.approx(10.0)
    assert identical.median == pytest.approx(10.0)
    assert identical.p75 == pytest.approx(10.0)
    assert identical.iqr == pytest.approx(0.0)
    assert identical.agreement_score == pytest.approx(1.0)
    assert identical.n_recordings == 3

    spread = robust_stats([20.0, 22.0, 24.0, 26.0], scale=3.0)
    assert spread.p25 == pytest.approx(21.5)
    assert spread.median == pytest.approx(23.0)
    assert spread.p75 == pytest.approx(24.5)
    assert spread.iqr == pytest.approx(3.0)
    assert spread.agreement_score == pytest.approx(0.5)
    assert spread.to_dict()["agreement_score"] == 0.5


def test_robust_stats_validation_errors() -> None:
    with pytest.raises(ValueError, match="empty"):
        robust_stats([], scale=1.0)
    with pytest.raises(ValueError, match="scale must be > 0"):
        robust_stats([1.0, 2.0], scale=0.0)


def test_requires_at_least_two_recordings() -> None:
    recs = _sample_recordings()
    with pytest.raises(ValueError, match="At least 2 recordings"):
        compute_cross_version_consensus("Shenandoah", [])
    with pytest.raises(ValueError, match="At least 2 recordings"):
        compute_cross_version_consensus("Shenandoah", recs[:1])
    with pytest.raises(ValueError, match="At least 2 recordings"):
        extract_shape_patterns("Shenandoah", recs[:1])


def test_outlier_resilience_in_consensus() -> None:
    clean = _sample_recordings()
    baseline = compute_cross_version_consensus("Danny Boy", clean)

    outlier = RecordingContourSummary(
        recording_id="rec-outlier",
        performer="Wild Outlier",
        phrases=(
            PhraseContourSummary(
                phrase_index=0,
                label="Verse 1",
                vibrato_extent_cents=180.0,
                vibrato_bloom_ratio=9.0,
                rms_swell_db=30.0,
                rubato_stretch_ratio=3.5,
                breath_count=10,
                breath_timings_norm=(0.95,),
            ),
            PhraseContourSummary(
                phrase_index=1,
                label="Climax",
                vibrato_extent_cents=200.0,
                vibrato_bloom_ratio=10.0,
                rms_swell_db=32.0,
                rubato_stretch_ratio=3.2,
                breath_count=12,
                breath_timings_norm=(0.90,),
            ),
            PhraseContourSummary(
                phrase_index=2,
                label="Cadence",
                vibrato_extent_cents=170.0,
                vibrato_bloom_ratio=8.5,
                rms_swell_db=28.0,
                rubato_stretch_ratio=4.0,
                breath_count=9,
                breath_timings_norm=(0.92,),
            ),
        ),
    )
    with_outlier = compute_cross_version_consensus("Danny Boy", [*clean, outlier])

    # Median stays tightly anchored to the 4 consistent recordings despite extreme outlier.
    assert abs(
        with_outlier.vibrato_extent_arc[1].stats.median
        - baseline.vibrato_extent_arc[1].stats.median
    ) <= 2.0
    assert abs(
        with_outlier.peak_swell_db_summary.median - baseline.peak_swell_db_summary.median
    ) <= 0.5
    assert abs(
        with_outlier.cadence_rubato_summary.median - baseline.cadence_rubato_summary.median
    ) <= 0.05


def test_candidate_schema_and_determinism() -> None:
    recs = _sample_recordings()
    bundle1 = extract_shape_patterns("Shenandoah", recs, license_class="public-domain")
    bundle2 = extract_shape_patterns("Shenandoah", list(reversed(recs)), license_class="public-domain")

    payload = bundle1.to_dict()
    assert payload["schema_version"] == SCHEMA_VERSION
    assert payload["song_title"] == "Shenandoah"
    assert len(payload["patterns"]) == 4

    # Serializable to JSON cleanly.
    encoded = json.dumps(payload)
    assert "PAT-CAND-" in encoded

    # Deterministic IDs regardless of recording list ordering.
    ids1 = {p["pattern_id"] for p in bundle1.patterns}
    ids2 = {p["pattern_id"] for p in bundle2.patterns}
    assert ids1 == ids2

    required_pattern_keys = {
        "pattern_id",
        "title",
        "domain",
        "status",
        "wave",
        "summary",
        "evidence",
        "actionable_rule",
        "tags",
        "applies_to_original_songs",
    }
    for rec in payload["patterns"]:
        assert required_pattern_keys.issubset(rec.keys())
        assert rec["status"] == CANDIDATE_STATUS
        assert rec["applies_to_original_songs"] is True
        assert isinstance(rec["tags"], list) and rec["tags"]
        assert "provenance" in rec and rec["provenance"]["song_title"] == "Shenandoah"
        assert rec["provenance"]["n_recordings"] == 4
        assert "thresholds" in rec and isinstance(rec["thresholds"], dict)
        assert rec["meets_agreement_threshold"] is True

    # Ensure consensus round-trips through to_dict().
    assert bundle1.consensus is not None
    c_dict = bundle1.consensus.to_dict()
    assert c_dict["n_phrases"] == 3
    assert len(c_dict["vibrato_extent_arc"]) == 3


def test_markdown_comparison_report_export() -> None:
    recs = _sample_recordings()
    consensus = compute_cross_version_consensus("Shenandoah", recs)
    candidates = synthesize_pattern_candidates(consensus)

    report = render_comparison_report(consensus, candidates)
    assert "# Reference Shape Comparison Report — Shenandoah" in report
    assert "## Cross-Version Summary Metrics" in report
    assert "## Per-Phrase Consensus Arc" in report
    assert "## Synthesized Candidate Patterns (`vocal-patterns/v1`)" in report
    assert "`CANDIDATE`" in report
    assert candidates[0]["pattern_id"] in report
    assert "Verse 1" in report
    assert "Climax" in report
    assert "Cadence" in report

    # Without candidates table.
    report_no_cands = render_comparison_report(consensus)
    assert "## Synthesized Candidate Patterns" not in report_no_cands


def test_from_dict_zero_breaths_and_validation_edges() -> None:
    raw = {
        "recording_id": "rec-z1",
        "performer": "Zero Breath A",
        "phrases": [
            {"phrase_index": 0, "label": "Only Phrase", "vibrato_extent_cents": 30.0},
            {"phrase_index": 1, "vibrato_extent_cents": 35.0},
        ],
    }
    rec1 = RecordingContourSummary.from_dict(raw)
    rec2 = RecordingContourSummary.from_dict(
        {
            "recording_id": "rec-z2",
            "performer": "Zero Breath B",
            "phrases": [
                {"phrase_index": 0, "vibrato_extent_cents": 32.0},
                {"phrase_index": 2, "vibrato_extent_cents": 40.0},
            ],
        }
    )
    consensus = compute_cross_version_consensus("Minimal", [rec1, rec2])
    assert consensus.n_phrases == 1
    assert consensus.breath_timing_summary.n_recordings == 0
    assert consensus.breath_timing_summary.agreement_score == 0.0

    # Validation error paths.
    with pytest.raises(ValueError, match="phrase_index"):
        PhraseContourSummary(phrase_index=-1)
    with pytest.raises(ValueError, match="breath_count"):
        PhraseContourSummary(phrase_index=0, breath_count=-2)
    with pytest.raises(ValueError, match="breath_timings_norm"):
        PhraseContourSummary(phrase_index=0, breath_timings_norm=(1.5,))
    with pytest.raises(ValueError, match="recording_id"):
        RecordingContourSummary(
            recording_id=" ",
            performer="X",
            phrases=(PhraseContourSummary(phrase_index=0),),
        )
    with pytest.raises(ValueError, match="performer"):
        RecordingContourSummary(
            recording_id="id",
            performer=" ",
            phrases=(PhraseContourSummary(phrase_index=0),),
        )
    with pytest.raises(ValueError, match="at least one phrase"):
        RecordingContourSummary(recording_id="id", performer="X", phrases=())
    with pytest.raises(ValueError, match="song_title"):
        compute_cross_version_consensus("  ", [rec1, rec2])
    with pytest.raises(ValueError, match="no common phrase_index"):
        compute_cross_version_consensus(
            "Disjoint",
            [
                RecordingContourSummary(
                    recording_id="a",
                    performer="A",
                    phrases=(PhraseContourSummary(phrase_index=0),),
                ),
                RecordingContourSummary(
                    recording_id="b",
                    performer="B",
                    phrases=(PhraseContourSummary(phrase_index=9),),
                ),
            ],
        )


def test_render_interactive_atlas_html_escapes_script_json_and_verdict() -> None:
    from html.parser import HTMLParser

    from vocal_critic.shape_atlas_viz import (
        render_interactive_atlas_html,
        render_shape_atlas_svg,
    )
    from vocal_critic.shape_profiler import VocalShapeProfile

    class _TelemetryParser(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=False)
            self.in_telemetry_script = False
            self.telemetry_chunks: list[str] = []
            self.comments_outside_script: list[str] = []
            self.in_any_script = False
            self.injected_tags: list[str] = []

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            attr_map = dict(attrs)
            if tag == "script":
                self.in_any_script = True
                if attr_map.get("id") == "vocal-shape-telemetry":
                    self.in_telemetry_script = True
            elif tag == "img":
                self.injected_tags.append(tag)

        def handle_endtag(self, tag: str) -> None:
            if tag == "script":
                self.in_any_script = False
                self.in_telemetry_script = False

        def handle_data(self, data: str) -> None:
            if self.in_telemetry_script:
                self.telemetry_chunks.append(data)

        def handle_comment(self, data: str) -> None:
            if not self.in_any_script:
                self.comments_outside_script.append(data)

    payload = "</script><!-- INERT_XSS_MARKER -->"
    mixed_case_payload = "</SCRIPT><img src=x onerror=alert(1)>&\u2028\u2029"
    profile = VocalShapeProfile(
        recording_id=f"rec-inert-{payload}",
        title=payload,
        license=mixed_case_payload,
        gate_a_verdict="<b>PASS</b>",
        summary_metrics={"phrase3_swell_db": 0.0},
    )
    html_out = render_interactive_atlas_html([profile], render_shape_atlas_svg([profile]))

    parser = _TelemetryParser()
    parser.feed(html_out)

    assert parser.comments_outside_script == []
    assert parser.injected_tags == []

    telemetry_text = "".join(parser.telemetry_chunks)
    assert telemetry_text
    assert "<" not in telemetry_text
    assert ">" not in telemetry_text
    assert "&" not in telemetry_text
    assert "\u2028" not in telemetry_text
    assert "\u2029" not in telemetry_text

    decoded = json.loads(telemetry_text)
    assert len(decoded) == 1
    assert decoded[0]["title"] == payload
    assert decoded[0]["recording_id"] == f"rec-inert-{payload}"
    assert decoded[0]["license"] == mixed_case_payload
    assert decoded[0]["gate_a_verdict"] == "<b>PASS</b>"

    # gate_a_verdict is also HTML-escaped in the card and SVG text
    assert "<b>&lt;b&gt;PASS&lt;/b&gt;</b>" in html_out

