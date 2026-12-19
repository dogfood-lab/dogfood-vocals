"""Pure-Python zero-NumPy diatonic scale and motif helpers ported from Motif Studio."""

from __future__ import annotations

from collections.abc import Iterable
import re

_ROOT_TO_PC: dict[str, int] = {
    "C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3,
    "E": 4, "FB": 4, "E#": 5, "F": 5, "F#": 6, "GB": 6,
    "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10,
    "B": 11, "CB": 11,
}

_MODE_INTERVALS: dict[str, tuple[int, ...]] = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "pentatonic": (0, 2, 4, 7, 9),
    "minor_pentatonic": (0, 3, 5, 7, 10),
}

_KEY_RE = re.compile(r"^\s*([A-Ga-g][#b]?)")


def scale_pitch_classes(key: str, mode: str = "major") -> frozenset[int]:
    """Return pitch classes (0..11) for the given tonic key and mode."""
    m = _KEY_RE.match(key or "")
    if not m:
        raise ValueError(f"Invalid key name: {key!r}")
    tonic = _ROOT_TO_PC.get(m.group(1).upper())
    if tonic is None:
        raise ValueError(f"Unrecognized tonic in key: {key!r}")

    norm_mode = (mode or "major").strip().lower().replace("-", "_").replace(" ", "_")
    if norm_mode not in _MODE_INTERVALS:
        raise ValueError(
            f"Unsupported mode {mode!r}; expected one of {sorted(_MODE_INTERVALS)}."
        )
    intervals = _MODE_INTERVALS[norm_mode]
    return frozenset((tonic + iv) % 12 for iv in intervals)


def is_in_scale(midi: int, scale_pcs: frozenset[int]) -> bool:
    """Return True if ``midi`` belongs to ``scale_pcs``."""
    return (int(midi) % 12) in scale_pcs


def snap_to_scale(midi: int, scale_pcs: frozenset[int]) -> int:
    """Snap ``midi`` to the nearest pitch in ``scale_pcs`` (ties prefer lower pitch)."""
    if not scale_pcs:
        raise ValueError("scale_pcs must be non-empty.")
    m = int(midi)
    if (m % 12) in scale_pcs:
        return m
    for dist in range(1, 7):
        if ((m - dist) % 12) in scale_pcs:
            return m - dist
        if ((m + dist) % 12) in scale_pcs:
            return m + dist
    return m


def _sorted_scale_midis(scale_pcs: frozenset[int], lo: int = 0, hi: int = 127) -> list[int]:
    if not scale_pcs:
        raise ValueError("scale_pcs must be non-empty.")
    return [m for m in range(lo, hi + 1) if (m % 12) in scale_pcs]


def _nearest_scale_index(midi: int, ladder: list[int]) -> int:
    snapped = snap_to_scale(midi, frozenset(m % 12 for m in ladder))
    return min(range(len(ladder)), key=lambda i: abs(ladder[i] - snapped))


def transpose_diatonic(midi: int, degrees: int, scale_pcs: frozenset[int]) -> int:
    """Transpose ``midi`` by ``degrees`` scale steps inside ``scale_pcs``."""
    if not scale_pcs:
        raise ValueError("scale_pcs must be non-empty.")
    ladder = _sorted_scale_midis(scale_pcs, lo=0, hi=127)
    idx = _nearest_scale_index(int(midi), ladder)
    target = max(0, min(len(ladder) - 1, idx + int(degrees)))
    return ladder[target]


def find_out_of_scale(midis: Iterable[int], scale_pcs: frozenset[int]) -> list[int]:
    """Return 0-based indices of pitches in ``midis`` outside ``scale_pcs``."""
    return [i for i, m in enumerate(midis) if not is_in_scale(int(m), scale_pcs)]


def transpose_motif_in_key(
    midis: Iterable[int],
    degrees: int,
    scale_pcs: frozenset[int],
) -> list[int]:
    """Transpose a sequence of MIDI pitches by ``degrees`` diatonic scale steps."""
    return [transpose_diatonic(int(m), degrees, scale_pcs) for m in midis]


def invert_motif_in_key(
    midis: Iterable[int],
    pivot_midi: int,
    scale_pcs: frozenset[int],
) -> list[int]:
    """Invert a motif diatonically around ``pivot_midi`` in scale-degree space."""
    if not scale_pcs:
        raise ValueError("scale_pcs must be non-empty.")
    ladder = _sorted_scale_midis(scale_pcs, lo=0, hi=127)
    pivot_idx = _nearest_scale_index(int(pivot_midi), ladder)
    out: list[int] = []
    for m in midis:
        idx = _nearest_scale_index(int(m), ladder)
        inv_idx = max(0, min(len(ladder) - 1, 2 * pivot_idx - idx))
        out.append(ladder[inv_idx])
    return out


def _note_field(note: object, field: str, default: object = 0) -> object:
    if isinstance(note, dict):
        return note.get(field, default)
    return getattr(note, field, default)


def audit_accompaniment_diatonic(
    score: dict[str, object],
    piano_notes: Iterable[object],
    bass_notes: Iterable[object],
) -> dict[str, object]:
    """Verify every piano and bass note lies strictly inside the score's diatonic scale."""
    key_str = str(score.get("key", ""))
    raw_mode = score.get("mode")
    if raw_mode is None or str(raw_mode).strip() == "":
        low_key = key_str.lower()
        mode_str = "minor" if ("minor" in low_key or "min" in low_key) else "major"
    else:
        mode_str = str(raw_mode)

    scale_pcs = scale_pitch_classes(key_str, mode_str)
    piano_total = 0
    piano_off_key = 0
    bass_total = 0
    bass_off_key = 0
    examples: list[dict[str, object]] = []

    for instrument, notes in (("piano", piano_notes), ("bass", bass_notes)):
        for n in notes:
            midi = int(_note_field(n, "midi", 0))
            if instrument == "piano":
                piano_total += 1
            else:
                bass_total += 1
            if not is_in_scale(midi, scale_pcs):
                if instrument == "piano":
                    piano_off_key += 1
                else:
                    bass_off_key += 1
                if len(examples) < 10:
                    start_sec = float(_note_field(n, "start_sec", 0.0))
                    examples.append(
                        {
                            "instrument": instrument,
                            "start_sec": round(start_sec, 4),
                            "midi": midi,
                        }
                    )

    verdict = "PASS" if (piano_off_key == 0 and bass_off_key == 0) else "FAIL"
    return {
        "verdict": verdict,
        "key": key_str,
        "mode": mode_str,
        "piano_total": piano_total,
        "piano_off_key": piano_off_key,
        "bass_total": bass_total,
        "bass_off_key": bass_off_key,
        "off_key_examples": examples,
    }
