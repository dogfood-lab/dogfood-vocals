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
            (1.8, 293.66, 0.45, "sound"),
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

