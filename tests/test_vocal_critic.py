"""Tests for vocal_critic (Pre-GPU preflight, zero-bias-subtraction pitch truth, anti-EKG flow,
backing consonance, 5-pillar Eyes+Ears scoring, visual SVG sheet, and real CLI entrypoint).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np
import pytest

from vocal_critic import (
    audit_score_preflight,
    audit_vocal_performance,
    build_diff_musicxml,
    compute_backing_consonance_and_mode,
    compute_flow_and_timbre_tells,
    compute_uncorrected_pitch_truth,
    detect_key_mode_from_text,
    extract_f0_yin_10ms,
    run_sheet_diff_audit,
    score_five_pillars,
)
from vocal_critic.lever_ledger import append_sheet_diff_to_ledger, summarize_lever_ledger
from vocal_composer import ChordEventSpec, PhraseSpec, VocalNoteSpec, VocalScoreIR


def _write_pcm16_wav(path: Path, mono: np.ndarray, sr: int = 44_100) -> None:
    clipped = np.clip(mono, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _synth_sung_wav(notes: list[tuple[float, float, int]], total_sec: float, sr: int = 44_100,
                    detune_cents: float = 0.0, vib_cents: float = 34.0, noise_level: float = 0.0) -> np.ndarray:
    """Synthesize realistic harmonic vocal test tones (20 glottal harmonics + onset scoop + vibrato + >10 kHz air)."""
    n_tot = int(round(total_sec * sr))
    out = np.zeros(n_tot, dtype=np.float64)
    rng = np.random.default_rng(42)
    for st, dur, midi in notes:
        ia = int(round(st * sr))
        n = int(round(dur * sr))
        ib = min(n_tot, ia + n)
        if ib <= ia:
            continue
        t = np.arange(ib - ia, dtype=np.float64) / sr
        f0 = 440.0 * (2.0 ** (((midi - 69.0) * 100.0 + detune_cents) / 1200.0))
        # Natural gospel onset scoop (-140c -> 0c over first 120 ms on held notes) + blooming vibrato
        scoop = (-140.0 * np.exp(-t / 0.055)) if dur >= 0.50 else 0.0
        vib_env = np.clip((t - 0.14) / 0.16, 0.0, 1.0)
        inst_f = f0 * (2.0 ** ((scoop + vib_cents * vib_env * np.sin(2.0 * math.pi * 5.4 * t)) / 1200.0))
        ph = 2.0 * math.pi * np.cumsum(inst_f) / sr
        sig = np.zeros_like(t)
        # Glottal harmonic comb up to ~7 kHz with warm vowel formant rolloff (keeps 2-7 kHz harmonic, low SFM)
        for k in range(1, 24):
            fk = k * f0
            if fk > 7500.0:
                break
            amp = (1.0 / (k ** 1.15)) * (1.0 + 0.8 * math.exp(-((fk - 2700.0) / 650.0) ** 2))
            sig += amp * np.sin(k * ph)
        sig /= max(1e-6, float(np.max(np.abs(sig))))
        # High-frequency breath air strictly above 10 kHz (two-step diff high-pass)
        raw_air = rng.standard_normal(len(t) + 2)
        hi_air = (raw_air[2:] - 2.0 * raw_air[1:-1] + raw_air[:-2]) * 0.020
        env = np.minimum(1.0, t / 0.025) * np.minimum(1.0, (t[-1] - t + 1e-6) / 0.035)
        out[ia:ib] += (sig + hi_air) * env * 0.48
    if noise_level > 0.0:
        out += rng.standard_normal(n_tot) * noise_level
    return out


def _synth_chord_backing(chords: list[tuple[float, float, list[int]]], total_sec: float, sr: int = 44_100) -> np.ndarray:
    n_tot = int(round(total_sec * sr))
    out = np.zeros(n_tot, dtype=np.float64)
    for st, dur, midis in chords:
        ia = int(round(st * sr))
        ib = min(n_tot, ia + int(round(dur * sr)))
        if ib <= ia:
            continue
        t = np.arange(ib - ia, dtype=np.float64) / sr
        env = np.minimum(1.0, t / 0.02) * np.exp(-t / max(0.8, dur * 0.9))
        for m in midis:
            f = 440.0 * (2.0 ** ((m - 69.0) / 12.0))
            out[ia:ib] += (0.22 * np.sin(2.0 * math.pi * f * t) + 0.08 * np.sin(4.0 * math.pi * f * t)) * env
    return out


def test_preflight_passes_breathing_v2_score() -> None:
    score = {
        "title": "Breathing Soul Standard",
        "key": "Dm9 -> Gm9 -> C13 -> Fmaj9",
        "total_sec": 14.0,
        "phrases": [
            {
                "pid": "V1", "singer": "solomon", "role": "solo",
                "start_sec": 1.0, "end_sec": 5.5,
                "lyrics": "Stay where the warm light falls",
                "sembridge_notes": [
                    {"text": "stay", "pitch": 60, "duration": 1.25, "note_type": 2},
                    {"text": "where", "pitch": 58, "duration": 0.275, "note_type": 2},
                    {"text": "the", "pitch": 55, "duration": 0.25, "note_type": 2},
                    {"text": "warm", "pitch": 62, "duration": 0.95, "note_type": 2},
                    {"text": "light", "pitch": 60, "duration": 0.425, "note_type": 2},
                    {"text": "falls", "pitch": 55, "duration": 1.35, "note_type": 2},
                ],
            },
            {
                "pid": "V2", "singer": "celeste", "role": "solo",
                "start_sec": 7.0, "end_sec": 11.4,
                "lyrics": "Hold on through the night",
                "sembridge_notes": [
                    {"text": "hold", "pitch": 60, "duration": 0.95, "note_type": 2},
                    {"text": "on", "pitch": 63, "duration": 1.05, "note_type": 2},
                    {"text": "through", "pitch": 61, "duration": 0.275, "note_type": 2},
                    {"text": "the", "pitch": 63, "duration": 0.25, "note_type": 2},
                    {"text": "night", "pitch": 65, "duration": 1.45, "note_type": 2},
                ],
            },
        ],
    }
    rep = audit_score_preflight(score)
    assert rep.verdict == "PASS"
    assert rep.key_mode == "minor_blues"
    assert rep.score_0_100 >= 95.0
    assert rep.metrics["mean_syl_per_phrase"] <= 6.0


def test_preflight_catches_cramped_major_and_harmony_clash() -> None:
    cramped_notes = [{"text": f"w{i}", "pitch": 60 + (i % 3), "duration": 0.35, "note_type": 2} for i in range(11)]
    clash_harm = [{"text": f"w{i}", "pitch": 61 + (i % 3), "duration": 0.35, "note_type": 2} for i in range(11)]
    score = {
        "title": "Cramped Clashing Duet",
        "key": "F Major",
        "total_sec": 10.0,
        "phrases": [
            {"pid": "P1", "singer": "celeste", "role": "harmony_lead", "start_sec": 0.5, "end_sec": 4.35, "sembridge_notes": cramped_notes},
            {"pid": "P1_h", "singer": "solomon", "role": "harmony_support", "harmony_of": "P1", "start_sec": 0.5, "end_sec": 4.35, "sembridge_notes": clash_harm},
        ],
    }
    rep = audit_score_preflight(score)
    codes = {i.code for i in rep.issues}
    assert rep.verdict == "FAIL"
    assert rep.key_mode == "major"
    assert "CRAMPED_SYLLABLE_DENSITY" in codes
    assert "MONOTONE_RHYTHM" in codes
    assert "HARMONY_INTERVAL_CLASH" in codes


def test_zero_bias_subtraction_catches_75c_flat_major_singing(tmp_path: Path) -> None:
    """Proves vocal_critic NEVER hides -75c flat singing behind bias-subtracted NARPA."""
    notes = [
        (0.50, 0.20, 57),  # quick swung pickup A3
        (0.72, 1.10, 60),  # held C4
        (1.86, 0.19, 62),  # quick pickup D4
        (2.08, 0.19, 60),  # quick pickup C4
        (2.30, 1.15, 62),  # held D4
        (3.50, 0.19, 64),  # quick pickup E4
        (3.72, 1.35, 65),  # held F4
    ]
    score = {
        "title": "F Major Intonation Test",
        "key": "F Major",
        "total_sec": 6.0,
        "phrases": [{
            "pid": "P1", "singer": "solomon", "role": "solo", "start_sec": 0.5, "end_sec": 5.07,
            "sembridge_notes": [
                {"text": "oh", "pitch": 57, "duration": 0.20, "note_type": 2},
                {"text": "warm", "pitch": 60, "duration": 1.10, "note_type": 2},
                {"text": "the", "pitch": 62, "duration": 0.19, "note_type": 2},
                {"text": "bright", "pitch": 60, "duration": 0.19, "note_type": 2},
                {"text": "sun", "pitch": 62, "duration": 1.15, "note_type": 2},
                {"text": "shines", "pitch": 64, "duration": 0.19, "note_type": 2},
                {"text": "now", "pitch": 65, "duration": 1.35, "note_type": 2},
            ],
        }],
    }
    backing = _synth_chord_backing([(0.0, 6.0, [41, 45, 48, 53, 57, 60])], 6.0)
    voc_intune = _synth_sung_wav(notes, 6.0, detune_cents=0.0, vib_cents=34.0)
    voc_flat75 = _synth_sung_wav(notes, 6.0, detune_cents=-75.0, vib_cents=34.0)

    p_back = tmp_path / "backing.wav"
    p_good = tmp_path / "good.wav"
    p_flat = tmp_path / "flat75.wav"
    _write_pcm16_wav(p_back, backing)
    _write_pcm16_wav(p_good, voc_intune)
    _write_pcm16_wav(p_flat, voc_flat75)

    svg_good = tmp_path / "good.svg"
    rep_good = audit_vocal_performance(
        vocal_wav=p_good, backing_wav=p_back, score=score, out_svg=svg_good, use_fcpe=False,
    )
    rep_flat = audit_vocal_performance(
        vocal_wav=p_flat, backing_wav=p_back, score=score, use_fcpe=False,
    )

    assert abs(rep_good.metrics["abs_median_c"]) < 15.0
    assert rep_good.metrics["abs_arpa_25c"] >= 85.0
    assert rep_good.verdict == "PASS"
    assert svg_good.exists() and "<polyline" in svg_good.read_text(encoding="utf-8")

    # The -75c flat take MUST be caught as MAJOR_OUT_OF_TUNE and FAIL!
    assert rep_flat.metrics["abs_median_c"] < -55.0
    assert "MAJOR_OUT_OF_TUNE" in rep_flat.flags
    assert rep_flat.verdict == "FAIL"
    assert rep_flat.score_0_100 < rep_good.score_0_100 - 20.0


def test_key_mode_detection() -> None:
    assert detect_key_mode_from_text("F Major / D minor") == "major"
    assert detect_key_mode_from_text("Dm9 -> Gm9 -> C13 -> Fmaj9") == "minor_blues"
    assert detect_key_mode_from_text("Fm9 -> Bbm7 -> Eb13 -> Abmaj9") == "minor_blues"
    assert detect_key_mode_from_text("Bbmaj9 Gospel Ballad") == "major"


def test_five_pillar_scoring_catches_metallic_and_robotic_ears() -> None:
    clean_phys = {
        "plateau_frac": 0.72, "vibrato_ribbon_std_c": 24.0, "ekg_spike_rate": 1.1,
        "mean_syl_per_phrase": 7.2, "abs_median_c": -12.0, "abs_mae_c": 22.0,
        "abs_sour_gt55c": 5.0, "interval_corr": 0.96, "air_db": -19.0, "sfm_2_7k": 0.03,
    }
    score_ok, verd_ok, _, flags_ok, _ = score_five_pillars(
        physics=clean_phys, key_mode="minor_blues", assembled_per_pct=1.0,
        ear={"available": True, "pair_logodds": 0.08, "q_natural": 1.25, "q_clean": -0.90},
        clap={"available": True, "zs_voc": -0.22},
        eye={"available": True, "parsed": True, "overall": 5.5},
    )
    assert verd_ok == "PASS" and score_ok >= 80.0 and flags_ok == []

    score_met, verd_met, _, flags_met, _ = score_five_pillars(
        physics=clean_phys, key_mode="minor_blues", assembled_per_pct=1.0,
        ear={"available": True, "pair_logodds": -0.06, "q_natural": -0.10, "q_clean": -1.94},
        clap={"available": True, "zs_voc": -0.45},
        eye={"available": True, "parsed": True, "overall": 3.0},
    )
    assert verd_met == "FAIL"
    assert "METALLIC_ARTIFACT" in flags_met
    assert "EAR_ROBOTIC_OR_WEAK" in flags_met
    assert score_met < 55.0


def test_cli_preflight_and_audit_real_entrypoint(tmp_path: Path) -> None:
    """Real subprocess boundary proof invoking `python -m vocal_critic preflight` and `audit`."""
    score = {
        "title": "CLI Smoke Test",
        "key": "Dm9",
        "total_sec": 6.0,
        "phrases": [{
            "pid": "P1", "singer": "solomon", "role": "solo", "start_sec": 0.5, "end_sec": 4.95,
            "sembridge_notes": [
                {"text": "stay", "pitch": 60, "duration": 1.20, "note_type": 2},
                {"text": "where", "pitch": 58, "duration": 0.20, "note_type": 2},
                {"text": "the", "pitch": 55, "duration": 0.19, "note_type": 2},
                {"text": "warm", "pitch": 62, "duration": 1.05, "note_type": 2},
                {"text": "light", "pitch": 60, "duration": 0.21, "note_type": 2},
                {"text": "falls", "pitch": 57, "duration": 1.35, "note_type": 2},
            ],
        }],
    }
    p_sc = tmp_path / "score.json"
    p_sc.write_text(json.dumps(score), encoding="utf-8")
    p_voc = tmp_path / "voc.wav"
    _write_pcm16_wav(
        p_voc,
        _synth_sung_wav(
            [(0.50, 1.20, 60), (1.72, 0.20, 58), (1.94, 0.19, 55), (2.16, 1.05, 62), (3.24, 0.21, 60), (3.48, 1.35, 57)],
            6.0, vib_cents=34.0,
        ),
    )

    env_path = str(Path(__file__).resolve().parents[1] / "src")
    res_pre = subprocess.run(
        [sys.executable, "-m", "vocal_critic", "preflight", "--score", str(p_sc)],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
        env={**dict(__import__("os").environ), "PYTHONPATH": env_path},
        timeout=30,
    )
    assert res_pre.returncode == 0, res_pre.stderr
    pre_d = json.loads(res_pre.stdout)
    assert pre_d["verdict"] == "PASS"

    p_svg = tmp_path / "out.svg"
    res_aud = subprocess.run(
        [sys.executable, "-m", "vocal_critic", "audit", "--vocal", str(p_voc), "--score", str(p_sc), "--svg", str(p_svg), "--no-fcpe"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
        env={**dict(__import__("os").environ), "PYTHONPATH": env_path},
        timeout=60,
    )
    assert res_aud.returncode == 0, res_aud.stderr
    aud_d = json.loads(res_aud.stdout)
    assert aud_d["verdict"] == "PASS"
    assert p_svg.exists()


def test_preflight_catches_sustained_chord_melody_clash_and_passes_clean_dm9() -> None:
    """Reproduces the Jubilee v2 Db4-over-Fmaj9 semitone clash and confirms clean Dm9 passes."""
    clashing_score = {
        "title": "Chord Clash Regression",
        "key": "F Major",
        "total_sec": 8.0,
        "chords": [
            {"start_sec": 0.0, "end_sec": 4.0, "name": "Bbm6"},
            {"start_sec": 4.0, "end_sec": 8.0, "name": "Fmaj9"},
        ],
        "phrases": [{
            "pid": "BR_2", "singer": "celeste", "role": "solo", "start_sec": 4.0, "end_sec": 7.6,
            "sembridge_notes": [
                {"text": "through", "pitch": 58, "duration": 0.28, "note_type": 2},
                {"text": "rain", "pitch": 61, "duration": 1.15, "note_type": 2},  # Db4 against Fmaj9 (C)!
                {"text": "and", "pitch": 60, "duration": 0.25, "note_type": 2},
                {"text": "heavy", "pitch": 61, "duration": 0.50, "note_type": 2},
                {"text": "stone", "pitch": 57, "duration": 1.42, "note_type": 2},
            ],
        }],
    }
    rep_bad = audit_score_preflight(clashing_score)
    assert rep_bad.verdict == "FAIL"
    assert rep_bad.metrics["severe_chord_clashes"] >= 2
    assert any(i.code == "CHORD_MELODY_CLASH" and i.severity == "FAIL" for i in rep_bad.issues)

    clean_dm9 = {
        "title": "Clean Dm9 Soul",
        "key": "Dm9 -> Gm9 -> C13 -> Fmaj9",
        "total_sec": 8.0,
        "chords": [
            {"start_sec": 0.0, "end_sec": 4.0, "name": "Dm9"},
            {"start_sec": 4.0, "end_sec": 8.0, "name": "Gm9"},
        ],
        "phrases": [{
            "pid": "V1", "singer": "solomon", "role": "solo", "start_sec": 0.9, "end_sec": 5.28,
            "sembridge_notes": [
                {"text": "fog", "pitch": 53, "duration": 0.95, "note_type": 2},    # F3 (b3 of Dm9)
                {"text": "rolls", "pitch": 55, "duration": 0.28, "note_type": 2},
                {"text": "on", "pitch": 57, "duration": 0.25, "note_type": 2},     # A3 (5 of Dm9)
                {"text": "the", "pitch": 60, "duration": 0.25, "note_type": 2},    # C4 (b7 of Dm9)
                {"text": "wharf", "pitch": 57, "duration": 1.40, "note_type": 2},  # A3 (5 of Dm9, 9 of Gm9)
                {"text": "tonight", "pitch": 58, "duration": 1.25, "note_type": 2},  # Bb3 starts at 4.03s -> Gm9!
            ],
        }],
    }
    rep_ok = audit_score_preflight(clean_dm9)
    assert rep_ok.verdict == "PASS"
    assert rep_ok.metrics["chord_clashes"] == 0
    assert rep_ok.metrics["severe_chord_clashes"] == 0


def test_five_pillar_v2_catches_cancelled_major_mae_derailed_siren_and_chord_clash() -> None:
    """Verifies all 4 Jubilee v2 blind-spot fixes and hard-veto <=59.9 score cap."""
    base = {
        "plateau_frac": 0.72, "vibrato_ribbon_std_c": 24.0, "ekg_spike_rate": 1.1,
        "mean_syl_per_phrase": 6.0, "abs_median_c": -2.0, "abs_mae_c": 18.0,
        "abs_sour_gt55c": 4.0, "interval_corr": 0.97, "air_db": -19.0, "sfm_2_7k": 0.03,
        "broken_phrase_count": 0,
    }
    # 1. Cancelled +/- errors in Major (median -2c, MAE 41c!)
    sc, verd, _, fl, _ = score_five_pillars(physics={**base, "abs_mae_c": 41.0}, key_mode="major")
    assert verd == "FAIL" and "MAJOR_OUT_OF_TUNE" in fl and sc <= 59.9

    # 2. Derailed melody tracking (interval_corr = 0.37)
    sc, verd, _, fl, _ = score_five_pillars(physics={**base, "interval_corr": 0.37}, key_mode="minor_blues")
    assert verd == "FAIL" and "MELODY_DERAILED" in fl and sc <= 59.9

    # 3. Excessive siren vibrato wobble (45.5c)
    sc, verd, _, fl, _ = score_five_pillars(physics={**base, "vibrato_ribbon_std_c": 45.5}, key_mode="minor_blues")
    assert verd == "FAIL" and "SIREN_VIBRATO" in fl and sc <= 59.9

    # 4. Severe score-vs-chord minor-2nd clash propagated from preflight
    sc, verd, _, fl, _ = score_five_pillars(physics=base, key_mode="major", severe_chord_clashes=2)
    assert verd == "FAIL" and "HARMONIC_CLASH" in fl and sc <= 59.9

    # 5. Pairwise A/B loss vs studio champion (-0.094)
    sc, verd, _, fl, _ = score_five_pillars(
        physics=base, key_mode="minor_blues",
        ear={"available": True, "pair_logodds": -0.094, "q_natural": 1.25, "q_clean": -0.56},
    )
    assert "EAR_ROBOTIC_OR_WEAK" in fl


def test_preflight_v3_textbook_craft_and_section_ear_veto() -> None:
    """Verifies all v3 textbook melodic-craft gates + SECTION_EAR_FAIL / COMPOSITION_CRAFT_FAIL / SHEET_DIFF_BROKEN."""
    broken = {
        "title": "Broken Arpeggio Pilot",
        "key": "Dm9",
        "bpm": 72.0,
        "t0_sec": 0.50,
        "total_sec": 28.0,
        "chords": [
            {"start_sec": 0.50, "end_sec": 28.0, "name": "Dm9", "bass_midi": 38, "voicing_midis": [52, 53, 57, 60]},
        ],
        "phrases": [
            {
                "pid": f"P{pi + 1}",
                "singer": "solomon",
                "role": "solo",
                "start_sec": 1.66 + pi * (8 * (60.0 / 72.0)),
                "end_sec": 6.28 + pi * (8 * (60.0 / 72.0)),
                "sembridge_notes": [
                    {"text": "cold", "pitch": 50, "duration": 1.14, "note_type": 2, "stress": "primary"},
                    {"text": "horn", "pitch": 53, "duration": 0.94, "note_type": 2},
                    {"text": "blows", "pitch": 57, "duration": 1.18, "note_type": 2},
                    {"text": "far", "pitch": 65, "duration": 0.93, "note_type": 2},
                    {"text": "out", "pitch": 57, "duration": 0.43, "note_type": 2},
                ],
            }
            for pi in range(4)
        ],
    }
    rep = audit_score_preflight(broken)
    codes = {i.code for i in rep.issues}
    assert rep.verdict == "FAIL"
    assert "ARPEGGIO_MELODY" in codes
    assert "CONSECUTIVE_LEAPS_SPAN" in codes
    assert "OVER_STRETCHED_DRAWL" in codes
    assert "VOICING_SEMITONE_CLASH" in codes
    assert "OFF_GRID_RHYTHM" in codes
    assert "WIDE_LEAP_SEMBRIDGE_RISK" in codes

    base = {
        "plateau_frac": 0.72, "vibrato_ribbon_std_c": 24.0, "ekg_spike_rate": 1.1,
        "mean_syl_per_phrase": 6.0, "abs_median_c": -4.0, "abs_mae_c": 18.0,
        "abs_sour_gt55c": 4.0, "interval_corr": 0.96, "air_db": -19.0, "sfm_2_7k": 0.03,
        "broken_phrase_count": 0,
    }
    sc, verd, _, fl, _ = score_five_pillars(
        physics=base,
        key_mode="minor_blues",
        preflight_report=rep.to_dict(),
        sheet_diff={"verdict": "FAIL", "metrics": {"wrong_pitch_pct": 35.0, "warble_split_ratio": 1.85}},
        ear={"available": True, "pair_logodds": 0.03, "q_natural": 1.10, "q_clean": -0.60},
        section_ears={
            "verse1": {"available": True, "pair_logodds": -0.25},
            "chorus": {"available": True, "pair_logodds": -0.19},
        },
    )
    assert verd == "FAIL"
    assert "SECTION_EAR_FAIL" in fl
    assert "COMPOSITION_CRAFT_FAIL" in fl
    assert "SHEET_DIFF_BROKEN" in fl
    assert sc <= 59.9


def test_vocal_score_ir_sheet_diff_cli_and_lever_ledger(tmp_path: Path) -> None:
    """End-to-end test of VocalScoreIR -> 100/100 v3 preflight -> MusicXML -> sheet-diff CLI -> lever ledger."""
    ir = VocalScoreIR(
        title="Algiers Unit Phrase",
        composer="Test",
        key="Dm9",
        bpm=82.0,
        swing_ratio=1.45,
        t0_sec=0.50,
        n_bars=4,
        voice="solomon",
        chords=[
            ChordEventSpec(bar=1, beat=1.0, duration_beats=4.0, symbol="Dm9", bass_midi=38, voicing_midis=[53, 57, 60, 64]),
            ChordEventSpec(bar=2, beat=1.0, duration_beats=2.0, symbol="Em7b5", bass_midi=40, voicing_midis=[55, 58, 62]),
            ChordEventSpec(bar=2, beat=3.0, duration_beats=2.0, symbol="A7b9", bass_midi=45, voicing_midis=[55, 58, 61, 64]),
            ChordEventSpec(bar=3, beat=1.0, duration_beats=4.0, symbol="Dm9", bass_midi=38, voicing_midis=[53, 57, 60, 64]),
        ],
        phrases=[
            PhraseSpec(
                pid="P1", section="A", singer="solomon", motif_role="A", anacrusis_beats=0.5,
                lyrics="cold wind calls out on the bay",
                notes=[
                    VocalNoteSpec(1, 1.0, 1.0, 53, "cold", stress="primary", role="guide_tone"),
                    VocalNoteSpec(1, 2.0, 0.5, 55, "wind", stress="unstressed", role="passing"),
                    VocalNoteSpec(1, 2.5, 0.5, 57, "calls", stress="secondary", role="chord_tone"),
                    VocalNoteSpec(1, 3.0, 1.0, 60, "out", stress="primary", role="guide_tone"),
                    VocalNoteSpec(1, 4.0, 0.5, 57, "on", stress="unstressed", role="chord_tone"),
                    VocalNoteSpec(1, 4.5, 0.5, 57, "the", stress="unstressed", role="chord_tone"),
                    VocalNoteSpec(2, 1.0, 2.0, 58, "bay", stress="primary", role="guide_tone"),
                ],
            ),
        ],
    )
    compiled = ir.compile_score()
    pf = audit_score_preflight(compiled)
    assert pf.verdict == "PASS"
    assert pf.score_0_100 == 100.0
    assert pf.metrics["on_grid_pct"] == 100.0
    assert pf.metrics["voicing_clashes"] == 0

    mxml = build_diff_musicxml(compiled, diff_report=None)
    assert '<score-partwise version="4.0">' in mxml
    assert "Tempo: 82 BPM (Swing feel)" in mxml
    assert "Em7b5" in mxml and "A7b9" in mxml

    # Synthesize matching in-tune vocal stem & run full sheet-diff + lever ledger + CLI smoke!
    syls = compiled["phrases"][0]["syllables"]
    wav_notes = [(s["start_sec"], s["duration_sec"], s["pitch"]) for s in syls]
    p_voc = tmp_path / "voc.wav"
    p_sc = tmp_path / "score.json"
    p_sc.write_text(json.dumps(compiled), encoding="utf-8")
    _write_pcm16_wav(p_voc, _synth_sung_wav(wav_notes, compiled["total_sec"], detune_cents=0.0, vib_cents=22.0))

    rep = run_sheet_diff_audit(
        vocal_wav=p_voc, score=compiled, out_dir=tmp_path / "sheet_out",
        stem="unit_sheet", use_basic_pitch=False, use_fcpe=False, render_png=False,
    )
    assert rep.verdict == "PASS"
    assert rep.metrics["pitch_match_pct"] >= 85.0
    assert rep.musicxml_path and Path(rep.musicxml_path).exists()

    ledger_p = tmp_path / "lever_matrix.json"
    ledger = append_sheet_diff_to_ledger(ledger_p, rep, track_id="unit_algiers", human_verdict="PASS")
    summary = summarize_lever_ledger(ledger)
    assert summary["n_tracks"] == 1
    assert summary["n_total_notes"] == len(syls)

    # Real CLI boundary test: `python -m vocal_critic sheet-diff`
    env_path = str(Path(__file__).resolve().parents[1] / "src")
    res_sd = subprocess.run(
        [
            sys.executable, "-m", "vocal_critic", "sheet-diff",
            "--vocal", str(p_voc), "--score", str(p_sc),
            "--out-dir", str(tmp_path / "cli_sheet"),
            "--no-basic-pitch", "--no-fcpe", "--no-png",
            "--ledger", str(tmp_path / "cli_ledger.json"),
            "--track-id", "cli_smoke",
        ],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
        env={**dict(__import__("os").environ), "PYTHONPATH": env_path},
        timeout=60,
    )
    assert res_sd.returncode == 0, res_sd.stderr
    cli_d = json.loads(res_sd.stdout)
    assert cli_d["verdict"] == "PASS"
    assert (tmp_path / "cli_ledger.json").exists()

    # Verify audit_vocal_performance wires sheet_diff + section_ears end-to-end
    aud_ok = audit_vocal_performance(
        vocal_wav=p_voc, score=compiled, use_fcpe=False, sheet_diff=rep.to_dict(),
    )
    assert aud_ok.sheet_diff_report is not None
    assert "SHEET_DIFF_BROKEN" not in aud_ok.flags

    aud_fail = audit_vocal_performance(
        vocal_wav=p_voc, score=compiled, use_fcpe=False,
        sheet_diff={"verdict": "FAIL", "flags": ["EXCESS_WRONG_PITCH"]},
        section_ears={"verse1": {"available": True, "pair_logodds": -0.25}},
    )
    assert aud_fail.verdict == "FAIL"
    assert "SHEET_DIFF_BROKEN" in aud_fail.flags
    assert "SECTION_EAR_FAIL" in aud_fail.flags


def test_sinc_varispeed_calibration_eliminates_flat_attractor_without_sfm_noise() -> None:
    """Proves Kaiser-sinc per-phrase varispeed corrects a -42c flat sung take to ~0c with zero SFM noise jump."""
    from vocal_critic.calibration import calibrate_vocal_sinc_varispeed
    from vocal_critic.physics import compute_flow_and_timbre_tells, compute_uncorrected_pitch_truth, extract_f0_10ms

    notes = [(0.60, 1.10, 60), (1.75, 1.00, 62), (2.80, 1.25, 64)]
    score = {
        "title": "Calibration Unit",
        "key": "C Major",
        "total_sec": 5.0,
        "phrases": [{
            "pid": "P1",
            "singer": "celeste",
            "start_sec": 0.60,
            "end_sec": 4.05,
            "syllables": [
                {"start_sec": 0.60, "duration_sec": 1.10, "pitch": 60, "word": "ah", "syl_text": "ah"},
                {"start_sec": 1.75, "duration_sec": 1.00, "pitch": 62, "word": "la", "syl_text": "la"},
                {"start_sec": 2.80, "duration_sec": 1.25, "pitch": 64, "word": "so", "syl_text": "so"},
            ],
            "sembridge_notes": [
                {"text": "ah", "pitch": 60, "duration": 1.10, "note_type": 2},
                {"text": "la", "pitch": 62, "duration": 1.00, "note_type": 2},
                {"text": "so", "pitch": 64, "duration": 1.25, "note_type": 2},
            ],
        }],
    }
    sr = 44_100
    raw_wav = _synth_sung_wav(notes, 5.0, detune_cents=-42.0, vib_cents=18.0)
    f0_raw = extract_f0_10ms(raw_wav, sr, use_fcpe=False)
    truth_raw = compute_uncorrected_pitch_truth(f0_raw, score["phrases"])
    tells_raw = compute_flow_and_timbre_tells(f0_raw, raw_wav, sr)
    assert truth_raw["abs_median_c"] < -35.0

    cal_wav, cal_score, receipts = calibrate_vocal_sinc_varispeed(raw_wav, sr, score, use_fcpe=False)
    f0_cal = extract_f0_10ms(cal_wav, sr, use_fcpe=False)
    truth_cal = compute_uncorrected_pitch_truth(f0_cal, cal_score["phrases"])
    tells_cal = compute_flow_and_timbre_tells(f0_cal, cal_wav, sr)

    assert len(receipts) == 1
    assert abs(truth_cal["abs_median_c"]) < 5.0
    assert truth_cal["abs_arpa_25c"] > 80.0
    assert tells_cal["sfm_2_7k"] <= tells_raw["sfm_2_7k"] + 0.005


def test_preflight_catches_function_word_melisma_apostrophe_poison_and_overlong_span() -> None:
    """Regression test for Wave 1 Amazing Grace prosody/inflection defects caught by AI Studio & sheet-diff."""
    bad_score = {
        "title": "Legacy Broken Prosody",
        "key": "Bb Major",
        "bpm": 66.0,
        "time_signature": "3/4",
        "t0_sec": 0.50,
        "total_sec": 18.0,
        "phrases": [{
            "pid": "v1_p1",
            "singer": "celeste",
            "role": "solo",
            "anacrusis_beats": 1.0,
            "start_sec": 2.3182,
            "end_sec": 12.50,
            "syllables": [
                {"word": "amazing", "syl_text": "A-", "pitch": 53, "start_sec": 2.32, "duration_sec": 0.91, "note_type": 2},
                {"word": "amazing", "syl_text": "-ma-", "pitch": 58, "start_sec": 3.23, "duration_sec": 1.82, "note_type": 3},
                {"word": "amazing", "syl_text": "-zing", "pitch": 62, "start_sec": 5.05, "duration_sec": 0.45, "note_type": 3},
                {"word": "amazing", "syl_text": "", "pitch": 58, "start_sec": 5.50, "duration_sec": 0.45, "note_type": 3},
                {"word": "was", "syl_text": "was", "pitch": 65, "start_sec": 5.95, "duration_sec": 0.45, "note_type": 2},
                {"word": "was", "syl_text": "", "pitch": 62, "start_sec": 6.40, "duration_sec": 0.45, "note_type": 3},
                {"word": "wed", "syl_text": "we'd", "pitch": 62, "start_sec": 6.85, "duration_sec": 0.91, "note_type": 2},
                {"word": "begun", "syl_text": "begun", "pitch": 58, "start_sec": 7.76, "duration_sec": 1.82, "note_type": 2},
            ],
            "sembridge_notes": [
                {"text": "amazing", "pitch": 53, "duration": 0.91, "note_type": 2},
                {"text": "amazing", "pitch": 58, "duration": 1.82, "note_type": 3},
                {"text": "amazing", "pitch": 62, "duration": 0.45, "note_type": 3},
                {"text": "amazing", "pitch": 58, "duration": 0.45, "note_type": 3},
                {"text": "was", "pitch": 65, "duration": 0.45, "note_type": 2},
                {"text": "was", "pitch": 62, "duration": 0.45, "note_type": 3},
                {"text": "wed", "pitch": 62, "duration": 0.91, "note_type": 2},
                {"text": "begun", "pitch": 58, "duration": 1.82, "note_type": 2},
            ],
        }],
    }
    pf = audit_score_preflight(bad_score)
    codes = {i.code for i in pf.issues if i.severity == "FAIL"}
    assert pf.verdict == "FAIL"
    assert "FUNCTION_WORD_MELISMA" in codes
    assert "APOSTROPHE_CONTRACTION_POISON" in codes
    assert "OVERLONG_WORD_TOKEN_SPAN" in codes

    base_phys = {
        "plateau_frac": 0.72, "vibrato_ribbon_std_c": 24.0, "ekg_spike_rate": 1.1,
        "mean_syl_per_phrase": 7.0, "abs_median_c": 0.0, "abs_mae_c": 16.0,
        "abs_sour_gt55c": 2.0, "interval_corr": 0.98, "air_db": -19.0, "sfm_2_7k": 0.02,
        "broken_phrase_count": 0,
    }
    sc, verd, _, fl, _ = score_five_pillars(physics=base_phys, key_mode="major", preflight_report=pf.to_dict())
    assert verd == "FAIL"
    assert "COMPOSITION_CRAFT_FAIL" in fl
    assert sc <= 59.9


def test_vowel_onset_alignment_and_mid_note_step_break_detector() -> None:
    """Verifies pre-beat unvoiced consonant alignment (`place_phrase_on_vowel_onset`) and step-break counter."""
    from vocal_critic.calibration import count_mid_note_step_breaks, detect_first_vowel_onset_sec, place_phrase_on_vowel_onset

    sr = 44_100
    rng = np.random.default_rng(7)
    # 110 ms unvoiced high-frequency sibilant ("s-") followed by voiced A3 (220 Hz) vowel at t=0.110s
    raw_noise = rng.standard_normal(int(0.110 * sr) + 2)
    sibilant = (raw_noise[2:] - 2.0 * raw_noise[1:-1] + raw_noise[:-2]) * 0.05
    vowel = _synth_sung_wav([(0.0, 0.90, 57)], 1.0, sr=sr, vib_cents=12.0)[: int(0.90 * sr)]
    clip = np.concatenate([sibilant, vowel]).astype(np.float32)

    v_on = detect_first_vowel_onset_sec(clip, sr)
    assert 0.085 <= v_on <= 0.145, f"expected ~0.11s vowel onset, got {v_on}"

    st_samp, placed, meta = place_phrase_on_vowel_onset(
        clip, sr, target_first_vowel_sec=1.500, min_start_sec=0.500, max_end_sec=3.000,
    )
    assert abs(meta["vowel_err_ms"]) <= 2.0
    assert st_samp < int(1.500 * sr)  # unvoiced consonant sits BEFORE 1.500s beat!
    assert abs(float(placed[-1])) < 1e-4  # smooth raised-cosine release fade

    # Mid-note step-break test: clean steady note (0 breaks) vs stepped Bb3->D4 break (1 break)
    clean_wav = _synth_sung_wav([(0.20, 1.10, 58)], 1.6, sr=sr, vib_cents=15.0)
    broken_wav = _synth_sung_wav([(0.20, 0.55, 58), (0.75, 0.55, 62)], 1.6, sr=sr, vib_cents=10.0)
    phrases = [{"pid": "p1", "syllables": [{"word": "saved", "syl_text": "saved", "pitch": 58, "start_sec": 0.20, "duration_sec": 1.10}]}]

    res_clean = count_mid_note_step_breaks(extract_f0_yin_10ms(clean_wav, sr), phrases)
    res_brok = count_mid_note_step_breaks(extract_f0_yin_10ms(broken_wav, sr), phrases)
    assert res_clean["mid_note_step_breaks"] == 0
    assert res_brok["mid_note_step_breaks"] == 1
    assert res_brok["broken_notes"][0]["step_jump_cents"] > 300.0


def test_sheet_diff_catches_sustain_inversion_and_major_red_notes() -> None:
    """Verifies sheet_diff fails when weak Beat-3 pickups bleed across barlines and swallow downbeat sustains."""
    from vocal_critic.sheet_diff import TranscribedNote, align_and_score_diff

    score = {
        "title": "Barline Bleed & Red Note Regression",
        "key": "Db Major",
        "bpm": 80.0,
        "time_signature": "3/4",
        "t0_sec": 0.50,
        "phrases": [{
            "pid": "v1_p2",
            "singer": "celeste",
            "start_sec": 2.00,
            "syllables": [
                {"word": "that",   "syl_text": "That",   "bar": 1, "beat": 3.0, "duration_beats": 1.0, "start_sec": 2.00, "duration_sec": 0.75, "pitch": 56, "stress": "unstressed"},
                {"word": "saved",  "syl_text": "saved",  "bar": 2, "beat": 1.0, "duration_beats": 2.0, "start_sec": 2.75, "duration_sec": 1.50, "pitch": 61, "stress": "primary"},
                {"word": "a",      "syl_text": "a",      "bar": 2, "beat": 3.0, "duration_beats": 1.0, "start_sec": 4.25, "duration_sec": 0.75, "pitch": 65, "stress": "unstressed"},
                {"word": "wretch", "syl_text": "wretch", "bar": 3, "beat": 1.0, "duration_beats": 2.0, "start_sec": 5.00, "duration_sec": 1.50, "pitch": 65, "stress": "primary"},
                {"word": "like",   "syl_text": "like",   "bar": 3, "beat": 3.0, "duration_beats": 1.0, "start_sec": 6.50, "duration_sec": 0.75, "pitch": 63, "stress": "unstressed"},
                {"word": "me",     "syl_text": "me",     "bar": 4, "beat": 1.0, "duration_beats": 3.0, "start_sec": 7.25, "duration_sec": 2.25, "pitch": 68, "stress": "primary"},
            ],
        }],
    }
    # Simulate weak "a" bleeding across Bar 3 downbeat while "wretch" fractures into 3 off-key fragments and "me" is chopped
    est = [
        TranscribedNote(2.00, 2.70, 56),
        TranscribedNote(2.75, 3.45, 61),  # "saved" chopped to 0.70s
        TranscribedNote(4.25, 5.65, 65),  # "a" bleeds across barline into "wretch"!
        TranscribedNote(5.70, 6.00, 61),  # off-key fragment 1 on "wretch"
        TranscribedNote(6.02, 6.35, 63),  # off-key fragment 2 on "wretch"
        TranscribedNote(6.50, 7.98, 63),  # "like" bleeds across barline into "me"!
        TranscribedNote(8.00, 8.60, 68),  # "me" chopped short
    ]
    f0 = np.zeros(1000, dtype=np.float64)
    for tn in est:
        i0, i1 = int(tn.start_sec * 100), int(tn.end_sec * 100)
        f0[i0:i1] = 440.0 * (2.0 ** ((tn.midi - 69.0) / 12.0))

    rep = align_and_score_diff(score=score, transcribed=est, f0_10ms=f0)
    assert rep.verdict == "FAIL"
    assert "SHEET_SUSTAIN_INVERSION" in rep.flags
    assert "SHEET_RED_NOTE_EXCESS" in rep.flags
    assert rep.metrics["barline_bleed_count"] >= 2


def test_shape_profiler_and_shape_atlas_cli_distinguishes_coupled_human_vs_robotic_lfo(tmp_path: Path) -> None:
    """Proves 10-variable shape_profiler & `vocal-critic shape-atlas` pass coupled dynamics+bloom and fail flat/top-hat LFO."""
    from vocal_critic.shape_profiler import NEW_BRITAIN_CANONICAL_STANZA, profile_vocal_recording

    sr = 44_100
    beat_s = 0.55
    dur_s = 48.0 * beat_s + 1.2
    n_tot = int(round(dur_s * sr))
    rng = np.random.default_rng(42)

    human_wav = np.zeros(n_tot, dtype=np.float64)
    robot_wav = np.zeros(n_tot, dtype=np.float64)

    for k, (_, b_k, db_k, deg_st, is_hold, has_coda) in enumerate(NEW_BRITAIN_CANONICAL_STANZA):
        t_v = 0.40 + b_k * beat_s
        # Phrase 3 macro swell (+4.5 dB) & cadence stretch
        is_p3 = (14 <= k < 22)
        amp = 0.24 * (1.55 if is_p3 else (1.12 if is_hold else 0.78))
        ndur = max(0.18, db_k * beat_s - (0.28 if k in (7, 13, 21) else 0.03))
        i0 = int(round(t_v * sr))
        i1 = min(n_tot, int(round((t_v + ndur) * sr)))
        m_len = max(1, i1 - i0)
        t_loc = np.arange(m_len, dtype=np.float64) / sr
        u = t_loc / max(0.05, ndur)
        f_base = 440.0 * (2.0 ** ((61.0 + deg_st - 69.0) / 12.0))

        # Human-coupled signal: gentle onset scoop, delayed vibrato bloom (starts after 35% of note),
        # louder notes have richer upper harmonics (positive RMS <-> alpha tilt covariance!), plus coda burst & breaths!
        scoop_c = -28.0 * np.exp(-t_loc / 0.055)
        bloom_env = np.clip((u - 0.34) / 0.45, 0.0, 1.0) if (is_hold and ndur >= 0.70) else 0.08
        drift_c = 5.5 * np.sin(2.0 * np.pi * 1.1 * t_loc + k)
        vib_c = (26.0 * bloom_env) * np.sin(2.0 * np.pi * 5.6 * t_loc)
        f_inst_h = f_base * (2.0 ** ((scoop_c + drift_c + vib_c) / 1200.0))
        ph_h = 2.0 * np.pi * np.cumsum(f_inst_h) / sr
        bright = (amp / 0.24) ** 1.35  # louder -> stronger harmonics 2..6 (positive RMS-alpha correlation)
        env_h = np.sin(np.pi * np.clip(u, 0.02, 0.98)) ** 0.35
        sig_h = amp * env_h * (
            np.sin(ph_h)
            + 0.48 * bright * np.sin(2.0 * ph_h)
            + 0.26 * (bright ** 1.3) * np.sin(3.0 * ph_h)
            + 0.14 * (bright ** 1.6) * np.sin(4.0 * ph_h)
            + 0.07 * (bright ** 1.9) * np.sin(5.0 * ph_h)
        )
        human_wav[i0:i1] += sig_h
        if has_coda and i1 + int(0.05 * sr) < n_tot:
            c_len = int(0.055 * sr)
            noise = rng.standard_normal(c_len + 2)
            fric = (noise[2:] - 1.8 * noise[1:-1] + noise[:-2]) * (0.045 * amp / 0.24)
            human_wav[max(0, i1 - c_len // 2) : max(0, i1 - c_len // 2) + c_len] += fric
        if k in (7, 13, 21):
            # Insert natural -26 dB inspiratory breath with 75 ms pre-attack closure gap before next phrase
            next_tv = 0.40 + NEW_BRITAIN_CANONICAL_STANZA[k + 1][1] * beat_s
            b_end = int(round((next_tv - 0.085) * sr))
            b_st = max(i1 + int(0.03 * sr), b_end - int(0.18 * sr))
            if b_end > b_st + 200:
                bn = rng.standard_normal(b_end - b_st + 2)
                b_air = (bn[2:] - bn[:-2]) * 0.014 * np.hanning(b_end - b_st)
                human_wav[b_st:b_end] += b_air

        # Robotic signal: dead-flat 0.0c intra-note pitch, static brightness regardless of RMS, zero coda consonants
        ph_r = 2.0 * np.pi * f_base * t_loc
        robot_wav[i0:i1] += 0.22 * (np.sin(ph_r) + 0.35 * np.sin(2.0 * ph_r))

    p_hum = tmp_path / "human_coupled.wav"
    p_rob = tmp_path / "robot_flat.wav"
    _write_pcm16_wav(p_hum, human_wav.astype(np.float32))
    _write_pcm16_wav(p_rob, robot_wav.astype(np.float32))

    prof_h = profile_vocal_recording(p_hum, recording_id="hum", title="Coupled Human Proxy", tier="tier1_full_physics", use_fcpe=False)
    prof_r = profile_vocal_recording(p_rob, recording_id="rob", title="Dead-Flat Robot", tier="synthetic_render", use_fcpe=False)

    assert prof_h.gate_a_verdict == "PASS", f"Expected Gate A PASS, got {prof_h.gate_a_verdict} flags={prof_h.flags} metrics={prof_h.summary_metrics}"
    assert prof_h.summary_metrics["rms_alpha_corr"] >= 0.30
    assert prof_h.summary_metrics["breath_count"] >= 1
    assert prof_r.gate_a_verdict == "FAIL"
    assert "ROBOTIC_DEAD_FLAT_PITCH" in prof_r.flags
    assert prof_h.overall_human_score_0_100 > prof_r.overall_human_score_0_100 + 25.0

    # Real subprocess CLI boundary test for `python -m vocal_critic shape-atlas` using a fast representative clip
    p_rob_short = tmp_path / "robot_flat_short.wav"
    _write_pcm16_wav(p_rob_short, robot_wav[: int(4.0 * sr)].astype(np.float32))
    manifest_p = tmp_path / "atlas_manifest.json"
    manifest_p.write_text(json.dumps([
        {"id": "rob_short", "wav": str(p_rob_short), "title": "Dead-Flat Robot", "tier": "synthetic_render", "license": "MIT"},
    ]), encoding="utf-8")
    out_atlas = tmp_path / "atlas_out"
    env_path = str(Path(__file__).resolve().parents[1] / "src")
    res_at = subprocess.run(
        [sys.executable, "-m", "vocal_critic", "shape-atlas", "--manifest", str(manifest_p), "--out-dir", str(out_atlas), "--no-fcpe", "--no-png"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
        env={**dict(__import__("os").environ), "PYTHONPATH": env_path},
        timeout=90,
    )
    # Exit code 1 expected because 'rob_short' fails Gate A!
    assert res_at.returncode == 1, res_at.stderr
    at_d = json.loads(res_at.stdout)
    assert at_d["schema_version"] == "vocal-shape-atlas/v1"
    assert (out_atlas / "vocal_shape_atlas.svg").exists()
    assert (out_atlas / "vocal_shape_atlas.html").exists()
    assert (out_atlas / "shape_profiles.json").exists()


def test_glitch_forensics_and_cli_catches_hiccups_clicks_and_pre_chirps(tmp_path: Path) -> None:
    """Verifies all 4 acoustic glitch gates (V-notch hiccup, LPC-12 click, pre-onset chirp, F0 spike) + real CLI."""
    from vocal_critic.glitch_forensics import audit_vocal_glitches

    sr = 44_100
    notes = [(0.80, 1.30, 61), (2.50, 1.30, 65)]
    score = {
        "title": "Glitch Unit",
        "key": "Db Major",
        "total_sec": 4.2,
        "phrases": [
            {
                "pid": "p1",
                "start_sec": 0.80,
                "end_sec": 2.10,
                "syllables": [{"word": "grace", "syl_text": "grace", "pitch": 61, "start_sec": 0.80, "duration_sec": 1.30}],
            },
            {
                "pid": "p2",
                "start_sec": 2.50,
                "end_sec": 3.80,
                "syllables": [{"word": "that", "syl_text": "That", "pitch": 65, "start_sec": 2.50, "duration_sec": 1.30}],
            },
        ],
    }

    clean_wav = _synth_sung_wav(notes, 4.2, detune_cents=0.0, vib_cents=20.0)
    p_clean = tmp_path / "clean_vocal.wav"
    p_score = tmp_path / "score.json"
    _write_pcm16_wav(p_clean, clean_wav)
    p_score.write_text(json.dumps(score), encoding="utf-8")

    rep_clean = audit_vocal_glitches(p_clean, score=score, use_fcpe=False)
    assert rep_clean.verdict == "PASS", f"Expected clean vocal PASS, got {rep_clean.to_dict()}"
    assert rep_clean.counts["fail_events"] == 0

    # Inject: (1) 35 ms mid-note -18 dB V-notch hiccup at 1.35s, (2) LPC impulse click at 1.75s, (3) 60ms pitched "uh-" pre-chirp at 2.34s before "That"
    glitchy = clean_wav.copy()
    i_hic_a, i_hic_b = int(1.335 * sr), int(1.370 * sr)
    win_notch = 1.0 - 0.88 * np.sin(np.pi * np.linspace(0.0, 1.0, i_hic_b - i_hic_a))
    glitchy[i_hic_a:i_hic_b] *= win_notch.astype(np.float32)

    glitchy[int(1.750 * sr)] += 0.36  # sharp LPC-12 click

    i_ch_a, i_ch_b = int(2.33 * sr), int(2.40 * sr)
    t_ch = np.arange(i_ch_b - i_ch_a) / float(sr)
    chirp = 0.08 * np.sin(2.0 * np.pi * 220.0 * t_ch) * np.hanning(len(t_ch))
    glitchy[i_ch_a:i_ch_b] += chirp.astype(np.float32)

    p_glitch = tmp_path / "glitchy_vocal.wav"
    _write_pcm16_wav(p_glitch, np.clip(glitchy, -0.98, 0.98))

    rep_bad = audit_vocal_glitches(p_glitch, score=score, use_fcpe=False)
    assert rep_bad.verdict == "FAIL"
    assert rep_bad.counts["v_notch_hiccup"] >= 1
    assert rep_bad.counts["lpc_click"] >= 1
    assert rep_bad.counts["orphan_chirp"] >= 1

    # Real subprocess CLI boundary verification (`vocal-critic glitch-scan`) on fast 1-phrase representative clips
    short_n = int(2.2 * sr)
    p_clean_short = tmp_path / "clean_vocal_short.wav"
    p_glitch_short = tmp_path / "glitchy_vocal_short.wav"
    p_score_short = tmp_path / "score_short.json"
    _write_pcm16_wav(p_clean_short, clean_wav[:short_n])
    _write_pcm16_wav(p_glitch_short, np.clip(glitchy[:short_n], -0.98, 0.98))
    p_score_short.write_text(json.dumps({
        "title": "Glitch Unit Short",
        "key": "Db Major",
        "total_sec": 2.2,
        "phrases": [score["phrases"][0]],
    }), encoding="utf-8")

    env_path = str(Path(__file__).resolve().parents[1] / "src")
    res_ok = subprocess.run(
        [sys.executable, "-m", "vocal_critic", "glitch-scan", "--vocal", str(p_clean_short), "--score", str(p_score_short), "--no-fcpe"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
        env={**dict(__import__("os").environ), "PYTHONPATH": env_path},
        timeout=60,
    )
    assert res_ok.returncode == 0, res_ok.stderr
    assert json.loads(res_ok.stdout)["verdict"] == "PASS"

    res_bad = subprocess.run(
        [sys.executable, "-m", "vocal_critic", "glitch-scan", "--vocal", str(p_glitch_short), "--score", str(p_score_short), "--no-fcpe"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
        env={**dict(__import__("os").environ), "PYTHONPATH": env_path},
        timeout=60,
    )
    assert res_bad.returncode == 1
    assert json.loads(res_bad.stdout)["verdict"] == "FAIL"

    # Regression check: healthy human plosive burst (12ms @ -34 dB after stop silence) + 20ms VOT before vowel onset
    # (e.g. '/b/' in 'hath brought' or '/g/' in 'grace') MUST NOT trigger a false mid-note V-notch hiccup!
    plosive_vot_wav = clean_wav.copy()
    rng_pv = np.random.default_rng(77)
    b_a, b_b = int(0.755 * sr), int(0.768 * sr)
    plosive_vot_wav[b_a:b_b] += (0.022 * rng_pv.standard_normal(b_b - b_a) * np.hanning(b_b - b_a)).astype(np.float32)
    rep_vot = audit_vocal_glitches(plosive_vot_wav, sr, score=score, use_fcpe=False)
    assert rep_vot.verdict == "PASS", f"Plosive burst + 20ms VOT triggered false hiccup: {rep_vot.to_dict()}"
    assert rep_vot.counts["v_notch_hiccup"] == 0


def test_gate5_cpps_clean_vibrato_and_octave_jump_glitch() -> None:
    """Verifies Wave 19 Gate 5: clean vibrato passes with 0 Gate 5 events; 30ms +1200c & -1200c octave jumps FAIL."""
    from vocal_critic.glitch_forensics import audit_vocal_glitches

    sr = 44_100
    notes = [(0.50, 1.50, 61)]  # C#4 (~277.18 Hz)
    score = {
        "title": "Wave 19 Gate 5 Clean + Octave Jump",
        "key": "Db Major",
        "total_sec": 2.4,
        "phrases": [
            {
                "pid": "p1",
                "start_sec": 0.50,
                "end_sec": 2.00,
                "syllables": [{"word": "grace", "syl_text": "grace", "pitch": 61, "start_sec": 0.50, "duration_sec": 1.50}],
            }
        ],
    }

    clean_wav = _synth_sung_wav(notes, 2.4, detune_cents=0.0, vib_cents=22.0, noise_level=0.004)
    rep_clean = audit_vocal_glitches(clean_wav, sr, score=score, use_fcpe=False)
    assert rep_clean.verdict == "PASS", f"Clean vibrato failed Gate 5: {rep_clean.to_dict()}"
    assert rep_clean.cpps_median_db is not None and math.isfinite(rep_clean.cpps_median_db)
    assert rep_clean.cpps_p95_db is not None and math.isfinite(rep_clean.cpps_p95_db)
    assert rep_clean.counts["cpps_over_periodic"] == 0
    assert rep_clean.counts["cpps_periodicity_drop"] == 0
    assert rep_clean.counts["octave_jump_glitch"] == 0

    # Synthetic 30 ms +1200c octave-jump glitch (and -1200c sub-harmonic halving) inside sustained voiced hold
    n_10ms = int(2.4 * 100)
    f0_up = np.zeros(n_10ms, dtype=np.float64)
    f0_up[50:200] = 277.18
    f0_up[120:123] = 277.18 * 2.0  # 30 ms +1200c spike
    rep_up = audit_vocal_glitches(clean_wav, sr, score=score, f0_10ms=f0_up, use_fcpe=False)
    assert rep_up.verdict == "FAIL"
    assert rep_up.counts["octave_jump_glitch"] == 1
    assert "OCTAVE_JUMP_GLITCH" in rep_up.flags

    f0_dn = np.zeros(n_10ms, dtype=np.float64)
    f0_dn[50:200] = 277.18
    f0_dn[120:124] = 277.18 * 0.5  # 40 ms -1200c sub-harmonic halving
    rep_dn = audit_vocal_glitches(clean_wav, sr, score=score, f0_10ms=f0_dn, use_fcpe=False)
    assert rep_dn.verdict == "FAIL"
    assert rep_dn.counts["octave_jump_glitch"] == 1

    # Short unvoiced/empty signal keeps backward-compatible None CPPS summaries
    rep_short = audit_vocal_glitches(np.zeros(256, dtype=np.float32), sr, f0_10ms=np.zeros(2, dtype=np.float64))
    assert rep_short.cpps_median_db is None
    assert rep_short.cpps_p95_db is None


def test_gate5_cpps_over_periodic_and_periodicity_drop() -> None:
    """Verifies Wave 19 Gate 5A flags sustained metallic/robotic buzz (>16.5 dB) and noise dropout (<3.5 dB)."""
    from vocal_critic.glitch_forensics import audit_vocal_glitches

    sr = 44_100
    dur = 1.6
    t = np.arange(int(round(dur * sr)), dtype=np.float64) / sr
    score = {
        "title": "Wave 19 Gate 5A CPPS",
        "key": "Db Major",
        "total_sec": dur,
        "phrases": [
            {
                "pid": "p1",
                "start_sec": 0.10,
                "end_sec": 1.50,
                "syllables": [{"word": "hold", "syl_text": "hold", "pitch": 61, "start_sec": 0.10, "duration_sec": 1.40}],
            }
        ],
    }
    f0_flat = np.full(int(dur * 100), 277.18, dtype=np.float64)

    # Pure unmodulated metallic harmonic sawtooth buzz (no vibrato, no breath noise)
    saw_buzz = 0.25 * (2.0 * ((t * 220.0) % 1.0) - 1.0)
    rep_buzz = audit_vocal_glitches(saw_buzz, sr, score=score, f0_10ms=f0_flat, use_fcpe=False)
    assert rep_buzz.cpps_median_db is not None and rep_buzz.cpps_median_db > 16.5
    assert rep_buzz.counts["cpps_over_periodic"] >= 1
    assert "CPPS_OVER_PERIODIC_ROBOTIC" in rep_buzz.flags

    # Heavy broadband noise dropout during active voiced hold (> -34 dBFS)
    rng = np.random.default_rng(123)
    noise_drop = 0.18 * rng.standard_normal(len(t))
    rep_noise = audit_vocal_glitches(noise_drop, sr, score=score, f0_10ms=f0_flat, use_fcpe=False)
    assert rep_noise.cpps_median_db is not None and rep_noise.cpps_median_db < 3.5
    assert rep_noise.counts["cpps_periodicity_drop"] >= 1
    assert "CPPS_PERIODICITY_DROP" in rep_noise.flags


def _write_wav_16bit(path: Path, y: np.ndarray, sr: int = 16000) -> None:
    import wave

    pcm = (np.clip(y, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


class TestSprint46AcapellaScatShapeProfiler:
    def test_swung_pitched_scat_detected(self, tmp_path: Path) -> None:
        from vocal_critic import profile_acapella_scat_shape

        sr = 16000
        # Alternating 0.22 s / 0.13 s swung IOI pulsed notes with +70c 60 ms onset scoop & -160c tail fall-off
        ioi_pattern = [0.22, 0.13, 0.22, 0.13, 0.22, 0.13, 0.22, 0.13]
        chunks: list[np.ndarray] = [np.zeros(int(0.05 * sr), dtype=np.float64)]
        f0_frames: list[float] = [0.0] * 5
        for idx, ioi in enumerate(ioi_pattern):
            note_dur = 0.11 if ioi >= 0.20 else 0.08
            gap_dur = max(0.03, ioi - note_dur)
            n_note = int(round(note_dur * sr))
            t = np.arange(n_note, dtype=np.float64) / sr
            base_hz = 260.0 + 18.0 * (idx % 3)
            # Linear +70c upward scoop over first 60 ms
            cents = np.where(t < 0.06, -70.0 * (1.0 - t / 0.06), 0.0)
            # Add -160c downward fall-off on the final note tail
            if idx == len(ioi_pattern) - 1:
                cents = np.where(t >= note_dur - 0.08, -160.0 * ((t - (note_dur - 0.08)) / 0.08), cents)
                n_note = int(round(0.28 * sr))
                t = np.arange(n_note, dtype=np.float64) / sr
                cents = np.where(t < 0.06, -70.0 * (1.0 - t / 0.06), 0.0)
                cents = np.where(t >= 0.14, -160.0 * ((t - 0.14) / 0.14), cents)
                gap_dur = 0.16
            f_inst = base_hz * (2.0 ** (cents / 1200.0))
            phase = 2.0 * np.pi * np.cumsum(f_inst) / sr
            env = np.exp(-10.0 * np.maximum(0.0, t - 0.02))
            env[: int(0.008 * sr)] *= np.linspace(0.0, 1.0, int(0.008 * sr))
            sig = 0.35 * env * np.sin(phase)
            chunks.append(sig)
            n_fr = max(1, int(round((n_note / sr) * 100)))
            f0_t = np.linspace(0.0, n_note / sr, n_fr, endpoint=False)
            if idx == len(ioi_pattern) - 1:
                f0_c = np.where(f0_t < 0.06, -70.0 * (1.0 - f0_t / 0.06), 0.0)
                f0_c = np.where(f0_t >= 0.14, -160.0 * ((f0_t - 0.14) / 0.14), f0_c)
            else:
                f0_c = np.where(f0_t < 0.06, -70.0 * (1.0 - f0_t / 0.06), 0.0)
            f0_frames.extend((base_hz * (2.0 ** (f0_c / 1200.0))).tolist())

            n_gap = int(round(gap_dur * sr))
            chunks.append(np.zeros(n_gap, dtype=np.float64))
            f0_frames.extend([0.0] * max(1, int(round(gap_dur * 100))))

        audio = np.concatenate(chunks)
        f0_arr = np.asarray(f0_frames, dtype=np.float64)
        res = profile_acapella_scat_shape(audio, sr=sr, f0_10ms=f0_arr, use_fcpe=False)
        assert res["schema_version"] == "vocal-critic-scat-shape/v1"
        assert res["verdict"] == "SWING_SCAT_GROOVE"
        assert res["onset_count"] >= 6
        assert res["swing_bounce_ratio"] > 1.35
        assert res["blue_scoop_count"] >= 2
        assert res["staccato_pocket_ratio"] > 0.3
        assert res["falloff_count"] >= 1
        assert res["voiced_pitch_lock_ratio"] >= 0.45

        # Verify WAV file path + Python CLI scat-scan --json and plain text
        wav_path = tmp_path / "swung_scat.wav"
        _write_wav_16bit(wav_path, audio, sr=sr)
        from vocal_critic.cli import main as vc_main
        import io
        from contextlib import redirect_stdout

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = vc_main(["scat-scan", str(wav_path), "--no-fcpe", "--json"])
        assert rc == 0
        cli_res = json.loads(buf.getvalue())
        assert cli_res["schema_version"] == "vocal-critic-scat-shape/v1"
        assert cli_res["verdict"] == "SWING_SCAT_GROOVE"

        buf_txt = io.StringIO()
        with redirect_stdout(buf_txt):
            rc_txt = vc_main(["scat-scan", str(wav_path), "--no-fcpe"])
        assert rc_txt == 0
        assert "A Cappella & Scat Groove Scan:" in buf_txt.getvalue()

    def test_smooth_lyric_a_cappella(self) -> None:
        from vocal_critic import profile_acapella_scat_shape

        sr = 16000
        chunks: list[np.ndarray] = [np.zeros(int(0.05 * sr), dtype=np.float64)]
        f0_frames: list[float] = [0.0] * 5
        for idx in range(4):
            dur = 1.0
            n = int(round(dur * sr))
            t = np.arange(n, dtype=np.float64) / sr
            hz = 293.66 + idx * 10.0
            env = np.ones(n, dtype=np.float64)
            fade = int(0.02 * sr)
            env[:fade] = np.linspace(0.0, 1.0, fade)
            env[-fade:] = np.linspace(1.0, 0.0, fade)
            chunks.append(0.3 * env * np.sin(2.0 * np.pi * hz * t))
            f0_frames.extend([hz] * 100)
            if idx < 3:
                chunks.append(np.zeros(int(0.20 * sr), dtype=np.float64))
                f0_frames.extend([0.0] * 20)
        audio = np.concatenate(chunks)
        res = profile_acapella_scat_shape(audio, sr=sr, f0_10ms=np.asarray(f0_frames), use_fcpe=False)
        assert res["verdict"] == "LYRIC_A_CAPPELLA"
        assert res["onset_count"] >= 4
        assert res["catch_breath_count"] == 3
        assert res["voiced_pitch_lock_ratio"] >= 0.45

    def test_unpitched_speech_patter(self) -> None:
        from vocal_critic import profile_acapella_scat_shape

        sr = 16000
        rng = np.random.default_rng(7)
        chunks: list[np.ndarray] = [np.zeros(int(0.05 * sr), dtype=np.float64)]
        for _ in range(8):
            burst = 0.25 * rng.standard_normal(int(0.09 * sr))
            chunks.append(burst)
            chunks.append(np.zeros(int(0.11 * sr), dtype=np.float64))
        audio = np.concatenate(chunks)
        f0_zeros = np.zeros(int(len(audio) / sr * 100), dtype=np.float64)
        res = profile_acapella_scat_shape(audio, sr=sr, f0_10ms=f0_zeros, use_fcpe=False)
        assert res["verdict"] == "UNPITCHED_SPEECH_PATTER"
        assert res["onset_count"] >= 6
        assert res["voiced_pitch_lock_ratio"] < 0.45

    def test_silent_or_too_short(self) -> None:
        from vocal_critic import profile_acapella_scat_shape

        res_empty = profile_acapella_scat_shape(np.zeros(0, dtype=np.float32), sr=16000)
        assert res_empty["verdict"] == "SILENT_OR_TOO_SHORT"
        assert res_empty["onset_count"] == 0

        res_silent = profile_acapella_scat_shape(np.zeros(16000, dtype=np.float32), sr=16000)
        assert res_silent["verdict"] == "SILENT_OR_TOO_SHORT"
        assert res_silent["schema_version"] == "vocal-critic-scat-shape/v1"

    def test_archival_78rpm_bandlimit_recovers_groove_under_hiss(self, tmp_path: Path) -> None:
        from scipy.signal import butter, sosfiltfilt
        from vocal_critic import profile_acapella_scat_shape
        from vocal_critic.cli import main as vc_main
        import io
        from contextlib import redirect_stdout

        sr = 16000
        ioi_pattern = [0.22, 0.13, 0.22, 0.13, 0.22, 0.13, 0.22, 0.13]
        chunks: list[np.ndarray] = [np.zeros(int(0.05 * sr), dtype=np.float64)]
        f0_frames: list[float] = [0.0] * 5
        for idx, ioi in enumerate(ioi_pattern):
            note_dur = 0.11 if ioi >= 0.20 else 0.08
            gap_dur = max(0.03, ioi - note_dur)
            n_note = int(round(note_dur * sr))
            t = np.arange(n_note, dtype=np.float64) / sr
            base_hz = 260.0 + 18.0 * (idx % 3)
            cents = np.where(t < 0.06, -70.0 * (1.0 - t / 0.06), 0.0)
            f_inst = base_hz * (2.0 ** (cents / 1200.0))
            phase = 2.0 * np.pi * np.cumsum(f_inst) / sr
            env = np.exp(-10.0 * np.maximum(0.0, t - 0.02))
            env[: int(0.008 * sr)] *= np.linspace(0.0, 1.0, int(0.008 * sr))
            chunks.append(0.32 * env * np.sin(phase))
            n_fr = max(1, int(round((n_note / sr) * 100)))
            f0_t = np.linspace(0.0, n_note / sr, n_fr, endpoint=False)
            f0_c = np.where(f0_t < 0.06, -70.0 * (1.0 - f0_t / 0.06), 0.0)
            f0_frames.extend((base_hz * (2.0 ** (f0_c / 1200.0))).tolist())
            n_gap = int(round(gap_dur * sr))
            chunks.append(np.zeros(n_gap, dtype=np.float64))
            f0_frames.extend([0.0] * max(1, int(round(gap_dur * 100))))

        clean = np.concatenate(chunks)
        rng = np.random.default_rng(42)
        sos_hiss = butter(4, [4000.0 / (0.5 * sr), 7000.0 / (0.5 * sr)], btype="bandpass", output="sos")
        hiss = sosfiltfilt(sos_hiss, rng.standard_normal(len(clean)))
        hiss *= 0.28 / max(1e-6, float(np.sqrt(np.mean(hiss ** 2))))
        noisy = clean + hiss

        res_bl = profile_acapella_scat_shape(noisy, sr=sr, f0_10ms=np.asarray(f0_frames), use_fcpe=False, archival_bandlimit=True)
        res_raw = profile_acapella_scat_shape(noisy, sr=sr, f0_10ms=np.asarray(f0_frames), use_fcpe=False, archival_bandlimit=False)
        assert res_bl["archival_bandlimit"] is True
        assert res_raw["archival_bandlimit"] is False
        assert res_bl["verdict"] == "SWING_SCAT_GROOVE"
        assert res_bl["swing_bounce_ratio"] > 1.35
        assert res_bl["staccato_pocket_ratio"] >= res_raw["staccato_pocket_ratio"]

        wav_path = tmp_path / "archival_scat.wav"
        _write_wav_16bit(wav_path, noisy, sr=sr)
        buf = io.StringIO()
        with redirect_stdout(buf):
            vc_main(["scat-scan", str(wav_path), "--no-fcpe", "--no-archival-bandlimit", "--json"])
        cli_raw = json.loads(buf.getvalue())
        assert cli_raw["archival_bandlimit"] is False


class TestSprint49EvaluatePhrasePitchWithRests:
    """Tests for rest-preserving phrase pitch & cadence evaluation."""

    def test_two_clause_jazz_phrase_preserves_rest_and_accuracy(self) -> None:
        from vocal_critic import evaluate_phrase_pitch_with_rests

        # C4 (MIDI 60) 0.50 s -> <SP> 0.60 s rest (f0=0) -> G3 (MIDI 55) 0.80 s
        c4_hz = 440.0 * (2.0 ** ((60.0 - 69.0) / 12.0))
        g3_hz = 440.0 * (2.0 ** ((55.0 - 69.0) / 12.0))
        f0 = np.concatenate([
            np.full(50, c4_hz, dtype=np.float64),
            np.zeros(60, dtype=np.float64),
            np.full(80, g3_hz, dtype=np.float64),
        ])
        notes = [
            {"text": "doo", "pitch": 60, "duration": 0.50},
            {"text": "<SP>", "pitch": 0, "duration": 0.60},
            {"text": "bah", "pitch": 55, "duration_sec": 0.80},
        ]
        res = evaluate_phrase_pitch_with_rests(f0, notes)
        assert res["rest_sec_preserved"] == pytest.approx(0.6, abs=1e-4)
        assert res["voiced_note_count"] == 2
        assert res["unvoiced_note_count"] == 0
        assert res["calibrated_mae_cents"] < 2.0
        assert res["final_hold_mae_cents"] < 2.0

    def test_systematic_sharp_bias_and_edge_cases(self) -> None:
        from vocal_critic import evaluate_phrase_pitch_with_rests

        # +22c sharp bias across both notes
        sharp_factor = 2.0 ** (22.0 / 1200.0)
        c4_hz = 440.0 * (2.0 ** ((60.0 - 69.0) / 12.0)) * sharp_factor
        g3_hz = 440.0 * (2.0 ** ((55.0 - 69.0) / 12.0)) * sharp_factor
        f0 = np.concatenate([
            np.full(10, 0.0, dtype=np.float64),  # vowel_onset_sec = 0.10
            np.full(50, c4_hz, dtype=np.float64),
            np.zeros(60, dtype=np.float64),
            np.full(80, g3_hz, dtype=np.float64),
        ])
        notes = [
            {"word": "doo", "pitch": 60, "duration": 0.50},
            {"word": "<SP>", "pitch": 0, "duration": 0.60},
            {"word": "bah", "pitch": 55, "duration": 0.80},
        ]
        res = evaluate_phrase_pitch_with_rests(f0, notes, vowel_onset_sec=0.10)
        assert res["raw_bias_cents"] == pytest.approx(22.0, abs=0.5)
        assert res["recommended_shift_cents"] == pytest.approx(-22.0, abs=0.5)
        assert res["calibrated_mae_cents"] < 2.0
        assert res["final_hold_mae_cents"] < 2.0

        # Empty notes edge case
        empty = evaluate_phrase_pitch_with_rests(np.zeros(100), [])
        assert empty["calibrated_mae_cents"] == 999.0
        assert empty["final_hold_mae_cents"] == 999.0
        assert empty["voiced_note_count"] == 0
        assert empty["unvoiced_note_count"] == 0
        assert empty["rest_sec_preserved"] == 0.0

        # Unvoiced contour edge case
        unvoiced = evaluate_phrase_pitch_with_rests(
            np.zeros(100),
            [{"text": "la", "pitch": 60, "duration": 0.50}],
        )
        assert unvoiced["calibrated_mae_cents"] == 999.0
        assert unvoiced["final_hold_mae_cents"] == 999.0
        assert unvoiced["voiced_note_count"] == 0
        assert unvoiced["unvoiced_note_count"] == 1


class TestVectorizedYinPitchParity:
    """Numerical parity and chunk-boundary regression tests for vectorized extract_f0_yin_10ms."""

    @staticmethod
    def _scalar_yin_reference(
        mono: np.ndarray, sr: int, fmin: float = 65.0, fmax: float = 750.0
    ) -> np.ndarray:
        """Baseline per-frame scalar YIN reference implementation."""
        from scipy.signal import resample_poly

        if sr != 16_000:
            g = math.gcd(sr, 16_000)
            x = resample_poly(mono, 16_000 // g, sr // g).astype(np.float64)
            sr_w = 16_000
        else:
            x = mono.astype(np.float64)
            sr_w = sr

        hop = int(sr_w * 0.010)
        frame_len = 1024
        tau_min = max(2, int(sr_w / fmax))
        tau_max = min(frame_len // 2, int(sr_w / fmin))
        n_frames = max(0, (len(x) - frame_len) // hop + 1)
        if n_frames == 0:
            return np.zeros(0, dtype=np.float64)

        f0 = np.zeros(n_frames, dtype=np.float64)
        n_fft = 2048
        rms_all = np.array([
            math.sqrt(float(np.mean(x[i * hop : i * hop + frame_len] ** 2)) + 1e-12)
            for i in range(n_frames)
        ])
        rms_floor = max(1e-4, float(np.max(rms_all)) * (10.0 ** (-34.0 / 20.0)))

        for idx in range(n_frames):
            if rms_all[idx] < rms_floor:
                continue
            frame = x[idx * hop : idx * hop + frame_len]
            frame = frame - np.mean(frame)
            w = frame[: frame_len // 2]
            e0 = float(np.dot(w, w))
            sq = frame ** 2
            csum = np.concatenate([[0.0], np.cumsum(sq)])
            half = frame_len // 2
            e_shift = csum[half : half + tau_max + 1] - csum[0 : tau_max + 1]
            F1 = np.fft.rfft(w, n=n_fft)
            F2 = np.fft.rfft(frame, n=n_fft)
            corr = np.fft.irfft(np.conj(F1) * F2, n=n_fft)[: tau_max + 1]
            d = np.maximum(0.0, e0 + e_shift - 2.0 * corr)
            cmnd = np.ones_like(d)
            run = np.cumsum(d[1:])
            denom = np.where(run > 1e-12, run, 1e-12)
            cmnd[1:] = d[1:] * np.arange(1, len(d)) / denom

            sub = cmnd[tau_min : tau_max + 1]
            below = np.where(sub < 0.18)[0]
            if len(below) > 0:
                best_rel = int(below[0])
                while best_rel + 1 < len(sub) and sub[best_rel + 1] < sub[best_rel]:
                    best_rel += 1
                tau = tau_min + best_rel
            else:
                best_rel = int(np.argmin(sub))
                if sub[best_rel] > 0.30:
                    continue
                tau = tau_min + best_rel

            if 1 <= tau < len(cmnd) - 1:
                s0, s1, s2 = cmnd[tau - 1], cmnd[tau], cmnd[tau + 1]
                den = 2.0 * (2.0 * s1 - s2 - s0)
                shift = (s2 - s0) / den if abs(den) > 1e-9 else 0.0
                tau_f = tau + float(np.clip(shift, -0.5, 0.5))
            else:
                tau_f = float(tau)
            f0[idx] = sr_w / max(1.0, tau_f)
        return f0

    def _assert_parity(
        self, mono: np.ndarray, sr: int, fmin: float = 65.0, fmax: float = 750.0
    ) -> np.ndarray:
        got = extract_f0_yin_10ms(mono, sr, fmin=fmin, fmax=fmax)
        ref = self._scalar_yin_reference(mono, sr, fmin=fmin, fmax=fmax)
        assert got.dtype == np.float64
        assert got.shape == ref.shape
        assert np.array_equal(got == 0.0, ref == 0.0)
        voiced = ref > 0.0
        if np.any(voiced):
            max_err = float(np.max(np.abs(got[voiced] - ref[voiced])))
            assert max_err <= 1e-9, f"max pitch diff {max_err:.3e} Hz exceeds 1e-9 Hz"
        return got

    def test_edge_cases_empty_short_silence_and_noise(self) -> None:
        # Empty buffer and clips shorter than 1024 samples
        for n_samp in (0, 1, 512, 1023):
            out = self._assert_parity(np.zeros(n_samp, dtype=np.float64), 16_000)
            assert out.shape == (0,)

        # Exact single frame (1024 samples) with a 220 Hz sine
        t_one = np.arange(1024, dtype=np.float64) / 16_000
        one_frame = 0.5 * np.sin(2.0 * math.pi * 220.0 * t_one)
        out_one = self._assert_parity(one_frame, 16_000)
        assert out_one.shape == (1,)
        assert out_one[0] == pytest.approx(220.0, abs=1.0)

        # Silence (all zeros and sub-floor hum)
        silent = np.zeros(16_000 * 2, dtype=np.float64)
        out_sil = self._assert_parity(silent, 16_000)
        assert np.all(out_sil == 0.0)

        subfloor = np.full(16_000, 1e-6, dtype=np.float64)
        out_sub = self._assert_parity(subfloor, 16_000)
        assert np.all(out_sub == 0.0)

        # White noise at 16 kHz and 44.1 kHz
        rng = np.random.default_rng(12345)
        self._assert_parity(rng.standard_normal(16_000 * 2) * 0.2, 16_000)
        self._assert_parity(rng.standard_normal(44_100 * 2) * 0.2, 44_100)

    def test_pure_tones_harmonic_vocals_vibrato_and_custom_bounds(self) -> None:
        # Pure tones at 16 kHz and 44.1 kHz
        for sr in (16_000, 44_100):
            t = np.arange(int(sr * 1.5), dtype=np.float64) / sr
            tone = 0.4 * np.sin(2.0 * math.pi * 330.0 * t)
            out = self._assert_parity(tone, sr)
            assert np.median(out[out > 0.0]) == pytest.approx(330.0, abs=1.0)

        # Synthetic harmonic vocals with vibrato holds and silence gaps
        notes = [(0.15, 0.90, 57), (1.20, 1.10, 62), (2.45, 1.00, 65)]
        voc_44k = _synth_sung_wav(notes, 3.8, sr=44_100, vib_cents=36.0)
        voc_16k = _synth_sung_wav(notes, 3.8, sr=16_000, vib_cents=36.0)
        self._assert_parity(voc_44k, 44_100)
        self._assert_parity(voc_16k, 16_000)

        # Custom (fmin, fmax) bounds including extreme tau_max = frame_len // 2
        self._assert_parity(voc_16k, 16_000, fmin=80.0, fmax=500.0)
        self._assert_parity(voc_44k, 44_100, fmin=30.0, fmax=1200.0)

    def test_chunk_boundary_invariance(self) -> None:
        """Verify signals spanning multiple 512-frame chunks match scalar reference across boundaries."""
        sr = 16_000
        dur_sec = 12.5  # 1,244 frames -> spans 3 chunks (512 + 512 + 220)
        t = np.arange(int(sr * dur_sec), dtype=np.float64) / sr
        inst_f = (196.0 + 45.0 * np.sin(2.0 * math.pi * 0.4 * t)) * (
            2.0 ** (28.0 * np.sin(2.0 * math.pi * 5.6 * t) / 1200.0)
        )
        phase = 2.0 * math.pi * np.cumsum(inst_f) / sr
        sig = 0.45 * np.sin(phase) + 0.22 * np.sin(2.0 * phase) + 0.10 * np.sin(3.0 * phase)
        # Insert a silence gap mid-chunk to verify active-frame index remapping across chunks
        sig[int(3.0 * sr) : int(3.4 * sr)] = 0.0
        sig[int(8.0 * sr) : int(8.3 * sr)] = 0.0

        got = self._assert_parity(sig, sr)
        assert len(got) > 1200
        assert int(np.sum(got > 0.0)) > 1024


class TestSheetDiffStemContainment:
    """Regression tests for CWE-22 stem validation and out_dir containment."""

    MINIMAL_XML = '<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0"/>'

    @pytest.mark.parametrize(
        "bad_stem",
        [
            "../inert-traversal-marker",
            "sub/name",
            r"a\b",
            "",
            ".",
            "..",
            "bad\x00stem",
        ],
    )
    def test_engrave_musicxml_rejects_invalid_stems(self, tmp_path: Path, bad_stem: str) -> None:
        from vocal_critic.sheet_diff import engrave_musicxml

        out_dir = tmp_path / "allowed_out"
        with pytest.raises(ValueError):
            engrave_musicxml(self.MINIMAL_XML, out_dir, stem=bad_stem, render_png=False)

        assert not (tmp_path / "inert-traversal-marker.musicxml").exists()
        assert not out_dir.exists()

    def test_engrave_musicxml_rejects_absolute_stem_and_symlink_escape(self, tmp_path: Path) -> None:
        from vocal_critic.sheet_diff import engrave_musicxml

        out_dir = tmp_path / "allowed_out"
        abs_stem = str(tmp_path / "inert-abs-marker")
        with pytest.raises(ValueError):
            engrave_musicxml(self.MINIMAL_XML, out_dir, stem=abs_stem, render_png=False)
        assert not (tmp_path / "inert-abs-marker.musicxml").exists()

        # Pre-existing symlink inside out_dir pointing outside must also be rejected
        out_dir.mkdir(parents=True, exist_ok=True)
        escaped = tmp_path / "escaped.musicxml"
        link_path = out_dir / "symlink_stem.musicxml"
        link_path.symlink_to(escaped)
        with pytest.raises(ValueError, match="outside out_dir"):
            engrave_musicxml(self.MINIMAL_XML, out_dir, stem="symlink_stem", render_png=False)
        assert not escaped.exists()

    @pytest.mark.parametrize("good_stem", ["audit_sheet", "S01_amazing_grace_solomon"])
    def test_engrave_musicxml_accepts_valid_stems_and_symlinked_out_dir(
        self, tmp_path: Path, good_stem: str,
    ) -> None:
        from vocal_critic.sheet_diff import engrave_musicxml

        real_out = tmp_path / "real_out"
        real_out.mkdir()
        link_out = tmp_path / "link_out"
        link_out.symlink_to(real_out, target_is_directory=True)

        res = engrave_musicxml(self.MINIMAL_XML, link_out, stem=good_stem, render_png=False)
        written = Path(res["musicxml_path"])
        assert written.exists()
        assert written.resolve().is_relative_to(real_out.resolve())

    def test_run_sheet_diff_audit_rejects_invalid_stems_before_transcription(
        self, tmp_path: Path,
    ) -> None:
        out_dir = tmp_path / "allowed_out"
        missing_wav = tmp_path / "does_not_exist.wav"
        for bad_stem in (
            "../inert-traversal-marker",
            "sub/name",
            r"a\b",
            str(tmp_path / "inert-abs-marker"),
        ):
            with pytest.raises(ValueError):
                run_sheet_diff_audit(
                    vocal_wav=missing_wav,
                    score={"title": "Test", "phrases": []},
                    out_dir=out_dir,
                    stem=bad_stem,
                    use_basic_pitch=False,
                    use_fcpe=False,
                    render_png=False,
                )
        assert not (tmp_path / "inert-traversal-marker_diff.json").exists()
        assert not (tmp_path / "inert-abs-marker_diff.json").exists()

    @pytest.mark.parametrize(
        "bad_stem_kind",
        ["../inert-traversal-marker", "sub/name", r"a\b", "ABSOLUTE"],
    )
    def test_cli_sheet_diff_rejects_invalid_stem_early(
        self, tmp_path: Path, bad_stem_kind: str,
    ) -> None:
        bad_stem = str(tmp_path / "inert-abs-marker") if bad_stem_kind == "ABSOLUTE" else bad_stem_kind
        out_dir = tmp_path / "allowed_out"
        env_path = str(Path(__file__).resolve().parents[1] / "src")
        res = subprocess.run(
            [
                sys.executable, "-m", "vocal_critic", "sheet-diff",
                "--vocal", str(tmp_path / "missing.wav"),
                "--score", str(tmp_path / "missing.json"),
                "--out-dir", str(out_dir),
                "--stem", bad_stem,
                "--no-basic-pitch", "--no-fcpe", "--no-png",
            ],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
            env={**dict(__import__("os").environ), "PYTHONPATH": env_path},
            timeout=30,
        )
        assert res.returncode == 2
        assert "Invalid --stem" in res.stderr
        assert not (tmp_path / "inert-traversal-marker.musicxml").exists()
        assert not (tmp_path / "inert-abs-marker.musicxml").exists()
        assert not out_dir.exists()


def test_cli_preflight_runs_without_numpy(tmp_path: Path) -> None:
    """Verify `python -m vocal_critic preflight --score` executes with pure stdlib and no NumPy."""
    score = {
        "title": "Stdlib Preflight Check",
        "key": "F major",
        "bpm": 72,
        "time_signature": "4/4",
        "total_sec": 8.0,
        "phrases": [
            {
                "pid": "V1",
                "singer": "solomon",
                "role": "solo",
                "start_sec": 0.5,
                "end_sec": 4.5,
                "lyrics": "Warm light falls",
                "sembridge_notes": [
                    {"text": "warm", "pitch": 57, "duration": 1.0, "note_type": 2},
                    {"text": "light", "pitch": 58, "duration": 0.5, "note_type": 2},
                    {"text": "falls", "pitch": 53, "duration": 2.0, "note_type": 2},
                ],
            }
        ],
    }
    score_path = tmp_path / "score.json"
    score_path.write_text(json.dumps(score), encoding="utf-8")

    env_path = str(Path(__file__).resolve().parents[1] / "src")
    runner = (
        "import sys\n"
        "class _BlockNumpy:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'numpy' or name.startswith('numpy.'):\n"
        "            raise ModuleNotFoundError(\"No module named 'numpy'\")\n"
        "        return None\n"
        "sys.meta_path.insert(0, _BlockNumpy())\n"
        "from vocal_critic.cli import main\n"
        f"rc = main(['preflight', '--score', {str(score_path)!r}])\n"
        "assert 'numpy' not in sys.modules\n"
        "raise SystemExit(rc)\n"
    )
    res = subprocess.run(
        [sys.executable, "-c", runner],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        env={**dict(__import__("os").environ), "PYTHONPATH": env_path},
        timeout=30,
    )
    assert res.returncode in (0, 1), f"stderr: {res.stderr}"
    payload = json.loads(res.stdout)
    assert payload["verdict"] in ("PASS", "WARN", "FAIL")
    assert isinstance(payload["score_0_100"], (int, float))


def test_shape_atlas_manifest_relative_paths_and_direct_cli_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from vocal_critic.cli import main as vc_main

    sr = 44_100
    notes = [(0.40, 1.10, 61), (1.70, 1.10, 65)]
    wav_data = _synth_sung_wav(notes, total_sec=3.2, sr=sr).astype(np.float32)
    score_obj = {
        "title": "Manifest Relative Test",
        "key": "Db Major",
        "total_sec": 3.2,
        "phrases": [
            {
                "pid": "p1",
                "start_sec": 0.40,
                "end_sec": 2.80,
                "syllables": [
                    {"word": "grace", "syl_text": "grace", "pitch": 61, "start_sec": 0.40, "duration_sec": 1.10},
                    {"word": "sweet", "syl_text": "sweet", "pitch": 65, "start_sec": 1.70, "duration_sec": 1.10},
                ],
            }
        ],
    }

    bundle_dir = tmp_path / "atlas_bundle"
    (bundle_dir / "audio").mkdir(parents=True)
    (bundle_dir / "scores").mkdir(parents=True)
    rel_wav = bundle_dir / "audio" / "rel_clip.wav"
    rel_score = bundle_dir / "scores" / "rel_score.json"
    _write_pcm16_wav(rel_wav, wav_data, sr=sr)
    rel_score.write_text(json.dumps(score_obj), encoding="utf-8")

    abs_dir = tmp_path / "elsewhere"
    abs_dir.mkdir(parents=True)
    abs_wav = abs_dir / "abs_clip.wav"
    _write_pcm16_wav(abs_wav, wav_data, sr=sr)

    manifest_p = bundle_dir / "manifest.json"
    manifest_p.write_text(
        json.dumps(
            [
                {"id": "rel_item", "wav": "audio/rel_clip.wav", "score": "scores/rel_score.json", "title": "Rel Item"},
                {"id": "abs_item", "wav": str(abs_wav), "title": "Abs Item"},
            ]
        ),
        encoding="utf-8",
    )

    other_cwd = tmp_path / "other_cwd"
    other_cwd.mkdir()
    monkeypatch.chdir(other_cwd)

    out_manifest = tmp_path / "out_manifest"
    rc = vc_main(
        [
            "shape-atlas",
            "--manifest",
            str(manifest_p),
            "--out-dir",
            str(out_manifest),
            "--no-fcpe",
            "--no-png",
        ]
    )
    assert rc in (0, 1)
    out_d = json.loads(capsys.readouterr().out)
    assert out_d["png_path"] is None
    assert [row["id"] for row in out_d["summary"]] == ["rel_item", "abs_item"]

    # Direct --vocal and --score remain relative to CWD.
    _write_pcm16_wav(other_cwd / "direct.wav", wav_data, sr=sr)
    (other_cwd / "direct_score.json").write_text(json.dumps(score_obj), encoding="utf-8")
    out_direct = tmp_path / "out_direct"
    rc_direct = vc_main(
        [
            "shape-atlas",
            "--vocal",
            "direct.wav",
            "--score",
            "direct_score.json",
            "--out-dir",
            str(out_direct),
            "--no-fcpe",
            "--no-png",
        ]
    )
    assert rc_direct in (0, 1)
    direct_d = json.loads(capsys.readouterr().out)
    assert direct_d["png_path"] is None
    assert [row["id"] for row in direct_d["summary"]] == ["direct"]


def test_shape_atlas_png_import_error_vs_render_and_write_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import types
    from vocal_critic.cli import main as vc_main

    sr = 44_100
    wav_data = _synth_sung_wav([(0.40, 1.10, 61)], total_sec=2.0, sr=sr).astype(np.float32)
    wav_p = tmp_path / "clip.wav"
    _write_pcm16_wav(wav_p, wav_data, sr=sr)

    # 1. Missing resvg_py (ImportError) skips PNG export gracefully with png_path=None.
    monkeypatch.setitem(sys.modules, "resvg_py", None)
    out_no_resvg = tmp_path / "out_no_resvg"
    rc_missing = vc_main(["shape-atlas", "--vocal", str(wav_p), "--out-dir", str(out_no_resvg), "--no-fcpe"])
    assert rc_missing in (0, 1)
    d_missing = json.loads(capsys.readouterr().out)
    assert d_missing["png_path"] is None
    assert json.loads((out_no_resvg / "shape_profiles.json").read_text(encoding="utf-8"))["png_path"] is None

    # 2. svg_to_bytes() failure exits non-zero with diagnostic message on stderr.
    bad_render_mod = types.ModuleType("resvg_py")

    def _boom_render(_svg: str) -> bytes:
        raise RuntimeError("svg render exploded")

    bad_render_mod.svg_to_bytes = _boom_render  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "resvg_py", bad_render_mod)
    rc_render_err = vc_main(["shape-atlas", "--vocal", str(wav_p), "--out-dir", str(tmp_path / "out_render_err"), "--no-fcpe"])
    captured_render = capsys.readouterr()
    assert rc_render_err == 1
    assert "svg render exploded" in captured_render.err
    assert "shape-atlas PNG" in captured_render.err

    # 3. write_bytes() failure exits non-zero with diagnostic message on stderr.
    ok_mod = types.ModuleType("resvg_py")
    ok_mod.svg_to_bytes = lambda _svg: b"\x89PNG\r\n\x1a\n"  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "resvg_py", ok_mod)

    orig_write_bytes = Path.write_bytes

    def _fail_png_write(self: Path, data: bytes) -> int:
        if self.suffix == ".png":
            raise OSError("disk full")
        return orig_write_bytes(self, data)

    monkeypatch.setattr(Path, "write_bytes", _fail_png_write)
    rc_write_err = vc_main(["shape-atlas", "--vocal", str(wav_p), "--out-dir", str(tmp_path / "out_write_err"), "--no-fcpe"])
    captured_write = capsys.readouterr()
    assert rc_write_err == 1
    assert "disk full" in captured_write.err
    assert "shape-atlas PNG" in captured_write.err

    # 4. Working resvg_py writes PNG and populates png_path.
    monkeypatch.setattr(Path, "write_bytes", orig_write_bytes)
    out_ok = tmp_path / "out_ok"
    rc_ok = vc_main(["shape-atlas", "--vocal", str(wav_p), "--out-dir", str(out_ok), "--no-fcpe"])
    assert rc_ok in (0, 1)
    d_ok = json.loads(capsys.readouterr().out)
    assert d_ok["png_path"] == str(out_ok / "vocal_shape_atlas.png")
    assert (out_ok / "vocal_shape_atlas.png").read_bytes() == b"\x89PNG\r\n\x1a\n"

