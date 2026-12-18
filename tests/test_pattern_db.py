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
    assert len(raw["patterns"]) == 19

    db_file = tmp_path / "patterns.sqlite"
    with PatternDatabase(db_file) as db:
        first_count = db.load_seed()
        second_count = db.load_seed()
        assert first_count == 19
        assert second_count == 19

        rows = db.list_patterns()
        assert len(rows) == 19
        ids = {r.pattern_id for r in rows}
        assert ids == {f"PAT-{i:03d}" for i in range(1, 20)}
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
        assert len(proven) == 14
        assert len(falsified) == 5

        breaths = db.list_patterns(domain="breaths")
        assert {p.pattern_id for p in breaths} == {"PAT-010", "PAT-011"}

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
        assert [p.pattern_id for p in db.list_patterns(status="CANDIDATE")] == ["PAT-900"]
        assert db.search("wave-20")[0].pattern_id == "PAT-900"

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
    assert len(listed) == 19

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
