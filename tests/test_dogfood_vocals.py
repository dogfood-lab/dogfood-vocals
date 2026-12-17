"""Tests for dogfood-vocals: 7 Vocal Mechanics Drills (M01-M07), 4 Worldwide PD Standards (S01-S04),
standalone acoustic guide renderer, 3/4 + 6/8 + 4/4 MusicXML emission, and real CLI entrypoints.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np
import pytest

from dogfood_vocals import ALL_CATALOG, DRILL_CATALOG, STANDARDS_CATALOG, render_clean_vocal_guide
from vocal_critic.preflight import SINGER_SWEET_SPOTS, audit_score_preflight
from vocal_critic.sheet_diff import build_diff_musicxml


@pytest.mark.parametrize("drill_id", sorted(DRILL_CATALOG.keys()))
@pytest.mark.parametrize("singer", ["solomon", "celeste"])
def test_all_seven_drills_compile_inside_sweet_spot_and_emit_musicxml(drill_id: str, singer: str) -> None:
    ir = DRILL_CATALOG[drill_id].builder(singer)
    score = ir.compile_score()
    pf = audit_score_preflight(score)
    lo, hi = SINGER_SWEET_SPOTS[singer]

    pitches = [s["pitch"] for ph in score["phrases"] for s in ph["syllables"]]
    assert pitches, f"{drill_id} produced zero sung notes"
    assert min(pitches) >= lo and max(pitches) <= hi, (
        f"{drill_id} ({singer}) pitch range {min(pitches)}..{max(pitches)} outside sweet spot {lo}..{hi}"
    )

    fail_codes = {i.code for i in pf.issues if i.severity == "FAIL"}
    assert "REGISTER_OUT_OF_SWEET_SPOT" not in fail_codes
    assert "OFF_GRID_RHYTHM" not in fail_codes
    assert "VOICING_SEMITONE_CLASH" not in fail_codes
    assert "SUB_PATCH_SCOOP_SPLIT" not in fail_codes
    assert "TIGHT_BREATH_CRUNCH" not in fail_codes
    assert pf.metrics["on_grid_pct"] == 100.0

    mxml = build_diff_musicxml(score, diff_report=None)
    assert '<score-partwise version="4.0">' in mxml
    assert 'id="P1"' in mxml
    assert 'id="P3"' in mxml


@pytest.mark.parametrize("std_id", sorted(STANDARDS_CATALOG.keys()))
@pytest.mark.parametrize("singer", ["solomon", "celeste"])
def test_all_four_worldwide_pd_standards_clean_sweet_spot_and_meter(std_id: str, singer: str) -> None:
    ir = STANDARDS_CATALOG[std_id].builder(singer)
    score = ir.compile_score()
    pf = audit_score_preflight(score)
    lo, hi = SINGER_SWEET_SPOTS[singer]

    pitches = [s["pitch"] for ph in score["phrases"] for s in ph["syllables"]]
    assert pitches
    assert min(pitches) >= lo and max(pitches) <= hi, (
        f"{std_id} ({singer}) pitch range {min(pitches)}..{max(pitches)} outside sweet spot {lo}..{hi}"
    )
    assert "Worldwide Public Domain" in score["license_note"]

    fail_codes = {i.code for i in pf.issues if i.severity == "FAIL"}
    assert "REGISTER_OUT_OF_SWEET_SPOT" not in fail_codes
    assert "OFF_GRID_RHYTHM" not in fail_codes
    assert "VOICING_SEMITONE_CLASH" not in fail_codes
    assert "SUB_PATCH_SCOOP_SPLIT" not in fail_codes
    assert "CHORD_MELODY_CLASH" not in fail_codes
    assert "FUNCTION_WORD_MELISMA" not in fail_codes
    assert "APOSTROPHE_CONTRACTION_POISON" not in fail_codes
    assert "OVERLONG_WORD_TOKEN_SPAN" not in fail_codes
    assert pf.metrics["on_grid_pct"] == 100.0

    mxml = build_diff_musicxml(score, diff_report=None)
    beats_num, beat_type = score["time_signature"].split("/")
    assert f"<beats>{beats_num}</beats>" in mxml
    assert f"<beat-type>{beat_type}</beat-type>" in mxml


def test_standalone_acoustic_preview_renderer_all_styles(tmp_path: Path) -> None:
    """Verifies piano_ballad (3/4), arpeggio_68 (6/8), and drone_and_guide (4/4) render clean non-clipping WAVs."""
    for item_id in ("M01_vowel_sustain", "S01_amazing_grace", "S02_house_of_the_rising_sun"):
        score = ALL_CATALOG[item_id].builder("solomon").compile_score()
        wav_p = tmp_path / f"{item_id}.wav"
        res = render_clean_vocal_guide(score, wav_p, use_salamander=False)
        assert wav_p.exists()
        assert res["duration_sec"] > 10.0
        assert res["peak_dbfs"] <= -1.4

        with wave.open(str(wav_p), "rb") as wf:
            assert wf.getnchannels() == 2
            assert wf.getframerate() == 44_100
            raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float64) / 32768.0
            assert float(np.max(np.abs(raw))) < 0.99
            assert float(np.sqrt(np.mean(raw * raw))) > 0.02


def test_dogfood_vocals_cli_real_entrypoint(tmp_path: Path) -> None:
    """Real subprocess boundary proof for `python -m dogfood_vocals list` and `preview`."""
    env_path = str(Path(__file__).resolve().parents[1] / "src")
    env = {**dict(os.environ), "PYTHONPATH": env_path}

    res_list = subprocess.run(
        [sys.executable, "-m", "dogfood_vocals", "list", "--json"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env, timeout=30,
    )
    assert res_list.returncode == 0, res_list.stderr
    rows = json.loads(res_list.stdout)
    ids = {r["id"] for r in rows}
    assert len(rows) == 11
    assert {"M01_vowel_sustain", "M07_vaccai_cantabile", "S01_amazing_grace", "S02_house_of_the_rising_sun", "S03_danny_boy", "S04_swing_low_sweet_chariot"} <= ids

    out_dir = tmp_path / "cli_prev"
    res_prev = subprocess.run(
        [
            sys.executable, "-m", "dogfood_vocals", "preview", "S01_amazing_grace",
            "--singer", "solomon", "--out-dir", str(out_dir), "--no-salamander", "--no-png",
        ],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env, timeout=60,
    )
    assert res_prev.returncode == 0, res_prev.stderr
    payload = json.loads(res_prev.stdout)
    assert len(payload) == 1
    assert Path(payload[0]["score_path"]).exists()
    assert Path(payload[0]["musicxml_path"]).exists()
    assert Path(payload[0]["wav_path"]).exists()


def test_catalog_json_matches_python_drills_standards_and_singers() -> None:
    """Ensures Node @dogfood-lab/dogfood-vocals catalog/catalog.json never drifts from Python catalogs."""
    from dogfood_vocals.drills import SINGER_DRILL_ANCHORS

    cat_path = Path(__file__).resolve().parents[1] / "catalog" / "catalog.json"
    cat = json.loads(cat_path.read_text(encoding="utf-8"))
    assert cat["schema_version"] == "dogfood-vocals-catalog/v1"

    json_drills = {d["id"]: d for d in cat["drills"]}
    assert set(json_drills) == set(DRILL_CATALOG)
    for did, meta in DRILL_CATALOG.items():
        assert json_drills[did]["title"] == meta.title
        assert json_drills[did]["lever"] == meta.lever

    json_stds = {s["id"]: s for s in cat["standards"]}
    assert set(json_stds) == set(STANDARDS_CATALOG)
    for sid, meta in STANDARDS_CATALOG.items():
        assert json_stds[sid]["title"] == meta.title
        assert json_stds[sid]["meter"] == meta.meter

    json_singers = {s["id"]: s for s in cat["singers"]}
    assert set(json_singers) == set(SINGER_DRILL_ANCHORS)
    for singer_id, anchor in SINGER_DRILL_ANCHORS.items():
        for k, v in anchor.items():
            assert json_singers[singer_id][k] == v

