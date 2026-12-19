"""Unit tests for pure-Python zero-NumPy vocal_composer.motif_bridge helpers."""

from __future__ import annotations

import subprocess
import sys

import pytest

from vocal_composer import (
    find_out_of_scale,
    invert_motif_in_key,
    is_in_scale,
    scale_pitch_classes,
    snap_to_scale,
    transpose_diatonic,
    transpose_motif_in_key,
)


def test_scale_pitch_classes_modes() -> None:
    assert scale_pitch_classes("A", "major") == frozenset({9, 11, 1, 2, 4, 6, 8})
    assert scale_pitch_classes("D", "minor") == frozenset({2, 4, 5, 7, 9, 10, 0})
    assert scale_pitch_classes("D", "dorian") == frozenset({2, 4, 5, 7, 9, 11, 0})
    assert scale_pitch_classes("G", "mixolydian") == frozenset({7, 9, 11, 0, 2, 4, 5})
    assert scale_pitch_classes("C", "pentatonic") == frozenset({0, 2, 4, 7, 9})
    assert scale_pitch_classes("A", "minor_pentatonic") == frozenset({9, 0, 2, 4, 7})

    with pytest.raises(ValueError, match="Invalid key"):
        scale_pitch_classes("??", "major")
    with pytest.raises(ValueError, match="Unsupported mode"):
        scale_pitch_classes("C", "phrygian")


def test_in_scale_snap_and_find_out_of_scale() -> None:
    a_maj = scale_pitch_classes("A", "major")
    assert is_in_scale(57, a_maj) is True   # A3
    assert is_in_scale(61, a_maj) is True   # C#4
    assert is_in_scale(60, a_maj) is False  # C4 (tie prefers lower: B3=59)
    assert snap_to_scale(60, a_maj) == 59
    assert snap_to_scale(61, a_maj) == 61

    melody = [57, 60, 61, 63, 64]  # C4 (idx 1) and Eb4 (idx 3) are outside A Major
    assert find_out_of_scale(melody, a_maj) == [1, 3]


def test_transpose_and_invert_diatonic() -> None:
    c_maj = scale_pitch_classes("C", "major")
    # C4 (60) + 2 scale steps = E4 (64); E4 (64) + 1 = F4 (65); C4 - 1 = B3 (59)
    assert transpose_diatonic(60, 2, c_maj) == 64
    assert transpose_diatonic(64, 1, c_maj) == 65
    assert transpose_diatonic(60, -1, c_maj) == 59

    # Motif transposition preserves diatonic degrees
    motif = [60, 62, 64, 67]  # C D E G
    assert transpose_motif_in_key(motif, 2, c_maj) == [64, 65, 67, 71]  # E F G B

    # Diatonic inversion around C4 (60): C->C, D->B3, E->A3, G->F3
    assert invert_motif_in_key(motif, 60, c_maj) == [60, 59, 57, 53]

    # Pentatonic transposition & inversion (C major pentatonic: C D E G A)
    c_pent = scale_pitch_classes("C", "pentatonic")
    assert transpose_motif_in_key([60, 62, 64], 1, c_pent) == [62, 64, 67]
    assert invert_motif_in_key([60, 64], 62, c_pent) == [64, 60]

    # D minor diatonic transposition: D4 (62) + 2 = F4 (65)
    d_min = scale_pitch_classes("D", "minor")
    assert transpose_diatonic(62, 2, d_min) == 65


def test_motif_bridge_zero_numpy_import() -> None:
    code = (
        "import sys; "
        "from vocal_composer.motif_bridge import scale_pitch_classes, transpose_motif_in_key; "
        "s = scale_pitch_classes('A', 'major'); "
        "assert transpose_motif_in_key([57, 59, 61], 1, s) == [59, 61, 62]; "
        "assert 'numpy' not in sys.modules; "
        "assert 'scipy' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"stderr: {proc.stderr}"


def test_audit_accompaniment_diatonic_unit_and_integration() -> None:
    from dogfood_vocals.accompaniment import build_studio_piano_bass_events
    from vocal_composer import audit_accompaniment_diatonic

    # (a) Clean A Major score -> PASS
    clean_score = {"key": "A", "mode": "major"}
    clean_res = audit_accompaniment_diatonic(
        clean_score,
        [{"start_sec": 0.0, "midi": 57}, {"start_sec": 1.0, "midi": 61}],
        [{"start_sec": 0.0, "midi": 45}, {"start_sec": 1.0, "midi": 40}],
    )
    assert clean_res["verdict"] == "PASS"
    assert clean_res["piano_total"] == 2
    assert clean_res["piano_off_key"] == 0
    assert clean_res["bass_total"] == 2
    assert clean_res["bass_off_key"] == 0
    assert clean_res["off_key_examples"] == []

    # (b) Injected C3 (48) piano + D#2 (39) bass -> FAIL with exact counts and examples
    bad_res = audit_accompaniment_diatonic(
        {"key": "A major"},
        [{"start_sec": 0.5, "midi": 57}, {"start_sec": 1.25, "midi": 48}],
        [{"start_sec": 0.5, "midi": 45}, {"start_sec": 2.0, "midi": 39}],
    )
    assert bad_res["verdict"] == "FAIL"
    assert bad_res["piano_off_key"] == 1
    assert bad_res["bass_off_key"] == 1
    assert bad_res["off_key_examples"] == [
        {"instrument": "piano", "start_sec": 1.25, "midi": 48},
        {"instrument": "bass", "start_sec": 2.0, "midi": 39},
    ]

    # (c) Real integration test with build_studio_piano_bass_events on A Major slash chords
    slash_score = {
        "key": "A",
        "mode": "major",
        "bpm": 72.0,
        "meter": "4/4",
        "total_sec": 12.0,
        "phrases": [
            {"pid": "v1_p0", "start_sec": 0.0, "end_sec": 6.0},
            {"pid": "v2_p0", "start_sec": 6.0, "end_sec": 12.0},
        ],
        "chords": [
            {"start_sec": 0.0, "end_sec": 3.0, "bar": 1, "symbol": "A", "bass_midi": 45, "voicing_midis": [57, 61, 64]},
            {"start_sec": 3.0, "end_sec": 6.0, "bar": 2, "symbol": "E/G#", "bass_midi": 44, "voicing_midis": [56, 59, 64]},
            {"start_sec": 6.0, "end_sec": 9.0, "bar": 3, "symbol": "A/C#", "bass_midi": 37, "voicing_midis": [57, 61, 64]},
            {"start_sec": 9.0, "end_sec": 12.0, "bar": 4, "symbol": "Bm7", "bass_midi": 35, "voicing_midis": [57, 59, 62, 66]},
        ],
    }
    piano_notes, bass_notes = build_studio_piano_bass_events(slash_score, seed=2026, stanza_pyramid=True)
    int_res = audit_accompaniment_diatonic(slash_score, piano_notes, bass_notes)
    assert int_res["piano_total"] > 0
    assert int_res["bass_total"] > 0
    assert int_res["verdict"] == "PASS", f"Off-key examples: {int_res['off_key_examples']}"
    assert int_res["piano_off_key"] == 0
    assert int_res["bass_off_key"] == 0
