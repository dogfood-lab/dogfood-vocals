"""Unit and CLI tests for vocal_critic.scorecard (Unified 3-Engine Studio Vocal Scorecard)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import wave

import numpy as np
import pytest

from vocal_critic import (
    ExpressivenessReport,
    GlitchEvent,
    GlitchForensicsReport,
    StudioVocalScorecard,
    VibratoReport,
    audit_vocal_scorecard,
    render_scorecard_markdown,
)
from vocal_critic.cli import main as vocal_critic_main
from vocal_critic.scorecard import _build_action_items, _compute_expression_score


def _write_wav(path: Path, samples: np.ndarray, sr: int = 16000) -> None:
    pcm = np.clip(samples, -1.0, 1.0)
    data = (pcm * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(data.tobytes())


def _synth_note(
    duration_sec: float,
    f0: float,
    amp: float,
    *,
    sr: int = 16000,
    rate_hz: float = 5.5,
    extent_cents: float = 25.0,
    delayed_bloom: bool = True,
    swell: bool = True,
) -> np.ndarray:
    n = int(round(duration_sec * sr))
    t = np.arange(n, dtype=np.float64) / float(sr)
    u = t / max(duration_sec, 1e-6)
    if delayed_bloom:
        v_env = np.clip((u - 0.28) / 0.17, 0.0, 1.0)
        v_env = 0.5 * (1.0 - np.cos(math.pi * v_env))
        v_env = np.where(u <= 0.28, 0.0, np.where(u >= 0.45, 1.0, v_env))
    else:
        v_env = np.ones_like(t)
    vib_c = extent_cents * v_env * np.sin(2.0 * math.pi * rate_hz * t)
    inst_freq = f0 * (2.0 ** (vib_c / 1200.0))
    phase = 2.0 * math.pi * np.cumsum(inst_freq) / float(sr)
    y = 0.65 * np.sin(phase) + 0.25 * np.sin(2.0 * phase) + 0.10 * np.sin(3.0 * phase)
    if swell:
        a_env = 0.45 + 0.55 * (np.sin(math.pi * u) ** 1.1)
    else:
        a_env = np.ones_like(t)
    fade = min(int(0.03 * sr), n // 6)
    if fade > 0:
        a_env[:fade] *= 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, fade)))
        a_env[-fade:] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, fade)))
    return (amp * a_env * y).astype(np.float64)


def _synth_four_phrase_vocal(
    sr: int = 16000,
    *,
    expressive: bool = True,
    extent_cents: float = 25.0,
    delayed_bloom: bool = True,
) -> tuple[np.ndarray, dict]:
    gap = np.zeros(int(0.35 * sr), dtype=np.float64)
    if expressive:
        specs = [
            (1.5, 220.0, 0.20, "grace"),
            (1.5, 261.63, 0.28, "sweet"),
            (1.8, 293.66, 0.40, "sound"),
            (1.5, 220.0, 0.22, "home"),
        ]
    else:
        specs = [
            (1.5, 261.63, 0.25, "grace"),
            (1.5, 261.63, 0.25, "sweet"),
            (1.5, 261.63, 0.25, "sound"),
            (1.5, 261.63, 0.25, "home"),
        ]
    chunks: list[np.ndarray] = [gap]
    phrases = []
    t = 0.35
    for idx, (dur, f0, amp, text) in enumerate(specs):
        chunks.append(
            _synth_note(
                dur,
                f0,
                amp,
                sr=sr,
                rate_hz=5.5,
                extent_cents=extent_cents,
                delayed_bloom=delayed_bloom,
                swell=expressive,
            )
        )
        chunks.append(gap)
        phrases.append(
            {
                "id": f"P{idx + 1}",
                "syllables": [
                    {
                        "text": text,
                        "start_sec": t,
                        "end_sec": t + dur,
                        "duration_sec": dur,
                    }
                ],
            }
        )
        t += dur + 0.35
    return np.concatenate(chunks), {"phrases": phrases}


class TestStudioVocalScorecard:
    def test_clean_expressive_controlled_bloom_is_studio_ready(self, tmp_path: Path) -> None:
        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        wav_path = tmp_path / "clean_bloom.wav"
        _write_wav(wav_path, audio, sr=sr)

        rep = audit_vocal_scorecard(wav_path, score=score, use_fcpe=False)
        assert isinstance(rep, StudioVocalScorecard)
        assert rep.overall_verdict == "STUDIO_READY"
        assert rep.composite_score_0_100 >= 75.0
        assert rep.glitch["verdict"] == "PASS"
        assert rep.glitch["fail_count"] == 0
        assert rep.vibrato["verdict"] == "CONTROLLED_BLOOM"
        assert rep.expression["verdict"] in ("EXPRESSIVE", "MODERATE")

        d = rep.to_dict()
        assert d["schema_version"] == "vocal-critic-scorecard/v1"
        assert d["overall_verdict"] == "STUDIO_READY"
        json.dumps(d)

    def test_flat_monotone_vocal_needs_polish_with_law_x(self, tmp_path: Path) -> None:
        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=False, extent_cents=0.0, delayed_bloom=False)
        wav_path = tmp_path / "flat_monotone.wav"
        _write_wav(wav_path, audio, sr=sr)

        rep = audit_vocal_scorecard(wav_path, score=score, use_fcpe=False)
        assert rep.overall_verdict == "NEEDS_POLISH"
        assert rep.vibrato["verdict"] == "STRAIGHT_FLAT"
        assert rep.vibrato["dead_flat_count"] >= 1
        assert any("Law X" in item for item in rep.action_items)

    def test_glitched_vocal_with_transient_click_fails_and_caps_score(self, tmp_path: Path) -> None:
        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        # Inject sharp full-scale transient clicks inside active holds.
        audio_glitch = audio.copy()
        for t_click in (1.0, 2.8, 4.9):
            idx = int(t_click * sr)
            audio_glitch[idx] = 0.99
            audio_glitch[idx + 1] = -0.99
        wav_path = tmp_path / "glitched_click.wav"
        _write_wav(wav_path, audio_glitch, sr=sr)

        rep = audit_vocal_scorecard(wav_path, score=score, use_fcpe=False)
        assert rep.overall_verdict == "FAIL"
        assert rep.glitch["verdict"] == "FAIL"
        assert rep.glitch["fail_count"] >= 1
        assert rep.composite_score_0_100 <= 49.0
        assert any("Glitch Forensics FAIL" in item for item in rep.action_items)

    def test_render_scorecard_markdown_structure(self, tmp_path: Path) -> None:
        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        wav_path = tmp_path / "clean_md.wav"
        _write_wav(wav_path, audio, sr=sr)

        rep = audit_vocal_scorecard(wav_path, score=score, use_fcpe=False)
        md = render_scorecard_markdown(rep)
        assert "### Studio Vocal Scorecard:" in md
        assert "| Pillar | Verdict | Score | Key Metrics |" in md
        assert "Glitch Forensics (5-Gate)" in md
        assert "Vibrato Mastery" in md
        assert "Clarity & Expressiveness" in md
        assert "#### Action Items" in md
        assert "None required" in md

    def test_scoring_and_action_item_edge_branches(self) -> None:
        expr_none = ExpressivenessReport(
            phrase_rms_db=[-18.0],
            phrase_rms_range_db=2.0,
            climax_lift_db=None,
            mean_swell_db=None,
            glare_to_warmth_db=-6.0,
            cpps_median_db=None,
            verdict="MODERATE",
        )
        expr_hi_cpps = ExpressivenessReport(
            phrase_rms_db=[-18.0, -17.0],
            phrase_rms_range_db=1.0,
            climax_lift_db=0.0,
            mean_swell_db=0.2,
            glare_to_warmth_db=-5.0,
            cpps_median_db=23.5,
            verdict="FLAT_OR_METALLIC",
        )
        s_none = _compute_expression_score(expr_none)
        s_hi = _compute_expression_score(expr_hi_cpps)
        assert 0.0 <= s_none <= 100.0
        assert 0.0 <= s_hi < s_none

        # Glitch WARN, wobble, high glare, flat/metallic, over-periodic CPPS
        g_warn = GlitchForensicsReport(
            verdict="WARN",
            clean_score_0_100=91.0,
            counts={"total": 2, "fail_events": 0, "warn_events": 2},
            events=[GlitchEvent(kind="v_notch_hiccup", severity="WARN", time_sec=1.25, duration_ms=40.0, magnitude=7.1, unit="dB")],
            flags=["MID_NOTE_ENVELOPE_HICCUP"],
        )
        v_wob = VibratoReport(
            holds=[],
            hold_count=1,
            median_rate_hz=7.4,
            median_extent_cents=55.0,
            p90_extent_cents=60.0,
            delayed_onset_ratio=0.9,
            excessive_wobble_count=1,
            dead_flat_count=0,
            vibrato_score_0_100=40.0,
            verdict="TOO_WIDE_WOBBLE",
        )
        items = _build_action_items(g_warn, expr_hi_cpps, v_wob)
        joined = "\n".join(items)
        assert "Glitch Forensics WARN" in joined
        assert "Straight->Vibrato hybrid prompt" in joined
        assert "Zero-IMD" in joined
        assert "Wave 19 Law IX" in joined
        assert "Over-periodic CPPS" in joined

        # Glitch FAIL without events list + IRREGULAR vibrato
        g_fail_empty = GlitchForensicsReport(
            verdict="FAIL",
            clean_score_0_100=70.0,
            counts={"total": 1, "fail_events": 1, "warn_events": 0},
            events=[],
        )
        v_irreg = VibratoReport(
            holds=[],
            hold_count=1,
            median_rate_hz=5.2,
            median_extent_cents=12.0,
            p90_extent_cents=14.0,
            delayed_onset_ratio=1.0,
            excessive_wobble_count=0,
            dead_flat_count=0,
            vibrato_score_0_100=62.0,
            verdict="IRREGULAR",
        )
        items2 = _build_action_items(g_fail_empty, expr_none, v_irreg)
        joined2 = "\n".join(items2)
        assert "Glitch Forensics FAIL" in joined2
        assert "Irregular vibrato bloom" in joined2


class TestScorecardCLI:
    def test_cli_json_markdown_out_json_and_text_modes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        clean_wav = tmp_path / "clean.wav"
        glitch_wav = tmp_path / "glitch.wav"
        score_path = tmp_path / "score.json"
        out_json = tmp_path / "reports" / "scorecard.json"

        _write_wav(clean_wav, audio, sr=sr)
        audio_g = audio.copy()
        idx = int(1.0 * sr)
        audio_g[idx] = 0.99
        audio_g[idx + 1] = -0.99
        _write_wav(glitch_wav, audio_g, sr=sr)
        score_path.write_text(json.dumps(score), encoding="utf-8")

        # --json + --out-json on clean vocal -> exit 0
        rc = vocal_critic_main(
            ["scorecard", str(clean_wav), "--score", str(score_path), "--json", "--out-json", str(out_json)]
        )
        out = capsys.readouterr().out
        assert rc == 0
        payload = json.loads(out)
        assert payload["overall_verdict"] == "STUDIO_READY"
        assert out_json.exists()
        assert json.loads(out_json.read_text(encoding="utf-8"))["overall_verdict"] == "STUDIO_READY"

        # --markdown on clean vocal -> exit 0
        rc_md = vocal_critic_main(["scorecard", str(clean_wav), "--score", str(score_path), "--markdown"])
        out_md = capsys.readouterr().out
        assert rc_md == 0
        assert "| Pillar | Verdict | Score | Key Metrics |" in out_md

        # Plain text on glitched vocal -> exit 1
        rc_fail = vocal_critic_main(["scorecard", str(glitch_wav), "--score", str(score_path)])
        out_fail = capsys.readouterr().out
        assert rc_fail == 1
        assert "Studio Vocal Scorecard:" in out_fail
        assert "FAIL" in out_fail


class TestSprint40CryWarmthAndMixPocket:
    def test_scorecard_populates_cry_warmth_and_backing_mix_pocket(self, tmp_path: Path) -> None:
        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        vocal_path = tmp_path / "vocal.wav"
        backing_hot_path = tmp_path / "backing_quiet.wav"
        _write_wav(vocal_path, audio, sr=sr)
        # Quiet backing so vocal mid pocket delta > +7.0 dB (TOO_HOT_MASKING).
        t = np.arange(len(audio), dtype=np.float64) / float(sr)
        backing_quiet = 0.02 * np.sin(2.0 * math.pi * 600.0 * t)
        _write_wav(backing_hot_path, backing_quiet, sr=sr)

        rep_base = audit_vocal_scorecard(vocal_path, score=score, use_fcpe=False)
        assert rep_base.cry_warmth is not None
        assert "verdict" in rep_base.cry_warmth
        assert rep_base.mix_pocket is None

        rep = audit_vocal_scorecard(
            vocal_path,
            score=score,
            backing_wav=backing_hot_path,
            use_fcpe=False,
        )
        assert rep.cry_warmth is not None
        assert rep.mix_pocket is not None
        assert rep.mix_pocket["verdict"] == "TOO_HOT_MASKING"
        assert rep.composite_score_0_100 == rep_base.composite_score_0_100
        assert rep.overall_verdict == rep_base.overall_verdict
        assert any("PAT-030" in item for item in rep.action_items)

        d = rep.to_dict()
        assert d["cry_warmth"] is not None
        assert d["mix_pocket"]["verdict"] == "TOO_HOT_MASKING"
        json.dumps(d)

        md = render_scorecard_markdown(rep)
        assert "Cry/Sob Warmth (PAT-027)" in md
        assert "Mix Vocal Pocket (PAT-030)" in md

    def test_scorecard_backing_sample_rate_mismatch_raises(self, tmp_path: Path) -> None:
        audio, _ = _synth_four_phrase_vocal(sr=16000, expressive=True, extent_cents=25.0, delayed_bloom=True)
        vocal_path = tmp_path / "vocal_16k.wav"
        backing_path = tmp_path / "backing_22k.wav"
        _write_wav(vocal_path, audio, sr=16000)
        _write_wav(backing_path, np.zeros(1000, dtype=np.float64), sr=22050)

        with pytest.raises(ValueError, match="Sample rate mismatch"):
            audit_vocal_scorecard(vocal_path, backing_wav=backing_path, use_fcpe=False)

    def test_cli_scorecard_backing_flag(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        vocal_path = tmp_path / "vocal.wav"
        backing_path = tmp_path / "backing.wav"
        score_path = tmp_path / "score.json"
        _write_wav(vocal_path, audio, sr=sr)
        t = np.arange(len(audio), dtype=np.float64) / float(sr)
        _write_wav(backing_path, 0.02 * np.sin(2.0 * math.pi * 600.0 * t), sr=sr)
        score_path.write_text(json.dumps(score), encoding="utf-8")

        rc = vocal_critic_main(
            ["scorecard", str(vocal_path), "--score", str(score_path), "--backing", str(backing_path), "--json"]
        )
        payload = json.loads(capsys.readouterr().out)
        assert rc == 0
        assert payload["cry_warmth"] is not None
        assert payload["mix_pocket"] is not None
        assert payload["mix_pocket"]["verdict"] == "TOO_HOT_MASKING"

        rc_txt = vocal_critic_main(
            ["scorecard", str(vocal_path), "--score", str(score_path), "--backing", str(backing_path)]
        )
        out_txt = capsys.readouterr().out
        assert rc_txt == 0
        assert "Cry/Sob Warmth:" in out_txt
        assert "Mix Vocal Pocket:" in out_txt



class TestSprint43RubatoAwareAlignment:
    @pytest.mark.parametrize("bad_lag", [-1.0, 250.1, float("nan"), float("inf"), float("-inf")])
    def test_invalid_max_rubato_lag_ms_raises_value_error(self, bad_lag: float) -> None:
        from vocal_critic import audit_vocal_glitches

        y = np.zeros(16000, dtype=np.float32)
        with pytest.raises(ValueError, match="max_rubato_lag_ms"):
            audit_vocal_glitches(y, sr=16000, max_rubato_lag_ms=bad_lag)

    def test_lagged_phrase_consonant_dip_cleared_by_auto_and_explicit_lag(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from vocal_critic import audit_vocal_glitches

        sr = 16000
        lead = np.zeros(int(0.46 * sr), dtype=np.float64)  # +60 ms lag past score start at 0.40 s
        s1 = _synth_note(0.40, 220.0, 0.30, sr=sr, extent_cents=0.0, delayed_bloom=False, swell=False)
        s2 = _synth_note(0.60, 261.63, 0.30, sr=sr, extent_cents=0.0, delayed_bloom=False, swell=False)
        # Inject a legitimate brief consonant closure dip right at the shifted syllable boundary (t = 0.86 s)
        dip = np.linspace(1.0, 0.08, int(0.015 * sr))
        rise = np.linspace(0.08, 1.0, int(0.015 * sr))
        s1[-len(dip) :] *= dip
        s2[: len(rise)] *= rise
        tail = np.zeros(int(0.25 * sr), dtype=np.float64)
        audio = np.concatenate([lead, s1, s2, tail])

        score_auto = {
            "phrases": [
                {
                    "pid": "P1",
                    "syllables": [
                        {"text": "mid", "start_sec": 0.40, "duration_sec": 0.40, "end_sec": 0.80},
                        {"text": "night", "start_sec": 0.80, "duration_sec": 0.60, "end_sec": 1.40},
                    ],
                }
            ]
        }
        score_explicit = {
            "phrases": [
                {
                    "pid": "P1",
                    "rubato_lag_ms": 60.0,
                    "syllables": [
                        {"text": "mid", "start_sec": 0.40, "duration_sec": 0.40, "end_sec": 0.80},
                        {"text": "night", "start_sec": 0.80, "duration_sec": 0.60, "end_sec": 1.40},
                    ],
                }
            ]
        }

        wav_path = tmp_path / "lagged_dip.wav"
        score_path = tmp_path / "score_auto.json"
        _write_wav(wav_path, audio, sr=sr)
        score_path.write_text(json.dumps(score_auto), encoding="utf-8")

        # Default 0.0 ms sees the shifted consonant closure as a mid-note v_notch_hiccup FAIL
        rep_zero = audit_vocal_glitches(wav_path, score=score_auto, use_fcpe=False, max_rubato_lag_ms=0.0)
        assert any(e.kind == "v_notch_hiccup" for e in rep_zero.events)
        assert rep_zero.counts["fail_events"] >= 1

        # Auto-estimated lag with max_rubato_lag_ms=80.0 aligns and clears the false positive
        rep_auto = audit_vocal_glitches(wav_path, score=score_auto, use_fcpe=False, max_rubato_lag_ms=80.0)
        assert rep_auto.counts["fail_events"] == 0
        assert not any(e.kind == "v_notch_hiccup" for e in rep_auto.events)

        # Explicit phrase rubato_lag_ms=60.0 also aligns cleanly
        rep_exp = audit_vocal_glitches(wav_path, score=score_explicit, use_fcpe=False, max_rubato_lag_ms=80.0)
        assert rep_exp.counts["fail_events"] == 0

        # CLI flags: glitch-scan and scorecard forward --max-rubato-lag-ms
        rc_gl = vocal_critic_main(
            ["glitch-scan", "--vocal", str(wav_path), "--score", str(score_path), "--no-fcpe", "--max-rubato-lag-ms", "80"]
        )
        gl_json = json.loads(capsys.readouterr().out)
        assert rc_gl == 0
        assert gl_json["counts"]["fail_events"] == 0

        rc_sc = vocal_critic_main(
            ["scorecard", str(wav_path), "--score", str(score_path), "--no-fcpe", "--max-rubato-lag-ms", "80", "--json"]
        )
        sc_json = json.loads(capsys.readouterr().out)
        assert rc_sc == 0
        assert sc_json["glitch"]["fail_count"] == 0

    def test_voiceless_onset_detached_pre_chirp_still_fails_with_rubato_lag(self, tmp_path: Path) -> None:
        from vocal_critic import audit_vocal_glitches

        sr = 16000
        pre_sil = np.zeros(int(0.20 * sr), dtype=np.float64)
        chirp = _synth_note(0.05, 220.0, 0.25, sr=sr, extent_cents=0.0, delayed_bloom=False, swell=False)
        gap = np.zeros(int(0.15 * sr), dtype=np.float64)
        note = _synth_note(0.80, 261.63, 0.30, sr=sr, extent_cents=0.0, delayed_bloom=False, swell=False)
        audio = np.concatenate([pre_sil, chirp, gap, note])
        # Detached chirp sits at 0.20..0.25 s; voiceless "stone" begins at 0.40 s
        score = {
            "phrases": [
                {
                    "pid": "P1",
                    "rubato_lag_ms": 0.0,
                    "syllables": [{"text": "stone", "start_sec": 0.40, "duration_sec": 0.80, "end_sec": 1.20}],
                }
            ]
        }
        wav_path = tmp_path / "voiceless_chirp.wav"
        _write_wav(wav_path, audio, sr=sr)

        rep = audit_vocal_glitches(wav_path, score=score, use_fcpe=False, max_rubato_lag_ms=80.0)
        assert any(e.kind == "orphan_chirp" and e.severity == "FAIL" for e in rep.events)


class TestSprint44Pat032RmsCliffGuard:
    def test_smooth_arch_has_no_cliff_penalty_and_stays_expressive(self, tmp_path: Path) -> None:
        from vocal_critic import audit_vocal_expressiveness

        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        rep = audit_vocal_expressiveness(audio, sr=sr, score=score)
        assert rep.max_adjacent_rms_step_db <= 5.5
        assert rep.verdict == "EXPRESSIVE"
        assert not any("PAT-032" in n for n in rep.notes)

        wav_path = tmp_path / "smooth_arch.wav"
        _write_wav(wav_path, audio, sr=sr)
        sc = audit_vocal_scorecard(wav_path, score=score, use_fcpe=False)
        assert sc.expression["max_adjacent_rms_step_db"] <= 5.5
        assert sc.expression["verdict"] == "EXPRESSIVE"
        assert not any("PAT-032" in item for item in sc.action_items)

    def test_unleveled_8db_tier_cliff_penalized_and_leveled_restores_expressive(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from vocal_critic import audit_vocal_expressiveness, level_phrases_rms_before_contour

        sr = 16000
        gap = np.zeros(int(0.35 * sr), dtype=np.float64)
        # P1 (-14 dB relative) -> P2 (drop ~8.0 dB) -> P3 (jump ~8.0 dB) -> P4 (drop ~6 dB)
        raw_clips = [
            _synth_note(1.5, 220.0, 0.25, sr=sr, extent_cents=25.0, delayed_bloom=True, swell=True),
            _synth_note(1.5, 261.63, 0.28, sr=sr, extent_cents=25.0, delayed_bloom=True, swell=True),
            _synth_note(1.8, 293.66, 0.48, sr=sr, extent_cents=25.0, delayed_bloom=True, swell=True),
            _synth_note(1.5, 220.0, 0.18, sr=sr, extent_cents=25.0, delayed_bloom=True, swell=True),
        ]

        def _pack(clips: list[np.ndarray]) -> tuple[np.ndarray, dict]:
            chunks: list[np.ndarray] = [gap]
            phrases = []
            t = 0.35
            texts = ["grace", "sweet", "sound", "home"]
            for idx, (c, txt) in enumerate(zip(clips, texts)):
                dur = len(c) / float(sr)
                chunks.append(np.asarray(c, dtype=np.float64))
                chunks.append(gap)
                phrases.append(
                    {
                        "id": f"P{idx + 1}",
                        "syllables": [{"text": txt, "start_sec": t, "end_sec": t + dur, "duration_sec": dur}],
                    }
                )
                t += dur + 0.35
            return np.concatenate(chunks), {"phrases": phrases}

        # Un-leveled multi-tier vocal: ~8.5 dB step drop P3 -> P4
        raw_audio, score = _pack(raw_clips)
        raw_wav = tmp_path / "unleveled_cliff.wav"
        score_path = tmp_path / "score.json"
        _write_wav(raw_wav, raw_audio, sr=sr)
        score_path.write_text(json.dumps(score), encoding="utf-8")

        expr_raw = audit_vocal_expressiveness(raw_audio, sr=sr, score=score)
        assert expr_raw.max_adjacent_rms_step_db > 5.5
        assert expr_raw.verdict == "MODERATE"
        assert any("PAT-032" in n for n in expr_raw.notes)

        sc_raw = audit_vocal_scorecard(raw_wav, score=score, use_fcpe=False)
        assert sc_raw.expression["max_adjacent_rms_step_db"] > 5.5
        assert sc_raw.expression["verdict"] == "MODERATE"
        assert sc_raw.expression_score_0_100 < 85.0
        assert any("PAT-032" in item and "level_phrases_rms_before_contour" in item for item in sc_raw.action_items)

        # CLI expression-scan: text and JSON modes
        rc_txt = vocal_critic_main(["expression-scan", str(raw_wav), "--score", str(score_path)])
        out_txt = capsys.readouterr().out
        assert rc_txt == 0
        assert "Max Adj RMS Step:" in out_txt

        rc_js = vocal_critic_main(["expression-scan", str(raw_wav), "--score", str(score_path), "--json"])
        out_js = json.loads(capsys.readouterr().out)
        assert rc_js == 0
        assert out_js["max_adjacent_rms_step_db"] > 5.5

        # Leveling with PAT-032 before applying contour restores EXPRESSIVE and clears PAT-032 action item
        leveled_clips = level_phrases_rms_before_contour(
            [np.asarray(c, dtype=np.float32) for c in raw_clips],
            contour_db=[-1.2, 0.0, 2.0, -0.4],
            target_rms_db=-18.0,
        )
        lvl_audio, lvl_score = _pack(leveled_clips)
        lvl_wav = tmp_path / "leveled_smooth.wav"
        _write_wav(lvl_wav, lvl_audio, sr=sr)

        expr_lvl = audit_vocal_expressiveness(lvl_audio, sr=sr, score=lvl_score)
        assert expr_lvl.max_adjacent_rms_step_db <= 5.5
        assert expr_lvl.verdict == "EXPRESSIVE"

        sc_lvl = audit_vocal_scorecard(lvl_wav, score=lvl_score, use_fcpe=False)
        assert sc_lvl.expression["verdict"] == "EXPRESSIVE"
        assert sc_lvl.expression_score_0_100 > sc_raw.expression_score_0_100
        assert not any("PAT-032" in item for item in sc_lvl.action_items)


class TestSprint48ScorecardSwooshAndScatGroove:
    """Tests for PAT-035 breath-swoosh guard and PAT-038..041 scat/swing groove integration."""

    def test_clean_gaps_pass_and_synthetic_swoosh_penalizes_scorecard(self, tmp_path: Path) -> None:
        sr = 16000
        clean_audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        clean_wav = tmp_path / "clean_dry_gaps.wav"
        _write_wav(clean_wav, clean_audio, sr=sr)

        sc_clean = audit_vocal_scorecard(clean_wav, score=score, use_fcpe=False)
        assert sc_clean.breath_swoosh is not None
        assert sc_clean.breath_swoosh["verdict"] == "PASS"
        assert sc_clean.breath_swoosh["flagged_gap_count"] == 0
        assert sc_clean.scat_groove is None
        assert sc_clean.overall_verdict == "STUDIO_READY"
        assert not any("PAT-035" in item for item in sc_clean.action_items)

        d_clean = sc_clean.to_dict()
        assert d_clean["breath_swoosh"]["verdict"] == "PASS"
        assert d_clean["scat_groove"] is None

        # Inject deterministic -34 dBFS white-noise swooshes inside the 3 inter-phrase gaps
        rng = np.random.default_rng(48)
        noisy_audio = clean_audio.copy()
        target_rms = 10.0 ** (-34.0 / 20.0)
        spans = score["phrases"]
        for i in range(1, len(spans)):
            prev_end = float(spans[i - 1]["syllables"][-1]["end_sec"])
            cur_start = float(spans[i]["syllables"][0]["start_sec"])
            g0 = int(round((prev_end + 0.05) * sr))
            g1 = int(round((cur_start - 0.05) * sr))
            noise = rng.standard_normal(g1 - g0)
            noise *= target_rms / max(1e-9, float(np.sqrt(np.mean(noise * noise))))
            noisy_audio[g0:g1] += noise

        noisy_wav = tmp_path / "swoosh_gaps.wav"
        _write_wav(noisy_wav, noisy_audio, sr=sr)

        sc_noisy = audit_vocal_scorecard(noisy_wav, score=score, use_fcpe=False)
        assert sc_noisy.breath_swoosh is not None
        assert sc_noisy.breath_swoosh["verdict"] == "SYNTHETIC_SWOOSH_EXPOSED"
        assert sc_noisy.breath_swoosh["flagged_gap_count"] == 3
        assert sc_noisy.breath_swoosh["total_gaps_checked"] == 3
        assert sc_noisy.breath_swoosh["max_gap_rms_db"] > -40.0
        assert sc_noisy.overall_verdict == "NEEDS_POLISH"
        assert sc_noisy.composite_score_0_100 <= round(max(0.0, sc_clean.composite_score_0_100 - 17.5), 1)
        assert any(
            "PAT-035" in item and "3/3" in item for item in sc_noisy.action_items
        )

        md = render_scorecard_markdown(sc_noisy)
        assert "Breath Swoosh (PAT-035)" in md
        assert "SYNTHETIC_SWOOSH_EXPOSED" in md

    def test_auto_scat_groove_trigger_cli_flag_markdown_and_pat038_action_item(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        sr = 16000
        audio, base_score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        wav = tmp_path / "swung_take.wav"
        _write_wav(wav, audio, sr=sr)

        # (1) Automatic trigger via swing_ratio >= 1.20
        score_swing = dict(base_score)
        score_swing["swing_ratio"] = 1.67
        sc_swing = audit_vocal_scorecard(wav, score=score_swing, use_fcpe=False)
        assert sc_swing.scat_groove is not None
        assert sc_swing.scat_groove["schema_version"] == "vocal-critic-scat-shape/v1"

        # (2) Automatic trigger via accompaniment_style == "swung_jazz_blues"
        score_style = dict(base_score)
        score_style["accompaniment_style"] = "swung_jazz_blues"
        sc_style = audit_vocal_scorecard(wav, score=score_style, use_fcpe=False)
        assert sc_style.scat_groove is not None
        assert sc_style.scat_groove["schema_version"] == "vocal-critic-scat-shape/v1"

        # (3) Explicit CLI --scat-groove without score (JSON + Markdown + plain text)
        rc_js = vocal_critic_main(["scorecard", str(wav), "--scat-groove", "--no-fcpe", "--json"])
        assert rc_js in (0, 1)
        payload = json.loads(capsys.readouterr().out)
        assert payload["scat_groove"] is not None
        assert payload["scat_groove"]["schema_version"] == "vocal-critic-scat-shape/v1"

        rc_md = vocal_critic_main(["scorecard", str(wav), "--scat-groove", "--no-fcpe", "--markdown"])
        assert rc_md in (0, 1)
        md = capsys.readouterr().out
        assert "Scat/Swing Groove (PAT-038..041)" in md

        score_p = tmp_path / "score.json"
        score_p.write_text(json.dumps(base_score), encoding="utf-8")
        rc_txt = vocal_critic_main(["scorecard", str(wav), "--score", str(score_p), "--scat-groove", "--no-fcpe"])
        assert rc_txt in (0, 1)
        txt = capsys.readouterr().out
        assert "Breath Swoosh:" in txt
        assert "Scat/Swing Groove:" in txt

        # (4) PAT-038 remediation item on UNPITCHED_SPEECH_PATTER
        g_ok = GlitchForensicsReport(
            verdict="PASS", clean_score_0_100=95.0,
            counts={"fail_events": 0, "warn_events": 0}, flags=[], cpps_median_db=12.0, events=[],
        )
        e_ok = ExpressivenessReport(
            phrase_rms_db=[-18.0, -16.0, -14.0, -17.0],
            verdict="EXPRESSIVE", phrase_rms_range_db=6.0, climax_lift_db=2.0,
            mean_swell_db=3.0, glare_to_warmth_db=-16.0, cpps_median_db=12.0, notes=[],
        )
        v_ok = VibratoReport(
            verdict="CONTROLLED_BLOOM", vibrato_score_0_100=92.0, hold_count=4,
            median_rate_hz=5.5, median_extent_cents=25.0, p90_extent_cents=32.0,
            delayed_onset_ratio=2.0, excessive_wobble_count=0, dead_flat_count=0,
            holds=[], notes=[],
        )
        actions = _build_action_items(
            g_ok, e_ok, v_ok,
            scat_groove={"verdict": "UNPITCHED_SPEECH_PATTER", "voiced_pitch_lock_ratio": 0.123},
        )
        assert any("PAT-038" in a and "0.123" in a for a in actions)


class TestAudioFeatureBundleSharing:
    def test_standard_mode_calls_shared_dsp_once(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import vocal_critic.expression as ex_mod
        import vocal_critic.glitch_forensics as gf_mod
        import vocal_critic.physics as ph_mod
        import vocal_critic.scorecard as sc_mod
        import vocal_critic.shape_profiler as sp_mod
        import vocal_critic.vibrato as vib_mod

        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        wav_path = tmp_path / "shared_std.wav"
        _write_wav(wav_path, audio, sr=sr)

        counts = {"read_wav_mono": 0, "cpps": 0, "yin": 0}
        orig_read = ph_mod.read_wav_mono
        orig_cpps = gf_mod._compute_cpps_10ms
        orig_yin = ph_mod.extract_f0_yin_10ms

        def spy_read(*args, **kwargs):
            counts["read_wav_mono"] += 1
            return orig_read(*args, **kwargs)

        def spy_cpps(*args, **kwargs):
            counts["cpps"] += 1
            return orig_cpps(*args, **kwargs)

        def spy_yin(*args, **kwargs):
            counts["yin"] += 1
            return orig_yin(*args, **kwargs)

        for mod in (ph_mod, sc_mod, gf_mod, sp_mod):
            monkeypatch.setattr(mod, "read_wav_mono", spy_read)
        for mod in (gf_mod, ex_mod):
            monkeypatch.setattr(mod, "_compute_cpps_10ms", spy_cpps)
        for mod in (ph_mod, gf_mod, vib_mod, sp_mod):
            monkeypatch.setattr(mod, "extract_f0_yin_10ms", spy_yin)

        audit_vocal_scorecard(wav_path, use_fcpe=False)
        assert counts == {"read_wav_mono": 1, "cpps": 1, "yin": 1}

        for k in counts:
            counts[k] = 0
        audit_vocal_scorecard(wav_path, score=score, use_fcpe=False)
        assert counts == {"read_wav_mono": 1, "cpps": 1, "yin": 1}

    def test_scat_groove_reuses_full_band_and_separates_bandlimited_f0(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import vocal_critic.expression as ex_mod
        import vocal_critic.glitch_forensics as gf_mod
        import vocal_critic.physics as ph_mod
        import vocal_critic.scorecard as sc_mod
        import vocal_critic.shape_profiler as sp_mod
        import vocal_critic.vibrato as vib_mod

        sr = 16000
        audio, _ = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        wav_path = tmp_path / "shared_scat.wav"
        _write_wav(wav_path, audio, sr=sr)

        counts = {"read_wav_mono": 0, "cpps": 0, "yin": 0}
        orig_read = ph_mod.read_wav_mono
        orig_cpps = gf_mod._compute_cpps_10ms
        orig_yin = ph_mod.extract_f0_yin_10ms

        def spy_read(*args, **kwargs):
            counts["read_wav_mono"] += 1
            return orig_read(*args, **kwargs)

        def spy_cpps(*args, **kwargs):
            counts["cpps"] += 1
            return orig_cpps(*args, **kwargs)

        def spy_yin(*args, **kwargs):
            counts["yin"] += 1
            return orig_yin(*args, **kwargs)

        for mod in (ph_mod, sc_mod, gf_mod, sp_mod):
            monkeypatch.setattr(mod, "read_wav_mono", spy_read)
        for mod in (gf_mod, ex_mod):
            monkeypatch.setattr(mod, "_compute_cpps_10ms", spy_cpps)
        for mod in (ph_mod, gf_mod, vib_mod, sp_mod):
            monkeypatch.setattr(mod, "extract_f0_yin_10ms", spy_yin)

        # Scorecard with include_scat_groove=True (default archival_bandlimit=True at 16 kHz):
        # 1 full-band YIN + 1 bandlimited YIN = 2 total YIN calls.
        audit_vocal_scorecard(wav_path, include_scat_groove=True, use_fcpe=False)
        assert counts == {"read_wav_mono": 1, "cpps": 1, "yin": 2}

        # Direct bundle verification: archival_bandlimit=False reuses full-band F0 (0 extra calls),
        # and repeated archival_bandlimit=True calls compute bandlimited F0 at most once.
        for k in counts:
            counts[k] = 0
        bundle = ph_mod.AudioFeatureBundle(audio=audio, sr=sr)
        bundle.get_f0_10ms(use_fcpe=False, archival_bandlimit=False)
        assert counts["yin"] == 1

        sp_mod.profile_acapella_scat_shape(audio, sr=sr, use_fcpe=False, archival_bandlimit=False, features=bundle)
        assert counts["yin"] == 1

        sp_mod.profile_acapella_scat_shape(audio, sr=sr, use_fcpe=False, archival_bandlimit=True, features=bundle)
        assert counts["yin"] == 2

        sp_mod.profile_acapella_scat_shape(audio, sr=sr, use_fcpe=False, archival_bandlimit=True, features=bundle)
        assert counts["yin"] == 2

    def test_scorecard_parity_between_bundled_and_standalone_subauditors(
        self, tmp_path: Path
    ) -> None:
        from vocal_critic import (
            AudioFeatureBundle,
            audit_cry_warmth,
            audit_vocal_expressiveness,
            audit_vocal_glitches,
            audit_vocal_vibrato,
            profile_acapella_scat_shape,
            read_wav_mono,
        )

        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        wav_path = tmp_path / "parity.wav"
        _write_wav(wav_path, audio, sr=sr)
        decoded, sr_dec = read_wav_mono(wav_path)

        for cur_score, inc_scat in [(None, False), (score, False), (score, True)]:
            bundle = AudioFeatureBundle(audio=decoded, sr=sr_dec)
            g_b = audit_vocal_glitches(decoded, sr=sr_dec, score=cur_score, use_fcpe=False, features=bundle)
            g_s = audit_vocal_glitches(wav_path, score=cur_score, use_fcpe=False)
            assert g_b.to_dict() == g_s.to_dict()

            e_b = audit_vocal_expressiveness(decoded, sr=sr_dec, score=cur_score, features=bundle)
            e_s = audit_vocal_expressiveness(decoded, sr=sr_dec, score=cur_score)
            assert e_b.to_dict() == e_s.to_dict()

            v_b = audit_vocal_vibrato(decoded, sr=sr_dec, score=cur_score, features=bundle)
            v_s = audit_vocal_vibrato(decoded, sr=sr_dec, score=cur_score)
            assert v_b.to_dict() == v_s.to_dict()

            c_b = audit_cry_warmth(decoded, sr_dec, features=bundle)
            c_s = audit_cry_warmth(decoded, sr_dec)
            assert c_b == c_s

            if inc_scat:
                s_b = profile_acapella_scat_shape(decoded, sr=sr_dec, use_fcpe=False, features=bundle)
                s_s = profile_acapella_scat_shape(decoded, sr=sr_dec, use_fcpe=False)
                assert s_b == s_s

    def test_bundle_immutability_and_despike_pass2_provenance(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import vocal_critic.glitch_forensics as gf_mod
        from vocal_critic.physics import AudioFeatureBundle, F0FeatureEntry

        sr = 16000
        audio, _ = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        bundle = AudioFeatureBundle(audio=audio, sr=sr)

        # Mutating returned arrays must not alter cached arrays inside the bundle.
        cpps_a = bundle.get_cpps_10ms()
        cpps_orig = cpps_a.copy()
        cpps_a[:] = -999.0
        np.testing.assert_array_equal(bundle.get_cpps_10ms(), cpps_orig)

        f0_a = bundle.get_f0_10ms(use_fcpe=False, archival_bandlimit=False)
        f0_orig = f0_a.copy()
        f0_a[:] = 0.0
        np.testing.assert_array_equal(bundle.get_f0_10ms(use_fcpe=False, archival_bandlimit=False), f0_orig)

        # Verify _despike_yin_octave_flips receives multi_frame=True for raw YIN bundle entries
        # and multi_frame=False for non-raw entries or caller-supplied f0_10ms.
        seen_multi_frame: list[bool] = []
        orig_despike = gf_mod._despike_yin_octave_flips

        def spy_despike(*args, **kwargs):
            seen_multi_frame.append(bool(kwargs.get("multi_frame", True)))
            return orig_despike(*args, **kwargs)

        monkeypatch.setattr(gf_mod, "_despike_yin_octave_flips", spy_despike)

        gf_mod.audit_vocal_glitches(audio, sr=sr, use_fcpe=False, features=bundle)
        assert seen_multi_frame[-1] is True
        # Cached raw F0 in bundle must remain untouched after despiking.
        np.testing.assert_array_equal(bundle.get_f0_10ms(use_fcpe=False, archival_bandlimit=False), f0_orig)

        # Non-raw entry -> multi_frame=False
        bundle_non_raw = AudioFeatureBundle(
            audio=audio,
            sr=sr,
            f0_entries={
                (False, False): F0FeatureEntry(
                    f0_10ms=f0_orig.copy(),
                    f0_source="yin",
                    bandlimited=False,
                    is_raw_extracted=False,
                )
            },
        )
        gf_mod.audit_vocal_glitches(audio, sr=sr, use_fcpe=False, features=bundle_non_raw)
        assert seen_multi_frame[-1] is False

        # Direct caller-supplied f0_10ms -> multi_frame=False
        gf_mod.audit_vocal_glitches(audio, sr=sr, f0_10ms=f0_orig.copy(), use_fcpe=False)
        assert seen_multi_frame[-1] is False

    def test_fcpe_semantics_preserve_yin_for_vibrato(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import vocal_critic.physics as ph_mod
        from vocal_critic.vibrato import audit_vocal_vibrato

        sr = 16000
        audio, _ = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        bundle = ph_mod.AudioFeatureBundle(audio=audio, sr=sr)

        fcpe_dummy = np.full(100, 333.0, dtype=np.float64)
        yin_calls = {"n": 0}
        orig_yin = ph_mod.extract_f0_yin_10ms

        def fake_fcpe_with_source(mono, sr_in, use_fcpe=True):
            assert use_fcpe is True
            return fcpe_dummy.copy(), "fcpe"

        def spy_yin(*args, **kwargs):
            yin_calls["n"] += 1
            return orig_yin(*args, **kwargs)

        monkeypatch.setattr(ph_mod, "_extract_f0_10ms_with_source", fake_fcpe_with_source)
        monkeypatch.setattr(ph_mod, "extract_f0_yin_10ms", spy_yin)

        entry = bundle.get_f0_entry(use_fcpe=True, archival_bandlimit=False)
        assert entry.f0_source == "fcpe"
        assert yin_calls["n"] == 0

        # audit_vocal_vibrato must request YIN rather than reusing the FCPE entry.
        vib_with_bundle = audit_vocal_vibrato(audio, sr=sr, features=bundle)
        assert yin_calls["n"] == 1
        vib_direct = audit_vocal_vibrato(audio, sr=sr)
        assert vib_with_bundle.to_dict() == vib_direct.to_dict()

    def test_scorecard_shares_welch_psd_once_and_bundle_psd_is_immutable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import vocal_critic.expression as ex_mod
        import vocal_critic.physics as ph_mod

        sr = 16000
        audio, score = _synth_four_phrase_vocal(sr=sr, expressive=True, extent_cents=25.0, delayed_bloom=True)
        wav_path = tmp_path / "shared_psd.wav"
        _write_wav(wav_path, audio, sr=sr)

        psd_calls = {"n": 0}
        orig_psd = ph_mod.compute_welch_psd

        def spy_psd(*args, **kwargs):
            psd_calls["n"] += 1
            return orig_psd(*args, **kwargs)

        monkeypatch.setattr(ph_mod, "compute_welch_psd", spy_psd)
        monkeypatch.setattr(ex_mod, "compute_welch_psd", spy_psd)

        audit_vocal_scorecard(wav_path, score=score, use_fcpe=False)
        assert psd_calls["n"] == 1

        # Mutating returned PSD arrays must not alter cached arrays inside AudioFeatureBundle.
        bundle = ph_mod.AudioFeatureBundle(audio=audio, sr=sr)
        f_a, p_a = bundle.get_psd()
        f_orig = f_a.copy()
        p_orig = p_a.copy()
        f_a[:] = -1.0
        p_a[:] = -1.0
        f_b, p_b = bundle.get_psd()
        np.testing.assert_array_equal(f_b, f_orig)
        np.testing.assert_array_equal(p_b, p_orig)

