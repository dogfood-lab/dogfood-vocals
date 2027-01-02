"""Unit tests for the Baritone YIN single-frame octave-flip despiker in vocal_critic.glitch_forensics."""

from __future__ import annotations

import math

import numpy as np

from vocal_critic.glitch_forensics import (
    _despike_yin_octave_flips,
    _map_frames_to_syllables,
    _min_boundary_distance,
    _resolve_expected_f0_bounds,
    audit_vocal_glitches,
)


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


def test_multiframe_30ms_yin_subharmonic_unwrap_vs_real_glitches(monkeypatch) -> None:
    sr = 44100
    f0_hz = 165.0  # E3 baritone (0.5x = 82.5 Hz > 75 Hz gate floor)
    wav = _synth_baritone_tone(duration_sec=1.6, sr=sr, f0_hz=f0_hz, amp=0.25)
    n_frames = len(wav) // int(round(0.010 * sr))
    score = {
        "phrases": [
            {
                "pid": "P1",
                "syllables": [{"syl_text": "ah", "start_sec": 0.0, "duration_sec": 1.6}],
            }
        ]
    }

    # (a) Clean baritone vocal with a 3-frame (30 ms) smooth-amplitude YIN subharmonic flip (0.5x)
    #     via real use_fcpe=False extraction path -> cleanly unwrapped, 0 pitch FAILs.
    f0_sub = np.full(n_frames, f0_hz, dtype=np.float64)
    f0_sub[60:63] = f0_hz * 0.5
    monkeypatch.setattr(
        "vocal_critic.glitch_forensics.extract_f0_10ms",
        lambda _y, _sr, use_fcpe=False: f0_sub.copy(),
    )
    rep_clean = audit_vocal_glitches(wav, sr=sr, score=score, f0_10ms=None, use_fcpe=False)
    pitch_fails = [
        e for e in rep_clean.events
        if e.severity == "FAIL" and e.kind in ("octave_jump_glitch", "f0_accel_spike")
    ]
    assert len(pitch_fails) == 0, f"Expected 0 false pitch FAILs after unwrap, got {pitch_fails}"

    # Verify direct _despike_yin_octave_flips unwraps both 0.5x and 2.0x 3-frame smooth runs
    db_flat = np.full(n_frames, -20.0, dtype=np.float64)
    cpps_flat = np.full(n_frames, 12.0, dtype=np.float64)
    cleaned_sub = _despike_yin_octave_flips(f0_sub, db_flat, cpps_flat)
    assert np.allclose(cleaned_sub[60:63], f0_hz, atol=1e-6)

    f0_oct_up = np.full(n_frames, f0_hz, dtype=np.float64)
    f0_oct_up[60:63] = f0_hz * 2.0
    cleaned_up = _despike_yin_octave_flips(f0_oct_up, db_flat, cpps_flat)
    assert np.allclose(cleaned_up[60:63], f0_hz, atol=1e-6)

    # Runs > 6 frames (70 ms) are preserved
    f0_long = np.full(n_frames, f0_hz, dtype=np.float64)
    f0_long[60:67] = f0_hz * 0.5
    assert np.allclose(_despike_yin_octave_flips(f0_long, db_flat, cpps_flat)[60:67], f0_hz * 0.5)

    # (b) Concurrent >= 3.0 dB RMS drop or >= 3.0 dB CPPS drop -> preserved (NOT unwrapped)
    db_dip = db_flat.copy()
    db_dip[60:63] = -24.5  # -4.5 dB drop
    assert np.allclose(_despike_yin_octave_flips(f0_sub, db_dip, cpps_flat)[60:63], f0_hz * 0.5)

    cpps_dip = cpps_flat.copy()
    cpps_dip[60:63] = 8.0  # -4.0 dB drop
    assert np.allclose(_despike_yin_octave_flips(f0_sub, db_flat, cpps_dip)[60:63], f0_hz * 0.5)

    # Same real-audio dip check via audit_vocal_glitches: attenuated 30 ms window triggers FAIL
    wav_dip = wav.copy()
    s0 = 60 * int(round(0.010 * sr))
    s1 = 63 * int(round(0.010 * sr))
    wav_dip[s0:s1] *= 10.0 ** (-6.0 / 20.0)  # -6 dB amplitude dip
    rep_dip = audit_vocal_glitches(wav_dip, sr=sr, score=score, f0_10ms=None, use_fcpe=False)
    dip_fails = [
        e for e in rep_dip.events
        if e.severity == "FAIL" and e.kind in ("octave_jump_glitch", "f0_accel_spike")
    ]
    assert len(dip_fails) >= 1, f"Expected FAIL on 30 ms octave flip with -6 dB dip, got {rep_dip.events}"

    # (c) Real glitch with non-octave jump (+10 st = 1000 cents) -> STILL flagged as FAIL
    f0_10st = np.full(n_frames, f0_hz, dtype=np.float64)
    f0_10st[60:63] = f0_hz * (2.0 ** (10.0 / 12.0))
    monkeypatch.setattr(
        "vocal_critic.glitch_forensics.extract_f0_10ms",
        lambda _y, _sr, use_fcpe=False: f0_10st.copy(),
    )
    rep_10st = audit_vocal_glitches(wav, sr=sr, score=score, f0_10ms=None, use_fcpe=False)
    non_oct_fails = [
        e for e in rep_10st.events
        if e.severity == "FAIL" and e.kind == "f0_accel_spike"
    ]
    assert len(non_oct_fails) >= 1, f"Expected FAIL on +10 st non-octave jump, got {rep_10st.events}"


def test_resolve_expected_f0_bounds_handles_invalid_and_clamps() -> None:
    """Sprint 20: invalid/degenerate expected_f0_hz tuples return None; valid values clamp cleanly."""
    assert _resolve_expected_f0_bounds(None) is None
    assert _resolve_expected_f0_bounds((0.0, 300.0)) is None
    assert _resolve_expected_f0_bounds((-50.0, 200.0)) is None
    assert _resolve_expected_f0_bounds((300.0, 150.0)) is None
    assert _resolve_expected_f0_bounds((220.0, 220.0)) is None
    assert _resolve_expected_f0_bounds((float("nan"), 300.0)) is None
    assert _resolve_expected_f0_bounds((100.0, float("inf"))) is None
    assert _resolve_expected_f0_bounds((1500.0, 1800.0)) is None
    assert _resolve_expected_f0_bounds("bad") is None  # type: ignore[arg-type]

    assert _resolve_expected_f0_bounds((20.0, 2000.0)) == (40.0, 1400.0)
    assert _resolve_expected_f0_bounds((110.0, 260.0)) == (110.0, 260.0)
    assert _resolve_expected_f0_bounds((390.0, 880.0)) == (390.0, 880.0)


def test_audit_vocal_glitches_score_guided_yin_bounds_baritone_and_soprano(monkeypatch) -> None:
    """Sprint 20: expected_f0_hz clamps YIN search for baritone & soprano without sub-harmonic false positives."""
    sr = 44100
    score_tmpl = {
        "phrases": [
            {
                "pid": "P1",
                "syllables": [{"syl_text": "ah", "start_sec": 0.0, "duration_sec": 1.2}],
            }
        ]
    }

    # (a) Baritone D3 (146.83 Hz) with tessitura bounds (110, 260)
    wav_bar = _synth_baritone_tone(duration_sec=1.2, sr=sr, f0_hz=146.83, amp=0.25)
    calls: list[tuple[float, float]] = []
    from vocal_critic import physics as _physics
    real_yin = _physics.extract_f0_yin_10ms

    def _spy_yin(mono, sample_rate, fmin=65.0, fmax=750.0):
        calls.append((fmin, fmax))
        return real_yin(mono, sample_rate, fmin=fmin, fmax=fmax)

    monkeypatch.setattr("vocal_critic.glitch_forensics.extract_f0_yin_10ms", _spy_yin)

    rep_bar = audit_vocal_glitches(
        wav_bar, sr=sr, score=score_tmpl, f0_10ms=None, use_fcpe=False, expected_f0_hz=(110.0, 260.0)
    )
    assert calls[-1] == (110.0, 260.0)
    bar_f0 = real_yin(wav_bar.astype(np.float32), sr, fmin=110.0, fmax=260.0)
    voiced_bar = bar_f0[bar_f0 > 0.0]
    assert len(voiced_bar) > 50
    assert float(np.min(voiced_bar)) >= 109.0
    assert float(np.max(voiced_bar)) <= 261.0
    assert not any(e.kind in ("octave_jump_glitch", "f0_accel_spike") for e in rep_bar.events)

    # (b) Soprano C5 (523.25 Hz) with tessitura bounds (390, 880)
    wav_sop = _synth_baritone_tone(duration_sec=1.2, sr=sr, f0_hz=523.25, amp=0.25)
    rep_sop = audit_vocal_glitches(
        wav_sop, sr=sr, score=score_tmpl, f0_10ms=None, use_fcpe=False, expected_f0_hz=(390.0, 880.0)
    )
    assert calls[-1] == (390.0, 880.0)
    sop_f0 = real_yin(wav_sop.astype(np.float32), sr, fmin=390.0, fmax=880.0)
    voiced_sop = sop_f0[sop_f0 > 0.0]
    assert len(voiced_sop) > 50
    assert float(np.min(voiced_sop)) >= 389.0
    assert float(np.max(voiced_sop)) <= 881.0
    assert not any(e.kind in ("octave_jump_glitch", "f0_accel_spike") for e in rep_sop.events)

    # (c) Degenerate expected_f0_hz falls back safely to default extract_f0_10ms
    fallback_called = {"n": 0}
    real_ext = _physics.extract_f0_10ms

    def _spy_ext(mono, sample_rate, use_fcpe=True):
        fallback_called["n"] += 1
        return real_ext(mono, sample_rate, use_fcpe=use_fcpe)

    monkeypatch.setattr("vocal_critic.glitch_forensics.extract_f0_10ms", _spy_ext)
    n_calls_before = len(calls)
    audit_vocal_glitches(
        wav_bar, sr=sr, score=score_tmpl, f0_10ms=None, use_fcpe=False, expected_f0_hz=(300.0, 100.0)
    )
    assert fallback_called["n"] == 1
    assert len(calls) == n_calls_before


def test_vectorized_boundary_and_syllable_indexers_match_naive_scan() -> None:
    """Exact parity check for O(N log M) boundary distance and O(N + M log N) syllable mapper."""
    syllables = [
        {"pid": "P1", "syl_text": "a", "start_sec": 0.10, "end_sec": 0.50},
        {"pid": "P1", "syl_text": "b", "start_sec": 0.52, "end_sec": 1.10},  # overlaps P1/a under ±0.03s pad
        {"pid": "P2", "syl_text": "c", "start_sec": 1.50, "end_sec": 2.20},
    ]
    boundary_times = [0.10, 0.50, 0.52, 1.10, 1.50, 2.20]
    bt_sorted = np.sort(np.asarray(boundary_times, dtype=np.float64))
    t_arr = np.arange(0, 250, dtype=np.float64) * 0.010

    got_dist = _min_boundary_distance(t_arr, bt_sorted)
    exp_dist = np.array([min(abs(t - bt) for bt in boundary_times) for t in t_arr], dtype=np.float64)
    assert np.allclose(got_dist, exp_dist, atol=1e-12)

    got_idx = _map_frames_to_syllables(t_arr, syllables, pad_sec=0.03)
    exp_idx = np.full(len(t_arr), -1, dtype=np.int32)
    for fi, t in enumerate(t_arr):
        for si, s in enumerate(syllables):
            if float(s["start_sec"]) - 0.03 <= t <= float(s["end_sec"]) + 0.03:
                exp_idx[fi] = si
                break
    assert np.array_equal(got_idx, exp_idx)


def test_audit_vocal_glitches_multi_gate_parity_and_120s_linear_scaling() -> None:
    """Verify all vectorized gates detect injected glitches accurately AND 120s track scales sub-second."""
    import time

    sr = 16000
    dur_sec = 120.0
    n_samples = int(dur_sec * sr)
    t = np.arange(n_samples, dtype=np.float64) / float(sr)
    f0_hz = 220.0
    y = (
        0.22 * np.sin(2.0 * math.pi * f0_hz * t)
        + 0.11 * np.sin(4.0 * math.pi * f0_hz * t)
        + 0.05 * np.sin(6.0 * math.pi * f0_hz * t)
    )

    # Build a dense 120s score: 40 phrases x 8 syllables = 320 syllables (640 boundaries)
    phrases = []
    for p_idx in range(40):
        base_t = p_idx * 3.0 + 0.15
        syls = []
        for s_idx in range(8):
            syls.append(
                {
                    "syl_text": f"s{p_idx}_{s_idx}",
                    "start_sec": round(base_t + s_idx * 0.34, 3),
                    "duration_sec": 0.30,
                }
            )
        phrases.append({"pid": f"P{p_idx + 1}", "syllables": syls})
    score = {"phrases": phrases}

    # Inject (1) a 40ms mid-syllable V-notch dip inside P1/s0_1 (0.49..0.79s -> center 0.64s)
    notch_a = int(0.625 * sr)
    notch_b = int(0.655 * sr)
    y[notch_a:notch_b] *= 0.15

    # Pre-supplied F0 with (2) 20ms voicing flicker in P2/s1_2 (3.83..4.13s -> 3.98s),
    # (3) 10ms F0 accel spike in P3/s2_2 (6.83..7.13s -> 6.98s),
    # (4) 30ms octave jump glitch in P4/s3_2 (9.83..10.13s -> 9.98s)
    n_10ms = n_samples // int(round(0.010 * sr))
    f0 = np.full(n_10ms, f0_hz, dtype=np.float64)
    f0[398:400] = 0.0  # 20ms voicing flicker
    f0[698] = f0_hz * (2.0 ** (4.0 / 12.0))  # +400c single-frame acceleration spike
    f0[998:1001] = f0_hz * 2.0  # 30ms octave jump glitch

    t0 = time.perf_counter()
    report = audit_vocal_glitches(
        y.astype(np.float32),
        sr=sr,
        score=score,
        f0_10ms=f0,
        use_fcpe=True,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    kinds = {e.kind for e in report.events}
    assert "v_notch_hiccup" in kinds, f"Expected v_notch_hiccup in {report.events}"
    assert "voicing_flicker" in kinds, f"Expected voicing_flicker in {report.events}"
    assert "f0_accel_spike" in kinds, f"Expected f0_accel_spike in {report.events}"
    assert "octave_jump_glitch" in kinds, f"Expected octave_jump_glitch in {report.events}"
    assert report.cpps_median_db is not None
    assert report.cpps_p95_db is not None
    # Regression guard: previously 13,115 ms due to quadratic per-frame scans; now must stay well under 2.5s
    assert elapsed_ms < 2500.0, f"120s audit_vocal_glitches took {elapsed_ms:.1f} ms (expected < 2500 ms)"
