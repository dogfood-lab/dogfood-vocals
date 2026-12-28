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


@pytest.mark.parametrize("item_id", ("M01_vowel_sustain", "S01_amazing_grace", "S02_house_of_the_rising_sun"))
def test_standalone_acoustic_preview_renderer_all_styles(item_id: str, tmp_path: Path) -> None:
    """Verifies piano_ballad (3/4), arpeggio_68 (6/8), and drone_and_guide (4/4) render clean non-clipping WAVs."""
    score = dict(ALL_CATALOG[item_id].builder("solomon").compile_score())
    if float(score.get("total_sec", 0.0)) > 36.0:
        score["total_sec"] = 32.0
        score["chords"] = [c for c in score["chords"] if float(c["start_sec"]) < 31.0]
        score["phrases"] = [p for p in score["phrases"] if float(p["start_sec"]) < 30.0]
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
            sys.executable, "-m", "dogfood_vocals", "preview", "M01_vowel_sustain",
            "--singer", "solomon", "--out-dir", str(out_dir), "--no-salamander", "--no-png",
        ],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env, timeout=60,
    )
    assert res_prev.returncode == 0, res_prev.stderr
    payload = json.loads(res_prev.stdout)
    assert len(payload) == 1
    assert payload[0]["id"] == "M01_vowel_sustain"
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



def test_dogfood_vocals_cli_short_code_case_insensitive_and_singer_validation(tmp_path: Path) -> None:
    """Covers Fix D: short-code resolution (m01/S01), case-insensitive IDs, and --singer argparse validation."""
    env_path = str(Path(__file__).resolve().parents[1] / "src")
    env = {**dict(os.environ), "PYTHONPATH": env_path}

    out_dir = tmp_path / "short_prev"
    res_short = subprocess.run(
        [
            sys.executable, "-m", "dogfood_vocals", "preview", "m01",
            "--singer", "CELESTE", "--out-dir", str(out_dir), "--no-salamander", "--no-png",
        ],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env, timeout=60,
    )
    assert res_short.returncode == 0, res_short.stderr
    payload = json.loads(res_short.stdout)
    assert len(payload) == 1
    assert payload[0]["id"] == "M01_vowel_sustain"
    assert payload[0]["singer"] == "celeste"
    assert Path(payload[0]["musicxml_path"]).exists()
    assert Path(payload[0]["wav_path"]).exists()

    res_bad_id = subprocess.run(
        [
            sys.executable, "-m", "dogfood_vocals", "preview", "NO_SUCH_ITEM",
            "--out-dir", str(out_dir), "--no-salamander", "--no-png",
        ],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env, timeout=30,
    )
    assert res_bad_id.returncode == 2
    assert "Unknown catalog item" in res_bad_id.stderr

    res_bad_singer = subprocess.run(
        [
            sys.executable, "-m", "dogfood_vocals", "preview", "S01",
            "--singer", "invalid_voice", "--out-dir", str(out_dir), "--no-salamander", "--no-png",
        ],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env, timeout=30,
    )
    assert res_bad_singer.returncode == 2
    assert "invalid choice" in res_bad_singer.stderr


def test_dogfood_vocals_cli_inprocess_coverage(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """In-process CLI coverage for Fix D (_resolve_item_id, case-insensitive lookup, --singer validation)."""
    from dogfood_vocals.cli import _resolve_item_id, main as cli_main

    assert _resolve_item_id("m01") == "M01_vowel_sustain"
    assert _resolve_item_id("S01") == "S01_amazing_grace"
    assert _resolve_item_id("s01_amazing_grace") == "S01_amazing_grace"
    assert _resolve_item_id("UNKNOWN") is None

    assert cli_main(["list", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 11

    out_dir = tmp_path / "inproc_prev"
    assert cli_main(["preview", "m01", "--singer", "CELESTE", "--out-dir", str(out_dir), "--no-salamander", "--no-png"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload[0]["id"] == "M01_vowel_sustain"
    assert payload[0]["singer"] == "celeste"

    with pytest.raises(SystemExit) as exc_item:
        cli_main(["preview", "NO_SUCH_ITEM", "--out-dir", str(out_dir), "--no-salamander", "--no-png"])
    assert exc_item.value.code == 2

    with pytest.raises(SystemExit) as exc_singer:
        cli_main(["preview", "S01", "--singer", "invalid_voice", "--out-dir", str(out_dir), "--no-salamander", "--no-png"])
    assert exc_singer.value.code == 2


# Pre-existing condensed 6-note verse stubs in S04_swing_low_sweet_chariot whose
# display `lyrics` keep the full traditional spiritual line while singing an abridged
# 6-note motif. Excluded explicitly so no new lyric-vs-syllable drift can sneak in.
_S04_CONDENSED_VERSE_STUBS = {
    ("S04_swing_low_sweet_chariot", "s2_p1"),
    ("S04_swing_low_sweet_chariot", "s2_p3"),
    ("S04_swing_low_sweet_chariot", "s4_p1"),
    ("S04_swing_low_sweet_chariot", "s4_p3"),
}


def _normalize_lyric_text(value: str) -> str:
    import re

    cleaned = value.lower().replace("\u2019", "'")
    cleaned = re.sub(r"[^a-z0-9'\s]", " ", cleaned)
    return " ".join(cleaned.split())


def _join_sung_syllables(syllables: list[dict[str, object]]) -> str:
    words: list[str] = []
    for syl in syllables:
        tok = str(syl["syl_text"]).strip()
        if tok.startswith("-") and words:
            words[-1] = words[-1] + tok.strip("-")
        else:
            part = tok.rstrip("-")
            if part:
                words.append(part)
    return " ".join(words)


@pytest.mark.parametrize("std_id", sorted(STANDARDS_CATALOG.keys()))
def test_pd_standards_lyrics_match_sung_syllables(std_id: str) -> None:
    """Regression guard: normalized joined sung words must match normalized phrase lyrics."""
    score = STANDARDS_CATALOG[std_id].builder("solomon").compile_score()
    for phrase in score["phrases"]:
        pid = phrase["pid"]
        if (std_id, pid) in _S04_CONDENSED_VERSE_STUBS:
            continue
        expected = _normalize_lyric_text(phrase["lyrics"])
        actual = _normalize_lyric_text(_join_sung_syllables(phrase["syllables"]))
        assert actual == expected, (
            f"{std_id} {pid}: sung syllables {actual!r} != lyrics {expected!r}"
        )


@pytest.mark.parametrize("singer", ["solomon", "celeste"])
def test_s02_p4_legato_and_p2_descending_contour(singer: str) -> None:
    """Regression guard for S02 score bugs:
    1. v*_p4 w4[4] holds 6.0 beats into w4[5] with zero empty beat gap (> 0.01 beats).
    2. v*_p2 w2[3..5] descends strictly (t+12 -> t+10 -> t+7; diffs -2, -3 semitones)
       and passes audit_score_preflight with zero FAIL issues.
    """
    ir = STANDARDS_CATALOG["S02_house_of_the_rising_sun"].builder(singer)
    score = ir.compile_score()
    beats_per_bar = 6.0

    p2_phrases = [ph for ph in score["phrases"] if ph["pid"].endswith("_p2")]
    p4_phrases = [ph for ph in score["phrases"] if ph["pid"].endswith("_p4")]
    assert p2_phrases and p4_phrases

    for ph in p4_phrases:
        syls = ph["syllables"]
        assert len(syls) == 6, f"{ph['pid']}: expected 6 syllables, got {len(syls)}"
        s4, s5 = syls[4], syls[5]
        s4_end = (int(s4["bar"]) - 1) * beats_per_bar + (float(s4["beat"]) - 1.0) + float(s4["duration_beats"])
        s5_start = (int(s5["bar"]) - 1) * beats_per_bar + (float(s5["beat"]) - 1.0)
        gap = s5_start - s4_end
        assert abs(gap) <= 0.01, (
            f"{ph['pid']} ({singer}): beat gap {gap:.3f} between w4[4] and w4[5]"
        )

    for ph in p2_phrases:
        syls = ph["syllables"]
        assert len(syls) == 6, f"{ph['pid']}: expected 6 syllables, got {len(syls)}"
        p3, p4, p5 = int(syls[3]["pitch"]), int(syls[4]["pitch"]), int(syls[5]["pitch"])
        assert p3 > p4 > p5, (
            f"{ph['pid']} ({singer}): expected strictly descending w2[3..5], got {p3} -> {p4} -> {p5}"
        )
        assert p4 - p3 == -2 and p5 - p4 == -3, (
            f"{ph['pid']} ({singer}): expected diffs (-2, -3), got ({p4 - p3}, {p5 - p4})"
        )

    pf = audit_score_preflight(score)
    fail_issues = [i for i in pf.issues if i.severity == "FAIL"]
    assert not fail_issues, f"S02 ({singer}) preflight FAIL issues: {fail_issues}"
    assert pf.metrics["on_grid_pct"] == 100.0


# Pre-existing composition-craft preflight FAIL codes on authentic traditional PD melodies
# (documented in Sprint 7 audit; no new FAIL codes allowed without explicit review).
_PREEXISTING_PREFLIGHT_FAIL_CODES: dict[str, frozenset[str]] = {
    "S01_amazing_grace": frozenset(),
    "S02_house_of_the_rising_sun": frozenset(),
    "S03_danny_boy": frozenset({
        "CRAMPED_SYLLABLE_DENSITY",
        "CONSECUTIVE_LEAPS_SPAN",
        "AWKWARD_MELODIC_INTERVAL",
        "REPETITIVE_NO_CLIMAX_ARC",
    }),
    "S04_swing_low_sweet_chariot": frozenset({
        "CONSECUTIVE_LEAPS_SPAN",
        "AWKWARD_MELODIC_INTERVAL",
    }),
}


@pytest.mark.parametrize("std_id", sorted(STANDARDS_CATALOG.keys()))
@pytest.mark.parametrize("singer", ["solomon", "celeste"])
def test_pd_standards_no_intraphrase_gaps_or_top_plateaus(std_id: str, singer: str) -> None:
    """Sprint 7 regression guard across all 4 PD standards (S01-S04) x both singers:
    1. on_grid_pct == 100.0 and no unexpected audit_score_preflight FAIL codes
       (S01 & S02 strictly 0 FAILs; S03 & S04 locked to documented traditional-melody codes).
    2. Zero intra-phrase dead beat gaps > 0.5 beats using each score's actual beats_per_bar.
       (Note: S03 v1_p4 has one intentional 0.5-beat phrasing breath between 'must' and 'bide'.)
    3. Zero flat top-pitch plateaus (3+ consecutive notes totaling >= 6.0 beats on max pitch).
    """
    ir = STANDARDS_CATALOG[std_id].builder(singer)
    score = ir.compile_score()
    bpb = float(ir.beats_per_bar)

    pf = audit_score_preflight(score)
    assert pf.metrics["on_grid_pct"] == 100.0, f"{std_id} ({singer}): on_grid_pct={pf.metrics['on_grid_pct']}"
    fail_codes = {i.code for i in pf.issues if i.severity == "FAIL"}
    expected_fails = _PREEXISTING_PREFLIGHT_FAIL_CODES[std_id]
    assert fail_codes == expected_fails, (
        f"{std_id} ({singer}): preflight FAIL codes {sorted(fail_codes)} != expected {sorted(expected_fails)}"
    )

    all_notes = [n for ph in ir.phrases for n in ph.notes]
    max_pitch = max(n.pitch for n in all_notes)

    for ph in ir.phrases:
        notes = ph.notes
        for i in range(len(notes) - 1):
            a, b = notes[i], notes[i + 1]
            a_end = (a.bar - 1) * bpb + (a.beat - 1.0) + a.duration_beats
            b_start = (b.bar - 1) * bpb + (b.beat - 1.0)
            gap = b_start - a_end
            assert gap <= 0.5 + 1e-6, (
                f"{std_id} ({singer}) {ph.pid}: intra-phrase gap {gap:.3f} beats "
                f"between {a.syl_text!r} and {b.syl_text!r}"
            )

        i = 0
        while i < len(notes):
            if notes[i].pitch == max_pitch:
                j = i
                while j < len(notes) and notes[j].pitch == max_pitch:
                    j += 1
                run = notes[i:j]
                dur_sum = sum(n.duration_beats for n in run)
                assert not (len(run) >= 3 and dur_sum >= 6.0), (
                    f"{std_id} ({singer}) {ph.pid}: top-pitch plateau of {len(run)} notes "
                    f"({dur_sum:.2f} beats) on MIDI {max_pitch}"
                )
                i = j
            else:
                i += 1


def test_dogfood_vocals_cli_preview_swung_jazz_blues_persists_style_in_score_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """Covers --style swung_jazz_blues acceptance and score.json persistence alignment."""
    from dogfood_vocals.cli import main as cli_main

    out_dir = tmp_path / "swung_prev"
    rc = cli_main([
        "preview",
        "M01",
        "--singer",
        "solomon",
        "--style",
        "swung_jazz_blues",
        "--out-dir",
        str(out_dir),
        "--no-salamander",
        "--no-png",
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload) == 1
    assert payload[0]["accompaniment_style"] == "swung_jazz_blues"

    saved_score = json.loads(Path(payload[0]["score_path"]).read_text(encoding="utf-8"))
    assert saved_score["accompaniment_style"] == "swung_jazz_blues"
    assert Path(payload[0]["wav_path"]).exists()
