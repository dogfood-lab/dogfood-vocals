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
