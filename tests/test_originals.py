"""Tests for Sprint 24 declarative Original Song Score Compiler and reference_studies.json."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dogfood_vocals import OriginalSongSpec, compile_original_song_score
from dogfood_vocals.originals import (
    ChordSpanSpec,
    PhraseSpec,
    SyllableNoteSpec,
)


def _sample_spec(meter: str = "3/4", bpm: float = 72.0) -> OriginalSongSpec:
    return OriginalSongSpec(
        song_id="orig_grace_demo",
        title="Graceful Horizon",
        key="F",
        mode="major",
        bpm=bpm,
        meter=meter,
        phrases=(
            PhraseSpec(
                pid="v0_p0",
                verse=0,
                start_beat=0.0,
                syllables=(
                    SyllableNoteSpec("Grace", 53, 1.0),
                    SyllableNoteSpec("appear", 57, 2.0),
                ),
            ),
            PhraseSpec(
                pid="v0_p1",
                verse=0,
                start_beat=4.0,
                cadence=True,
                syllables=(
                    SyllableNoteSpec("This", 58, 1.0),
                    SyllableNoteSpec("hour", 55, 1.0),
                    SyllableNoteSpec("<SP>", 0, 0.5, note_type=1),
                    SyllableNoteSpec("stays", 53, 2.0),
                ),
            ),
        ),
        chords=(
            ChordSpanSpec("F", 0.0, 3.0, 41, (53, 57, 60)),
            ChordSpanSpec("C", 3.0, 3.0, 36, (48, 52, 55), bar=2),
        ),
    )


def test_compile_original_song_score_pipeline_and_metadata() -> None:
    score = compile_original_song_score(
        _sample_spec(meter="3/4", bpm=60.0),
        prompt_low_midi=52,
        prompt_high_midi=64,
        vibrato_style="ballad",
    )
    assert score["schema_version"] == "dogfood-vocals-score/v1"
    assert score["accompaniment_style"] == "studio_piano_bass"
    assert score["key"] == "F"
    assert score["meter"] == "3/4"
    assert len(score["phrases"]) == 2
    assert len(score["chords"]) == 2
    assert score["chords"][0]["bar"] == 1
    assert score["chords"][1]["bar"] == 2
    assert score["chords"][0]["start_sec"] == 0.0
    assert score["chords"][0]["end_sec"] == 3.0

    # Phrase 0: "Grace" + sanitized "appear" -> ["uh", "peer"], plus 130 ms micro-rest between "Grace" and "uh"!
    p0 = score["phrases"][0]
    tokens = [n["text"] for n in p0["sembridge_notes"]]
    assert tokens == ["Grace", "<SP>", "uh", "peer"]
    assert p0["sembridge_notes"][1]["duration"] == pytest.approx(0.130)
    assert p0["lyrics"] == "Grace uh peer"
    assert p0["vibrato_plan"]["prompt_mode"] == "straight"
    assert [s["word"] for s in p0["syllables"]] == ["Grace", "uh", "peer"]
    assert score["time_signature"] == "3/4"
    assert score["t0_sec"] == 0.0

    # Phrase 1: "hour" respelled -> "our"
    p1 = score["phrases"][1]
    assert "our" in p1["lyrics"]
    assert p1["vibrato_plan"]["release_fade_sec"] == 0.22

    # Craft preflight metadata
    cp = score["craft_preflight"]
    assert cp["tessitura"]["verdict"] == "OPTIMAL"
    # Both "Grace" + "uh" (from "appear") and "This" + "our" (from "hour") receive 130 ms micro-rests.
    assert cp["micro_rests_inserted"] == 2
    assert cp["diction_hazards_sanitized"] >= 2
    assert cp["out_of_scale_count"] == 0
    assert "harmony_preflight" in cp
    assert len(cp["vibrato_plan"]) == 2
    assert score["total_sec"] >= p1["end_sec"]


def test_compile_44_minor_out_of_scale_and_custom_scale() -> None:
    spec = OriginalSongSpec(
        song_id="orig_minor_44",
        title="Night Walk",
        key="Dm",
        mode="minor",
        bpm=120.0,
        meter="4/4",
        phrases=(
            PhraseSpec(
                pid="v0_p0",
                verse=0,
                start_beat=0.0,
                syllables=(
                    SyllableNoteSpec("Home", 50, 2.0),  # D (in Dm)
                    SyllableNoteSpec("now", 51, 2.0),   # Eb (out of Dm)
                ),
            ),
        ),
        chords=(ChordSpanSpec("Dm", 0.0, 4.0, 38, (50, 53, 57)),),
    )
    score = compile_original_song_score(spec, prompt_low_midi=50, prompt_high_midi=62)
    assert score["craft_preflight"]["out_of_scale_count"] == 1
    assert score["total_sec"] == pytest.approx(2.0)

    # Custom scale_pcs overrides inferred scale.
    spec_custom = OriginalSongSpec(
        song_id="orig_custom",
        title="Custom Scale",
        key="UnknownKey",
        bpm=120.0,
        meter="4/4",
        scale_pcs=(2, 3),
        phrases=spec.phrases,
    )
    score_custom = compile_original_song_score(spec_custom)
    assert score_custom["craft_preflight"]["out_of_scale_count"] == 0

    # Unrecognized key with no custom scale_pcs cleanly skips scale check.
    spec_unkeyed = OriginalSongSpec(
        song_id="orig_unkeyed",
        title="Unkeyed",
        key="??",
        bpm=120.0,
        meter="4/4",
        phrases=spec.phrases,
    )
    assert compile_original_song_score(spec_unkeyed)["craft_preflight"]["out_of_scale_count"] == 0


def test_compile_original_song_validation_errors() -> None:
    base_note = (SyllableNoteSpec("la", 55, 1.0),)
    base_phrase = (PhraseSpec("v0_p0", 0, 0.0, base_note),)

    bad_specs = [
        (OriginalSongSpec("", "T", "C", base_phrase), "song_id"),
        (OriginalSongSpec("id", "", "C", base_phrase), "title"),
        (OriginalSongSpec("id", "T", "", base_phrase), "key"),
        (OriginalSongSpec("id", "T", "C", base_phrase, meter="5/4"), "Unsupported meter"),
        (OriginalSongSpec("id", "T", "C", base_phrase, bpm=0.0), "bpm"),
        (OriginalSongSpec("id", "T", "C", ()), "at least one phrase"),
        (OriginalSongSpec("id", "T", "C", (PhraseSpec("", 0, 0.0, base_note),)), "pid"),
        (OriginalSongSpec("id", "T", "C", (PhraseSpec("p0", -1, 0.0, base_note),)), "verse"),
        (OriginalSongSpec("id", "T", "C", (PhraseSpec("p0", 0, -0.5, base_note),)), "start_beat"),
        (
            OriginalSongSpec(
                "id", "T", "C",
                (PhraseSpec("p0", 0, 2.0, base_note), PhraseSpec("p1", 0, 1.0, base_note)),
            ),
            "monotonic",
        ),
        (OriginalSongSpec("id", "T", "C", (PhraseSpec("p0", 0, 0.0, ()),)), "at least one syllable"),
        (
            OriginalSongSpec("id", "T", "C", (PhraseSpec("p0", 0, 0.0, (SyllableNoteSpec("la", 55, 0.0),)),)),
            "beats must be > 0",
        ),
        (
            OriginalSongSpec("id", "T", "C", (PhraseSpec("p0", 0, 0.0, (SyllableNoteSpec("<SP>", 55, 1.0),)),)),
            "midi == 0",
        ),
        (
            OriginalSongSpec("id", "T", "C", (PhraseSpec("p0", 0, 0.0, (SyllableNoteSpec("hi", 95, 1.0),)),)),
            "outside valid range",
        ),
        (
            OriginalSongSpec("id", "T", "C", base_phrase, chords=(ChordSpanSpec("", 0.0, 4.0, 36, (48, 52)),)),
            "symbol",
        ),
        (
            OriginalSongSpec("id", "T", "C", base_phrase, chords=(ChordSpanSpec("C", -1.0, 4.0, 36, (48, 52)),)),
            "start_beat",
        ),
        (
            OriginalSongSpec(
                "id", "T", "C", base_phrase,
                chords=(
                    ChordSpanSpec("C", 4.0, 4.0, 36, (48, 52)),
                    ChordSpanSpec("G", 2.0, 4.0, 43, (55, 59)),
                ),
            ),
            "monotonic",
        ),
        (
            OriginalSongSpec("id", "T", "C", base_phrase, chords=(ChordSpanSpec("C", 0.0, 0.0, 36, (48, 52)),)),
            "beats must be > 0",
        ),
        (
            OriginalSongSpec("id", "T", "C", base_phrase, chords=(ChordSpanSpec("C", 0.0, 4.0, 12, (48, 52)),)),
            "bass_midi",
        ),
        (
            OriginalSongSpec("id", "T", "C", base_phrase, chords=(ChordSpanSpec("C", 0.0, 4.0, 36, ()),)),
            "voicing_midis must be non-empty",
        ),
        (
            OriginalSongSpec("id", "T", "C", base_phrase, chords=(ChordSpanSpec("C", 0.0, 4.0, 36, (99,)),)),
            "voicing MIDI",
        ),
    ]
    for spec, msg in bad_specs:
        with pytest.raises(ValueError, match=msg):
            compile_original_song_score(spec)


def test_reference_studies_catalog_schema() -> None:
    path = Path(__file__).resolve().parents[1] / "catalog" / "reference_studies.json"
    assert path.exists()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == "reference-studies/v1"
    studies = data["studies"]
    assert len(studies) == 8
    titles = {s["title"] for s in studies}
    assert titles == {
        "Amazing Grace",
        "The House of the Rising Sun",
        "Wayfaring Stranger",
        "Shenandoah",
        "Scarborough Fair",
        "Swing Low, Sweet Chariot",
        "Good News, the Chariot's Coming!",
        "It Had to Be You (1924 Early Jazz & Scat)",
    }
    for s in studies:
        assert s["license"].startswith("Public Domain")
        assert s["study_id"].startswith("REF-")
        assert s["meter"] in {"3/4", "4/4", "6/8"}
        assert len(s["target_voices"]) >= 2
        assert len(s["teaching_focus"]) >= 2
        assert len(s["clean_source_archives"]) >= 2


def test_load_original_song_spec_and_cli_zero_numpy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import subprocess
    import sys

    from dogfood_vocals import load_original_song_spec
    from dogfood_vocals.cli import main as dv_main

    raw_spec = {
        "song_id": "porch_light_demo",
        "title": "Porch Light Still On",
        "key": "F",
        "mode": "major",
        "bpm": 60.0,
        "meter": "4/4",
        "phrases": [
            {
                "pid": "v0_p0",
                "verse": 0,
                "start_beat": 0.0,
                "cadence": True,
                "syllables": [
                    {"text": "Grace", "midi": 53, "beats": 1.0},
                    {"text": "appear", "midi": 57, "beats": 2.0},
                ],
            }
        ],
        "chords": [
            {
                "symbol": "F",
                "start_beat": 0.0,
                "beats": 4.0,
                "bass_midi": 41,
                "voicing_midis": [53, 57, 60],
            }
        ],
    }
    spec_path = tmp_path / "spec.json"
    out_score = tmp_path / "score.json"
    spec_path.write_text(json.dumps(raw_spec), encoding="utf-8")

    # Dict and path loaders match identically.
    s_dict = load_original_song_spec(raw_spec)
    s_file = load_original_song_spec(spec_path)
    assert s_dict == s_file

    with pytest.raises(ValueError, match="path or dict"):
        load_original_song_spec(123)  # type: ignore[arg-type]
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="object"):
        load_original_song_spec(bad_json)

    # CLI originals compile --json and plain text
    assert dv_main(["originals", "compile", str(spec_path), "--out-score", str(out_score), "--json"]) == 0
    compiled = json.loads(capsys.readouterr().out)
    assert compiled["song_id"] == "porch_light_demo"
    assert compiled["craft_preflight"]["micro_rests_inserted"] == 1
    assert out_score.exists()

    assert dv_main(["originals", "compile", str(spec_path), "--out-score", str(out_score)]) == 0
    txt = capsys.readouterr().out
    assert "Porch Light Still On" in txt
    assert "Tessitura:" in txt
    assert "Micro-Rests:" in txt

    # Verify zero-NumPy/SciPy import on CLI originals compile subprocess.
    code = (
        "import sys; "
        "from dogfood_vocals.cli import main; "
        f"rc = main(['originals', 'compile', {str(spec_path)!r}, '--json']); "
        "assert rc == 0; "
        "assert 'numpy' not in sys.modules; "
        "assert 'scipy' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"stderr: {proc.stderr}"


def test_preflight_dadd9_excludes_flat_seventh_and_slur_dedup() -> None:
    from vocal_critic.preflight import parse_chord_pitch_classes

    _, pcs = parse_chord_pitch_classes("Dadd9")
    assert pcs == {2, 4, 6, 9}, f"Unexpected Dadd9 pitch classes: {pcs}"
    assert 0 not in pcs  # no flat-7th (C)

    spec = OriginalSongSpec(
        song_id="slur_dedup_demo",
        title="Slur Test",
        key="D",
        mode="major",
        bpm=60.0,
        meter="4/4",
        phrases=(
            PhraseSpec(
                pid="v0_p0",
                verse=0,
                start_beat=0.0,
                cadence=True,
                syllables=(
                    SyllableNoteSpec(text="Home", midi=50, beats=1.0, note_type=2),
                    SyllableNoteSpec(text="Home", midi=52, beats=1.0, note_type=3),
                    SyllableNoteSpec(text="Home", midi=54, beats=1.0, note_type=3),
                ),
            ),
        ),
        chords=(
            ChordSpanSpec(
                symbol="Dadd9",
                start_beat=0.0,
                beats=4.0,
                bass_midi=38,
                voicing_midis=(50, 54, 57, 64),
            ),
        ),
    )
    score = compile_original_song_score(spec, prompt_low_midi=48, prompt_high_midi=64)
    assert score["phrases"][0]["lyrics"] == "Home"
    assert score["craft_preflight"]["harmony_preflight"]["chord_clashes"] == 0


def test_pat024_cadence_hold_restraint_preflight_gate() -> None:
    from vocal_critic.preflight import audit_score_preflight

    # (a) 4-phrase score holding every line 3.0 beats triggers both PAT-024 warnings
    overheld_spec = OriginalSongSpec(
        song_id="pat024_overheld",
        title="Overheld Lines",
        key="F",
        mode="major",
        bpm=60.0,
        meter="4/4",
        phrases=(
            PhraseSpec("p1", 0, 0.0, (SyllableNoteSpec("Wait", 53, 1.0), SyllableNoteSpec("here", 55, 3.0))),
            PhraseSpec("p2", 0, 5.0, (SyllableNoteSpec("Stay", 57, 1.0), SyllableNoteSpec("long", 58, 3.0))),
            PhraseSpec("p3", 0, 10.0, (SyllableNoteSpec("Hold", 60, 1.0), SyllableNoteSpec("on", 57, 3.0))),
            PhraseSpec("p4", 0, 15.0, (SyllableNoteSpec("End", 55, 1.0), SyllableNoteSpec("home", 53, 3.0))),
        ),
        chords=(ChordSpanSpec("F", 0.0, 20.0, 41, (53, 57, 60)),),
    )
    overheld_score = compile_original_song_score(overheld_spec)
    pf_bad = audit_score_preflight(overheld_score)
    codes_bad = {i.code for i in pf_bad.issues}
    assert "OVERHELD_ROUTINE_ENDING" in codes_bad
    assert "EXCESSIVE_ALL_LINE_HOLDS" in codes_bad
    assert pf_bad.metrics["overheld_routine_endings"] == 3
    assert pf_bad.metrics["routine_ending_mean_beats"] == pytest.approx(3.0)
    assert pf_bad.metrics["long_ending_fraction"] == pytest.approx(1.0)
    hp_bad = overheld_score["craft_preflight"]["harmony_preflight"]
    assert hp_bad["overheld_routine_endings"] == 3
    assert hp_bad["routine_ending_mean_beats"] == pytest.approx(3.0)

    # (b) Restrained score: 1.75b routine endings + 2.75b final cadence ending passes cleanly
    restrained_spec = OriginalSongSpec(
        song_id="pat024_restrained",
        title="Restrained Lines",
        key="F",
        mode="major",
        bpm=60.0,
        meter="4/4",
        phrases=(
            PhraseSpec("p1", 0, 0.0, (SyllableNoteSpec("Walk", 53, 1.0), SyllableNoteSpec("by", 55, 1.75))),
            PhraseSpec("p2", 0, 4.0, (SyllableNoteSpec("Speak", 57, 1.0), SyllableNoteSpec("low", 58, 1.75))),
            PhraseSpec("p3", 0, 8.0, (SyllableNoteSpec("Turn", 60, 1.0), SyllableNoteSpec("now", 57, 1.75))),
            PhraseSpec(
                "p4", 0, 12.0,
                (SyllableNoteSpec("Rest", 55, 1.0), SyllableNoteSpec("home", 53, 2.75)),
                cadence=True,
            ),
        ),
        chords=(ChordSpanSpec("F", 0.0, 18.0, 41, (53, 57, 60)),),
    )
    restrained_score = compile_original_song_score(restrained_spec)
    pf_good = audit_score_preflight(restrained_score)
    codes_good = {i.code for i in pf_good.issues}
    assert "OVERHELD_ROUTINE_ENDING" not in codes_good
    assert "EXCESSIVE_ALL_LINE_HOLDS" not in codes_good
    assert pf_good.metrics["overheld_routine_endings"] == 0
    assert pf_good.metrics["routine_ending_mean_beats"] == pytest.approx(1.75)
    assert pf_good.metrics["long_ending_fraction"] == pytest.approx(0.25)
    hp_good = restrained_score["craft_preflight"]["harmony_preflight"]
    assert hp_good["overheld_routine_endings"] == 0
    assert hp_good["routine_ending_mean_beats"] == pytest.approx(1.75)


def test_beat_locked_micro_rest_borrowing_preserves_barlines() -> None:
    spec = OriginalSongSpec(
        song_id="beat_locked_micro_rest_demo",
        title="Beat Locked Micro Rest",
        key="F",
        mode="major",
        bpm=60.0,
        meter="4/4",
        phrases=(
            PhraseSpec(
                pid="p1",
                verse=0,
                start_beat=0.0,
                cadence=True,
                syllables=(
                    SyllableNoteSpec("Grace", 53, 1.0),
                    SyllableNoteSpec("is", 57, 1.0),
                    SyllableNoteSpec("ours", 60, 2.0),
                ),
            ),
        ),
        chords=(ChordSpanSpec("F", 0.0, 4.0, 41, (53, 57, 60)),),
    )
    score = compile_original_song_score(spec, prompt_low_midi=50, prompt_high_midi=64)
    p1 = score["phrases"][0]
    notes = p1["sembridge_notes"]
    assert score["craft_preflight"]["micro_rests_inserted"] >= 1
    assert p1["end_sec"] == pytest.approx(4.0, abs=1e-4)
    # First <SP> borrows 0.130 s from "Grace" (1.0 -> 0.870 s) so "is" stays at 1.0 s!
    assert notes[0]["text"] == "Grace"
    assert notes[0]["duration"] == pytest.approx(0.870, abs=1e-4)
    assert notes[1]["text"] == "<SP>"
    assert notes[1]["duration"] == pytest.approx(0.130, abs=1e-4)
    assert notes[2]["text"] == "is"
    assert notes[2]["start_sec"] == pytest.approx(1.0, abs=1e-4)
    hp = score["craft_preflight"]["harmony_preflight"]
    assert hp["chord_clashes"] == 0
    assert hp["on_grid_pct"] == pytest.approx(100.0)




def test_originals_compile_elastic_rubato_conserves_phrase_duration_zero_numpy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import subprocess
    import sys

    from dogfood_vocals.cli import main as dv_main

    raw_spec = {
        "song_id": "elastic_rubato_demo",
        "title": "Elastic Rubato Demo",
        "key": "F",
        "mode": "major",
        "bpm": 60.0,
        "meter": "4/4",
        "phrases": [
            {
                "pid": "v0_p0",
                "verse": 0,
                "start_beat": 0.0,
                "cadence": True,
                "syllables": [
                    {"text": "In", "midi": 53, "beats": 0.5},
                    {"text": "the", "midi": 55, "beats": 0.5},
                    {"text": "golden", "midi": 57, "beats": 1.0},
                    {"text": "light", "midi": 60, "beats": 1.0},
                    {"text": "home", "midi": 53, "beats": 1.0},
                ],
            }
        ],
        "chords": [
            {
                "symbol": "F",
                "start_beat": 0.0,
                "beats": 4.0,
                "bass_midi": 41,
                "voicing_midis": [53, 57, 60],
            }
        ],
    }
    spec_path = tmp_path / "elastic_spec.json"
    spec_path.write_text(json.dumps(raw_spec), encoding="utf-8")

    assert dv_main(["originals", "compile", str(spec_path), "--json"]) == 0
    base = json.loads(capsys.readouterr().out)
    assert dv_main(["originals", "compile", str(spec_path), "--elastic-rubato", "--json"]) == 0
    rub = json.loads(capsys.readouterr().out)

    b_sylls = base["phrases"][0]["syllables"]
    r_sylls = rub["phrases"][0]["syllables"]
    b_total = sum(n["duration_sec"] for n in b_sylls)
    r_total = sum(n["duration_sec"] for n in r_sylls)
    assert r_total == pytest.approx(b_total, abs=1e-6)
    assert rub["phrases"][0]["end_sec"] == pytest.approx(base["phrases"][0]["end_sec"], abs=1e-6)
    # Weak function words compress relative to stressed content words
    assert r_sylls[0]["duration_sec"] < b_sylls[0]["duration_sec"]
    assert r_sylls[2]["duration_sec"] > b_sylls[2]["duration_sec"]

    # Confirm sembridge_notes stay synchronized
    r_sb = rub["phrases"][0]["sembridge_notes"]
    assert len(r_sb) == len(r_sylls)
    assert sum(n["duration"] for n in r_sb) == pytest.approx(b_total, abs=1e-6)

    # Confirm zero-NumPy/SciPy import
    code = (
        "import sys; "
        "from dogfood_vocals.cli import main; "
        f"rc = main(['originals', 'compile', {str(spec_path)!r}, '--elastic-rubato', '--json']); "
        "assert rc == 0; "
        "assert 'numpy' not in sys.modules; "
        "assert 'scipy' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"stderr: {proc.stderr}"


def test_237d863f_and_ef397e8e_cli_guards_microrest_alignment_and_syllable_only_preflight(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from dogfood_vocals.cli import main as dv_main
    from vocal_critic.cli import main as vc_main
    from vocal_critic.expression import _extract_syllable_spans
    from vocal_critic.preflight import audit_score_preflight

    # 1. [237d863f] `patterns promote` with a missing DB path must exit 2 and NOT create a stray file
    missing_db = tmp_path / "typo_patterns.db"
    rc_prom = vc_main(["patterns", "promote", "PAT-001", "--status", "PROVEN", "--db", str(missing_db)])
    assert rc_prom == 2
    assert not missing_db.exists(), "patterns promote must never create a stray DB on mistyped path"
    assert "not found" in capsys.readouterr().err.lower()

    # 2. [237d863f] Malformed JSON inputs exit cleanly with code 2 (no raw traceback)
    bad_json = tmp_path / "broken.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    assert vc_main(["preflight", "--score", str(bad_json)]) == 2
    assert "invalid json" in capsys.readouterr().err.lower()

    assert dv_main(["originals", "compile", str(bad_json)]) == 2
    assert "failed to load song spec" in capsys.readouterr().err.lower()

    assert dv_main(["studies", "analyze", "--study-id", "REF-X", "--manifest", str(bad_json), "--out-dir", str(tmp_path / "out")]) == 2
    assert "failed to read manifest" in capsys.readouterr().err.lower()

    # 3. [ef397e8e] Compiled originals exclude <SP> rest markers from `syllables` while keeping them in `sembridge_notes`
    spec = OriginalSongSpec(
        song_id="microrest_sync",
        title="Micro-Rest Sync",
        key="F",
        mode="major",
        bpm=60.0,
        meter="4/4",
        phrases=(
            PhraseSpec(
                pid="v0_p0",
                verse=0,
                start_beat=0.0,
                cadence=True,
                syllables=(
                    SyllableNoteSpec(text="Grace", midi=53, beats=1.0),
                    SyllableNoteSpec(text="appear", midi=57, beats=2.0),
                ),
            ),
        ),
        chords=(
            ChordSpanSpec(symbol="F", start_beat=0.0, beats=4.0, bass_midi=41, voicing_midis=(53, 57, 60)),
        ),
    )
    compiled = compile_original_song_score(spec)
    ph0 = compiled["phrases"][0]
    assert any(n["text"] == "<SP>" for n in ph0["sembridge_notes"])
    assert all(s["word"] != "<SP>" and s["pitch"] > 0 for s in ph0["syllables"])

    # 4. [ef397e8e] audit_score_preflight handles syllable-only scores AND skips legacy <SP> entries in syllables
    syl_only_score = {
        "title": "Syllable Only",
        "key": "C Major",
        "bpm": 80.0,
        "phrases": [
            {
                "pid": "p1",
                "start_sec": 0.5,
                "end_sec": 3.0,
                "syllables": [
                    {"word": "hold", "pitch": 60, "start_sec": 0.5, "duration_sec": 0.75},
                    {"word": "<SP>", "pitch": 0, "start_sec": 1.25, "duration_sec": 0.13},
                    {"word": "bright", "pitch": 64, "start_sec": 1.38, "duration_sec": 1.0},
                ],
            }
        ],
    }
    pf = audit_score_preflight(syl_only_score)
    assert pf.metrics["max_syl_per_phrase"] == 2
    assert pf.metrics["mean_syl_per_phrase"] == pytest.approx(2.0)
    assert all(i.code != "EMPTY_SCORE" for i in pf.issues)

    # 5. [ef397e8e] _extract_syllable_spans ignores <SP>/pitch=0 rests instead of counting them as sung spans
    spans = _extract_syllable_spans(syl_only_score["phrases"][0], total_dur_sec=4.0)
    assert spans == [(0.5, 1.25), (1.38, 2.38)]
