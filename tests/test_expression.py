"""Unit tests for vocal_critic.expression (messa di voce shaping, ornaments, expressiveness audit)."""

from __future__ import annotations

import copy
import math

import numpy as np
import pytest

from vocal_critic import (
    ExpressivenessReport,
    add_expressive_melodic_ornaments,
    audit_cry_warmth,
    audit_mix_vocal_pocket,
    audit_vocal_expressiveness,
    audit_vocal_glitches,
    classify_vocal_break_event,
    place_pre_phrase_breaths,
    shape_messa_di_voce_phrase,
    synthesize_natural_breath_intake,
)
import json
import wave
from pathlib import Path

from vocal_critic.cli import main as vocal_critic_main
from vocal_critic.expression import DIPHTHONG_HAZARD_WORDS, WEAK_FUNCTION_WORDS


def _synth_vocal_tone(
    duration_sec: float = 2.0,
    sr: int = 44100,
    f0: float = 261.63,
    amp: float = 0.25,
    vibrato_hz: float = 5.4,
    vibrato_cents: float = 18.0,
) -> np.ndarray:
    """Synthesize a clean harmonic vocal-like tone with gentle vibrato and smooth harmonics."""
    t = np.arange(int(round(duration_sec * sr)), dtype=np.float64) / float(sr)
    vib = (vibrato_cents / 1200.0) * np.sin(2.0 * math.pi * vibrato_hz * t)
    inst_freq = f0 * (2.0 ** vib)
    phase = 2.0 * math.pi * np.cumsum(inst_freq) / float(sr)
    y = (
        0.55 * np.sin(phase)
        + 0.30 * np.sin(2.0 * phase)
        + 0.16 * np.sin(3.0 * phase)
        + 0.08 * np.sin(4.0 * phase)
        + 0.03 * np.sin(5.0 * phase)
    )
    return (amp * y).astype(np.float32)


def _rms_db(x: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2) + 1e-18))
    return 20.0 * math.log10(max(rms, 1e-9))


class TestAddExpressiveMelodicOrnaments:
    def test_strong_long_interior_syllable_gets_slur_without_mutation(self) -> None:
        notes = [
            {"text": "A", "duration": 0.6, "note_type": 2, "midi": 60, "start_sec": 0.0},
            {"text": "grace", "duration": 1.4, "note_type": 2, "midi": 64, "start_sec": 0.6},
            {"text": "how", "duration": 1.2, "note_type": 2, "midi": 62, "start_sec": 2.0},
            {"text": "sweet", "duration": 1.0, "note_type": 2, "midi": 65, "start_sec": 3.2},
        ]
        snapshot = copy.deepcopy(notes)
        before_sum = sum(n["duration"] for n in notes)

        out = add_expressive_melodic_ornaments(notes, phrase_index=0)

        assert notes == snapshot  # input never mutated
        assert len(out) == len(notes) + 1
        slurs = [n for n in out if n.get("note_type") == 3]
        assert len(slurs) == 1
        assert slurs[0]["text"] == "grace"
        assert slurs[0]["midi"] == 63  # stepped toward following note (62)
        assert abs(sum(n["duration"] for n in out) - before_sum) < 1e-6

    def test_weak_function_words_are_never_ornamented(self) -> None:
        for word in sorted(WEAK_FUNCTION_WORDS):
            notes = [
                {"text": "start", "duration": 1.2, "note_type": 2, "midi": 60},
                {"text": word, "duration": 1.8, "note_type": 2, "midi": 62},
                {"text": "end", "duration": 1.2, "note_type": 2, "midi": 64},
            ]
            out = add_expressive_melodic_ornaments(notes, phrase_index=1)
            assert len(out) == 3, f"Weak word {word!r} must not be ornamented"
            assert all(n["note_type"] == 2 for n in out)

    def test_boundary_and_short_and_non_type2_skipped(self) -> None:
        notes = [
            {"text": "grace", "duration": 1.8, "note_type": 2, "midi": 60},  # first
            {"text": "sweet", "duration": 1.04, "note_type": 2, "midi": 62},  # < 1.05
            {"text": "sound", "duration": 1.5, "note_type": 3, "midi": 64},  # already slur
            {"text": "home", "duration": 1.8, "note_type": 2, "midi": 65},  # last
        ]
        out = add_expressive_melodic_ornaments(notes, phrase_index=0)
        assert len(out) == 4
        assert out == notes

    def test_short_phrase_and_alternate_keys(self) -> None:
        assert add_expressive_melodic_ornaments([{"text": "only", "duration": 2.0, "note_type": 2}]) == [
            {"text": "only", "duration": 2.0, "note_type": 2}
        ]
        notes = [
            {"lyric": "oh", "duration_sec": 0.5, "note_type": 2, "pitch": 60, "start": 0.0, "end": 0.5},
            {"lyric": "glory", "duration_sec": 1.6, "note_type": 2, "pitch": 62, "start": 0.5, "end": 2.1},
            {"lyric": "now", "duration_sec": 0.8, "note_type": 2, "pitch": 62, "start": 2.1, "end": 2.9},
        ]
        out = add_expressive_melodic_ornaments(notes, phrase_index=2)
        assert len(out) == 4
        assert out[2]["note_type"] == 3
        assert out[2]["pitch"] == 64  # equal neighbor -> +2 on even phrase_index
        assert abs(sum(n["duration_sec"] for n in out) - 2.9) < 1e-6


class TestShapeMessaDiVocePhrase:
    def test_sustained_vowel_swell_and_climax_lift_and_safety(self) -> None:
        sr = 44100
        dry = _synth_vocal_tone(duration_sec=1.6, sr=sr, f0=261.63, amp=0.25)
        spec = {
            "syllables": [
                {"text": "grace", "start_sec": 0.0, "end_sec": 1.6},
            ]
        }

        p1 = shape_messa_di_voce_phrase(dry, spec, phrase_index=0, verse_index=0, sr=sr)
        p3 = shape_messa_di_voce_phrase(dry, spec, phrase_index=2, verse_index=0, sr=sr)
        v2 = shape_messa_di_voce_phrase(dry, spec, phrase_index=0, verse_index=1, sr=sr)

        assert p1.dtype == np.float32
        assert len(p1) == len(dry)
        assert np.all(np.isfinite(p1))
        assert float(np.max(np.abs(p1))) <= 0.95
        assert float(np.max(np.abs(p3))) <= 0.95

        # Phrase 3 climax arch (+2.2 dB) > Phrase 1 (-1.0 dB)
        assert _rms_db(p3) > _rms_db(p1) + 2.0
        # Verse 2 lift (+0.75 dB) > Verse 1
        assert _rms_db(v2) > _rms_db(p1) + 0.4

        # Measurable sustained-vowel swell (mid bloom louder than onset and tail)
        n = len(p1)
        onset_db = _rms_db(p1[int(0.05 * n) : int(0.20 * n)])
        mid_db = _rms_db(p1[int(0.45 * n) : int(0.65 * n)])
        tail_db = _rms_db(p1[int(0.80 * n) : int(0.95 * n)])
        assert mid_db > onset_db + 0.8
        assert mid_db > tail_db + 1.5

        # Passes 5-gate glitch forensics with 0 FAIL events
        glitch_report = audit_vocal_glitches(p1, sr=sr, score={"phrases": []}, use_fcpe=False)
        fail_events = [e for e in glitch_report.events if e.severity == "FAIL"]
        assert len(fail_events) == 0, f"Unexpected FAIL glitch events: {fail_events}"

    def test_empty_audio_and_spike_guard_and_short_syllable(self) -> None:
        empty = shape_messa_di_voce_phrase(np.array([], dtype=np.float32), {}, sr=44100)
        assert empty.dtype == np.float32
        assert len(empty) == 0

        sr = 44100
        y = _synth_vocal_tone(duration_sec=1.0, sr=sr, amp=0.15)
        # Inject a controlled loud mid-note burst to exercise the spike guard branch.
        y[int(0.45 * sr) : int(0.55 * sr)] *= 4.0
        spec = {"notes": [{"text": "a", "duration_sec": 0.4}, {"text": "hold", "duration_sec": 0.6}]}
        out = shape_messa_di_voce_phrase(y, spec, phrase_index=1, sr=sr, second_harmonic_mix=0.045)
        assert len(out) == len(y)
        assert np.all(np.isfinite(out))
        assert float(np.max(np.abs(out))) <= 0.95

    def test_zero_imd_default_and_opt_in_second_harmonic_mix(self) -> None:
        sr = 44100
        # Two-tone multi-formant test signal (f1=440 Hz, f2=700 Hz -> IMD at 1140 Hz & 260 Hz)
        t = np.arange(int(round(1.0 * sr)), dtype=np.float64) / float(sr)
        dual = (0.25 * np.sin(2.0 * math.pi * 440.0 * t) + 0.25 * np.sin(2.0 * math.pi * 700.0 * t)).astype(
            np.float32
        )
        spec = {"syllables": [{"text": "ah", "start_sec": 0.0, "end_sec": 1.0}]}

        default_out = shape_messa_di_voce_phrase(dual, spec, phrase_index=1, sr=sr)
        explicit_zero = shape_messa_di_voce_phrase(
            dual, spec, phrase_index=1, sr=sr, second_harmonic_mix=0.0
        )
        opt_in_out = shape_messa_di_voce_phrase(
            dual, spec, phrase_index=1, sr=sr, second_harmonic_mix=0.045
        )

        # Omitting second_harmonic_mix matches explicit 0.0 bit-for-bit.
        assert np.array_equal(default_out, explicit_zero)

        # Measure energy at the quadratic IMD sum frequency (f1 + f2 = 1140 Hz).
        def _tone_power_db(sig: np.ndarray, freq_hz: float) -> float:
            seg = np.asarray(sig, dtype=np.float64)[int(0.2 * sr) : int(0.8 * sr)]
            win = seg * np.hanning(len(seg))
            spec_mag = np.abs(np.fft.rfft(win))
            freqs = np.fft.rfftfreq(len(win), d=1.0 / float(sr))
            idx = int(np.argmin(np.abs(freqs - freq_hz)))
            band = spec_mag[max(0, idx - 2) : idx + 3]
            return 20.0 * math.log10(float(np.max(band)) + 1e-12)

        imd_default_db = _tone_power_db(default_out, 1140.0)
        imd_opt_in_db = _tone_power_db(opt_in_out, 1140.0)

        # Default 0.0 introduces no quadratic IMD product; opt-in 0.045 creates measurable energy.
        assert imd_opt_in_db > imd_default_db + 20.0, (
            f"Expected measurable IMD increase with opt-in 0.045, got "
            f"default={imd_default_db:.2f} dB vs opt_in={imd_opt_in_db:.2f} dB"
        )
        assert float(np.max(np.abs(opt_in_out - default_out))) > 1e-4


class TestAuditVocalExpressiveness:
    def test_distinguishes_expressive_vs_flat_vs_metallic(self) -> None:
        sr = 44100
        dur = 1.4
        dry = _synth_vocal_tone(duration_sec=dur, sr=sr, f0=261.63, amp=0.22)

        # Build a 4-phrase expressive shaped take
        phrases_audio = []
        phrases_score = []
        cursor = 0.0
        for idx in range(4):
            spec = {"syllables": [{"text": "grace", "start_sec": 0.0, "end_sec": dur}]}
            shaped = shape_messa_di_voce_phrase(dry, spec, phrase_index=idx, sr=sr)
            phrases_audio.append(shaped)
            phrases_score.append(
                {
                    "id": f"P{idx + 1}",
                    "start_sec": cursor,
                    "end_sec": cursor + dur,
                    "syllables": [{"text": "grace", "start_sec": cursor, "end_sec": cursor + dur}],
                }
            )
            cursor += dur

        expressive_wav = np.concatenate(phrases_audio)
        score = {"phrases": phrases_score}
        rep_expr = audit_vocal_expressiveness(expressive_wav, sr=sr, score=score)
        assert isinstance(rep_expr, ExpressivenessReport)
        assert rep_expr.verdict == "EXPRESSIVE"
        assert rep_expr.climax_lift_db is not None and rep_expr.climax_lift_db > 2.0
        assert rep_expr.mean_swell_db is not None and rep_expr.mean_swell_db > 1.0
        assert rep_expr.phrase_rms_range_db > 2.0
        d = rep_expr.to_dict()
        assert d["verdict"] == "EXPRESSIVE"
        assert len(d["phrase_rms_db"]) == 4

        # Flat constant-amplitude tone
        flat_wav = np.concatenate([dry for _ in range(4)])
        rep_flat = audit_vocal_expressiveness(flat_wav, sr=sr, score=score)
        assert rep_flat.verdict == "FLAT_OR_METALLIC"
        assert rep_flat.phrase_rms_range_db < 0.2

        # Harsh metallic signal dominated by 3.5 kHz energy
        t = np.arange(int(round(4 * dur * sr)), dtype=np.float64) / float(sr)
        metallic_wav = (0.05 * np.sin(2 * math.pi * 300.0 * t) + 0.35 * np.sin(2 * math.pi * 3500.0 * t)).astype(
            np.float32
        )
        rep_metal = audit_vocal_expressiveness(metallic_wav, sr=sr, score=score)
        assert rep_metal.verdict == "FLAT_OR_METALLIC"
        assert rep_metal.glare_to_warmth_db > 0.0

    def test_empty_and_no_score_fallback(self) -> None:
        rep_empty = audit_vocal_expressiveness(np.array([], dtype=np.float32), sr=44100)
        assert rep_empty.verdict == "FLAT_OR_METALLIC"
        assert rep_empty.cpps_median_db is None

        sr = 44100
        dry = _synth_vocal_tone(duration_sec=2.0, sr=sr, amp=0.2)
        rep_no_score = audit_vocal_expressiveness(dry, sr=sr)
        assert len(rep_no_score.phrase_rms_db) == 4
        assert rep_no_score.cpps_median_db is not None


class TestSprint4ScaleLockAndDiphthongs:
    def test_scale_lock_pentatonic_prefers_nxt_or_nearest_in_scale(self) -> None:
        # Db Major Pentatonic pitch classes: {Db=1, Eb=3, F=5, Ab=8, Bb=10}
        db_pent = {1, 3, 5, 8, 10}

        # Case 1: nxt_p (F4=65, pc=5) is in scale and within 1..4 semitones of Db4=61 -> picks 65
        notes_prefer = [
            {"text": "a", "duration": 0.5, "note_type": 2, "midi": 61},
            {"text": "grace", "duration": 1.4, "note_type": 2, "midi": 61},
            {"text": "sweet", "duration": 0.8, "note_type": 2, "midi": 65},
        ]
        out1 = add_expressive_melodic_ornaments(notes_prefer, phrase_index=0, scale_pitch_classes=db_pent)
        slur1 = [n for n in out1 if n.get("note_type") == 3][0]
        assert slur1["midi"] == 65
        assert slur1["midi"] % 12 in db_pent

        # Case 2: nxt_p (D4=62, out of scale) moving up from Db4=61 -> nearest in-scale tone up is Eb4=63
        notes_toward = [
            {"text": "a", "duration": 0.5, "note_type": 2, "midi": 61},
            {"text": "grace", "duration": 1.4, "note_type": 2, "midi": 61},
            {"text": "sweet", "duration": 0.8, "note_type": 2, "midi": 62},
        ]
        out2 = add_expressive_melodic_ornaments(notes_toward, phrase_index=0, scale_pitch_classes=db_pent)
        slur2 = [n for n in out2 if n.get("note_type") == 3][0]
        assert slur2["midi"] == 63
        assert slur2["midi"] % 12 in db_pent

        # Case 3: nxt_p far away (>4 st: Bb4=70, diff=+9) -> nearest in-scale tone moving toward nxt_p is Eb4=63
        notes_far = [
            {"text": "a", "duration": 0.5, "note_type": 2, "midi": 61},
            {"text": "grace", "duration": 1.4, "note_type": 2, "midi": 61},
            {"text": "sweet", "duration": 0.8, "note_type": 2, "midi": 70},
        ]
        out3 = add_expressive_melodic_ornaments(notes_far, phrase_index=0, scale_pitch_classes=db_pent)
        slur3 = [n for n in out3 if n.get("note_type") == 3][0]
        assert slur3["midi"] == 63
        assert slur3["midi"] % 12 in db_pent

        # Case 4: nxt_p equal to cur_pitch -> nearest in-scale neighbor (63 is +2 vs 58 at -3)
        notes_eq = [
            {"text": "a", "duration": 0.5, "note_type": 2, "midi": 61},
            {"text": "grace", "duration": 1.4, "note_type": 2, "midi": 61},
            {"text": "sweet", "duration": 0.8, "note_type": 2, "midi": 61},
        ]
        out4 = add_expressive_melodic_ornaments(notes_eq, phrase_index=0, scale_pitch_classes=db_pent)
        assert [n for n in out4 if n.get("note_type") == 3][0]["midi"] == 63
        # Equidistant neighbor tie-break on Eb4 (63): even -> +2 (65 F4), odd -> -2 (61 Db4)
        notes_mid = [
            {"text": "a", "duration": 0.5, "note_type": 2, "midi": 63},
            {"text": "grace", "duration": 1.4, "note_type": 2, "midi": 63},
            {"text": "sweet", "duration": 0.8, "note_type": 2, "midi": 63},
        ]
        out4_even = add_expressive_melodic_ornaments(notes_mid, phrase_index=0, scale_pitch_classes=db_pent)
        out4_odd = add_expressive_melodic_ornaments(notes_mid, phrase_index=1, scale_pitch_classes=db_pent)
        assert [n for n in out4_even if n.get("note_type") == 3][0]["midi"] == 65
        assert [n for n in out4_odd if n.get("note_type") == 3][0]["midi"] == 61

    def test_diphthong_hazard_skip_and_existing_slur_follow(self) -> None:
        assert {"now", "how", "our", "hour"}.issubset(DIPHTHONG_HAZARD_WORDS)

        for word in ("now", "our", "hour"):
            notes = [
                {"text": "start", "duration": 0.6, "note_type": 2, "midi": 60},
                {"text": word, "duration": 1.6, "note_type": 2, "midi": 61},
                {"text": "end", "duration": 0.6, "note_type": 2, "midi": 65},
            ]
            skipped = add_expressive_melodic_ornaments(notes, phrase_index=0, skip_diphthongs=True)
            assert len(skipped) == 3
            allowed = add_expressive_melodic_ornaments(notes, phrase_index=0, skip_diphthongs=False)
            assert len(allowed) == 4
            assert allowed[2]["note_type"] == 3

        # Note immediately followed by note_type == 3 must be skipped
        notes_followed_by_slur = [
            {"text": "start", "duration": 0.6, "note_type": 2, "midi": 60},
            {"text": "grace", "duration": 1.8, "note_type": 2, "midi": 61},
            {"text": "grace", "duration": 0.5, "note_type": 3, "midi": 63},
            {"text": "end", "duration": 0.6, "note_type": 2, "midi": 65},
        ]
        out = add_expressive_melodic_ornaments(notes_followed_by_slur, phrase_index=0)
        assert len(out) == 4
        assert out == notes_followed_by_slur


def _write_pcm16_wav(path: Path, samples: np.ndarray, sr: int = 44100) -> None:
    pcm = np.clip(np.asarray(samples, dtype=np.float64), -1.0, 1.0)
    pcm16 = (pcm * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())


class TestExpressionScanCli:
    def test_expression_scan_cli_json_and_human_modes(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        sr = 44100
        dur = 1.4
        dry = _synth_vocal_tone(duration_sec=dur, sr=sr, f0=261.63, amp=0.22)

        phrases_audio = []
        phrases_score = []
        cursor = 0.0
        for idx in range(4):
            spec = {"syllables": [{"text": "grace", "start_sec": 0.0, "end_sec": dur}]}
            phrases_audio.append(shape_messa_di_voce_phrase(dry, spec, phrase_index=idx, sr=sr))
            phrases_score.append(
                {
                    "id": f"P{idx + 1}",
                    "start_sec": cursor,
                    "end_sec": cursor + dur,
                    "syllables": [{"text": "grace", "start_sec": cursor, "end_sec": cursor + dur}],
                }
            )
            cursor += dur

        score_path = tmp_path / "score.json"
        score_path.write_text(json.dumps({"phrases": phrases_score}), encoding="utf-8")

        expr_wav = tmp_path / "expressive.wav"
        _write_pcm16_wav(expr_wav, np.concatenate(phrases_audio), sr=sr)

        rc = vocal_critic_main(["expression-scan", str(expr_wav), "--score", str(score_path), "--json"])
        captured = capsys.readouterr()
        assert rc == 0
        payload = json.loads(captured.out)
        assert payload["verdict"] == "EXPRESSIVE"
        assert "glare_to_warmth_db" in payload
        assert "phrase_rms_range_db" in payload

        # Human-readable mode
        rc_human = vocal_critic_main(["expression-scan", str(expr_wav), "--score", str(score_path)])
        captured_human = capsys.readouterr()
        assert rc_human == 0
        assert "Verdict:" in captured_human.out
        assert "EXPRESSIVE" in captured_human.out

        # Flat tone exits 1
        flat_wav = tmp_path / "flat.wav"
        _write_pcm16_wav(flat_wav, np.concatenate([dry for _ in range(4)]), sr=sr)
        rc_flat = vocal_critic_main(["expression-scan", str(flat_wav), "--score", str(score_path), "--json"])
        captured_flat = capsys.readouterr()
        assert rc_flat == 1
        flat_payload = json.loads(captured_flat.out)
        assert flat_payload["verdict"] == "FLAT_OR_METALLIC"


class TestSynthesizeNaturalBreathIntake:
    def test_length_dtype_rms_and_clipping_bounds(self) -> None:
        sr = 44100
        dur = 0.28
        target_db = -33.0
        breath = synthesize_natural_breath_intake(dur, sr=sr, target_rms_db=target_db, breath_intensity=1.0, seed=42)

        assert breath.dtype == np.float32
        assert len(breath) == int(round(dur * sr))
        assert np.all(np.isfinite(breath))
        assert float(np.max(np.abs(breath))) <= 0.95
        measured_db = _rms_db(breath)
        assert abs(measured_db - target_db) <= 1.0, f"Expected {target_db} dB ±1.0, got {measured_db:.2f} dB"

        # Half intensity scales linearly (~ -6.02 dB)
        half = synthesize_natural_breath_intake(dur, sr=sr, target_rms_db=target_db, breath_intensity=0.5, seed=42)
        assert abs((_rms_db(half) - measured_db) - (-6.02)) <= 0.2

    def test_low_frequency_rumble_suppressed_and_zero_edges(self) -> None:
        sr = 44100
        breath = synthesize_natural_breath_intake(0.28, sr=sr, target_rms_db=-33.0, seed=7)

        # Zero edge clicks
        assert breath[0] == 0.0
        assert breath[-1] == 0.0
        assert abs(float(breath[1])) < 1e-4
        assert abs(float(breath[-2])) < 1e-4

        # Sub-200 Hz power must be <= -25 dB below total power
        y = np.asarray(breath, dtype=np.float64)
        spec_pow = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
        freqs = np.fft.rfftfreq(len(y), d=1.0 / float(sr))
        total_pow = float(np.sum(spec_pow)) + 1e-18
        lf_pow = float(np.sum(spec_pow[freqs < 200.0]))
        lf_rel_db = 10.0 * math.log10((lf_pow + 1e-18) / total_pow)
        assert lf_rel_db <= -25.0, f"Expected <200 Hz energy <= -25 dB, got {lf_rel_db:.2f} dB"

    def test_determinism_and_edge_cases(self) -> None:
        b1 = synthesize_natural_breath_intake(0.25, sr=44100, seed=123)
        b2 = synthesize_natural_breath_intake(0.25, sr=44100, seed=123)
        b3 = synthesize_natural_breath_intake(0.25, sr=44100, seed=456)
        assert np.array_equal(b1, b2)
        assert not np.array_equal(b1, b3)

        # Zero/negative duration or intensity or sr
        assert len(synthesize_natural_breath_intake(0.0, sr=44100)) == 0
        assert len(synthesize_natural_breath_intake(-0.1, sr=44100)) == 0
        assert len(synthesize_natural_breath_intake(0.25, sr=0)) == 0
        zeros = synthesize_natural_breath_intake(0.25, sr=44100, breath_intensity=0.0)
        assert zeros.dtype == np.float32
        assert len(zeros) == int(round(0.25 * 44100))
        assert np.all(zeros == 0.0)

    def test_zero_glitch_forensics_fails_before_vocal_phrases(self) -> None:
        sr = 44100
        lead_silence = np.zeros(int(round(0.30 * sr)), dtype=np.float32)
        gap_silence = np.zeros(int(round(0.60 * sr)), dtype=np.float32)
        tone = _synth_vocal_tone(duration_sec=1.2, sr=sr, f0=261.63, amp=0.22)
        spec = {"syllables": [{"text": "grace", "start_sec": 0.0, "end_sec": 1.2}]}
        p1 = shape_messa_di_voce_phrase(tone, spec, phrase_index=0, sr=sr)
        p2 = shape_messa_di_voce_phrase(tone, spec, phrase_index=1, sr=sr)

        raw = np.concatenate([lead_silence, p1, gap_silence, p2])
        score = {
            "phrases": [
                {"id": "P1", "start_sec": 0.30, "end_sec": 1.50},
                {"id": "P2", "start_sec": 2.10, "end_sec": 3.30},
            ]
        }
        with_breaths = place_pre_phrase_breaths(raw, score, sr=sr, target_rms_db=-33.0, min_gap_sec=0.45)

        report = audit_vocal_glitches(with_breaths, sr=sr, score=score, use_fcpe=False)
        orphan_fails = [e for e in report.events if e.kind == "orphan_chirp" and e.severity == "FAIL"]
        all_fails = [e for e in report.events if e.severity == "FAIL"]
        assert len(orphan_fails) == 0, f"Unexpected orphan_chirp FAILs: {orphan_fails}"
        assert len(all_fails) == 0, f"Unexpected FAILs overall: {all_fails}"


class TestPlacePrePhraseBreaths:
    def test_skips_tight_gaps_preserves_sung_regions_and_no_mutation(self) -> None:
        sr = 44100
        # 4 phrases:
        # P1 starts at 0.55 (wide gap >= 0.45 -> breath placed, softly attenuated by -4 dB)
        # P2 starts at 1.75 (gap 0.20 < 0.45 -> skipped)
        # P3 (idx=2 climax) starts at 3.35 (gap 0.60 >= 0.45 -> climax +1.5 dB lift + jitter)
        # P4 starts at 4.95 (gap 0.60 >= 0.45 -> normal breath + jitter)
        total_sec = 6.0
        audio = np.zeros(int(round(total_sec * sr)), dtype=np.float32)
        score = {
            "phrases": [
                {"id": "P1", "start_sec": 0.55, "end_sec": 1.55},
                {"id": "P2", "start_sec": 1.75, "end_sec": 2.75},
                {"id": "P3", "start_sec": 3.35, "end_sec": 4.35},
                {"id": "P4", "start_sec": 4.95, "end_sec": 5.95},
            ]
        }
        tone = _synth_vocal_tone(duration_sec=1.0, sr=sr, f0=261.63, amp=0.25)
        for p in score["phrases"]:
            i0 = int(round(p["start_sec"] * sr))
            audio[i0 : i0 + len(tone)] = tone

        snapshot = audio.copy()
        out = place_pre_phrase_breaths(
            audio,
            score,
            sr=sr,
            min_gap_sec=0.45,
            seed=2026,
        )

        # Input never mutated
        assert np.array_equal(audio, snapshot)
        assert out.dtype == np.float32
        assert len(out) == len(audio)
        assert np.all(np.isfinite(out))
        assert float(np.max(np.abs(out))) <= 0.95

        # Sung phrase regions are completely unaltered
        for p in score["phrases"]:
            i0 = int(round(p["start_sec"] * sr))
            i1 = int(round(p["end_sec"] * sr))
            assert np.allclose(out[i0:i1], audio[i0:i1], atol=1e-7)

        # Tight gap between P1 and P2 remains exact zero
        g12_0 = int(round(1.55 * sr))
        g12_1 = int(round(1.75 * sr))
        assert np.all(out[g12_0:g12_1] == 0.0)

        # Wide gaps contain placed breaths anchored within [-52, -38] dBFS
        def _active_gap_rms_db(start_s: float, end_s: float) -> float:
            seg = out[int(round(start_s * sr)) : int(round(end_s * sr))]
            nz = seg[np.abs(seg) > 1e-7]
            assert len(nz) > 0, f"Expected breath audio in gap [{start_s}, {end_s}]"
            return _rms_db(nz)

        p1_breath_db = _active_gap_rms_db(0.0, 0.55)
        p3_breath_db = _active_gap_rms_db(2.75, 3.35)
        p4_breath_db = _active_gap_rms_db(4.35, 4.95)
        for db_val in (p1_breath_db, p3_breath_db, p4_breath_db):
            assert -53.0 <= db_val <= -37.0, f"Breath RMS {db_val:.2f} dB outside [-52, -38] ±1 dB band"
        assert p3_breath_db > p1_breath_db, (
            f"Expected climax P3 ({p3_breath_db:.2f} dB) louder than attenuated opening P1 ({p1_breath_db:.2f} dB)"
        )

        # skip_first_phrase=True leaves opening gap completely silent
        skipped = place_pre_phrase_breaths(
            audio,
            score,
            sr=sr,
            min_gap_sec=0.45,
            skip_first_phrase=True,
            seed=2026,
        )
        assert np.all(skipped[: int(round(0.55 * sr))] == 0.0)

        # Zero Gate 3 orphan_chirp FAILs
        report = audit_vocal_glitches(out, sr=sr, score=score, use_fcpe=False)
        orphan_fails = [e for e in report.events if e.kind == "orphan_chirp" and e.severity == "FAIL"]
        assert len(orphan_fails) == 0, f"Unexpected orphan_chirp FAILs: {orphan_fails}"

    def test_empty_audio_and_missing_phrases(self) -> None:
        empty = place_pre_phrase_breaths(np.array([], dtype=np.float32), {"phrases": []}, sr=44100)
        assert empty.dtype == np.float32
        assert len(empty) == 0

        audio = np.zeros(4410, dtype=np.float32)
        out = place_pre_phrase_breaths(audio, {}, sr=44100)
        assert np.array_equal(out, audio)


class TestLawXIWarmVariedBreaths:
    def test_default_target_rms_and_high_frequency_suppression(self) -> None:
        sr = 44100
        breath = synthesize_natural_breath_intake(0.28, sr=sr, seed=101)
        measured_db = _rms_db(breath)
        assert abs(measured_db - (-44.0)) <= 1.0, f"Expected default -44.0 dB ±1.0, got {measured_db:.2f} dB"

        # Strictly < 10% power above 3.2 kHz (4th-order Butterworth LPF at 2800 Hz, no 4600 Hz hiss)
        y = np.asarray(breath, dtype=np.float64)
        spec_pow = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
        freqs = np.fft.rfftfreq(len(y), d=1.0 / float(sr))
        total_pow = float(np.sum(spec_pow)) + 1e-18
        hf_pow = float(np.sum(spec_pow[freqs > 3200.0]))
        hf_ratio = hf_pow / total_pow
        assert hf_ratio < 0.10, f"Expected <10% power >3.2 kHz, got {hf_ratio * 100.0:.2f}%"

    def test_pairwise_dissimilarity_across_seeds(self) -> None:
        sr = 44100
        breaths = [synthesize_natural_breath_intake(0.28, sr=sr, seed=s) for s in (11, 22, 33, 44, 55)]
        for i in range(len(breaths)):
            for j in range(i + 1, len(breaths)):
                a = np.asarray(breaths[i], dtype=np.float64)
                b = np.asarray(breaths[j], dtype=np.float64)
                corr = abs(float(np.corrcoef(a, b)[0, 1]))
                assert corr < 0.5, f"Expected pairwise |corr| < 0.5 between seeds {i} and {j}, got {corr:.3f}"

    def test_place_breaths_zero_gate3_chirps_and_relative_clamping(self) -> None:
        sr = 44100
        lead = np.zeros(int(round(0.60 * sr)), dtype=np.float32)
        gap = np.zeros(int(round(0.65 * sr)), dtype=np.float32)
        loud_tone = _synth_vocal_tone(duration_sec=1.2, sr=sr, f0=261.63, amp=0.55)
        quiet_tone = _synth_vocal_tone(duration_sec=1.2, sr=sr, f0=261.63, amp=0.02)

        raw = np.concatenate([lead, loud_tone, gap, quiet_tone])
        score = {
            "phrases": [
                {"id": "P1", "start_sec": 0.60, "end_sec": 1.80, "syllables": [{"syl_text": "'Twas", "start_sec": 0.60, "duration_sec": 1.20}]},
                {"id": "P2", "start_sec": 2.45, "end_sec": 3.65, "syllables": [{"syl_text": "That", "start_sec": 2.45, "duration_sec": 1.20}]},
            ]
        }
        out = place_pre_phrase_breaths(raw, score, sr=sr, relative_to_phrase_db=-24.0, seed=77)
        report = audit_vocal_glitches(out, sr=sr, score=score, use_fcpe=False)
        orphan_fails = [e for e in report.events if e.kind == "orphan_chirp" and e.severity == "FAIL"]
        assert len(orphan_fails) == 0, f"Unexpected Gate 3 orphan_chirp FAILs: {orphan_fails}"

        # Confirm quiet phrase breath is clamped above -52 dBFS (within ±1 dB window)
        p2_gap = out[int(round(1.80 * sr)) : int(round(2.45 * sr))]
        nz2 = p2_gap[np.abs(p2_gap) > 1e-7]
        assert len(nz2) > 0
        assert -53.0 <= _rms_db(nz2) <= -37.0


class TestPAT026VocalBreakClassifier:
    def test_expressive_crack_bounded_on_climax(self) -> None:
        result = classify_vocal_break_event(
            duration_ms=110.0,
            f0_jump_semitones=5.0,
            cpps_dip_db=6.0,
            recovery_ms=120.0,
            on_climax_syllable=True,
        )
        assert result["classification"] == "EXPRESSIVE_CRACK"
        assert result["is_expressive"] is True
        assert result["reasons"]

    def test_subtle_catch_on_climax(self) -> None:
        result = classify_vocal_break_event(
            duration_ms=85.0,
            f0_jump_semitones=2.0,
            cpps_dip_db=2.8,
            recovery_ms=110.0,
            on_climax_syllable=True,
        )
        assert result["classification"] == "SUBTLE_CATCH"
        assert result["is_expressive"] is True
        assert result["reasons"]

    def test_codec_glitch_with_diagnostic_reasons(self) -> None:
        result = classify_vocal_break_event(
            duration_ms=290.0,
            f0_jump_semitones=15.0,
            cpps_dip_db=6.5,
            recovery_ms=240.0,
            on_climax_syllable=False,
        )
        assert result["classification"] == "CODEC_GLITCH"
        assert result["is_expressive"] is False
        assert "duration_exceeds_250ms_glitch_ceiling" in result["reasons"]
        assert "not_on_climax_syllable" in result["reasons"]
        assert "f0_jump_exceeds_octave" in result["reasons"]
        assert "slow_cpps_recovery" in result["reasons"]


class TestPAT027CryWarmthAuditor:
    def test_warm_sob_fundamental_heavy(self) -> None:
        sr = 44100
        f0 = 220.0
        t = np.arange(sr, dtype=np.float64) / float(sr)
        # Strong fundamental (H1), gentle H2, minimal 3 kHz glare
        audio = (0.60 * np.sin(2.0 * math.pi * f0 * t) + 0.12 * np.sin(2.0 * math.pi * 2.0 * f0 * t)).astype(
            np.float32
        )
        res = audit_cry_warmth(audio, sr, f0_hz=f0)
        assert res["verdict"] == "WARM_SOB"
        assert res["h1_minus_h2_db"] >= -1.0
        assert res["glare_2p5_3p5_ratio_db"] <= -6.0
        assert res["low_to_high_tilt_db"] > 0.0

    def test_pressed_strain_3khz_peaked(self) -> None:
        sr = 44100
        f0 = 220.0
        t = np.arange(sr, dtype=np.float64) / float(sr)
        # Weak fundamental, stronger H2, loud 3 kHz presence glare
        audio = (
            0.08 * np.sin(2.0 * math.pi * f0 * t)
            + 0.35 * np.sin(2.0 * math.pi * 2.0 * f0 * t)
            + 0.45 * np.sin(2.0 * math.pi * 3000.0 * t)
        ).astype(np.float32)
        res = audit_cry_warmth(audio, sr, f0_hz=f0)
        assert res["verdict"] == "PRESSED_STRAIN"
        assert res["h1_minus_h2_db"] <= -5.0 or res["glare_2p5_3p5_ratio_db"] > -2.0


class TestPAT030MixVocalPocketAuditor:
    def _pair_with_delta(self, delta_db: float, sr: int = 44100) -> tuple[np.ndarray, np.ndarray]:
        t = np.arange(sr, dtype=np.float64) / float(sr)
        backing_amp = 0.10
        vocal_amp = backing_amp * (10.0 ** (delta_db / 20.0))
        backing = (
            backing_amp * np.sin(2.0 * math.pi * 600.0 * t)
            + 0.05 * np.sin(2.0 * math.pi * 90.0 * t)
        ).astype(np.float32)
        vocal = (vocal_amp * np.sin(2.0 * math.pi * 600.0 * t)).astype(np.float32)
        return vocal, backing

    def test_balanced_plus_5db_passes(self) -> None:
        vocal, backing = self._pair_with_delta(5.0)
        res = audit_mix_vocal_pocket(vocal, backing, 44100)
        assert res["verdict"] == "PASS"
        assert 4.8 <= res["mid_pocket_delta_db"] <= 5.2

    def test_plus_10p8db_too_hot_masking(self) -> None:
        vocal, backing = self._pair_with_delta(10.8)
        res = audit_mix_vocal_pocket(vocal, backing, 44100)
        assert res["verdict"] == "TOO_HOT_MASKING"
        assert res["mid_pocket_delta_db"] > 7.0

    def test_plus_1db_buried_vocal(self) -> None:
        vocal, backing = self._pair_with_delta(1.0)
        res = audit_mix_vocal_pocket(vocal, backing, 44100)
        assert res["verdict"] == "BURIED_VOCAL"
        assert res["mid_pocket_delta_db"] < 3.5


class TestSprint39FramewiseAndCli:
    def _write_wav(self, path: Path, samples: np.ndarray, sr: int = 16000) -> None:
        pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

    def test_multinote_cry_warmth_framewise_avoids_false_pressed_strain(self) -> None:
        sr = 16000
        t1 = np.arange(sr, dtype=np.float64) / float(sr)
        t2 = np.arange(sr, dtype=np.float64) / float(sr)
        # 2-second 2-pitch warm melody (A3 220 Hz -> D4 293.66 Hz), strong H1, soft H2, zero glare
        n1 = 0.55 * np.sin(2.0 * math.pi * 220.0 * t1) + 0.14 * np.sin(2.0 * math.pi * 440.0 * t1)
        n2 = 0.55 * np.sin(2.0 * math.pi * 293.66 * t2) + 0.14 * np.sin(2.0 * math.pi * 587.32 * t2)
        melody = np.concatenate([n1, n2]).astype(np.float32)

        res = audit_cry_warmth(melody, sr)
        assert res["verdict"] == "WARM_SOB"
        assert res["h1_minus_h2_db"] >= 8.0
        assert res["f0_hz"] is not None and 200.0 <= res["f0_hz"] <= 310.0

    def test_f1_crossing_warmth_guard_blocks_false_pressed_strain(self) -> None:
        sr = 16000
        t = np.arange(sr, dtype=np.float64) / float(sr)
        # Very low H1 vs H2 (<= -5 dB), yet zero glare (<= -10 dB) and warm low-to-high tilt (>= +10 dB)
        audio = (0.10 * np.sin(2.0 * math.pi * 200.0 * t) + 0.50 * np.sin(2.0 * math.pi * 400.0 * t)).astype(
            np.float32
        )
        res = audit_cry_warmth(audio, sr, f0_hz=200.0)
        assert res["h1_minus_h2_db"] <= -5.0
        assert res["glare_2p5_3p5_ratio_db"] <= -10.0
        assert res["low_to_high_tilt_db"] >= 10.0
        assert res["verdict"] == "BALANCED"

    def test_cli_pocket_scan_and_cry_scan(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        sr = 16000
        t = np.arange(sr, dtype=np.float64) / float(sr)
        backing = (0.10 * np.sin(2.0 * math.pi * 600.0 * t) + 0.05 * np.sin(2.0 * math.pi * 90.0 * t)).astype(
            np.float32
        )
        vocal_ok = (0.10 * (10.0 ** (5.0 / 20.0)) * np.sin(2.0 * math.pi * 600.0 * t)).astype(np.float32)
        vocal_hot = (0.10 * (10.0 ** (11.0 / 20.0)) * np.sin(2.0 * math.pi * 600.0 * t)).astype(np.float32)
        warm = (0.60 * np.sin(2.0 * math.pi * 220.0 * t) + 0.12 * np.sin(2.0 * math.pi * 440.0 * t)).astype(
            np.float32
        )
        harsh = (
            0.08 * np.sin(2.0 * math.pi * 220.0 * t)
            + 0.35 * np.sin(2.0 * math.pi * 440.0 * t)
            + 0.45 * np.sin(2.0 * math.pi * 3000.0 * t)
        ).astype(np.float32)

        b_wav = tmp_path / "backing.wav"
        v_ok_wav = tmp_path / "vocal_ok.wav"
        v_hot_wav = tmp_path / "vocal_hot.wav"
        warm_wav = tmp_path / "warm.wav"
        harsh_wav = tmp_path / "harsh.wav"
        self._write_wav(b_wav, backing, sr)
        self._write_wav(v_ok_wav, vocal_ok, sr)
        self._write_wav(v_hot_wav, vocal_hot, sr)
        self._write_wav(warm_wav, warm, sr)
        self._write_wav(harsh_wav, harsh, sr)

        rc_pass = vocal_critic_main(["pocket-scan", "--vocal", str(v_ok_wav), "--backing", str(b_wav), "--json"])
        out_pass = json.loads(capsys.readouterr().out)
        assert rc_pass == 0
        assert out_pass["verdict"] == "PASS"

        rc_hot = vocal_critic_main(["pocket-scan", "--vocal", str(v_hot_wav), "--backing", str(b_wav), "--json"])
        out_hot = json.loads(capsys.readouterr().out)
        assert rc_hot == 1
        assert out_hot["verdict"] == "TOO_HOT_MASKING"

        rc_warm = vocal_critic_main(["cry-scan", str(warm_wav), "--f0", "220", "--json"])
        out_warm = json.loads(capsys.readouterr().out)
        assert rc_warm == 0
        assert out_warm["verdict"] == "WARM_SOB"

        rc_harsh = vocal_critic_main(["cry-scan", str(harsh_wav), "--f0", "220", "--json"])
        out_harsh = json.loads(capsys.readouterr().out)
        assert rc_harsh == 1
        assert out_harsh["verdict"] == "PRESSED_STRAIN"





class TestLevelPhrasesRmsBeforeContour:
    def test_erases_7p5db_tier_cliff_and_hits_contour_delta(self) -> None:
        from vocal_critic import level_phrases_rms_before_contour

        sr = 16000
        t = np.arange(sr, dtype=np.float64) / float(sr)
        pad = np.zeros(int(0.25 * sr), dtype=np.float32)

        def _make_clip(rms_db: float) -> np.ndarray:
            target_rms = 10.0 ** (rms_db / 20.0)
            amp = target_rms * math.sqrt(2.0)
            tone = (amp * np.sin(2.0 * math.pi * 220.0 * t)).astype(np.float32)
            return np.concatenate([pad, tone, pad])

        # Tier C (-17.5 dB) vs Tier A (-25.0 dB): 7.5 dB loudness cliff
        clip_c = _make_clip(-17.5)
        clip_a = _make_clip(-25.0)
        orig_c = clip_c.copy()
        orig_a = clip_a.copy()

        contour = [-2.0, 3.0]
        leveled = level_phrases_rms_before_contour(
            [clip_c, clip_a], contour_db=contour, target_rms_db=-20.0, peak_ceiling=0.95
        )
        assert len(leveled) == 2
        # Non-mutating & preserves float32 dtype and shape
        assert np.array_equal(clip_c, orig_c)
        assert np.array_equal(clip_a, orig_a)
        assert leveled[0].dtype == np.float32
        assert leveled[1].dtype == np.float32
        assert leveled[0].shape == clip_c.shape
        assert leveled[1].shape == clip_a.shape

        # Measure voiced interior (excluding 0.25 s <SP> padding on each end)
        start, end = int(0.25 * sr), int(1.25 * sr)
        rms_0_db = _rms_db(leveled[0][start:end])
        rms_1_db = _rms_db(leveled[1][start:end])
        assert abs(rms_0_db - (-22.0)) <= 0.15
        assert abs(rms_1_db - (-17.0)) <= 0.15
        assert abs((rms_1_db - rms_0_db) - 5.0) <= 0.10

    def test_silent_clip_passthrough_default_contour_and_peak_ceiling(self) -> None:
        from vocal_critic import level_phrases_rms_before_contour

        sr = 16000
        silent = np.zeros(sr // 2, dtype=np.float32)
        t = np.arange(sr // 2, dtype=np.float64) / float(sr)
        hot = (0.8 * np.sin(2.0 * math.pi * 220.0 * t)).astype(np.float32)

        out = level_phrases_rms_before_contour([silent, hot], contour_db=[0.0, 12.0], target_rms_db=-6.0, peak_ceiling=0.90)
        assert np.array_equal(out[0], silent)
        assert float(np.max(np.abs(out[1]))) <= 0.90 + 1e-6
        assert np.all(np.isfinite(out[1]))

        out_default = level_phrases_rms_before_contour([hot], contour_db=None, target_rms_db=-20.0)
        assert abs(_rms_db(out_default[0]) - (-20.0)) <= 0.15


class TestSprint45Pat035SyntheticBreathCeiling:
    def test_audit_synthetic_breath_swooshes_pass_and_exposed(self) -> None:
        from vocal_critic import audit_synthetic_breath_swooshes

        sr = 16000
        # 4 phrases (1.0 s each) separated by 0.60 s gaps
        phrases = []
        chunks: list[np.ndarray] = []
        t = 0.0
        for idx in range(4):
            tone = _synth_vocal_tone(duration_sec=1.0, sr=sr, f0=220.0 + 20.0 * idx, amp=0.22)
            chunks.append(tone)
            phrases.append(
                {
                    "pid": f"P{idx + 1}",
                    "syllables": [{"text": "grace", "start_sec": t, "duration_sec": 1.0, "end_sec": t + 1.0}],
                }
            )
            t += 1.0
            if idx < 3:
                chunks.append(np.zeros(int(0.60 * sr), dtype=np.float32))
                t += 0.60
        score = {"phrases": phrases}
        clean = np.concatenate(chunks)

        res_clean = audit_synthetic_breath_swooshes(clean, score, sr=sr, max_gap_rms_db=-45.0, min_flagged_gaps=3)
        assert res_clean["verdict"] == "PASS"
        assert res_clean["flagged_gap_count"] == 0
        assert res_clean["total_gaps_checked"] == 3

        # Inject loud -34 dBFS pink-noise breaths into all 3 inter-phrase gaps
        rng = np.random.default_rng(123)
        noisy = clean.copy()
        for idx in range(3):
            g_start = int(round((phrases[idx]["syllables"][0]["end_sec"] + 0.05) * sr))
            g_end = int(round((phrases[idx + 1]["syllables"][0]["start_sec"] - 0.05) * sr))
            n_g = g_end - g_start
            raw_n = rng.standard_normal(n_g)
            rms = float(np.sqrt(np.mean(raw_n ** 2)))
            target = 10.0 ** (-34.0 / 20.0)
            noisy[g_start:g_end] = (raw_n * (target / rms)).astype(np.float32)

        res_bad = audit_synthetic_breath_swooshes(noisy, score, sr=sr, max_gap_rms_db=-45.0, min_flagged_gaps=3)
        assert res_bad["verdict"] == "SYNTHETIC_SWOOSH_EXPOSED"
        assert res_bad["flagged_gap_count"] == 3
        assert len(res_bad["flagged_gaps"]) == 3
        assert res_bad["max_gap_rms_db"] > -36.0

    def test_place_pre_phrase_breaths_max_breath_rms_db_hard_clamps(self) -> None:
        from vocal_critic import PAT035_SAFE_SYNTHETIC_CEILING_DB, audit_synthetic_breath_swooshes

        assert PAT035_SAFE_SYNTHETIC_CEILING_DB == -48.0
        sr = 16000
        lead = np.zeros(int(0.60 * sr), dtype=np.float32)
        gap = np.zeros(int(0.60 * sr), dtype=np.float32)
        tone = _synth_vocal_tone(duration_sec=1.0, sr=sr, f0=240.0, amp=0.25)

        chunks = [lead]
        phrases = []
        t = 0.60
        for idx in range(4):
            chunks.append(tone)
            phrases.append({"pid": f"P{idx + 1}", "start_sec": t, "end_sec": t + 1.0})
            t += 1.0
            if idx < 3:
                chunks.append(gap)
                t += 0.60
        raw = np.concatenate(chunks)
        score = {"phrases": phrases}

        clamped = place_pre_phrase_breaths(
            raw,
            score,
            sr=sr,
            target_rms_db=-34.0,
            relative_to_phrase_db=None,
            max_breath_rms_db=PAT035_SAFE_SYNTHETIC_CEILING_DB,
        )
        # Verify every gap stays <= -47.5 dBFS and passes PAT-035 swoosh audit
        for idx in range(3):
            g0 = int(round((phrases[idx]["end_sec"] + 0.02) * sr))
            g1 = int(round((phrases[idx + 1]["start_sec"] - 0.02) * sr))
            assert _rms_db(clamped[g0:g1]) <= -47.5
        audit = audit_synthetic_breath_swooshes(clamped, score, sr=sr, max_gap_rms_db=-45.0, min_flagged_gaps=3)
        assert audit["verdict"] == "PASS"


class TestSprint50WoodenChamberDeglare:
    """Sprint 50 PAT-036 dynamic 2.6-3.8 kHz de-glare & pre-delayed wooden chamber tests."""

    def test_shape_empty_and_dry_passthrough(self) -> None:
        from vocal_critic import apply_wooden_chamber_deglare

        empty = apply_wooden_chamber_deglare(np.zeros((0,), dtype=np.float64), sr=44100)
        assert empty.shape == (0, 2)
        assert empty.dtype == np.float64

        sr = 44100
        t = np.arange(int(0.25 * sr), dtype=np.float64) / sr
        mono = 0.3 * np.sin(2.0 * np.pi * 300.0 * t)
        dry = apply_wooden_chamber_deglare(mono, sr=sr, chamber_mix=0.0, max_deglare_atten=0.0)
        assert dry.shape == (len(mono), 2)
        assert dry.dtype == np.float64
        assert np.allclose(dry[:, 0], mono, atol=1e-12)
        assert np.allclose(dry[:, 1], mono, atol=1e-12)

    def test_reduces_glare_ratio_on_modulated_dual_sine(self) -> None:
        from vocal_critic import apply_wooden_chamber_deglare

        sr = 44100
        n = int(1.0 * sr)
        t = np.arange(n, dtype=np.float64) / sr
        warm = 0.35 * np.sin(2.0 * np.pi * 300.0 * t)
        # Background glare + harsh 3.2 kHz bursts exceeding p72 active threshold
        glare_env = np.full(n, 0.08, dtype=np.float64)
        burst = slice(int(0.40 * sr), int(0.60 * sr))
        glare_env[burst] = 0.65
        harsh = warm + glare_env * np.sin(2.0 * np.pi * 3200.0 * t)

        def _ratio(sig: np.ndarray) -> float:
            seg = sig[burst]
            spec = np.abs(np.fft.rfft(seg)) ** 2
            freqs = np.fft.rfftfreq(seg.size, d=1.0 / sr)
            gl_p = float(np.sum(spec[(freqs >= 2900.0) & (freqs <= 3500.0)]))
            wm_p = float(np.sum(spec[(freqs >= 220.0) & (freqs <= 380.0)]))
            return gl_p / max(wm_p, 1e-18)

        out = apply_wooden_chamber_deglare(
            harsh, sr=sr, chamber_mix=0.0, max_deglare_atten=0.31
        )
        assert out.shape == (n, 2)
        assert _ratio(out[:, 0]) < _ratio(harsh)

    def test_impulse_adds_delayed_wooden_chamber_energy(self) -> None:
        from vocal_critic import apply_wooden_chamber_deglare

        sr = 44100
        n = int(0.50 * sr)
        imp = np.zeros(n, dtype=np.float64)
        imp[100] = 1.0

        out = apply_wooden_chamber_deglare(
            imp, sr=sr, pre_delay_ms=26.0, chamber_mix=0.25, max_deglare_atten=0.0
        )
        assert out.shape == (n, 2)
        # Pre-delay window before 26 ms + 11 ms (~37 ms) stays near zero
        early_end = 100 + int(0.025 * sr)
        assert float(np.max(np.abs(out[101:early_end]))) < 1e-9
        # Delayed wet energy appears after the pre-delay + first tap
        wet_region = out[100 + int(0.035 * sr) : 100 + int(0.25 * sr)]
        assert float(np.sqrt(np.mean(wet_region * wet_region))) > 1e-4


class TestSharedWelchPsdAndBatchedCryWarmth:
    def test_compute_welch_psd_edge_cases_and_prime_length_parity(self) -> None:
        from vocal_critic.physics import compute_welch_psd

        # Empty and invalid sample rate
        f_empty, p_empty = compute_welch_psd(np.array([], dtype=np.float64), 44100)
        assert f_empty.size == 0 and p_empty.size == 0
        f_bad_sr, p_bad_sr = compute_welch_psd(np.ones(128, dtype=np.float64), 0)
        assert f_bad_sr.size == 0 and p_bad_sr.size == 0

        # Single-sample edge case
        f_one, p_one = compute_welch_psd(np.array([0.5], dtype=np.float64), 16000)
        assert f_one.size == 1 and p_one.size == 1 and p_one[0] == pytest.approx(0.25)

        # Stereo (n, 2) and channels-first (2, n) downmix parity
        sr = 16000
        t_s = np.arange(4099, dtype=np.float64) / float(sr)  # prime length <= 8192
        sig_short = 0.40 * np.sin(2.0 * math.pi * 300.0 * t_s) + 0.10 * np.sin(2.0 * math.pi * 3200.0 * t_s)
        f_mono, p_mono = compute_welch_psd(sig_short, sr)
        f_st1, p_st1 = compute_welch_psd(np.column_stack([sig_short, sig_short]), sr)
        f_st2, p_st2 = compute_welch_psd(np.vstack([sig_short, sig_short]), sr)
        np.testing.assert_allclose(p_st1, p_mono, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(p_st2, p_mono, rtol=1e-12, atol=1e-12)

        # Short prime-length band ratio parity vs unpadded full-track FFT
        ref_pow_s = np.abs(np.fft.rfft(sig_short * np.hanning(len(sig_short)))) ** 2
        ref_f_s = np.fft.rfftfreq(len(sig_short), d=1.0 / float(sr))

        def _band_ratio_db(freqs: np.ndarray, spec_pow: np.ndarray) -> float:
            w = float(np.sum(spec_pow[(freqs >= 200.0) & (freqs <= 800.0)]))
            g = float(np.sum(spec_pow[(freqs >= 2500.0) & (freqs <= 5500.0)]))
            return 10.0 * math.log10((g + 1e-18) / (w + 1e-18))

        assert abs(_band_ratio_db(f_mono, p_mono) - _band_ratio_db(ref_f_s, ref_pow_s)) < 0.15

        # Long prime-length clip (> 8192 with non-aligned tail) parity vs full-track FFT
        t_l = np.arange(32771, dtype=np.float64) / float(sr)
        sig_long = (
            0.45 * np.sin(2.0 * math.pi * 320.0 * t_l)
            + 0.15 * np.sin(2.0 * math.pi * 640.0 * t_l)
            + 0.09 * np.sin(2.0 * math.pi * 3100.0 * t_l)
        )
        f_long, p_long = compute_welch_psd(sig_long, sr)
        ref_pow_l = np.abs(np.fft.rfft(sig_long * np.hanning(len(sig_long)))) ** 2
        ref_f_l = np.fft.rfftfreq(len(sig_long), d=1.0 / float(sr))
        assert abs(_band_ratio_db(f_long, p_long) - _band_ratio_db(ref_f_l, ref_pow_l)) < 0.30

    def test_batched_cry_warmth_matches_reference_on_multinote_and_silent_clips(self) -> None:
        from vocal_critic.physics import extract_f0_yin_10ms

        sr = 44100
        # Two notes (A3 220 Hz, D4 293.66 Hz) at prime-ish total length (66151 samples ~1.5s)
        n1 = 33075
        n2 = 33076
        t1 = np.arange(n1, dtype=np.float64) / float(sr)
        t2 = np.arange(n2, dtype=np.float64) / float(sr)
        seg1 = (
            0.52 * np.sin(2.0 * math.pi * 220.0 * t1)
            + 0.13 * np.sin(2.0 * math.pi * 440.0 * t1)
            + 0.02 * np.sin(2.0 * math.pi * 3000.0 * t1)
        )
        seg2 = (
            0.52 * np.sin(2.0 * math.pi * 293.66 * t2)
            + 0.13 * np.sin(2.0 * math.pi * 587.32 * t2)
            + 0.02 * np.sin(2.0 * math.pi * 3000.0 * t2)
        )
        y = np.concatenate([seg1, seg2])

        res = audit_cry_warmth(y, sr)

        # Inline scalar reference over unpadded full-track + per-frame FFTs
        f0_10ms = extract_f0_yin_10ms(y, sr)
        frame_len = max(int(round(0.060 * sr)), 64)
        hop_len = max(int(round(0.030 * sr)), 32)
        hann_f = np.hanning(frame_len)
        freqs_f = np.fft.rfftfreq(frame_len, d=1.0 / float(sr))
        starts = list(range(0, len(y) - frame_len + 1, hop_len))
        rms_list = [float(np.sqrt(np.mean(y[s : s + frame_len] ** 2))) for s in starts]
        thresh = 0.15 * max(rms_list)
        ref_h1_h2 = []
        ref_f0s = []
        for s, r in zip(starts, rms_list):
            if r <= thresh:
                continue
            ci = int(round((s + frame_len * 0.5) / float(sr) * 100.0))
            if 0 <= ci < len(f0_10ms) and math.isfinite(float(f0_10ms[ci])) and float(f0_10ms[ci]) > 60.0:
                fv = float(f0_10ms[ci])
                mf = np.abs(np.fft.rfft(y[s : s + frame_len] * hann_f))
                h1 = max(float(np.max(mf[(freqs_f >= fv * 0.92) & (freqs_f <= fv * 1.08)])), 1e-12)
                h2 = max(float(np.max(mf[(freqs_f >= fv * 1.84) & (freqs_f <= fv * 2.16)])), 1e-12)
                ref_h1_h2.append(20.0 * math.log10(h1 / h2))
                ref_f0s.append(fv)

        assert res["verdict"] == "WARM_SOB"
        assert abs(res["h1_minus_h2_db"] - float(np.median(ref_h1_h2))) < 0.5
        assert res["f0_hz"] is not None
        assert abs(res["f0_hz"] - float(np.median(ref_f0s))) < 0.5

        # Silent multi-note clip exercises peak_rms <= 1e-12 fallback cleanly
        silent = np.zeros(int(1.0 * sr), dtype=np.float64)
        res_silent = audit_cry_warmth(silent, sr)
        assert res_silent["f0_hz"] is None
        assert res_silent["h1_minus_h2_db"] == 0.0
