"""Tests for Sprint 19 SQLite FTS5 pattern_db and vocal-critic patterns CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vocal_critic import (
    CritiqueRecord,
    PatternDatabase,
    PatternRecord,
    default_patterns_seed_path,
)
from vocal_critic.cli import main as vc_main


def test_seed_loading_all_19_and_idempotency(tmp_path: Path) -> None:
    seed_path = default_patterns_seed_path()
    assert seed_path.exists()
    raw = json.loads(seed_path.read_text(encoding="utf-8"))
    assert raw["schema_version"] == "vocal-patterns/v1"
    assert len(raw["patterns"]) == 46

    db_file = tmp_path / "patterns.sqlite"
    with PatternDatabase(db_file) as db:
        first_count = db.load_seed()
        second_count = db.load_seed()
        assert first_count == 46
        assert second_count == 46

        rows = db.list_patterns()
        assert len(rows) == 46
        ids = {r.pattern_id for r in rows}
        assert ids == {f"PAT-{i:03d}" for i in range(1, 47)}
        assert "PAT-020" in ids
        assert "PAT-030" in ids
        assert "PAT-034" in ids
        assert "PAT-035" in ids
        assert "PAT-036" in ids
        assert "PAT-037" in ids
        by_id = {r.pattern_id: r for r in rows}
        assert by_id["PAT-034"].status == "FALSIFIED"
        assert by_id["PAT-035"].status == "PROVEN"
        assert by_id["PAT-036"].status == "PROVEN"
        assert by_id["PAT-039"].status == "FALSIFIED"
        for pid in ("PAT-038", "PAT-040", "PAT-041", "PAT-042", "PAT-043", "PAT-044", "PAT-045", "PAT-046"):
            assert by_id[pid].status == "PROVEN"
        assert isinstance(rows[0], PatternRecord)
        assert rows[0].to_dict()["pattern_id"] == "PAT-001"


def test_fts5_search_and_special_char_safety() -> None:
    with PatternDatabase(":memory:") as db:
        db.load_seed()

        vib = db.search("vibrato")
        vib_ids = {p.pattern_id for p in vib}
        assert "PAT-006" in vib_ids
        assert "PAT-007" in vib_ids

        hiss = db.search("4.6 kHz")
        assert any(p.pattern_id == "PAT-010" for p in hiss)

        bass = db.search("upright bass")
        assert any(p.pattern_id == "PAT-012" for p in bass)

        # Special FTS5 syntax chars must never raise OperationalError.
        for tricky in ('vibrato* OR "unclosed', "(((4.6-kHz)))", "a:b^c", "***", ""):
            res = db.search(tricky)
            assert isinstance(res, list)

        # Non-matching query returns empty list cleanly.
        assert db.search("zzzyyyxxx_nonexistent_token") == []
        # Limit <= 0 returns empty list cleanly.
        assert db.search("vibrato", limit=0) == []


def test_domain_status_filtering_and_upsert_validation() -> None:
    with PatternDatabase(":memory:") as db:
        db.load_seed()

        proven = db.list_patterns(status="PROVEN")
        falsified = db.list_patterns(status="FALSIFIED")
        candidates = db.list_patterns(status="CANDIDATE")
        assert len(proven) == 35
        assert len(falsified) == 7
        assert len(candidates) == 4

        breaths = db.list_patterns(domain="breaths")
        assert {p.pattern_id for p in breaths} == {"PAT-010", "PAT-011", "PAT-035", "PAT-041", "PAT-042"}

        orig_only = db.list_patterns(domain="vibrato", status="proven", original_song_only=True)
        assert {p.pattern_id for p in orig_only} == {"PAT-006", "PAT-007"}

        cand = PatternRecord(
            pattern_id="PAT-900",
            title="Candidate Experiment",
            domain="workflow",
            status="CANDIDATE",
            summary="Testing a new breath envelope.",
            actionable_rule="Evaluate in Wave 20.",
            tags=["wave-20", "experiment"],
            applies_to_original_songs=True,
        )
        db.upsert_pattern(cand)
        assert "PAT-900" in [p.pattern_id for p in db.list_patterns(status="CANDIDATE")]
        assert "PAT-900" in [p.pattern_id for p in db.search("wave-20")]

        with pytest.raises(ValueError, match="Invalid pattern status"):
            db.upsert_pattern(
                PatternRecord(
                    pattern_id="PAT-BAD",
                    title="Bad",
                    domain="melody",
                    status="UNKNOWN",
                    summary="Bad status",
                    actionable_rule="Nope",
                )
            )
        with pytest.raises(ValueError, match="Invalid pattern status"):
            db.list_patterns(status="BOGUS")


def test_record_critique_persistence_and_validation(tmp_path: Path) -> None:
    db_file = tmp_path / "critiques.sqlite"
    with PatternDatabase(db_file) as db:
        db.load_seed()
        crit = CritiqueRecord(
            critique_id="crit_001",
            song_id="orig_ballad_01",
            song_kind="original",
            reviewer="director",
            scores={"naturalness": 8.2, "expression": 8.5},
            summary="Warm duo felt cohesive; Verse 3 bloom landed cleanly.",
            timestamped_notes="0:42 Verse 1 intimate; 2:10 peak vibrato bloom.",
            linked_pattern_ids=["PAT-007", "PAT-012"],
        )
        db.record_critique(crit)
        assert crit.to_dict()["song_id"] == "orig_ballad_01"

        with pytest.raises(ValueError, match="Invalid song_kind"):
            db.record_critique(
                CritiqueRecord(
                    critique_id="bad1",
                    song_id="s1",
                    song_kind="invalid",
                    reviewer="director",
                    summary="x",
                )
            )
        with pytest.raises(ValueError, match="Invalid reviewer"):
            db.record_critique(
                CritiqueRecord(
                    critique_id="bad2",
                    song_id="s1",
                    song_kind="original",
                    reviewer="nobody",
                    summary="x",
                )
            )

    # Re-open from disk to confirm persistence.
    with PatternDatabase(db_file) as db2:
        all_c = db2.list_critiques()
        assert len(all_c) == 1
        by_song = db2.list_critiques(song_id="orig_ballad_01")
        assert len(by_song) == 1
        assert by_song[0].scores["naturalness"] == 8.2
        assert by_song[0].linked_pattern_ids == ["PAT-007", "PAT-012"]
        assert db2.list_critiques(song_id="missing") == []


def test_export_songwriting_brief_structure() -> None:
    with PatternDatabase(":memory:") as db:
        db.load_seed()
        db.upsert_pattern(
            PatternRecord(
                pattern_id="PAT-099",
                title="Wave 20 Trial",
                domain="expression",
                status="CANDIDATE",
                summary="Trial swell curve.",
                actionable_rule="Test gentle swell.",
                applies_to_original_songs=True,
            )
        )
        brief_full = db.export_songwriting_brief(genre="gospel ballad", include_falsified=True)
        assert "# Songwriting & Synthesis Brief (gospel ballad)" in brief_full
        assert "## PROVEN Levers (Apply)" in brief_full
        assert "## FALSIFIED Anti-Patterns (Avoid)" in brief_full
        assert "## CANDIDATE Experiments" in brief_full
        assert "PAT-001" in brief_full
        assert "PAT-010" in brief_full
        assert "PAT-099" in brief_full

        brief_no_false = db.export_songwriting_brief(genre="ballad", include_falsified=False)
        assert "## FALSIFIED Anti-Patterns" not in brief_no_false


def test_cli_patterns_end_to_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db_file = tmp_path / "cli_patterns.sqlite"
    brief_file = tmp_path / "brief.md"

    # list --json (in-memory default seed)
    assert vc_main(["patterns", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed) == 46

    # list plain text + filter
    assert vc_main(["patterns", "list", "--domain", "vibrato", "--status", "PROVEN"]) == 0
    plain_list = capsys.readouterr().out
    assert "PAT-006" in plain_list and "PAT-007" in plain_list

    # search --json & plain text
    assert vc_main(["patterns", "search", "vibrato", "--json"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert any(r["pattern_id"] == "PAT-007" for r in found)

    assert vc_main(["patterns", "search", "upright bass"]) == 0
    assert "PAT-012" in capsys.readouterr().out

    # brief stdout & --out file
    assert vc_main(["patterns", "brief", "--genre", "soul ballad"]) == 0
    assert "soul ballad" in capsys.readouterr().out

    assert vc_main(["patterns", "brief", "--genre", "ballad", "--out", str(brief_file)]) == 0
    assert brief_file.exists()
    assert "PROVEN Levers" in brief_file.read_text(encoding="utf-8")

    # record-critique --json & plain text
    assert vc_main([
        "patterns", "record-critique",
        "--db", str(db_file),
        "--song-id", "song_demo",
        "--song-kind", "original",
        "--reviewer", "director",
        "--summary", "Clean cadence taper.",
        "--patterns", "PAT-001,PAT-007",
        "--scores-json", '{"naturalness": 7.5}',
        "--json",
    ]) == 0
    rec = json.loads(capsys.readouterr().out)
    assert rec["song_id"] == "song_demo"
    assert rec["linked_pattern_ids"] == ["PAT-001", "PAT-007"]
    assert rec["scores"]["naturalness"] == 7.5

    assert vc_main([
        "patterns", "record-critique",
        "--db", str(db_file),
        "--song-id", "song_demo",
        "--song-kind", "original",
        "--reviewer", "ai_studio",
        "--summary", "Zero breath hiss.",
    ]) == 0
    assert "Recorded critique" in capsys.readouterr().out


def test_lazy_shape_patterns_exports_and_import_candidates_zero_numpy(tmp_path: Path) -> None:
    import subprocess
    import sys

    # Confirm importing vocal_critic and PatternDatabase does not load numpy.
    code = (
        "import sys, vocal_critic; "
        "assert 'numpy' not in sys.modules; "
        "db = vocal_critic.PatternDatabase(':memory:'); "
        "db.load_seed(); "
        "assert db.import_candidates([{'pattern_id': 'PAT-001', 'title': 'Override', 'domain': 'x', "
        "'status': 'CANDIDATE', 'summary': 's', 'actionable_rule': 'r'}]) == 0; "
        "assert 'numpy' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"stderr: {proc.stderr}"

    # Verify all 8 PEP 562 lazy exports resolve via vocal_critic.
    import vocal_critic

    for sym in (
        "extract_shape_patterns",
        "compute_cross_version_consensus",
        "synthesize_pattern_candidates",
        "render_comparison_report",
        "PhraseContourSummary",
        "RecordingContourSummary",
        "CrossVersionConsensus",
        "PatternCandidateBundle",
    ):
        assert sym in vocal_critic.__all__
        assert getattr(vocal_critic, sym) is not None

    with PatternDatabase(tmp_path / "cand.sqlite") as db:
        db.load_seed()
        bundle = {
            "schema_version": "vocal-patterns/v1",
            "patterns": [
                {
                    "pattern_id": "PAT-001",
                    "title": "Should Not Clobber Proven",
                    "domain": "melody",
                    "status": "CANDIDATE",
                    "summary": "Attempted downgrade.",
                    "actionable_rule": "Ignored.",
                },
                {
                    "pattern_id": "PAT-CAND-TEST-VIB",
                    "title": "Candidate Vibrato Arc",
                    "domain": "vibrato",
                    "status": "CANDIDATE",
                    "wave": "Wave 20",
                    "summary": "Extracted consensus vibrato arc.",
                    "evidence": "2 recordings agreed.",
                    "actionable_rule": "Bloom 1.4-1.8x.",
                    "tags": ["candidate", "vibrato"],
                },
            ],
        }
        assert db.import_candidates(bundle) == 1
        pat001 = [p for p in db.list_patterns() if p.pattern_id == "PAT-001"][0]
        assert pat001.status == "PROVEN"
        assert pat001.title != "Should Not Clobber Proven"
        cand = [p for p in db.list_patterns(status="CANDIDATE") if p.pattern_id == "PAT-CAND-TEST-VIB"][0]
        assert cand.status == "CANDIDATE"
        assert any(p.pattern_id == "PAT-CAND-TEST-VIB" for p in db.search("consensus vibrato"))

        # Explicit promote_status="PROVEN" promotes the candidate and allows updating.
        assert db.import_candidates([bundle["patterns"][1]], promote_status="PROVEN") == 1
        promoted = [p for p in db.list_patterns() if p.pattern_id == "PAT-CAND-TEST-VIB"][0]
        assert promoted.status == "PROVEN"

        with pytest.raises(ValueError, match="Invalid promote_status"):
            db.import_candidates([], promote_status="BOGUS")
        with pytest.raises(ValueError, match="must be a list"):
            db.import_candidates({"patterns": "not-a-list"})
        with pytest.raises(ValueError, match="vocal-patterns/v1 dict or a list"):
            db.import_candidates("bad-payload")  # type: ignore[arg-type]


def test_cli_extract_shape_and_import_candidates_end_to_end(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    contours = {
        "song_title": "Amazing Grace",
        "license_class": "public-domain",
        "wave": "Wave 20 Study",
        "min_agreement": 0.45,
        "recordings": [
            {
                "recording_id": "rec_a",
                "performer": "Singer A",
                "phrases": [
                    {
                        "phrase_index": 0,
                        "label": "P1",
                        "vibrato_extent_cents": 22.0,
                        "vibrato_rate_hz": 5.2,
                        "vibrato_bloom_ratio": 1.5,
                        "rms_swell_db": 4.2,
                        "rubato_stretch_ratio": 1.02,
                        "pitch_scoop_cents": 12.0,
                        "pitch_mae_cents": 9.0,
                        "breath_count": 1,
                        "breath_timings_norm": [0.1],
                    },
                    {
                        "phrase_index": 1,
                        "label": "P2",
                        "vibrato_extent_cents": 38.0,
                        "vibrato_rate_hz": 5.4,
                        "vibrato_bloom_ratio": 1.7,
                        "rms_swell_db": 6.5,
                        "rubato_stretch_ratio": 1.18,
                        "pitch_scoop_cents": 16.0,
                        "pitch_mae_cents": 10.5,
                        "breath_count": 1,
                        "breath_timings_norm": [0.15],
                    },
                ],
            },
            {
                "recording_id": "rec_b",
                "performer": "Singer B",
                "phrases": [
                    {
                        "phrase_index": 0,
                        "label": "P1",
                        "vibrato_extent_cents": 24.0,
                        "vibrato_rate_hz": 5.1,
                        "vibrato_bloom_ratio": 1.6,
                        "rms_swell_db": 4.5,
                        "rubato_stretch_ratio": 1.0,
                        "pitch_scoop_cents": 14.0,
                        "pitch_mae_cents": 8.5,
                        "breath_count": 1,
                        "breath_timings_norm": [0.12],
                    },
                    {
                        "phrase_index": 1,
                        "label": "P2",
                        "vibrato_extent_cents": 40.0,
                        "vibrato_rate_hz": 5.5,
                        "vibrato_bloom_ratio": 1.8,
                        "rms_swell_db": 6.8,
                        "rubato_stretch_ratio": 1.22,
                        "pitch_scoop_cents": 18.0,
                        "pitch_mae_cents": 11.0,
                        "breath_count": 1,
                        "breath_timings_norm": [0.18],
                    },
                ],
            },
        ],
    }
    in_json = tmp_path / "contours.json"
    in_list_json = tmp_path / "contours_list.json"
    out_json = tmp_path / "candidates.json"
    out_list_json = tmp_path / "candidates_list.json"
    report_md = tmp_path / "report.md"
    db_file = tmp_path / "shape_patterns.sqlite"

    in_json.write_text(json.dumps(contours), encoding="utf-8")
    in_list_json.write_text(json.dumps(contours["recordings"]), encoding="utf-8")

    # extract-shape with --report-md and --json
    assert vc_main([
        "patterns", "extract-shape",
        "--in-json", str(in_json),
        "--out-json", str(out_json),
        "--report-md", str(report_md),
        "--json",
    ]) == 0
    bundle = json.loads(capsys.readouterr().out)
    assert bundle["schema_version"] == "vocal-patterns/v1"
    assert len(bundle["patterns"]) == 4
    assert out_json.exists()
    assert report_md.exists()
    assert "Reference Shape Comparison Report" in report_md.read_text(encoding="utf-8")

    # extract-shape with raw list input and plain text output
    assert vc_main([
        "patterns", "extract-shape",
        "--in-json", str(in_list_json),
        "--out-json", str(out_list_json),
    ]) == 0
    assert "Extracted 4 candidates" in capsys.readouterr().out

    # import-candidates --json (as CANDIDATE)
    assert vc_main([
        "patterns", "import-candidates",
        "--db", str(db_file),
        "--in-json", str(out_json),
        "--json",
    ]) == 0
    imp_res = json.loads(capsys.readouterr().out)
    assert imp_res["imported"] == 4
    assert imp_res["promote_status"] is None

    # import-candidates --promote-proven (plain text output)
    assert vc_main([
        "patterns", "import-candidates",
        "--db", str(db_file),
        "--in-json", str(out_json),
        "--promote-proven",
    ]) == 0
    assert "Imported 4 pattern(s)" in capsys.readouterr().out
    with PatternDatabase(db_file) as db:
        assert len(db.list_patterns(status="PROVEN")) == 39
        assert len(db.list_patterns(status="CANDIDATE")) == 4


def test_promote_list_critiques_stats_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db_file = tmp_path / "lifecycle.sqlite"
    with PatternDatabase(db_file) as db:
        db.load_seed()
        db.upsert_pattern(
            PatternRecord(
                pattern_id="PAT-950",
                title="Open Voicing Bloom",
                domain="harmony",
                status="CANDIDATE",
                wave="Wave 20",
                summary="Open-voiced add9 chords reduce vocal masking.",
                evidence="Initial pilot",
                actionable_rule="Spread chord tones >= 3 semitones.",
                tags=["harmony", "open-voicing"],
                applies_to_original_songs=True,
            )
        )
        promoted = db.promote_pattern(
            "pat-950",
            "PROVEN",
            evidence_note="Verified on Porch Light Still On",
            actionable_rule="Use open add9 voicings with zero minor-2nd rubs.",
        )
        assert promoted.pattern_id == "PAT-950"
        assert promoted.status == "PROVEN"
        assert "Initial pilot | Verified on Porch Light Still On" == promoted.evidence
        assert promoted.actionable_rule == "Use open add9 voicings with zero minor-2nd rubs."
        assert any(p.pattern_id == "PAT-950" for p in db.search("Porch Light"))

        with pytest.raises(ValueError, match="Invalid pattern status"):
            db.promote_pattern("PAT-950", "MAYBE")
        with pytest.raises(KeyError, match="not found"):
            db.promote_pattern("PAT-NOPE", "PROVEN")

        db.record_critique(
            CritiqueRecord(
                critique_id="crit_a",
                song_id="orig_001",
                song_kind="original",
                reviewer="director",
                summary="Warm chorus lift",
                linked_pattern_ids=["PAT-950"],
                created_at="2026-12-18T10:00:00Z",
            )
        )
        db.record_critique(
            CritiqueRecord(
                critique_id="crit_b",
                song_id="orig_001",
                song_kind="original",
                reviewer="ai_studio",
                summary="Clean cadence sustain",
                linked_pattern_ids=["PAT-018"],
                created_at="2026-12-18T11:00:00Z",
            )
        )
        db.record_critique(
            CritiqueRecord(
                critique_id="crit_c",
                song_id="S01_amazing_grace",
                song_kind="standard",
                reviewer="director",
                summary="Tight diction",
                created_at="2026-12-18T12:00:00Z",
            )
        )

        by_song = db.list_critiques(song_id="orig_001")
        assert [c.critique_id for c in by_song] == ["crit_b", "crit_a"]
        by_rev = db.list_critiques(reviewer="director", limit=1)
        assert [c.critique_id for c in by_rev] == ["crit_c"]
        by_kind = db.list_critiques(song_kind="standard")
        assert [c.critique_id for c in by_kind] == ["crit_c"]
        with pytest.raises(ValueError, match="Invalid song_kind"):
            db.list_critiques(song_kind="podcast")
        with pytest.raises(ValueError, match="Invalid reviewer"):
            db.list_critiques(reviewer="robot")

        st = db.stats()
        assert st["total_patterns"] == 47
        assert st["by_status"] == {"PROVEN": 36, "FALSIFIED": 7, "CANDIDATE": 4}
        assert st["total_critiques"] == 3
        assert st["unique_songs_audited"] == 2
        assert st["by_reviewer"] == {"ai_studio": 1, "director": 2}

    # CLI promote (JSON + text + unknown ID exit 2)
    assert vc_main([
        "patterns", "promote", "PAT-950",
        "--status", "CANDIDATE",
        "--evidence", "Re-checking",
        "--db", str(db_file),
        "--json",
    ]) == 0
    p_json = json.loads(capsys.readouterr().out)
    assert p_json["status"] == "CANDIDATE"
    assert "Re-checking" in p_json["evidence"]

    assert vc_main([
        "patterns", "promote", "PAT-950",
        "--status", "PROVEN",
        "--db", str(db_file),
    ]) == 0
    assert "PAT-950 -> PROVEN" in capsys.readouterr().out

    assert vc_main([
        "patterns", "promote", "PAT-MISSING",
        "--status", "PROVEN",
        "--db", str(db_file),
    ]) == 2
    assert "not found" in capsys.readouterr().err

    # CLI critiques (JSON + text)
    assert vc_main([
        "patterns", "critiques",
        "--song-id", "orig_001",
        "--reviewer", "ai_studio",
        "--db", str(db_file),
        "--json",
    ]) == 0
    c_json = json.loads(capsys.readouterr().out)
    assert [c["critique_id"] for c in c_json] == ["crit_b"]

    assert vc_main(["patterns", "critiques", "--db", str(db_file)]) == 0
    assert "crit_c" in capsys.readouterr().out

    # CLI stats (JSON + text)
    assert vc_main(["patterns", "stats", "--db", str(db_file), "--json"]) == 0
    s_json = json.loads(capsys.readouterr().out)
    assert s_json["total_patterns"] == 47
    assert s_json["total_critiques"] == 3

    assert vc_main(["patterns", "stats"]) == 0
    assert "Patterns: 46" in capsys.readouterr().out


def test_packaged_patterns_seed_matches_repo_catalog_and_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import importlib.resources

    repo_root = Path(__file__).resolve().parents[1]
    repo_catalog = repo_root / "catalog" / "patterns.json"
    packaged_catalog = repo_root / "src" / "vocal_critic" / "data" / "patterns.json"
    assert packaged_catalog.exists()
    assert json.loads(packaged_catalog.read_text(encoding="utf-8")) == json.loads(
        repo_catalog.read_text(encoding="utf-8")
    )

    # Default resolves to the packaged data file via importlib.resources.
    assert default_patterns_seed_path() == packaged_catalog

    # Custom importlib.resources location (simulating non-editable wheel install).
    wheel_pkg = tmp_path / "site_packages_vocal_critic"
    wheel_data = wheel_pkg / "data" / "patterns.json"
    wheel_data.parent.mkdir(parents=True)
    wheel_data.write_text(repo_catalog.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(importlib.resources, "files", lambda _pkg: wheel_pkg)
    assert default_patterns_seed_path() == wheel_data

    # Missing packaged resource falls back to repository catalog/patterns.json.
    empty_pkg = tmp_path / "empty_pkg"
    empty_pkg.mkdir()
    monkeypatch.setattr(importlib.resources, "files", lambda _pkg: empty_pkg)
    assert default_patterns_seed_path() == repo_catalog


@pytest.mark.parametrize(
    "argv_prefix",
    [
        ["patterns", "list"],
        ["patterns", "search", "vibrato"],
        ["patterns", "brief"],
        ["patterns", "critiques"],
        ["patterns", "stats"],
    ],
)
def test_cli_patterns_readonly_missing_db_exits_2_without_creating_files(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    argv_prefix: list[str],
) -> None:
    missing_dir = tmp_path / "nonexistent_parent"
    missing_db = missing_dir / "missing.sqlite"

    rc = vc_main([*argv_prefix, "--db", str(missing_db)])
    captured = capsys.readouterr()
    assert rc == 2
    assert "not found" in captured.err.lower()
    assert not missing_db.exists()
    assert not missing_dir.exists()
