"""Unit tests for vocal_critic.expression (messa di voce shaping, ornaments, expressiveness audit)."""

from __future__ import annotations

import copy
import math

import numpy as np
import pytest

from vocal_critic import (
    ExpressivenessReport,
    add_expressive_melodic_ornaments,
    audit_vocal_expressiveness,
    audit_vocal_glitches,
    shape_messa_di_voce_phrase,
)
from vocal_critic.expression import WEAK_FUNCTION_WORDS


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
