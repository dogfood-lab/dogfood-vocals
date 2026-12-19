"""Tests for Sprint 18 song_craft engine and dogfood-vocals preview --style CLI wiring."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from dogfood_vocals.cli import main as cli_main
from vocal_composer import (
    SVS_DICTION_HAZARDS,
    PhraseVibratoPlan,
    TessituraMatchReport,
    match_reference_tessitura,
    plan_progressive_vibrato_arc,
    sanitize_svs_diction_hazards,
)


def _make_ballad_phrases(count: int = 16) -> list[dict]:
    phrases: list[dict] = []
    for i in range(count):
        v = i // 4
        p = i % 4
        is_cad = p == 3
        dur = 1.4 if is_cad else 0.7
        phrases.append(
            {
                "pid": f"v{v}_p{p}",
                "cadence": "perfect" if is_cad else None,
                "sembridge_notes": [
                    {"text": "sing", "pitch": 60, "duration": dur, "note_type": 2},
                    {"text": "<SP>", "pitch": 0, "duration": 0.4, "note_type": 1},
                ],
            }
        )
    return phrases


def test_sanitize_svs_diction_hazards_appear_hour_and_immutability() -> None:
    assert "appear" in SVS_DICTION_HAZARDS
    assert SVS_DICTION_HAZARDS["hour"] == ["our"]

    original = [
        {"text": "Appear,", "pitch": 64, "duration": 1.0, "note_type": 2, "start_sec": 0.5},
        {"text": "Hour.", "pitch": 62, "duration": 0.8, "note_type": 2, "start_sec": 1.5},
        {"text": "grace", "pitch": 60, "duration": 0.6, "note_type": 2, "start_sec": 2.3},
        {"text": "<SP>", "pitch": 0, "duration": 0.3, "note_type": 1},
    ]
    snapshot = copy.deepcopy(original)

    cleaned = sanitize_svs_diction_hazards(original)

    # Pure function: caller input is untouched.
    assert original == snapshot

    # Total duration strictly conserved.
    orig_total = sum(n["duration"] for n in original)
    clean_total = sum(n["duration"] for n in cleaned)
    assert clean_total == pytest.approx(orig_total, abs=1e-6)

    # "Appear," -> "Uh" (32%) + "peer," (68%), preserving pitch & note_type.
    assert [n["text"] for n in cleaned] == ["Uh", "peer,", "Our.", "grace", "<SP>"]
    assert cleaned[0]["pitch"] == 64
    assert cleaned[1]["pitch"] == 64
    assert cleaned[0]["note_type"] == 2
    assert cleaned[1]["note_type"] == 2
    assert cleaned[0]["duration"] == pytest.approx(0.32, abs=1e-6)
    assert cleaned[1]["duration"] == pytest.approx(0.68, abs=1e-6)
    assert cleaned[1]["start_sec"] == pytest.approx(0.82, abs=1e-4)

    # "Hour." -> "Our." (eliminates hard /h/ artifact while keeping case & punctuation).
    assert cleaned[2]["pitch"] == 62
    assert cleaned[2]["duration"] == pytest.approx(0.8, abs=1e-6)


def test_sanitize_svs_diction_hazards_hyphenated_allcaps_extra_and_syllables() -> None:
    # Pre-split hyphenated pair "ap-" + "-pear"
    pair = [
        {"text": "ap-", "pitch": 60, "duration": 0.25, "note_type": 2},
        {"text": "-pear", "pitch": 62, "duration": 0.55, "note_type": 3},
        {"text": "APPEAR", "pitch": 64, "duration": 1.0, "note_type": 2},
        {"text": "glory", "pitch": 65, "duration": 1.0, "note_type": 2},
    ]
    cleaned = sanitize_svs_diction_hazards(pair, extra_hazards={"glory": ["glo", "ruh", "ee"]})
    assert [n["text"] for n in cleaned] == ["uh", "peer", "UH", "PEER", "glo", "ruh", "ee"]
    assert sum(n["duration"] for n in cleaned) == pytest.approx(sum(n["duration"] for n in pair), abs=1e-6)
    assert cleaned[0]["pitch"] == 60
    assert cleaned[1]["pitch"] == 62
    assert cleaned[1]["note_type"] == 3

    # Compiled syllable dict format ("word" / "duration_sec")
    syls = [{"word": "hour", "duration_sec": 0.9, "pitch": 55, "note_type": 2}]
    syl_clean = sanitize_svs_diction_hazards(syls)
    assert syl_clean[0]["word"] == "our"
    assert syl_clean[0]["duration_sec"] == pytest.approx(0.9, abs=1e-6)

    # Non-alpha / punctuation-only token passes through safely.
    assert sanitize_svs_diction_hazards([{"text": "...", "pitch": 60, "duration": 0.2, "note_type": 2}])[0]["text"] == "..."


def test_plan_progressive_vibrato_arc_8_and_16_phrase_ballad() -> None:
    # 16-phrase ballad (4 verses x 4 phrases)
    phrases_16 = _make_ballad_phrases(16)
    arc16 = plan_progressive_vibrato_arc(phrases_16, style="ballad")
    assert len(arc16) == 16
    assert all(isinstance(p, PhraseVibratoPlan) for p in arc16)

    by_pid = {p.pid: p for p in arc16}
    # Opening Verse 1 lines stay intimate 20-28c.
    for open_pid in ("v0_p0", "v0_p1", "v0_p3"):
        assert 20.0 <= by_pid[open_pid].target_extent_cents <= 28.0
        assert by_pid[open_pid].prompt_mode == "straight"

    # Climax bloom progression: Verse 1 Phrase 1 < Verse 1 Phrase 3 climax < Verse 3 climax.
    assert by_pid["v0_p0"].target_extent_cents < by_pid["v0_p2"].target_extent_cents
    assert by_pid["v0_p2"].target_extent_cents < by_pid["v2_p2"].target_extent_cents
    assert by_pid["v2_p2"].target_extent_cents <= by_pid["v3_p2"].target_extent_cents
    assert by_pid["v0_p2"].is_climax is True
    assert by_pid["v2_p2"].is_climax is True
    assert 38.0 <= by_pid["v0_p2"].target_extent_cents <= 48.0
    assert 38.0 <= by_pid["v2_p2"].target_extent_cents <= 48.0

    # Release taper: 0.22s on cadential/long sustains >= 1.2s, 0.10s on short transitions.
    assert by_pid["v0_p0"].release_fade_sec == pytest.approx(0.10)
    assert by_pid["v0_p3"].release_fade_sec == pytest.approx(0.22)

    # 8-phrase ballad check
    arc8 = plan_progressive_vibrato_arc(_make_ballad_phrases(8), style="ballad")
    assert len(arc8) == 8
    assert arc8[0].target_extent_cents < arc8[2].target_extent_cents < arc8[6].target_extent_cents

    # Intimate style lowers ceiling; gospel_climax boosts Verse 3-4 peaks.
    intimate = plan_progressive_vibrato_arc(phrases_16, style="intimate")
    gospel = plan_progressive_vibrato_arc(phrases_16, style="gospel_climax")
    assert intimate[10].target_extent_cents < arc16[10].target_extent_cents
    assert intimate[14].target_extent_cents <= 40.0
    assert gospel[10].target_extent_cents > arc16[10].target_extent_cents
    assert gospel[14].prompt_mode == "vibrato"

    # Explicit verse_idx / phrase_in_verse fallback & long sustain detection without cadence flag.
    fallback_arc = plan_progressive_vibrato_arc(
        [{"pid": "bridge_a", "verse_idx": 2, "phrase_in_verse": 2, "max_sustain_sec": 1.5}]
    )
    assert fallback_arc[0].release_fade_sec == pytest.approx(0.22)
    assert fallback_arc[0].is_climax is True

    # Unknown style raises ValueError.
    with pytest.raises(ValueError, match="Unsupported vibrato arc style"):
        plan_progressive_vibrato_arc(phrases_16, style="opera_metal")


def test_match_reference_tessitura_michelle_noel_and_marcus() -> None:
    # Michelle Noel: G3-D4 (55-62) in Db Major peaking at Ab4 (68) -> STRETCH_RISK (-2 to -3 st)
    michelle_score = {
        "key": "Db",
        "phrases": [
            {
                "pid": "v0_p0",
                "syllables": [
                    {"pitch": 56},
                    {"pitch": 61},
                    {"pitch": 68},  # Ab4
                ],
            }
        ],
    }
    rep_m = match_reference_tessitura(michelle_score, prompt_low_midi=55, prompt_high_midi=62)
    assert isinstance(rep_m, TessituraMatchReport)
    assert rep_m.verdict == "STRETCH_RISK"
    assert rep_m.song_high_midi == 68
    assert rep_m.overshoot_semitones == 2
    assert rep_m.undershoot_semitones == 0
    assert -3 <= rep_m.recommended_transpose_semitones <= -2

    # Marcus: A2-A3 (45-57) in A Major -> OPTIMAL
    marcus_score = {
        "key": "A",
        "phrases": [
            {
                "pid": "v0_p0",
                "sembridge_notes": [
                    {"text": "home", "pitch": 45, "duration": 0.6, "note_type": 2},
                    {"text": "tonight", "pitch": 57, "duration": 0.8, "note_type": 2},
                ],
            }
        ],
    }
    rep_marcus = match_reference_tessitura(marcus_score, prompt_low_midi=45, prompt_high_midi=57)
    assert rep_marcus.verdict == "OPTIMAL"
    assert rep_marcus.recommended_transpose_semitones == 0
    assert rep_marcus.overshoot_semitones == 0
    assert rep_marcus.undershoot_semitones == 0

    # LOW_CHEST_RISK when dipping below prompt_low - 3
    low_score = {"phrases": [{"notes": [{"pitch": 45}, {"pitch": 52}]}]}
    rep_low = match_reference_tessitura(low_score, prompt_low_midi=52, prompt_high_midi=64)
    assert rep_low.verdict == "LOW_CHEST_RISK"
    assert rep_low.undershoot_semitones == 4
    assert rep_low.recommended_transpose_semitones == 4

    # Both overshoot and undershoot -> centered integer shift
    wide_score = {"phrases": [{"notes": [{"pitch": 40}, {"pitch": 75}]}]}
    rep_wide = match_reference_tessitura(wide_score, prompt_low_midi=52, prompt_high_midi=60)
    assert rep_wide.verdict == "STRETCH_RISK"
    assert rep_wide.overshoot_semitones > 0
    assert rep_wide.undershoot_semitones > 0

    # Validation errors
    with pytest.raises(ValueError, match="prompt_high_midi"):
        match_reference_tessitura(marcus_score, prompt_low_midi=60, prompt_high_midi=50)
    with pytest.raises(ValueError, match="no pitched vocal notes"):
        match_reference_tessitura({"phrases": [{"sembridge_notes": [{"text": "<SP>", "pitch": 0}]}]}, prompt_low_midi=50, prompt_high_midi=60)


def test_cli_preview_style_studio_piano_bass_smoke(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = cli_main(
        [
            "preview",
            "M01",
            "--style",
            "studio_piano_bass",
            "--backing-only",
            "--no-png",
            "--no-salamander",
            "--out-dir",
            str(tmp_path),
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload, list) and len(payload) == 1
    row = payload[0]
    assert row["id"].startswith("M01")
    assert row["accompaniment_style"] == "studio_piano_bass"
    assert Path(row["wav_path"]).exists()
    assert Path(row["score_path"]).exists()


def test_insert_sibilant_vowel_micro_rests_prevents_liaison() -> None:
    from vocal_composer import insert_sibilant_vowel_micro_rests

    notes = [
        {"text": "grace", "pitch": 60, "duration": 0.6, "note_type": 2, "start_sec": 1.0},
        {"text": "appear", "pitch": 62, "duration": 0.7, "note_type": 2, "start_sec": 1.6},
        {"text": "sweet", "pitch": 64, "duration": 0.5, "note_type": 2, "start_sec": 2.3},
        {"text": "sound", "pitch": 65, "duration": 0.5, "note_type": 2, "start_sec": 2.8},
        {"text": "is", "pitch": 60, "duration": 0.4, "note_type": 2, "start_sec": 3.3},
        {"text": "ours", "pitch": 62, "duration": 0.8, "note_type": 2, "start_sec": 3.7},
    ]
    snapshot = copy.deepcopy(notes)
    out = insert_sibilant_vowel_micro_rests(notes)

    assert notes == snapshot  # pure non-mutating
    texts = [n["text"] for n in out]
    assert texts == ["grace", "<SP>", "appear", "sweet", "sound", "is", "<SP>", "ours"]
    assert out[1]["duration"] == pytest.approx(0.130)
    assert out[1]["pitch"] == 0
    assert out[1]["start_sec"] == pytest.approx(1.6)


def test_apply_coda_safe_release_taper_preserves_trailing_fricative() -> None:
    import numpy as np
    from vocal_composer import apply_coda_safe_release_taper

    sr = 16_000
    n = int(0.8 * sr)
    t = np.arange(n, dtype=np.float64) / sr
    sig = np.zeros(n, dtype=np.float64)
    # Voiced vowel 0.0-0.35s, quiet gap, then trailing /s/ fricative burst (3.5 kHz) 0.42-0.52s
    sig[(t >= 0.0) & (t < 0.35)] = 0.4 * np.sin(2.0 * np.pi * 220.0 * t[(t >= 0.0) & (t < 0.35)])
    coda_mask = (t >= 0.42) & (t < 0.52)
    sig[coda_mask] = 0.12 * np.sin(2.0 * np.pi * 3500.0 * t[coda_mask])

    tapered = apply_coda_safe_release_taper(sig, sr, fade_sec=0.14)
    assert tapered.shape == sig.shape
    # Coda fricative energy at 0.42-0.52s must be preserved untouched
    assert np.allclose(tapered[coda_mask], sig[coda_mask], atol=1e-9)
    # Final samples after taper reach exact silence
    assert np.allclose(tapered[-int(0.05 * sr) :], 0.0)


def test_passes_cadence_pitch_gate_pat019() -> None:
    from vocal_composer import passes_cadence_pitch_gate

    assert passes_cadence_pitch_gate(12.0, 10.5) is True
    assert passes_cadence_pitch_gate(18.0, 15.0) is True
    # Rejects v45_sirwill_full4v_master sustained "me" (25.2c MAE on v1_p2)
    assert passes_cadence_pitch_gate(11.0, 25.2) is False
    assert passes_cadence_pitch_gate(19.5, 9.0) is False
    assert passes_cadence_pitch_gate(float("nan"), 8.0) is False
    assert passes_cadence_pitch_gate(-1.0, 8.0) is False


def test_pat021_refined_sibilant_comma_only_and_ing_preserved() -> None:
    from vocal_composer import insert_sibilant_vowel_micro_rests, sanitize_svs_diction_hazards

    # Refinement B: duplicated slurred "-ing" stays intact (no "Shake"+"ing" split)
    slurred = [
        {"text": "Glowing", "pitch": 60, "duration": 0.5, "note_type": 2},
        {"text": "Glowing", "pitch": 62, "duration": 0.5, "note_type": 3},
        {"text": "Shaking", "pitch": 64, "duration": 0.4, "note_type": 2},
        {"text": "Shaking", "pitch": 62, "duration": 0.4, "note_type": 3},
    ]
    cleaned = sanitize_svs_diction_hazards(slurred)
    assert [(n["text"], n["note_type"]) for n in cleaned] == [
        ("Glowing", 2),
        ("Glowing", 3),
        ("Shaking", 2),
        ("Shaking", 3),
    ]

    # Refinement A: explicit comma/semicolon and sibilants trigger 130 ms <SP>;
    # ordinary t/d endings ("light on", "coat on") stay silky legato.
    phrase = [
        {"text": "set,", "pitch": 60, "duration": 0.5, "note_type": 2, "start_sec": 0.0},
        {"text": "and", "pitch": 62, "duration": 0.4, "note_type": 2, "start_sec": 0.5},
        {"text": "light", "pitch": 64, "duration": 0.5, "note_type": 2, "start_sec": 0.9},
        {"text": "on", "pitch": 62, "duration": 0.4, "note_type": 2, "start_sec": 1.4},
        {"text": "coat", "pitch": 60, "duration": 0.4, "note_type": 2, "start_sec": 1.8},
        {"text": "on", "pitch": 62, "duration": 0.4, "note_type": 2, "start_sec": 2.2},
    ]
    rested = insert_sibilant_vowel_micro_rests(phrase)
    assert [n["text"] for n in rested] == ["set,", "<SP>", "and", "light", "on", "coat", "on"]
    assert rested[1]["duration"] == pytest.approx(0.130)


def test_apply_agogic_rubato_lag_preserves_total_duration() -> None:
    from vocal_composer import apply_agogic_rubato_lag

    phrase = [
        {"text": "Porch", "pitch": 55, "duration": 0.5, "note_type": 2, "start_sec": 0.0},
        {"text": "light", "pitch": 57, "duration": 0.5, "note_type": 2, "start_sec": 0.5},
        {"text": "on", "pitch": 59, "duration": 1.0, "note_type": 2, "start_sec": 1.0},
    ]
    snapshot = copy.deepcopy(phrase)
    lagged = apply_agogic_rubato_lag(phrase, lag_ms=45.0, min_final_dur_sec=0.35)

    assert phrase == snapshot  # pure non-mutating
    assert [n["text"] for n in lagged] == ["<SP>", "Porch", "light", "on"]
    assert lagged[0]["pitch"] == 0
    assert lagged[0]["duration"] == pytest.approx(0.045, abs=1e-6)
    assert lagged[1]["start_sec"] == pytest.approx(0.045, abs=1e-4)
    assert lagged[-1]["duration"] == pytest.approx(0.955, abs=1e-6)
    assert sum(n["duration"] for n in lagged) == pytest.approx(sum(n["duration"] for n in phrase), abs=1e-6)

    # Extending an existing leading <SP>
    with_lead = [{"text": "<SP>", "pitch": 0, "duration": 0.1, "note_type": 1, "start_sec": 0.0}] + copy.deepcopy(phrase)
    for n in with_lead[1:]:
        n["start_sec"] = round(n["start_sec"] + 0.1, 4)
    ext = apply_agogic_rubato_lag(with_lead, lag_ms=45.0, min_final_dur_sec=0.35)
    assert [n["text"] for n in ext] == ["<SP>", "Porch", "light", "on"]
    assert ext[0]["duration"] == pytest.approx(0.145, abs=1e-6)
    assert ext[-1]["duration"] == pytest.approx(0.955, abs=1e-6)
    assert sum(n["duration"] for n in ext) == pytest.approx(sum(n["duration"] for n in with_lead), abs=1e-6)

    # Guard: short final note leaves phrase unchanged
    short = [{"text": "go", "pitch": 60, "duration": 0.36, "note_type": 2}]
    assert apply_agogic_rubato_lag(short, lag_ms=45.0, min_final_dur_sec=0.35) == short


def test_apply_intra_phrase_elastic_rubato_conservation_and_weighting() -> None:
    from vocal_composer import apply_intra_phrase_elastic_rubato

    phrase = [
        {"text": "The", "pitch": 55, "duration": 0.40, "note_type": 2, "start_sec": 0.0},
        {"text": "porch", "pitch": 57, "duration": 0.50, "note_type": 2, "start_sec": 0.40},
        {"text": "light", "pitch": 59, "duration": 0.80, "note_type": 2, "start_sec": 0.90},
        {"text": "<SP>", "pitch": 0, "duration": 0.15, "note_type": 1, "start_sec": 1.70},
        {"text": "is", "pitch": 57, "duration": 0.40, "note_type": 2, "start_sec": 1.85},
        {"text": "on", "pitch": 55, "duration": 0.40, "note_type": 2, "start_sec": 2.25},
        {"text": "still", "pitch": 55, "duration": 0.75, "note_type": 2, "start_sec": 2.65},
    ]
    snapshot = copy.deepcopy(phrase)
    rub = apply_intra_phrase_elastic_rubato(
        phrase,
        anchor_stretch=1.18,
        function_compress=0.86,
        min_note_sec=0.18,
    )

    # Pure non-mutating deep copy.
    assert phrase == snapshot
    # <SP> rest duration untouched.
    assert rub[3]["text"] == "<SP>"
    assert rub[3]["duration"] == pytest.approx(0.15, abs=1e-6)
    # Exact total phrase duration and sung duration conservation (0.000 ms drift).
    orig_total = sum(n["duration"] for n in phrase)
    new_total = sum(n["duration"] for n in rub)
    assert new_total == pytest.approx(orig_total, abs=1e-6)
    orig_sung = sum(n["duration"] for n in phrase if n["text"] != "<SP>")
    new_sung = sum(n["duration"] for n in rub if n["text"] != "<SP>")
    assert new_sung == pytest.approx(orig_sung, abs=1e-6)
    # Function words compressed relative to content anchor words.
    assert rub[0]["duration"] < phrase[0]["duration"]  # "The"
    assert rub[4]["duration"] < phrase[4]["duration"]  # "is"
    assert rub[2]["duration"] > phrase[2]["duration"]  # longest interior climax "light" (1.18 * 1.06)
    # Monotonic start_sec preserved.
    for i in range(1, len(rub)):
        assert rub[i]["start_sec"] == pytest.approx(rub[i - 1]["start_sec"] + rub[i - 1]["duration"], abs=1e-3)
    # All sung notes >= min_note_sec.
    assert all(n["duration"] >= 0.18 for n in rub if n["text"] != "<SP>")


def test_apply_intra_phrase_elastic_rubato_lag_emphasis_and_ultrashort() -> None:
    from vocal_composer import apply_intra_phrase_elastic_rubato

    phrase = [
        {"text": "to", "pitch": 60, "duration": 0.40, "note_type": 2, "start_sec": 0.0},
        {"text": "home", "pitch": 62, "duration": 0.50, "note_type": 2, "start_sec": 0.40, "emphasis": True},
        {"text": "now", "pitch": 64, "duration": 0.90, "note_type": 2, "start_sec": 0.90},
    ]
    lagged = apply_intra_phrase_elastic_rubato(
        phrase,
        anchor_stretch=1.18,
        function_compress=0.86,
        min_note_sec=0.18,
        phrase_onset_lag_sec=0.045,
    )
    assert lagged[0]["text"] == "<SP>"
    assert lagged[0]["duration"] == pytest.approx(0.045, abs=1e-6)
    assert lagged[1]["start_sec"] == pytest.approx(0.045, abs=1e-4)
    assert sum(n["duration"] for n in lagged) == pytest.approx(sum(n["duration"] for n in phrase), abs=1e-6)
    assert lagged[2]["duration"] > phrase[1]["duration"]  # emphasis boosted

    # Ultra-short phrase: total sung < count * min_note_sec -> degrades proportionally, still conserves sum.
    tiny = [
        {"text": "a", "pitch": 60, "duration": 0.10, "note_type": 2},
        {"text": "light", "pitch": 62, "duration": 0.10, "note_type": 2},
        {"text": "on", "pitch": 64, "duration": 0.10, "note_type": 2},
    ]
    tiny_out = apply_intra_phrase_elastic_rubato(tiny, min_note_sec=0.18)
    assert sum(n["duration"] for n in tiny_out) == pytest.approx(0.30, abs=1e-6)
    assert tiny_out[1]["duration"] > tiny_out[0]["duration"]

    # Word/duration_sec dict format support & all-rest no-op.
    syls = [
        {"word": "the", "pitch": 55, "duration_sec": 0.3, "note_type": 2},
        {"word": "road", "pitch": 57, "duration_sec": 0.7, "note_type": 2},
    ]
    syl_out = apply_intra_phrase_elastic_rubato(syls)
    assert sum(n["duration_sec"] for n in syl_out) == pytest.approx(1.0, abs=1e-6)
    assert syl_out[1]["duration_sec"] > syl_out[0]["duration_sec"]

    rests = [{"text": "<SP>", "pitch": 0, "duration": 0.5, "note_type": 1}]
    assert apply_intra_phrase_elastic_rubato(rests) == rests


def test_audit_prompt_tier_sustained_real_v3_numbers_and_zero_numpy() -> None:
    import subprocess
    import sys
    from vocal_composer import audit_prompt_tier_sustained

    # Real v3 Tier A patter prompt: 13 words over 6.61 s (mean ~0.51 s, 1.97 wps) -> FAIL
    step_a = 6.61 / 13.0
    tier_a = [(f"w{i}", i * step_a, (i + 1) * step_a) for i in range(13)]
    res_a = audit_prompt_tier_sustained(tier_a)
    assert res_a["verdict"] == "FAIL"
    assert "FAST_PATTER_PROMPT" in res_a["reasons"]
    assert res_a["word_count"] == 13
    assert res_a["span_sec"] == pytest.approx(6.61, abs=1e-3)
    assert res_a["mean_word_dur_sec"] == pytest.approx(0.5085, abs=1e-3)
    assert res_a["words_per_sec"] == pytest.approx(1.9667, abs=1e-3)

    # Real v3 Tier B sustained prompt: 5 words over 6.82 s (mean ~1.36 s, 0.73 wps) -> PASS
    step_b = 6.82 / 5.0
    tier_b = [(f"s{i}", i * step_b, (i + 1) * step_b) for i in range(5)]
    res_b = audit_prompt_tier_sustained(tier_b)
    assert res_b["verdict"] == "PASS"
    assert res_b["reasons"] == []
    assert res_b["word_count"] == 5
    assert res_b["span_sec"] == pytest.approx(6.82, abs=1e-3)
    assert res_b["mean_word_dur_sec"] == pytest.approx(1.364, abs=1e-3)
    assert res_b["words_per_sec"] == pytest.approx(0.7331, abs=1e-3)

    # Empty / invalid spans -> FAIL EMPTY_PROMPT
    empty_res = audit_prompt_tier_sustained([("<SP>", 0.0, 0.5), ("bad", 1.0, 1.0)])
    assert empty_res["verdict"] == "FAIL"
    assert empty_res["reasons"] == ["EMPTY_PROMPT"]
    assert empty_res["word_count"] == 0

    # Lazy export from vocal_critic stays strictly zero-NumPy.
    code = (
        "import sys, vocal_critic; "
        "assert 'numpy' not in sys.modules; "
        "res = vocal_critic.audit_prompt_tier_sustained([('hold', 0.0, 1.4)]); "
        "assert res['verdict'] == 'PASS'; "
        "assert 'numpy' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"stderr: {proc.stderr}"


def test_apply_swing_bounce_and_pocket_zero_drift_and_non_mutating() -> None:
    from vocal_composer import apply_swing_bounce_and_pocket

    notes = [
        {"text": "doo", "pitch": 60, "note_type": 2, "start_sec": 0.0, "duration": 0.30},
        {"text": "bah", "pitch": 62, "note_type": 2, "start_sec": 0.30, "duration": 0.30},
        {"text": "bop", "pitch": 64, "note_type": 2, "start_sec": 0.60, "duration": 0.30},
        {"text": "zee", "pitch": 65, "note_type": 2, "start_sec": 0.90, "duration": 0.30},
    ]
    orig_snapshot = [dict(n) for n in notes]
    orig_total = sum(n["duration"] for n in notes)

    out = apply_swing_bounce_and_pocket(notes, swing_ratio=1.67, pocket_rest_sec=0.045, min_note_sec=0.14)
    # Non-mutating
    assert notes == orig_snapshot
    # Zero total duration drift
    out_total = sum(n["duration"] for n in out)
    assert out_total == pytest.approx(orig_total, abs=1e-9)
    # Swung pair bounce + <SP> pocket rests inserted
    sp_rests = [n for n in out if n.get("text") == "<SP>"]
    assert len(sp_rests) >= 2
    assert all(r["pitch"] == 0 and r["note_type"] == 1 for r in sp_rests)
    # Recomputed sequential start_sec
    cur = 0.0
    for item in out:
        assert item["start_sec"] == pytest.approx(cur, abs=1e-9)
        cur += item["duration"]
    # Empty input returns empty list
    assert apply_swing_bounce_and_pocket([]) == []


def test_apply_jazz_tail_falloff_lowers_tail_f0_and_preserves_contract() -> None:
    """Sprint 50 PAT-040: phase-continuous tail fall-off lowers tail F0 and keeps core intact."""
    import numpy as np
    from vocal_composer import apply_jazz_tail_falloff

    sr = 44100
    t = np.arange(int(0.60 * sr), dtype=np.float64) / sr
    sine_64 = 0.5 * np.sin(2.0 * np.pi * 300.0 * t)
    orig = sine_64.copy()

    out = apply_jazz_tail_falloff(sine_64, sr=sr, falloff_cents=-120.0, tail_sec=0.12)
    assert len(out) == len(sine_64)
    assert out.dtype == np.float64
    # Input not mutated
    assert np.array_equal(sine_64, orig)
    # Steady core well before tail stays untouched
    core_end = int(0.40 * sr)
    assert np.allclose(out[:core_end], sine_64[:core_end], atol=1e-12)

    # Tail F0 via mean inter-zero-crossing period in the last 60 ms should drop noticeably below 300 Hz
    tail_seg = out[-int(0.06 * sr) :]
    zc_idx = np.where((tail_seg[:-1] <= 0.0) & (tail_seg[1:] > 0.0))[0]
    assert len(zc_idx) >= 5
    est_f0 = float(sr / np.mean(np.diff(zc_idx)))
    assert est_f0 < 292.0

    # float32 dtype preservation
    sine_32 = sine_64.astype(np.float32)
    out_32 = apply_jazz_tail_falloff(sine_32, sr=sr, falloff_cents=-62.0, tail_sec=0.105)
    assert out_32.dtype == np.float32
    assert len(out_32) == len(sine_32)


def test_apply_jazz_tail_falloff_noops() -> None:
    """Sprint 50 PAT-040: short, silent, small-falloff, and invalid-sr inputs return clean copies."""
    import numpy as np
    from vocal_composer import apply_jazz_tail_falloff

    sr = 44100
    t = np.arange(int(0.50 * sr), dtype=np.float64) / sr
    tone = 0.4 * np.sin(2.0 * np.pi * 220.0 * t)

    # Small falloff (< 1 cent)
    r_small = apply_jazz_tail_falloff(tone, sr=sr, falloff_cents=-0.5)
    assert np.array_equal(r_small, tone)
    assert r_small is not tone

    # Invalid sr
    r_sr = apply_jazz_tail_falloff(tone, sr=0, falloff_cents=-62.0)
    assert np.array_equal(r_sr, tone)

    # Too short (< 0.30 s)
    short = tone[: int(0.15 * sr)]
    r_short = apply_jazz_tail_falloff(short, sr=sr, falloff_cents=-62.0)
    assert np.array_equal(r_short, short)

    # Silent
    silent = np.zeros(int(0.50 * sr), dtype=np.float64)
    r_silent = apply_jazz_tail_falloff(silent, sr=sr, falloff_cents=-62.0)
    assert np.array_equal(r_silent, silent)
    assert r_silent is not silent
