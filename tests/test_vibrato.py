"""Unit and CLI tests for vocal_critic.vibrato (Vibrato Mastery Analyzer)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import wave

import numpy as np
import pytest

from vocal_critic import VibratoNoteMetric, VibratoReport, audit_vocal_vibrato
from vocal_critic.cli import main as vocal_critic_main


def _write_wav(path: Path, samples: np.ndarray, sr: int = 16000) -> None:
    pcm = np.clip(samples, -1.0, 1.0)
    data = (pcm * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(data.tobytes())


def _synth_vibrato_wav(
    duration_sec: float = 2.0,
    sr: int = 16000,
    f0: float = 261.63,
    rate_hz: float = 5.5,
    extent_cents: float = 25.0,
    delayed_bloom: bool = True,
    amp: float = 0.25,
) -> np.ndarray:
    t = np.arange(int(round(duration_sec * sr)), dtype=np.float64) / float(sr)
    if delayed_bloom:
        u = t / max(duration_sec, 1e-6)
        # Straight tone onset (0..30%), smooth bloom to full extent by 45%
        env = np.clip((u - 0.28) / 0.17, 0.0, 1.0)
        env = 0.5 * (1.0 - np.cos(math.pi * env))
        env = np.where(u <= 0.28, 0.0, np.where(u >= 0.45, 1.0, env))
    else:
        env = np.ones_like(t)
    vib_c = extent_cents * env * np.sin(2.0 * math.pi * rate_hz * t)
    inst_freq = f0 * (2.0 ** (vib_c / 1200.0))
    phase = 2.0 * math.pi * np.cumsum(inst_freq) / float(sr)
    y = 0.60 * np.sin(phase) + 0.25 * np.sin(2.0 * phase) + 0.12 * np.sin(3.0 * phase)
    return (amp * y).astype(np.float32)


def _synth_f0_10ms(
    duration_sec: float = 2.0,
    f0: float = 261.63,
    rate_hz: float = 5.5,
    extent_cents: float = 25.0,
    delayed_bloom: bool = True,
) -> np.ndarray:
    n = int(round(duration_sec * 100.0))
    t = np.arange(n, dtype=np.float64) / 100.0
    if delayed_bloom:
        u = t / max(duration_sec, 1e-6)
        env = np.clip((u - 0.28) / 0.17, 0.0, 1.0)
        env = 0.5 * (1.0 - np.cos(math.pi * env))
        env = np.where(u <= 0.28, 0.0, np.where(u >= 0.45, 1.0, env))
    else:
        env = np.ones_like(t)
    cents = extent_cents * env * np.sin(2.0 * math.pi * rate_hz * t)
    return f0 * (2.0 ** (cents / 1200.0))


class TestVibratoSeparation:
    def test_controlled_bloom_from_audio_and_to_dict(self) -> None:
        sr = 16000
        y = _synth_vibrato_wav(
            duration_sec=2.2, sr=sr, f0=261.63, rate_hz=5.5, extent_cents=25.0, delayed_bloom=True
        )
        rep = audit_vocal_vibrato(y, sr=sr)

        assert isinstance(rep, VibratoReport)
        assert rep.hold_count == 1
        assert isinstance(rep.holds[0], VibratoNoteMetric)
        assert rep.verdict == "CONTROLLED_BLOOM"
        assert rep.median_rate_hz is not None and 5.0 <= rep.median_rate_hz <= 6.0
        assert 19.0 <= rep.median_extent_cents <= 31.0
        assert rep.delayed_onset_ratio is not None and rep.delayed_onset_ratio >= 1.15
        assert rep.excessive_wobble_count == 0
        assert rep.dead_flat_count == 0
        assert rep.vibrato_score_0_100 >= 90.0

        d = rep.to_dict()
        assert d["verdict"] == "CONTROLLED_BLOOM"
        assert d["hold_count"] == 1
        assert len(d["holds"]) == 1
        assert set(d["holds"][0].keys()) >= {
            "start_sec",
            "end_sec",
            "duration_sec",
            "median_f0_hz",
            "rate_hz",
            "extent_cents",
            "delayed_onset_ratio",
            "classification",
            "is_excessive_wobble",
            "is_dead_flat",
            "label",
        }
        # Round-trip JSON serializable
        json.dumps(d)

    def test_dead_flat_tone(self) -> None:
        sr = 16000
        y = _synth_vibrato_wav(
            duration_sec=2.0, sr=sr, f0=261.63, rate_hz=5.5, extent_cents=0.0, delayed_bloom=False
        )
        rep = audit_vocal_vibrato(y, sr=sr)

        assert rep.hold_count == 1
        assert rep.verdict == "STRAIGHT_FLAT"
        assert rep.dead_flat_count == 1
        assert rep.excessive_wobble_count == 0
        assert rep.median_extent_cents < 8.0
        assert rep.vibrato_score_0_100 < 25.0

    def test_excessive_wide_wobble(self) -> None:
        sr = 16000
        y = _synth_vibrato_wav(
            duration_sec=2.0, sr=sr, f0=261.63, rate_hz=5.5, extent_cents=70.0, delayed_bloom=False
        )
        rep = audit_vocal_vibrato(y, sr=sr)

        assert rep.hold_count == 1
        assert rep.verdict == "TOO_WIDE_WOBBLE"
        assert rep.excessive_wobble_count == 1
        assert rep.dead_flat_count == 0
        assert rep.median_extent_cents > 48.0
        assert rep.vibrato_score_0_100 < 60.0

    def test_irregular_narrow_vibrato(self) -> None:
        # 12c extent: above dead-flat (8c) but below target (16c) -> IRREGULAR
        f0 = _synth_f0_10ms(duration_sec=2.0, f0=293.66, rate_hz=5.5, extent_cents=12.0, delayed_bloom=False)
        rep = audit_vocal_vibrato(np.zeros(0), sr=16000, f0_10ms=f0)

        assert rep.hold_count == 1
        assert rep.verdict == "IRREGULAR"
        assert rep.holds[0].classification == "IRREGULAR"
        assert rep.dead_flat_count == 0
        assert rep.excessive_wobble_count == 0
        assert 8.0 <= rep.median_extent_cents < 16.0

    def test_rate_out_of_bounds_flagged_as_wobble(self) -> None:
        # 4.25 Hz is inside 4.2-7.2 bandpass but outside 4.4-7.0 wobble threshold
        f0 = _synth_f0_10ms(duration_sec=2.5, f0=261.63, rate_hz=4.25, extent_cents=25.0, delayed_bloom=False)
        rep = audit_vocal_vibrato(np.zeros(0), sr=16000, f0_10ms=f0)

        assert rep.hold_count == 1
        assert rep.excessive_wobble_count == 1
        assert rep.verdict == "TOO_WIDE_WOBBLE"


class TestScoreHoldsAndEdgeCases:
    def test_score_driven_holds_vs_score_none(self) -> None:
        seg_bloom = _synth_f0_10ms(duration_sec=1.2, f0=261.63, rate_hz=5.5, extent_cents=25.0, delayed_bloom=True)
        seg_gap = np.zeros(20, dtype=np.float64)
        seg_short = _synth_f0_10ms(duration_sec=0.4, f0=293.66, rate_hz=5.5, extent_cents=25.0, delayed_bloom=False)
        seg_flat = _synth_f0_10ms(duration_sec=1.0, f0=329.63, rate_hz=5.5, extent_cents=0.0, delayed_bloom=False)
        f0 = np.concatenate([seg_bloom, seg_gap, seg_short, seg_gap, seg_flat])

        score = {
            "phrases": [
                {
                    "syllables": [
                        {"text": "grace", "start_sec": 0.0, "end_sec": 1.2},
                        {"text": "so", "start_sec": 1.4, "end_sec": 1.8},  # < min_hold_sec
                        {"text": "sweet", "start": 2.0, "end": 3.0},
                    ]
                }
            ]
        }
        rep_sc = audit_vocal_vibrato(np.zeros(0), sr=16000, score=score, f0_10ms=f0)
        assert rep_sc.hold_count == 2
        assert [h.label for h in rep_sc.holds] == ["grace", "sweet"]
        assert rep_sc.holds[0].classification == "CONTROLLED_BLOOM"
        assert rep_sc.holds[1].classification == "STRAIGHT_FLAT"
        assert rep_sc.dead_flat_count == 1
        assert rep_sc.verdict == "IRREGULAR"

        rep_none = audit_vocal_vibrato(np.zeros(0), sr=16000, score=None, f0_10ms=f0)
        assert rep_none.hold_count == 2
        assert all(h.label is None for h in rep_none.holds)

    def test_score_notes_duration_only_and_tracker_flip_clamping(self) -> None:
        f0 = _synth_f0_10ms(duration_sec=1.6, f0=261.63, rate_hz=5.5, extent_cents=25.0, delayed_bloom=True)
        # Inject an octave-up tracker flip and a brief unvoiced frame
        f0_noisy = f0.copy()
        f0_noisy[50] = f0_noisy[50] * 2.0
        f0_noisy[90] = 0.0

        score = {
            "notes": [
                {"lyric": "amen", "duration_sec": 1.6},
            ]
        }
        rep = audit_vocal_vibrato(np.zeros(0), sr=16000, score=score, f0_10ms=f0_noisy)
        assert rep.hold_count == 1
        assert rep.holds[0].label == "amen"
        assert rep.holds[0].rate_hz is not None and 4.8 <= rep.holds[0].rate_hz <= 6.2
        assert 16.0 <= rep.holds[0].extent_cents <= 45.0

    def test_empty_and_too_short_inputs(self) -> None:
        rep_empty = audit_vocal_vibrato(np.array([], dtype=np.float32), sr=16000)
        assert rep_empty.hold_count == 0
        assert rep_empty.verdict == "STRAIGHT_FLAT"
        assert rep_empty.vibrato_score_0_100 == 0.0

        rep_empty_f0 = audit_vocal_vibrato(np.zeros(100), sr=16000, f0_10ms=np.array([]))
        assert rep_empty_f0.hold_count == 0
        assert rep_empty_f0.verdict == "STRAIGHT_FLAT"

        short_f0 = _synth_f0_10ms(duration_sec=0.4, f0=261.63, rate_hz=5.5, extent_cents=25.0)
        rep_short = audit_vocal_vibrato(np.zeros(0), sr=16000, f0_10ms=short_f0, min_hold_sec=0.70)
        assert rep_short.hold_count == 0
        assert rep_short.verdict == "STRAIGHT_FLAT"
        assert rep_short.notes


class TestVibratoCLI:
    def test_cli_json_and_text_outputs(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        sr = 16000
        bloom_wav = tmp_path / "bloom.wav"
        flat_wav = tmp_path / "flat.wav"
        score_path = tmp_path / "score.json"

        _write_wav(
            bloom_wav,
            _synth_vibrato_wav(duration_sec=2.0, sr=sr, f0=261.63, rate_hz=5.5, extent_cents=25.0, delayed_bloom=True),
            sr=sr,
        )
        _write_wav(
            flat_wav,
            _synth_vibrato_wav(duration_sec=1.5, sr=sr, f0=261.63, rate_hz=5.5, extent_cents=0.0, delayed_bloom=False),
            sr=sr,
        )
        score_path.write_text(
            json.dumps({"phrases": [{"syllables": [{"text": "grace", "start_sec": 0.0, "end_sec": 2.0}]}]}),
            encoding="utf-8",
        )

        # Bloom --json with --score -> exit 0
        rc = vocal_critic_main(["vibrato-scan", str(bloom_wav), "--score", str(score_path), "--json"])
        out = capsys.readouterr().out
        assert rc == 0
        payload = json.loads(out)
        assert payload["verdict"] == "CONTROLLED_BLOOM"
        assert payload["hold_count"] == 1
        assert payload["holds"][0]["label"] == "grace"

        # Flat text output -> exit 1
        rc_flat = vocal_critic_main(["vibrato-scan", str(flat_wav)])
        out_flat = capsys.readouterr().out
        assert rc_flat == 1
        assert "Vibrato Scan:" in out_flat
        assert "STRAIGHT_FLAT" in out_flat
