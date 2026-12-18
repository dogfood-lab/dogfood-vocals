"""Unit tests for the Baritone YIN single-frame octave-flip despiker in vocal_critic.glitch_forensics."""

from __future__ import annotations

import math

import numpy as np

from vocal_critic.glitch_forensics import _despike_yin_octave_flips, audit_vocal_glitches


def _synth_baritone_tone(
    duration_sec: float = 1.6,
    sr: int = 44100,
    f0_hz: float = 146.83,  # D3 baritone
    amp: float = 0.25,
) -> np.ndarray:
    t = np.arange(int(round(duration_sec * sr)), dtype=np.float64) / float(sr)
    phase = 2.0 * math.pi * f0_hz * t
    y = (
        0.55 * np.sin(phase)
        + 0.30 * np.sin(2.0 * phase)
        + 0.16 * np.sin(3.0 * phase)
        + 0.08 * np.sin(4.0 * phase)
    )
    # Smooth onset/release fades so there are no boundary clicks
    n_fade = int(round(0.030 * sr))
    y[:n_fade] *= 0.5 * (1.0 - np.cos(math.pi * np.arange(n_fade) / float(n_fade)))
    y[-n_fade:] *= 0.5 * (1.0 + np.cos(math.pi * np.arange(n_fade) / float(n_fade)))
    return (amp * y).astype(np.float32)


def test_clean_baritone_isolated_yin_octave_flip_zero_false_fails() -> None:
    sr = 44100
    for f0_hz in (110.0, 146.83, 196.0, 220.0):
        wav = _synth_baritone_tone(duration_sec=1.6, sr=sr, f0_hz=f0_hz, amp=0.25)
        n_frames = len(wav) // int(round(0.010 * sr))

        # Clean baseline F0 with isolated single-frame 0.5x and 2.0x YIN flips
        f0 = np.full(n_frames, f0_hz, dtype=np.float64)
        f0[40] = f0_hz * 0.5   # 10 ms sub-harmonic halving error
        f0[90] = f0_hz * 2.0   # 10 ms octave-doubling error

        score = {
            "phrases": [
                {
                    "pid": "P1",
                    "syllables": [{"syl_text": "ah", "start_sec": 0.0, "duration_sec": 1.6}],
                }
            ]
        }
        report = audit_vocal_glitches(wav, sr=sr, score=score, f0_10ms=f0, use_fcpe=False)
        pitch_fails = [
            e for e in report.events
            if e.severity == "FAIL" and e.kind in ("octave_jump_glitch", "f0_accel_spike")
        ]
        assert len(pitch_fails) == 0, f"f0={f0_hz} Hz had unexpected pitch FAILs: {pitch_fails}"
        if f0_hz >= 140.0:
            fail_events = [e for e in report.events if e.severity == "FAIL"]
            assert len(fail_events) == 0, f"f0={f0_hz} Hz had unexpected FAILs: {fail_events}"


def test_real_30ms_octave_jump_glitch_is_preserved() -> None:
    sr = 44100
    f0_hz = 146.83
    wav = _synth_baritone_tone(duration_sec=1.6, sr=sr, f0_hz=f0_hz, amp=0.25)
    n_frames = len(wav) // int(round(0.010 * sr))

    # Inject a real 30 ms (3-frame) +12 semitone octave jump glitch
    f0 = np.full(n_frames, f0_hz, dtype=np.float64)
    f0[60:63] = f0_hz * 2.0

    score = {
        "phrases": [
            {
                "pid": "P1",
                "syllables": [{"syl_text": "ah", "start_sec": 0.0, "duration_sec": 1.6}],
            }
        ]
    }
    report = audit_vocal_glitches(wav, sr=sr, score=score, f0_10ms=f0, use_fcpe=False)
    oct_events = [e for e in report.events if e.kind == "octave_jump_glitch" and e.severity == "FAIL"]
    assert len(oct_events) >= 1, f"Expected 30 ms octave_jump_glitch FAIL, got {report.events}"
    assert oct_events[0].duration_ms == 30.0
    assert oct_events[0].magnitude >= 900.0  # >= 9 semitones


def test_despiker_respects_rms_and_cpps_transients_and_fcpe_flag() -> None:
    f0 = np.full(20, 150.0, dtype=np.float64)
    f0[10] = 300.0  # isolated 2x flip
    db = np.full(20, -20.0, dtype=np.float64)
    cpps = np.full(20, 10.0, dtype=np.float64)

    # Steady neighbors -> despiked to 150 Hz
    cleaned = _despike_yin_octave_flips(f0, db, cpps)
    assert abs(cleaned[10] - 150.0) < 1e-6

    # RMS transient discontinuity (> 3.0 dB) -> preserved
    db_jump = db.copy()
    db_jump[10] = -12.0
    assert _despike_yin_octave_flips(f0, db_jump, cpps)[10] == 300.0

    # CPPS transient discontinuity (> 2.5 dB) -> preserved
    cpps_jump = cpps.copy()
    cpps_jump[10] = 4.0
    assert _despike_yin_octave_flips(f0, db, cpps_jump)[10] == 300.0

    # Neighbor disagreement (> ±150c) -> preserved
    f0_skew = f0.copy()
    f0_skew[11] = 180.0
    assert _despike_yin_octave_flips(f0_skew, db, cpps)[10] == 300.0

    # use_fcpe=True does NOT despike
    sr = 44100
    wav = _synth_baritone_tone(duration_sec=1.0, sr=sr, f0_hz=150.0, amp=0.25)
    n_frames = len(wav) // int(round(0.010 * sr))
    f0_fcpe = np.full(n_frames, 150.0, dtype=np.float64)
    f0_fcpe[50] = 300.0
    rep_fcpe = audit_vocal_glitches(wav, sr=sr, f0_10ms=f0_fcpe, use_fcpe=True)
    assert any(e.kind == "octave_jump_glitch" for e in rep_fcpe.events)
