"""White-box vocal vibrato mastery analyzer (rate, extent, delayed bloom, wobble/flat detection).

Pure NumPy + SciPy DSP module that evaluates sustained vocal holds (>= ``min_hold_sec``)
from a 10 ms F0 contour (provided directly or extracted via ``extract_f0_yin_10ms``):

- Isolates ``4.2–7.2 Hz`` vibrato modulation using a 3rd-order zero-phase Butterworth
  bandpass filter on cents deviation around each hold's median pitch (clamping ``>220c``
  tracker flips).
- Measures per-hold and aggregate ``median_rate_hz``, ``median_extent_cents``,
  ``p90_extent_cents``, ``delayed_onset_ratio`` (``rms(40..85%) / rms(5..30%)``),
  ``excessive_wobble_count`` (extent ``>48c`` or rate outside ``4.4–7.0 Hz``),
  ``dead_flat_count`` (extent ``<8c``), continuous ``vibrato_score_0_100``, and
  verdict (``"CONTROLLED_BLOOM"``, ``"TOO_WIDE_WOBBLE"``, ``"STRAIGHT_FLAT"``,
  or ``"IRREGULAR"``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

import numpy as np
from scipy.signal import butter, sosfiltfilt

from .physics import AudioFeatureBundle, extract_f0_yin_10ms

_F0_FS_HZ = 100.0  # 10 ms hop
_VIB_BAND_HZ = (4.2, 7.2)
_WOBBLE_RATE_HZ = (4.4, 7.0)
_WOBBLE_EXTENT_CENTS = 48.0
_DEAD_FLAT_CENTS = 8.0
_TRACKER_FLIP_CLAMP_CENTS = 220.0


@dataclass
class VibratoNoteMetric:
    """Per-hold vibrato analysis metric."""

    start_sec: float
    end_sec: float
    duration_sec: float
    median_f0_hz: float
    rate_hz: float | None
    extent_cents: float
    delayed_onset_ratio: float | None
    classification: str  # "CONTROLLED_BLOOM" | "TOO_WIDE_WOBBLE" | "STRAIGHT_FLAT" | "IRREGULAR"
    is_excessive_wobble: bool
    is_dead_flat: bool
    label: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_sec": round(float(self.start_sec), 3),
            "end_sec": round(float(self.end_sec), 3),
            "duration_sec": round(float(self.duration_sec), 3),
            "median_f0_hz": round(float(self.median_f0_hz), 3),
            "rate_hz": None if self.rate_hz is None else round(float(self.rate_hz), 3),
            "extent_cents": round(float(self.extent_cents), 3),
            "delayed_onset_ratio": (
                None if self.delayed_onset_ratio is None else round(float(self.delayed_onset_ratio), 3)
            ),
            "classification": self.classification,
            "is_excessive_wobble": bool(self.is_excessive_wobble),
            "is_dead_flat": bool(self.is_dead_flat),
            "label": self.label,
        }


@dataclass
class VibratoReport:
    """Aggregate vocal vibrato audit report."""

    holds: list[VibratoNoteMetric]
    hold_count: int
    median_rate_hz: float | None
    median_extent_cents: float
    p90_extent_cents: float
    delayed_onset_ratio: float | None
    excessive_wobble_count: int
    dead_flat_count: int
    vibrato_score_0_100: float
    verdict: str  # "CONTROLLED_BLOOM" | "TOO_WIDE_WOBBLE" | "STRAIGHT_FLAT" | "IRREGULAR"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "holds": [h.to_dict() for h in self.holds],
            "hold_count": int(self.hold_count),
            "median_rate_hz": None if self.median_rate_hz is None else round(float(self.median_rate_hz), 3),
            "median_extent_cents": round(float(self.median_extent_cents), 3),
            "p90_extent_cents": round(float(self.p90_extent_cents), 3),
            "delayed_onset_ratio": (
                None if self.delayed_onset_ratio is None else round(float(self.delayed_onset_ratio), 3)
            ),
            "excessive_wobble_count": int(self.excessive_wobble_count),
            "dead_flat_count": int(self.dead_flat_count),
            "vibrato_score_0_100": round(float(self.vibrato_score_0_100), 2),
            "verdict": self.verdict,
            "notes": list(self.notes),
        }


def _rms(x: np.ndarray) -> float:
    if len(x) == 0:
        return 0.0
    return float(np.sqrt(np.mean(x * x)))


def _note_duration(note: dict[str, Any]) -> float:
    for key in ("duration_sec", "duration", "dur_sec", "dur"):
        if key in note and note[key] is not None:
            return max(0.0, float(note[key]))
    if "start_sec" in note and "end_sec" in note:
        return max(0.0, float(note["end_sec"]) - float(note["start_sec"]))
    if "start" in note and "end" in note:
        return max(0.0, float(note["end"]) - float(note["start"]))
    return 0.0


def _note_label(note: dict[str, Any]) -> str | None:
    for key in ("text", "lyric", "word"):
        val = note.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


def _extract_container_syllables(
    container: dict[str, Any],
    total_dur_sec: float,
) -> list[tuple[float, float, str | None]]:
    """Extract ``(start_sec, end_sec, label)`` syllable spans from a phrase or score dict."""
    raw_list: list[dict[str, Any]] | None = None
    for key in ("syllables", "notes"):
        cand = container.get(key)
        if isinstance(cand, list) and cand:
            raw_list = [n for n in cand if isinstance(n, dict)]
            break
    if not raw_list:
        return []

    spans: list[tuple[float, float, str | None]] = []
    cursor = float(container.get("start_sec", container.get("start", 0.0)) or 0.0)
    for note in raw_list:
        dur = _note_duration(note)
        if "start_sec" in note and "end_sec" in note:
            s_sec, e_sec = float(note["start_sec"]), float(note["end_sec"])
        elif "start" in note and "end" in note:
            s_sec, e_sec = float(note["start"]), float(note["end"])
        elif "start_sec" in note:
            s_sec = float(note["start_sec"])
            e_sec = s_sec + dur
        elif "start" in note:
            s_sec = float(note["start"])
            e_sec = s_sec + dur
        else:
            s_sec = cursor
            e_sec = cursor + dur
        cursor = max(cursor, e_sec)
        s_cl = max(0.0, min(total_dur_sec, s_sec))
        e_cl = max(s_cl, min(total_dur_sec, e_sec))
        if e_cl > s_cl:
            spans.append((s_cl, e_cl, _note_label(note)))
    return spans


def _extract_score_holds(
    score: dict[str, Any] | None,
    total_dur_sec: float,
    min_hold_sec: float,
) -> list[tuple[float, float, str | None]]:
    if not score:
        return []
    holds: list[tuple[float, float, str | None]] = []
    phrases = score.get("phrases")
    if isinstance(phrases, list):
        for phrase in phrases:
            if isinstance(phrase, dict):
                for sp in _extract_container_syllables(phrase, total_dur_sec):
                    if (sp[1] - sp[0]) >= min_hold_sec:
                        holds.append(sp)
    if not holds:
        for sp in _extract_container_syllables(score, total_dur_sec):
            if (sp[1] - sp[0]) >= min_hold_sec:
                holds.append(sp)
    return holds


def _extract_voiced_holds(
    f0: np.ndarray,
    min_hold_sec: float,
) -> list[tuple[float, float, str | None]]:
    """Find contiguous voiced F0 holds lasting at least ``min_hold_sec``."""
    n = len(f0)
    min_frames = max(1, int(round(min_hold_sec * _F0_FS_HZ)))
    voiced = np.isfinite(f0) & (f0 > 0.0)
    holds: list[tuple[float, float, str | None]] = []

    idx = 0
    while idx < n:
        if not voiced[idx]:
            idx += 1
            continue
        start = idx
        while idx < n and voiced[idx]:
            idx += 1
        end = idx
        if (end - start) >= min_frames:
            holds.append((start / _F0_FS_HZ, end / _F0_FS_HZ, None))
    return holds


def _estimate_rate_hz(vib: np.ndarray) -> float | None:
    """Estimate dominant vibrato modulation rate in ``[4.2, 7.2] Hz`` via windowed FFT."""
    n = len(vib)
    if n < 16:
        return None
    win = np.hanning(n)
    x = (vib - float(np.mean(vib))) * win
    n_fft = max(1024, 1 << (n - 1).bit_length())
    spec = np.abs(np.fft.rfft(x, n=n_fft))
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / _F0_FS_HZ)
    mask = (freqs >= _VIB_BAND_HZ[0]) & (freqs <= _VIB_BAND_HZ[1])
    if not np.any(mask):
        return None
    indices = np.where(mask)[0]
    peak_local = int(np.argmax(spec[indices]))
    peak_idx = int(indices[peak_local])
    peak_val = float(spec[peak_idx])
    if peak_val <= 1e-9:
        return None

    # Parabolic interpolation around peak bin for sub-bin frequency accuracy.
    if 0 < peak_idx < len(spec) - 1:
        y0, y1, y2 = float(spec[peak_idx - 1]), peak_val, float(spec[peak_idx + 1])
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-12:
            shift = 0.5 * (y0 - y2) / denom
            shift = float(np.clip(shift, -0.5, 0.5))
            return float(np.clip(freqs[peak_idx] + shift * (_F0_FS_HZ / n_fft), _VIB_BAND_HZ[0], _VIB_BAND_HZ[1]))
    return float(freqs[peak_idx])


def _analyze_hold(
    f0_slice: np.ndarray,
    start_sec: float,
    end_sec: float,
    label: str | None,
    sos_bp: np.ndarray,
    min_hold_sec: float,
    target_rate_hz: tuple[float, float],
    target_extent_cents: tuple[float, float],
) -> VibratoNoteMetric | None:
    """Analyze a single sustained hold slice of 10 ms F0 frames."""
    n = len(f0_slice)
    min_voiced = max(16, int(round(min_hold_sec * _F0_FS_HZ * 0.5)))
    voiced_mask = np.isfinite(f0_slice) & (f0_slice > 0.0)
    if int(np.sum(voiced_mask)) < min_voiced:
        return None

    median_f0_hz = float(np.median(f0_slice[voiced_mask]))
    if median_f0_hz <= 0.0 or not math.isfinite(median_f0_hz):
        return None

    # Interpolate unvoiced gaps linearly, then clamp >220c tracker flips.
    xs = np.arange(n, dtype=np.float64)
    v_idx = np.where(voiced_mask)[0]
    f0_interp = np.interp(xs, v_idx.astype(np.float64), f0_slice[v_idx])
    cents = 1200.0 * np.log2(np.maximum(f0_interp, 1e-6) / median_f0_hz)
    cents_clamped = np.clip(cents, -_TRACKER_FLIP_CLAMP_CENTS, _TRACKER_FLIP_CLAMP_CENTS)

    if len(cents_clamped) <= 24:
        return None
    vib = sosfiltfilt(sos_bp, cents_clamped)

    # Measure extent (peak amplitude equivalent = sqrt(2) * RMS) over bloom window [40..85%].
    i_05 = int(round(0.05 * n))
    i_30 = max(i_05 + 1, int(round(0.30 * n)))
    i_40 = int(round(0.40 * n))
    i_85 = max(i_40 + 1, min(n, int(round(0.85 * n))))

    rms_early = _rms(vib[i_05:i_30])
    rms_late = _rms(vib[i_40:i_85])
    extent_cents = math.sqrt(2.0) * rms_late

    if rms_early < 1e-3 and rms_late < 1e-3:
        delayed_onset_ratio: float | None = None
    else:
        delayed_onset_ratio = float(min(10.0, rms_late / max(rms_early, 1e-3)))

    is_dead_flat = extent_cents < _DEAD_FLAT_CENTS
    rate_hz = None if extent_cents < 4.0 else _estimate_rate_hz(vib[i_40:i_85] if (i_85 - i_40) >= 24 else vib)

    rate_out_of_bounds = (
        rate_hz is not None and not is_dead_flat and (rate_hz < _WOBBLE_RATE_HZ[0] or rate_hz > _WOBBLE_RATE_HZ[1])
    )
    is_excessive_wobble = (extent_cents > _WOBBLE_EXTENT_CENTS) or rate_out_of_bounds

    if is_dead_flat:
        classification = "STRAIGHT_FLAT"
    elif is_excessive_wobble:
        classification = "TOO_WIDE_WOBBLE"
    elif (
        rate_hz is not None
        and target_rate_hz[0] <= rate_hz <= target_rate_hz[1]
        and target_extent_cents[0] <= extent_cents <= target_extent_cents[1]
    ):
        classification = "CONTROLLED_BLOOM"
    else:
        classification = "IRREGULAR"

    return VibratoNoteMetric(
        start_sec=start_sec,
        end_sec=end_sec,
        duration_sec=end_sec - start_sec,
        median_f0_hz=median_f0_hz,
        rate_hz=rate_hz,
        extent_cents=extent_cents,
        delayed_onset_ratio=delayed_onset_ratio,
        classification=classification,
        is_excessive_wobble=is_excessive_wobble,
        is_dead_flat=is_dead_flat,
        label=label,
    )


def _score_vibrato(
    median_rate_hz: float | None,
    median_extent_cents: float,
    delayed_onset_ratio: float | None,
    excessive_wobble_count: int,
    dead_flat_count: int,
    hold_count: int,
    target_rate_hz: tuple[float, float],
) -> float:
    """Compute a continuous 0–100 vibrato mastery score."""
    if hold_count <= 0:
        return 0.0

    # 1. Rate component (35 pts): full credit inside target_rate_hz (default 4.8–6.2 Hz).
    r_lo, r_hi = target_rate_hz
    if median_rate_hz is None:
        rate_pts = 0.0
    elif r_lo <= median_rate_hz <= r_hi:
        rate_pts = 35.0
    else:
        dist = (r_lo - median_rate_hz) if median_rate_hz < r_lo else (median_rate_hz - r_hi)
        rate_pts = max(0.0, 35.0 * (1.0 - dist / 2.0))

    # 2. Extent component (40 pts): full credit inside 18–35c.
    ext_lo, ext_hi = 18.0, 35.0
    if ext_lo <= median_extent_cents <= ext_hi:
        ext_pts = 40.0
    elif median_extent_cents < ext_lo:
        if median_extent_cents <= _DEAD_FLAT_CENTS:
            ext_pts = 0.0
        else:
            ext_pts = 40.0 * ((median_extent_cents - _DEAD_FLAT_CENTS) / (ext_lo - _DEAD_FLAT_CENTS))
    else:
        # Smooth taper above 35c, zero at 68c+.
        ext_pts = max(0.0, 40.0 * (1.0 - (median_extent_cents - ext_hi) / 33.0))

    # 3. Delayed onset bloom component (25 pts): full credit at >= 1.15.
    if delayed_onset_ratio is None:
        onset_pts = 0.0
    elif delayed_onset_ratio >= 1.15:
        onset_pts = 25.0
    else:
        onset_pts = max(0.0, 25.0 * (delayed_onset_ratio / 1.15))

    raw = rate_pts + ext_pts + onset_pts
    # Penalties for dead-flat and excessive wobble holds.
    flat_frac = dead_flat_count / float(hold_count)
    wobble_frac = excessive_wobble_count / float(hold_count)
    penalized = raw - 35.0 * flat_frac - 30.0 * wobble_frac
    return float(np.clip(penalized, 0.0, 100.0))


def audit_vocal_vibrato(
    audio: np.ndarray,
    sr: int = 44100,
    score: dict[str, Any] | None = None,
    f0_10ms: np.ndarray | None = None,
    *,
    min_hold_sec: float = 0.70,
    target_rate_hz: tuple[float, float] = (4.8, 6.2),
    target_extent_cents: tuple[float, float] = (16.0, 38.0),
    features: AudioFeatureBundle | None = None,
) -> VibratoReport:
    """Audit vocal vibrato rate, extent, delayed bloom, and wobble/flat defects on sustained holds."""
    if f0_10ms is not None:
        f0 = np.asarray(f0_10ms, dtype=np.float64).reshape(-1)
    else:
        y = np.asarray(audio, dtype=np.float64).reshape(-1)
        y = np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0)
        if len(y) == 0 or sr <= 0:
            return VibratoReport(
                holds=[],
                hold_count=0,
                median_rate_hz=None,
                median_extent_cents=0.0,
                p90_extent_cents=0.0,
                delayed_onset_ratio=None,
                excessive_wobble_count=0,
                dead_flat_count=0,
                vibrato_score_0_100=0.0,
                verdict="STRAIGHT_FLAT",
                notes=["Empty audio buffer."],
            )
        if features is not None:
            f0 = features.get_f0_10ms(use_fcpe=False, archival_bandlimit=False)
        else:
            f0 = extract_f0_yin_10ms(y, sr)

    if len(f0) == 0:
        return VibratoReport(
            holds=[],
            hold_count=0,
            median_rate_hz=None,
            median_extent_cents=0.0,
            p90_extent_cents=0.0,
            delayed_onset_ratio=None,
            excessive_wobble_count=0,
            dead_flat_count=0,
            vibrato_score_0_100=0.0,
            verdict="STRAIGHT_FLAT",
            notes=["No pitch frames available."],
        )

    total_dur_sec = len(f0) / _F0_FS_HZ
    candidate_holds = _extract_score_holds(score, total_dur_sec, min_hold_sec)
    if not candidate_holds:
        candidate_holds = _extract_voiced_holds(f0, min_hold_sec)

    sos_bp = butter(3, [_VIB_BAND_HZ[0], _VIB_BAND_HZ[1]], btype="bandpass", fs=_F0_FS_HZ, output="sos")

    holds: list[VibratoNoteMetric] = []
    for s_sec, e_sec, label in candidate_holds:
        i0 = max(0, min(len(f0), int(round(s_sec * _F0_FS_HZ))))
        i1 = max(i0, min(len(f0), int(round(e_sec * _F0_FS_HZ))))
        metric = _analyze_hold(
            f0[i0:i1],
            start_sec=s_sec,
            end_sec=e_sec,
            label=label,
            sos_bp=sos_bp,
            min_hold_sec=min_hold_sec,
            target_rate_hz=target_rate_hz,
            target_extent_cents=target_extent_cents,
        )
        if metric is not None:
            holds.append(metric)

    notes: list[str] = []
    hold_count = len(holds)
    if hold_count == 0:
        notes.append(f"No sustained voiced holds >= {min_hold_sec:.2f} s detected.")
        return VibratoReport(
            holds=[],
            hold_count=0,
            median_rate_hz=None,
            median_extent_cents=0.0,
            p90_extent_cents=0.0,
            delayed_onset_ratio=None,
            excessive_wobble_count=0,
            dead_flat_count=0,
            vibrato_score_0_100=0.0,
            verdict="STRAIGHT_FLAT",
            notes=notes,
        )

    extents = np.array([h.extent_cents for h in holds], dtype=np.float64)
    rates = [h.rate_hz for h in holds if h.rate_hz is not None]
    ratios = [h.delayed_onset_ratio for h in holds if h.delayed_onset_ratio is not None]

    median_rate_hz = float(np.median(rates)) if rates else None
    median_extent_cents = float(np.median(extents))
    p90_extent_cents = float(np.percentile(extents, 90))
    delayed_onset_ratio = float(np.median(ratios)) if ratios else None
    excessive_wobble_count = sum(1 for h in holds if h.is_excessive_wobble)
    dead_flat_count = sum(1 for h in holds if h.is_dead_flat)

    score_0_100 = _score_vibrato(
        median_rate_hz=median_rate_hz,
        median_extent_cents=median_extent_cents,
        delayed_onset_ratio=delayed_onset_ratio,
        excessive_wobble_count=excessive_wobble_count,
        dead_flat_count=dead_flat_count,
        hold_count=hold_count,
        target_rate_hz=target_rate_hz,
    )

    if excessive_wobble_count > 0 and excessive_wobble_count >= max(1, hold_count / 2.0):
        verdict = "TOO_WIDE_WOBBLE"
        notes.append(f"{excessive_wobble_count}/{hold_count} holds exhibit excessive wobble (>48c or rate outside 4.4–7.0 Hz).")
    elif dead_flat_count == hold_count or (dead_flat_count >= hold_count / 2.0 and median_extent_cents < _DEAD_FLAT_CENTS):
        verdict = "STRAIGHT_FLAT"
        notes.append(f"{dead_flat_count}/{hold_count} holds are dead flat (<8c vibrato extent).")
    elif (
        median_rate_hz is not None
        and target_rate_hz[0] <= median_rate_hz <= target_rate_hz[1]
        and target_extent_cents[0] <= median_extent_cents <= target_extent_cents[1]
        and excessive_wobble_count == 0
        and dead_flat_count == 0
    ):
        verdict = "CONTROLLED_BLOOM"
        if delayed_onset_ratio is not None and delayed_onset_ratio >= 1.15:
            notes.append(f"Healthy delayed-onset vibrato bloom (ratio {delayed_onset_ratio:.2f}x).")
    else:
        verdict = "IRREGULAR"
        notes.append("Vibrato rate or extent falls outside the controlled bloom window without uniform wobble or flatness.")

    return VibratoReport(
        holds=holds,
        hold_count=hold_count,
        median_rate_hz=median_rate_hz,
        median_extent_cents=median_extent_cents,
        p90_extent_cents=p90_extent_cents,
        delayed_onset_ratio=delayed_onset_ratio,
        excessive_wobble_count=excessive_wobble_count,
        dead_flat_count=dead_flat_count,
        vibrato_score_0_100=score_0_100,
        verdict=verdict,
        notes=notes,
    )
