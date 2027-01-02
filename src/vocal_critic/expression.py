"""White-box vocal expressiveness shaping, melodic ornament insertion, and auditing.

Implements pure NumPy/SciPy DSP and symbolic score utilities inspired by classical
Bel Canto phrasing (*messa di voce*) and canonical whole-word slur placement:

- ``add_expressive_melodic_ornaments``: Adds at most one duration-preserving
  canonical GTSinger whole-word slur continuation (``note_type=3``) per phrase on
  an interior strong content syllable, never mutating the input list and strictly
  forbidding unstressed function words.
- ``shape_messa_di_voce_phrase``: Applies sustained-vowel *messa di voce* dynamic
  bell arches, a gentle 220–3800 Hz spike guard, a 4-phrase emotional macro arch,
  chest/anti-glare peaking EQ, optional zero-DC bandpass-filtered 2nd-order
  even-harmonic warmth (default off to prevent IMD), and smooth onset/release tapers.
- ``audit_vocal_expressiveness`` / ``ExpressivenessReport``: Evaluates dynamic
  phrase range, Phrase-3 climax lift, sustained-vowel bloom, upper-mid glare-to-warmth
  ratio, and frame-synchronous CPPS periodicity.
- ``synthesize_natural_breath_intake``: Generates strictly unvoiced, zero-F0
  physiological oral/nasal inhalation noise shaped with vocal-tract formant
  resonators and an asymmetric inhalation envelope.
- ``place_pre_phrase_breaths``: Places varied unvoiced pre-phrase breaths in
  available silence gaps before phrase onsets without mutating the input array
  or overlapping sung syllables.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Iterable

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, iirpeak, sosfilt, sosfiltfilt, tf2sos

from .glitch_forensics import _compute_cpps_10ms
from .physics import AudioFeatureBundle, compute_welch_psd

WEAK_FUNCTION_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "the",
        "that",
        "was",
        "but",
        "and",
        "did",
        "hath",
        "how",
        "i",
        "am",
        "my",
        "like",
        "of",
        "in",
        "to",
        "is",
        "it",
        "for",
        "on",
        "at",
    }
)

DIPHTHONG_HAZARD_WORDS: frozenset[str] = frozenset(
    {
        "now",
        "how",
        "our",
        "hour",
    }
)


def _clean_word(note: dict[str, Any]) -> str:
    raw = note.get("text")
    if raw is None:
        raw = note.get("lyric")
    if raw is None:
        raw = note.get("word")
    if raw is None:
        return ""
    return str(raw).strip().lower().strip(".,!?;:'\"-()[]")


def _get_note_duration(note: dict[str, Any]) -> float:
    for key in ("duration_sec", "duration", "dur_sec", "dur"):
        if key in note and note[key] is not None:
            return float(note[key])
    if "start_sec" in note and "end_sec" in note:
        return max(0.0, float(note["end_sec"]) - float(note["start_sec"]))
    if "start" in note and "end" in note:
        return max(0.0, float(note["end"]) - float(note["start"]))
    return 0.0


def _get_note_span(note: dict[str, Any]) -> tuple[float, float] | None:
    if "start_sec" in note and "end_sec" in note:
        return float(note["start_sec"]), float(note["end_sec"])
    if "start" in note and "end" in note:
        return float(note["start"]), float(note["end"])
    if "start_sec" in note:
        start = float(note["start_sec"])
        return start, start + _get_note_duration(note)
    if "start" in note:
        start = float(note["start"])
        return start, start + _get_note_duration(note)
    return None


def _choose_scale_locked_pitch(
    cur_pitch: float,
    nxt_pitch: float | None,
    allowed_pcs: set[int],
    phrase_index: int,
) -> int:
    """Choose a slur pitch whose pitch class (mod 12) is guaranteed to be in ``allowed_pcs``."""
    cur_int = int(round(cur_pitch))
    if nxt_pitch is not None:
        nxt_int = int(round(nxt_pitch))
        diff = nxt_int - cur_int
        if diff != 0:
            # 1. Prefer nxt_p if in scale and within 1..4 semitones of cur_pitch.
            if (nxt_int % 12) in allowed_pcs and 1 <= abs(diff) <= 4:
                return nxt_int
            # 2. Else pick the nearest in-scale tone moving toward nxt_p.
            sgn = 1 if diff > 0 else -1
            for d in range(1, 12):
                cand = cur_int + sgn * d
                if (cand % 12) in allowed_pcs:
                    return cand
    # 3. Else pick the nearest in-scale neighbor (when nxt_p is absent or equal to cur_pitch).
    dirs = (1, -1) if phrase_index % 2 == 0 else (-1, 1)
    for d in range(1, 12):
        for sgn in dirs:
            cand = cur_int + sgn * d
            if (cand % 12) in allowed_pcs:
                return cand
    return cur_int


def add_expressive_melodic_ornaments(
    notes: list[dict[str, Any]],
    phrase_index: int = 0,
    *,
    scale_pitch_classes: Iterable[int] | None = None,
    skip_diphthongs: bool = True,
) -> list[dict[str, Any]]:
    """Return a new note list with at most one whole-word slur continuation.

    Only interior strong content syllables (``1 <= idx < len(notes) - 1``,
    ``duration >= 1.05``, ``note_type == 2``) are eligible. Weak function words
    listed in :data:`WEAK_FUNCTION_WORDS` are strictly excluded. When
    ``skip_diphthongs=True``, words in :data:`DIPHTHONG_HAZARD_WORDS` are also
    skipped. Notes immediately followed by an existing slur (``note_type == 3``)
    are skipped. When ``scale_pitch_classes`` is provided, the inserted slur
    pitch is locked to ``{int(pc) % 12 for pc in scale_pitch_classes}``.
    Total duration is preserved to floating-point precision and the input list
    is never mutated.
    """
    copied: list[dict[str, Any]] = [dict(n) for n in notes]
    if len(copied) < 3:
        return copied

    allowed_pcs: set[int] | None = None
    if scale_pitch_classes is not None:
        normalized = {int(pc) % 12 for pc in scale_pitch_classes}
        if normalized:
            allowed_pcs = normalized

    candidates: list[tuple[float, int]] = []
    for idx in range(1, len(copied) - 1):
        note = copied[idx]
        if int(note.get("note_type", 2)) != 2:
            continue
        if int(copied[idx + 1].get("note_type", 2)) == 3:
            continue
        dur = _get_note_duration(note)
        if dur < 1.05:
            continue
        word = _clean_word(note)
        if not word or word in WEAK_FUNCTION_WORDS:
            continue
        if skip_diphthongs and word in DIPHTHONG_HAZARD_WORDS:
            continue
        candidates.append((dur, idx))

    if not candidates:
        return copied

    # Prefer the longest eligible strong syllable; tie-break deterministically by phrase_index.
    max_dur = max(d for d, _ in candidates)
    tied = [idx for d, idx in candidates if abs(d - max_dur) <= 1e-6]
    chosen_idx = tied[phrase_index % len(tied)]

    orig = copied[chosen_idx]
    orig_dur = _get_note_duration(orig)
    dur_key = "duration_sec" if "duration_sec" in orig else "duration"
    main_dur = orig_dur * 0.72
    slur_dur = orig_dur - main_dur

    main_note = dict(orig)
    main_note[dur_key] = main_dur
    if "end_sec" in main_note and "start_sec" in main_note:
        main_note["end_sec"] = float(main_note["start_sec"]) + main_dur
    if "end" in main_note and "start" in main_note:
        main_note["end"] = float(main_note["start"]) + main_dur

    slur_note = dict(orig)
    slur_note["note_type"] = 3
    slur_note[dur_key] = slur_dur
    if "start_sec" in main_note:
        slur_start = float(main_note["start_sec"]) + main_dur
        slur_note["start_sec"] = slur_start
        if "end_sec" in slur_note:
            slur_note["end_sec"] = slur_start + slur_dur
    if "start" in main_note:
        slur_start = float(main_note["start"]) + main_dur
        slur_note["start"] = slur_start
        if "end" in slur_note:
            slur_note["end"] = slur_start + slur_dur

    # Step pitch tastefully toward the following note when possible, else a gentle neighbor tone.
    for pitch_key in ("midi", "pitch", "note_midi"):
        if pitch_key in orig and isinstance(orig[pitch_key], (int, float)):
            cur_pitch = float(orig[pitch_key])
            nxt = copied[chosen_idx + 1].get(pitch_key)
            nxt_pitch = float(nxt) if isinstance(nxt, (int, float)) else None
            if allowed_pcs is not None:
                target_int = _choose_scale_locked_pitch(cur_pitch, nxt_pitch, allowed_pcs, phrase_index)
                slur_note[pitch_key] = target_int if isinstance(orig[pitch_key], int) else float(target_int)
            else:
                if nxt_pitch is not None and nxt_pitch != cur_pitch:
                    step = 1.0 if nxt_pitch > cur_pitch else -1.0
                else:
                    step = 2.0 if phrase_index % 2 == 0 else -1.0
                slur_note[pitch_key] = (
                    int(round(cur_pitch + step)) if isinstance(orig[pitch_key], int) else cur_pitch + step
                )
            break

    result = copied[:chosen_idx] + [main_note, slur_note] + copied[chosen_idx + 1 :]
    return result


def _peaking_eq_sos(fc_hz: float, gain_db: float, q: float, sr: int) -> np.ndarray | None:
    """Design a single second-order peaking EQ section (Audio EQ Cookbook)."""
    if sr <= 0 or fc_hz <= 0.0 or fc_hz >= 0.45 * sr or abs(gain_db) < 1e-6:
        return None
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * fc_hz / float(sr)
    alpha = math.sin(w0) / (2.0 * max(1e-3, q))
    cos_w0 = math.cos(w0)

    b0 = 1.0 + alpha * a
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * a
    a0 = 1.0 + alpha / a
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / a
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def _extract_syllable_spans(phrase_spec: dict[str, Any], total_dur_sec: float) -> list[tuple[float, float]]:
    """Extract (start_sec, end_sec) spans from a phrase specification dict."""
    items = (
        phrase_spec.get("syllables")
        or phrase_spec.get("notes")
        or phrase_spec.get("items")
        or []
    )
    spans: list[tuple[float, float]] = []
    cursor = 0.0
    for item in items:
        is_rest = isinstance(item, dict) and (
            ("pitch" in item and int(item.get("pitch") or 0) <= 0)
            or str(item.get("word") or item.get("text") or item.get("syl_text") or "").strip() == "<SP>"
        )
        span = _get_note_span(item)
        if span is not None:
            s, e = span
            cursor = max(cursor, e)
        else:
            d = _get_note_duration(item)
            s, e = cursor, cursor + d
            cursor = e
        if is_rest:
            continue
        if e > s:
            spans.append((max(0.0, s), min(total_dur_sec, e)))
    return spans


def _extract_phrase_spans(
    score: dict[str, Any] | None,
    total_dur_sec: float,
) -> list[tuple[float, float]]:
    """Extract (start_sec, end_sec) phrase spans from a score dict."""
    phrase_spans: list[tuple[float, float]] = []
    if score and isinstance(score.get("phrases"), list):
        for p in score["phrases"]:
            if not isinstance(p, dict):
                continue
            span = _get_note_span(p)
            if span is not None:
                s, e = span
            else:
                syls = _extract_syllable_spans(p, total_dur_sec)
                if syls:
                    s, e = syls[0][0], syls[-1][1]
                else:
                    continue
            if e > s:
                phrase_spans.append((max(0.0, s), min(total_dur_sec, e)))
    return phrase_spans


def shape_messa_di_voce_phrase(
    audio: np.ndarray,
    phrase_spec: dict[str, Any],
    *,
    phrase_index: int = 0,
    verse_index: int = 0,
    sr: int = 44100,
    macro_arch_db: tuple[float, float, float, float] = (-1.0, 0.3, 2.2, -0.4),
    verse_lift_db: float = 0.75,
    second_harmonic_mix: float = 0.0,
) -> np.ndarray:
    """Shape a dry vocal phrase with *messa di voce* dynamics, warmth EQ, and tapers.

    ``second_harmonic_mix`` defaults to ``0.0`` (zero-IMD clean vocal default) because
    quadratic ``y * y`` waveshaping generates intermodulation distortion (IMD)
    sum/difference products across every pair of vocal formants, creating upper-mid
    harmonic buzz on real multi-formant singing. Values ``> 0.0`` remain supported as
    an opt-in subtle even-harmonic warmth effect.

    Returns a finite ``float32`` array matching ``len(audio)`` clipped to ``[-0.95, 0.95]``.
    """
    y = np.asarray(audio, dtype=np.float64).reshape(-1)
    n_samples = len(y)
    if n_samples == 0 or sr <= 0:
        return np.zeros(n_samples, dtype=np.float32)

    y = np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0).copy()
    total_dur_sec = n_samples / float(sr)

    # 1. Sustained-vowel messa di voce dynamic bell arch (duration_sec >= 0.75)
    env_db = np.zeros(n_samples, dtype=np.float64)
    spans = _extract_syllable_spans(phrase_spec or {}, total_dur_sec)
    if not spans and total_dur_sec >= 0.75:
        spans = [(0.0, total_dur_sec)]

    for s_sec, e_sec in spans:
        dur = e_sec - s_sec
        if dur < 0.75:
            continue
        i0 = max(0, min(n_samples, int(round(s_sec * sr))))
        i1 = max(i0, min(n_samples, int(round(e_sec * sr))))
        seg_len = i1 - i0
        if seg_len < 4:
            continue
        u = np.linspace(0.0, 1.0, seg_len, endpoint=True)
        seg_db = np.empty(seg_len, dtype=np.float64)
        rise = u <= 0.55
        p_rise = u[rise] / 0.55
        seg_db[rise] = -1.1 + 2.2 * 0.5 * (1.0 - np.cos(math.pi * p_rise))
        fall = ~rise
        p_fall = (u[fall] - 0.55) / 0.45
        seg_db[fall] = 1.1 - 2.6 * 0.5 * (1.0 - np.cos(math.pi * p_fall))
        env_db[i0:i1] = seg_db

    # Lightly smooth syllable arch transitions (~15 ms) to avoid step discontinuities.
    smooth_win = max(1, int(round(0.015 * sr)))
    if smooth_win > 1 and n_samples >= smooth_win:
        env_db = uniform_filter1d(env_db, size=smooth_win, mode="nearest")
    y *= 10.0 ** (env_db / 20.0)

    # 2. Gentle spike safety guard (1.5:1 soft reduction above p70 + 2.8 dB on 220–3800 Hz RMS)
    hi_guard = min(3800.0, 0.45 * sr)
    lo_guard = min(220.0, 0.5 * hi_guard)
    if n_samples >= 32 and hi_guard > lo_guard + 10.0:
        sos_guard = butter(2, [lo_guard, hi_guard], btype="bandpass", fs=sr, output="sos")
        y_band = sosfiltfilt(sos_guard, y)
        rms_win = max(8, int(round(0.030 * sr)))
        rms = np.sqrt(uniform_filter1d(y_band * y_band, size=rms_win, mode="nearest") + 1e-12)
        rms_db = 20.0 * np.log10(rms + 1e-12)
        active = rms_db > -55.0
        if np.any(active):
            p70 = float(np.percentile(rms_db[active], 70))
            thr_db = p70 + 2.8
            over_db = np.maximum(0.0, rms_db - thr_db)
            gr_db = -over_db * (1.0 - 1.0 / 1.5)
            gr_win = max(1, int(round(0.025 * sr)))
            if gr_win > 1 and n_samples >= gr_win:
                gr_db = uniform_filter1d(gr_db, size=gr_win, mode="nearest")
            y *= 10.0 ** (gr_db / 20.0)

    # 3. 4-phrase emotional macro arch + verse lift
    macro_db = float(macro_arch_db[phrase_index % 4]) + (
        float(verse_lift_db) if verse_index >= 1 else 0.0
    )
    y *= 10.0 ** (macro_db / 20.0)

    # 4. Warm chest resonance EQ (310 Hz) + silk upper-mid anti-glare (3250 Hz, Q=1.3)
    if n_samples >= 32:
        chest_gain = 1.6 if (phrase_index % 4 == 2) else 0.9
        sos_chest = _peaking_eq_sos(310.0, chest_gain, 1.0, sr)
        if sos_chest is not None:
            y = sosfiltfilt(sos_chest, y)
        sos_glare = _peaking_eq_sos(3250.0, -1.2, 1.3, sr)
        if sos_glare is not None:
            y = sosfiltfilt(sos_glare, y)

    # 5. Optional bandpass-filtered (160–1800 Hz) 2nd-order even-harmonic warmth (zero DC).
    #    Default is 0.0 because quadratic y * y waveshaping produces IMD sum/difference
    #    products across every pair of vocal formants (upper-mid harmonic buzz).
    hi_harm = min(1800.0, 0.45 * sr)
    lo_harm = min(160.0, 0.5 * hi_harm)
    if second_harmonic_mix > 0.0 and n_samples >= 32 and hi_harm > lo_harm + 10.0:
        sq = y * y
        sq = sq - float(np.mean(sq))
        sos_harm = butter(2, [lo_harm, hi_harm], btype="bandpass", fs=sr, output="sos")
        harm = sosfiltfilt(sos_harm, sq)
        harm = harm - float(np.mean(harm))
        y = y + float(second_harmonic_mix) * harm

    # 6. Smooth 16 ms half-cosine onset & 280 ms organic release taper
    n_on = min(n_samples, max(1, int(round(0.016 * sr))))
    if n_on > 1:
        y[:n_on] *= 0.5 * (1.0 - np.cos(math.pi * np.arange(n_on, dtype=np.float64) / float(n_on)))
    n_rel = min(n_samples, max(1, int(round(0.280 * sr))))
    if n_rel > 1:
        y[-n_rel:] *= 0.5 * (1.0 + np.cos(math.pi * np.arange(n_rel, dtype=np.float64) / float(n_rel)))

    y = np.nan_to_num(y, nan=0.0, posinf=0.95, neginf=-0.95)
    return np.clip(y, -0.95, 0.95).astype(np.float32)


_MAX_SMOOTH_ADJACENT_STEP_DB = 5.5


@dataclass
class ExpressivenessReport:
    """Acoustic summary of vocal phrasing expressiveness and timbral balance."""

    phrase_rms_db: list[float]
    phrase_rms_range_db: float
    climax_lift_db: float | None
    mean_swell_db: float | None
    glare_to_warmth_db: float
    cpps_median_db: float | None
    verdict: str  # "EXPRESSIVE" | "MODERATE" | "FLAT_OR_METALLIC"
    notes: list[str] = field(default_factory=list)
    max_adjacent_rms_step_db: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "phrase_rms_db": [round(float(v), 3) for v in self.phrase_rms_db],
            "phrase_rms_range_db": round(float(self.phrase_rms_range_db), 3),
            "climax_lift_db": None if self.climax_lift_db is None else round(float(self.climax_lift_db), 3),
            "mean_swell_db": None if self.mean_swell_db is None else round(float(self.mean_swell_db), 3),
            "glare_to_warmth_db": round(float(self.glare_to_warmth_db), 3),
            "cpps_median_db": None if self.cpps_median_db is None else round(float(self.cpps_median_db), 3),
            "verdict": self.verdict,
            "notes": list(self.notes),
            "max_adjacent_rms_step_db": round(float(self.max_adjacent_rms_step_db), 3),
        }


def _rms_db(seg: np.ndarray) -> float:
    if len(seg) == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(seg * seg) + 1e-18))
    return 20.0 * math.log10(max(rms, 1e-9))


def audit_vocal_expressiveness(
    audio: np.ndarray,
    sr: int = 44100,
    score: dict[str, Any] | None = None,
    *,
    features: AudioFeatureBundle | None = None,
) -> ExpressivenessReport:
    """Audit vocal dynamic shaping, sustained-vowel bloom, glare ratio, and CPPS."""
    y = np.asarray(audio, dtype=np.float64).reshape(-1)
    y = np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0)
    n_samples = len(y)
    if n_samples == 0 or sr <= 0:
        return ExpressivenessReport(
            phrase_rms_db=[],
            phrase_rms_range_db=0.0,
            climax_lift_db=None,
            mean_swell_db=None,
            glare_to_warmth_db=0.0,
            cpps_median_db=None,
            verdict="FLAT_OR_METALLIC",
            notes=["Empty audio buffer."],
        )

    total_dur_sec = n_samples / float(sr)

    # 1. Phrase RMS profile
    phrase_spans = _extract_phrase_spans(score, total_dur_sec)

    phrase_rms_db: list[float] = []
    if phrase_spans:
        for s_sec, e_sec in phrase_spans:
            i0 = max(0, min(n_samples, int(round(s_sec * sr))))
            i1 = max(i0, min(n_samples, int(round(e_sec * sr))))
            phrase_rms_db.append(_rms_db(y[i0:i1]))
    elif n_samples >= 4:
        chunk_len = n_samples // 4
        for k in range(4):
            seg = y[k * chunk_len : (k + 1) * chunk_len if k < 3 else n_samples]
            phrase_rms_db.append(_rms_db(seg))
    else:
        phrase_rms_db.append(_rms_db(y))

    phrase_rms_range_db = (
        float(max(phrase_rms_db) - min(phrase_rms_db)) if len(phrase_rms_db) >= 2 else 0.0
    )
    climax_lift_db = (
        float(phrase_rms_db[2] - phrase_rms_db[0]) if len(phrase_rms_db) >= 3 else None
    )
    max_adjacent_rms_step_db = max(
        (
            abs(phrase_rms_db[i] - phrase_rms_db[i - 1])
            for i in range(1, len(phrase_rms_db))
            if phrase_rms_db[i] > -80.0 and phrase_rms_db[i - 1] > -80.0
        ),
        default=0.0,
    )

    # 2. Mean sustained-vowel swell (mid-vowel bloom vs onset/tail across long holds >= 0.75 s)
    hold_spans: list[tuple[float, float]] = []
    if score:
        if isinstance(score.get("phrases"), list):
            for p in score["phrases"]:
                if isinstance(p, dict):
                    hold_spans.extend(
                        [sp for sp in _extract_syllable_spans(p, total_dur_sec) if (sp[1] - sp[0]) >= 0.75]
                    )
        hold_spans.extend(
            [sp for sp in _extract_syllable_spans(score, total_dur_sec) if (sp[1] - sp[0]) >= 0.75]
        )
    if not hold_spans and total_dur_sec >= 0.75:
        hold_spans = [(0.0, total_dur_sec)]

    swells: list[float] = []
    for s_sec, e_sec in hold_spans:
        i0 = max(0, min(n_samples, int(round(s_sec * sr))))
        i1 = max(i0, min(n_samples, int(round(e_sec * sr))))
        seg = y[i0:i1]
        m = len(seg)
        if m < 20:
            continue
        onset_db = _rms_db(seg[int(0.05 * m) : int(0.25 * m)])
        mid_db = _rms_db(seg[int(0.40 * m) : int(0.70 * m)])
        tail_db = _rms_db(seg[int(0.75 * m) : int(0.95 * m)])
        swells.append(mid_db - 0.5 * (onset_db + tail_db))
    mean_swell_db = float(np.mean(swells)) if swells else None

    # 3. Upper-mid glare (2.5–5.5 kHz) vs warmth (200–800 Hz) power ratio in dB
    freqs, spec_pow = features.get_psd() if features is not None else compute_welch_psd(y, sr)
    warmth_mask = (freqs >= 200.0) & (freqs <= 800.0)
    glare_mask = (freqs >= 2500.0) & (freqs <= 5500.0)
    p_warmth = float(np.sum(spec_pow[warmth_mask])) if np.any(warmth_mask) else 0.0
    p_glare = float(np.sum(spec_pow[glare_mask])) if np.any(glare_mask) else 0.0
    glare_to_warmth_db = 10.0 * math.log10((p_glare + 1e-18) / (p_warmth + 1e-18))

    # 4. Frame-synchronous CPPS median (reuses shared feature bundle or glitch_forensics helper)
    cpps = features.get_cpps_10ms() if features is not None else _compute_cpps_10ms(y, sr)
    finite_cpps = cpps[np.isfinite(cpps)]
    cpps_median_db = float(np.median(finite_cpps)) if len(finite_cpps) > 0 else None

    # 5. Verdict classification
    notes: list[str] = []
    if glare_to_warmth_db > -2.0:
        notes.append(f"High upper-mid glare ({glare_to_warmth_db:.1f} dB vs warmth).")
    if phrase_rms_range_db < 0.8:
        notes.append(f"Narrow phrase dynamic range ({phrase_rms_range_db:.2f} dB).")
    if climax_lift_db is not None and climax_lift_db >= 1.5:
        notes.append(f"Clear Phrase-3 climax lift (+{climax_lift_db:.2f} dB over Phrase 1).")
    if mean_swell_db is not None:
        if mean_swell_db >= 0.8:
            notes.append(f"Sustained-vowel bloom present (+{mean_swell_db:.2f} dB).")
        elif mean_swell_db < 0.4:
            notes.append(f"Flat sustained vowels ({mean_swell_db:.2f} dB swell).")

    is_metallic = glare_to_warmth_db > -2.0
    is_flat = phrase_rms_range_db < 0.8 and (mean_swell_db is None or abs(mean_swell_db) < 0.4)
    if max_adjacent_rms_step_db > _MAX_SMOOTH_ADJACENT_STEP_DB:
        notes.append(
            f"Abrupt adjacent-phrase RMS cliff ({max_adjacent_rms_step_db:.2f} dB > 5.5 dB; PAT-032): "
            "apply level_phrases_rms_before_contour across multi-tier prompts."
        )

    if is_metallic or is_flat:
        verdict = "FLAT_OR_METALLIC"
    elif (
        phrase_rms_range_db >= 2.0
        and (climax_lift_db is None or climax_lift_db >= 1.5)
        and (mean_swell_db is None or mean_swell_db >= 0.8)
        and glare_to_warmth_db <= -6.0
    ):
        verdict = "MODERATE" if max_adjacent_rms_step_db > _MAX_SMOOTH_ADJACENT_STEP_DB else "EXPRESSIVE"
    else:
        verdict = "MODERATE"

    if not notes:
        notes.append(f"Balanced vocal expressiveness ({verdict}).")

    return ExpressivenessReport(
        phrase_rms_db=phrase_rms_db,
        phrase_rms_range_db=phrase_rms_range_db,
        climax_lift_db=climax_lift_db,
        mean_swell_db=mean_swell_db,
        glare_to_warmth_db=glare_to_warmth_db,
        cpps_median_db=cpps_median_db,
        verdict=verdict,
        notes=notes,
        max_adjacent_rms_step_db=max_adjacent_rms_step_db,
    )


def synthesize_natural_breath_intake(
    duration_sec: float = 0.28,
    *,
    sr: int = 44100,
    target_rms_db: float = -44.0,
    breath_intensity: float = 1.0,
    seed: int = 0,
) -> np.ndarray:
    """Synthesize strictly unvoiced, zero-F0 warm physiological breath intake (Law XI).

    Generates deterministic 1/f pink-shaped noise filtered through warm
    chest/oral inhalation formant resonators (~720 Hz Q=1.9, ~1750 Hz Q=2.4)
    organically jittered by ±14% per breath from ``seed``, band-limited by both
    a 4th-order Butterworth high-pass at 290 Hz and a 4th-order Butterworth
    low-pass at 2800 Hz (suppressing >3.2 kHz sibilant hiss), and shaped with
    an asymmetric inhalation envelope whose peak ``t_peak`` is jittered in
    ``[0.48, 0.72]`` with click-free zero edges.
    """
    if sr <= 0 or duration_sec <= 0.0:
        return np.zeros(0, dtype=np.float32)

    n_samples = int(round(float(duration_sec) * float(sr)))
    if n_samples <= 0:
        return np.zeros(0, dtype=np.float32)
    if breath_intensity <= 0.0:
        return np.zeros(n_samples, dtype=np.float32)

    rng = np.random.default_rng(seed)
    white = rng.standard_normal(n_samples)

    # 1/f pink spectral shaping (amplitude ~ 1 / sqrt(f), zero DC)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n_samples, d=1.0 / float(sr))
    shaping = 1.0 / np.sqrt(np.maximum(freqs, 20.0))
    shaping[0] = 0.0
    pink = np.fft.irfft(spec * shaping, n=n_samples)

    # Warm chest/oral inhalation formants jittered organically by ±14% per breath
    f1_hz = 720.0 * float(rng.uniform(0.86, 1.14))
    f2_hz = 1750.0 * float(rng.uniform(0.86, 1.14))
    t_peak = float(rng.uniform(0.48, 0.72))

    nyq_limit = 0.45 * float(sr)
    y = np.zeros(n_samples, dtype=np.float64)
    formant_specs = (
        (f1_hz, 1.9, 0.65),
        (f2_hz, 2.4, 0.35),
    )
    if n_samples >= 32:
        for fc_hz, q, weight in formant_specs:
            if 0.0 < fc_hz < nyq_limit:
                b, a = iirpeak(fc_hz, q, fs=sr)
                sos_peak = tf2sos(b, a)
                y += weight * sosfiltfilt(sos_peak, pink)
        if not np.any(y):
            y = pink.copy()

        # 4th-order Butterworth high-pass at 290 Hz to strictly suppress sub-250 Hz rumble
        hp_hz = min(290.0, nyq_limit)
        if hp_hz > 10.0:
            sos_hp = butter(4, hp_hz, btype="highpass", fs=sr, output="sos")
            y = sosfiltfilt(sos_hp, y)

        # 4th-order Butterworth low-pass at 2800 Hz to eliminate >3.2 kHz sibilant hiss
        lp_hz = min(2800.0, nyq_limit)
        if lp_hz > hp_hz + 10.0:
            sos_lp = butter(4, lp_hz, btype="lowpass", fs=sr, output="sos")
            y = sosfiltfilt(sos_lp, y)
    else:
        y = pink.copy()

    # Asymmetric inhalation envelope with seed-jittered t_peak in [0.48, 0.72]
    if n_samples == 1:
        env = np.zeros(1, dtype=np.float64)
    else:
        u = np.linspace(0.0, 1.0, n_samples, endpoint=True)
        env = np.empty(n_samples, dtype=np.float64)
        rise = u <= t_peak
        p_rise = u[rise] / t_peak
        env[rise] = 0.5 * (1.0 - np.cos(math.pi * p_rise))
        fall = ~rise
        p_fall = (u[fall] - t_peak) / (1.0 - t_peak)
        env[fall] = (0.5 * (1.0 + np.cos(math.pi * p_fall))) ** 1.3

        # Short half-cosine edge fades so boundaries are exact 0.0 with zero clicks
        fade_len = min(n_samples // 4, max(2, int(round(0.012 * float(sr)))))
        if fade_len > 1:
            fade_in = 0.5 * (1.0 - np.cos(math.pi * np.linspace(0.0, 1.0, fade_len)))
            fade_out = fade_in[::-1]
            env[:fade_len] *= fade_in
            env[-fade_len:] *= fade_out
        env[0] = 0.0
        env[-1] = 0.0

    y *= env

    # Scale to target RMS dBFS and linear breath_intensity
    rms = float(np.sqrt(np.mean(y * y) + 1e-18))
    if rms > 1e-12:
        target_rms = 10.0 ** (float(target_rms_db) / 20.0)
        y *= (target_rms / rms) * float(breath_intensity)

    y = np.nan_to_num(y, nan=0.0, posinf=0.95, neginf=-0.95)
    return np.clip(y, -0.95, 0.95).astype(np.float32)


PAT035_SAFE_SYNTHETIC_CEILING_DB = -48.0


def place_pre_phrase_breaths(
    audio: np.ndarray,
    score: dict[str, Any],
    *,
    sr: int = 44100,
    target_rms_db: float = -44.0,
    min_gap_sec: float = 0.45,
    lead_offset_sec: float | None = None,
    skip_first_phrase: bool = False,
    relative_to_phrase_db: float | None = -24.0,
    seed: int = 2026,
    max_breath_rms_db: float = -38.0,
) -> np.ndarray:
    """Place varied warm unvoiced inhalation breaths in wide silence gaps before phrases.

    Returns a new finite ``float32`` array clipped to ``[-0.95, 0.95]`` without
    mutating ``audio`` or overlapping sung phrase spans. Per-breath duration
    varies in ``[0.18, 0.34] s``, lead offset varies in ``[0.075, 0.130] s``
    when ``lead_offset_sec`` is ``None``, and RMS jitters ``±2.5 dB`` around the
    base target (anchored via ``relative_to_phrase_db`` clamped to
    ``[-52.0, -38.0] dBFS`` when audible phrase audio is present), with a
    ``+1.5 dB`` climax lift on ``idx % 4 == 2`` and either skipping
    ``idx == 0`` (``skip_first_phrase=True``) or attenuating it by ``-4.0 dB``.
    """
    src = np.asarray(audio, dtype=np.float64).reshape(-1)
    n_samples = len(src)
    if n_samples == 0 or sr <= 0:
        return np.zeros(n_samples, dtype=np.float32)

    out = np.nan_to_num(src, nan=0.0, posinf=0.0, neginf=0.0).copy()
    total_dur_sec = n_samples / float(sr)
    phrase_spans = _extract_phrase_spans(score, total_dur_sec)

    for idx, (phrase_start, phrase_end) in enumerate(phrase_spans):
        if idx == 0 and skip_first_phrase:
            continue
        prev_end = 0.0 if idx == 0 else phrase_spans[idx - 1][1]
        gap_sec = phrase_start - prev_end
        if gap_sec < min_gap_sec:
            continue

        breath_seed = seed + idx * 1009 + 17
        rng = np.random.default_rng(breath_seed)
        eff_lead_offset = (
            float(rng.uniform(0.075, 0.130))
            if lead_offset_sec is None
            else float(lead_offset_sec)
        )

        max_dur = gap_sec - eff_lead_offset - 0.02
        if max_dur <= 0.0:
            continue

        breath_dur = min(float(rng.uniform(0.18, 0.34)), max_dur)

        # Anchor breath RMS relative to the upcoming phrase when audible audio is present
        base_rms_db = float(target_rms_db)
        if relative_to_phrase_db is not None:
            p0 = max(0, min(n_samples, int(round(phrase_start * float(sr)))))
            p1 = max(p0, min(n_samples, int(round(phrase_end * float(sr)))))
            if p1 > p0:
                phrase_db = _rms_db(src[p0:p1])
                if phrase_db > -80.0:
                    base_rms_db = float(np.clip(phrase_db + float(relative_to_phrase_db), -52.0, -38.0))

        rms_jitter_db = float(rng.uniform(-2.5, 2.5))
        climax_lift_db = 1.5 if (idx % 4 == 2) else 0.0
        opening_atten_db = -4.0 if idx == 0 else 0.0
        breath_rms_db = base_rms_db + rms_jitter_db + climax_lift_db + opening_atten_db
        if relative_to_phrase_db is not None:
            breath_rms_db = float(np.clip(breath_rms_db, -52.0, -38.0))
        breath_rms_db = min(breath_rms_db, float(max_breath_rms_db))

        breath = synthesize_natural_breath_intake(
            duration_sec=breath_dur,
            sr=sr,
            target_rms_db=breath_rms_db,
            breath_intensity=1.0,
            seed=breath_seed,
        )
        if len(breath) == 0:
            continue

        end_idx = int(round((phrase_start - eff_lead_offset) * float(sr)))
        end_idx = max(0, min(n_samples, end_idx))
        start_idx = end_idx - len(breath)
        if start_idx < 0:
            breath = breath[-start_idx:]
            start_idx = 0
        if end_idx > start_idx:
            out[start_idx:end_idx] += breath[: end_idx - start_idx].astype(np.float64)

    out = np.nan_to_num(out, nan=0.0, posinf=0.95, neginf=-0.95)
    return np.clip(out, -0.95, 0.95).astype(np.float32)


def classify_vocal_break_event(
    *,
    duration_ms: float,
    f0_jump_semitones: float,
    cpps_dip_db: float,
    recovery_ms: float,
    on_climax_syllable: bool,
) -> dict[str, Any]:
    """Classify a vocal register-break / catch event under PAT-026 (Wave 22 Deep Research).

    Distinguishes bounded, moving ``M1 -> M2`` vulnerability breaks (``EXPRESSIVE_CRACK``
    and ``SUBTLE_CATCH``) from unaccented, prolonged, or unstable ``CODEC_GLITCH`` artifacts.
    """
    dur = float(duration_ms)
    jump_abs = abs(float(f0_jump_semitones))
    dip = float(cpps_dip_db)
    rec = float(recovery_ms)
    climax = bool(on_climax_syllable)

    if (
        climax
        and 60.0 <= dur <= 180.0
        and jump_abs <= 12.0
        and 4.0 <= dip <= 10.0
        and rec <= 200.0
    ):
        return {
            "classification": "EXPRESSIVE_CRACK",
            "is_expressive": True,
            "reasons": ["bounded_m1_m2_climax_break"],
        }

    if (
        climax
        and 40.0 <= dur <= 140.0
        and jump_abs <= 4.0
        and 2.0 <= dip < 4.0
        and rec <= 160.0
    ):
        return {
            "classification": "SUBTLE_CATCH",
            "is_expressive": True,
            "reasons": ["bounded_glottal_catch_on_climax"],
        }

    reasons: list[str] = []
    if not climax:
        reasons.append("not_on_climax_syllable")
    if dur > 250.0:
        reasons.append("duration_exceeds_250ms_glitch_ceiling")
    elif dur > 180.0:
        reasons.append("duration_exceeds_180ms_expressive_window")
    elif dur < 40.0:
        reasons.append("duration_below_40ms_window")
    if jump_abs > 12.0:
        reasons.append("f0_jump_exceeds_octave")
    if dip > 10.0:
        reasons.append("cpps_dip_exceeds_10db")
    elif dip < 2.0:
        reasons.append("cpps_dip_below_2db")
    if rec > 200.0:
        reasons.append("slow_cpps_recovery")
    if not reasons:
        reasons.append("outside_expressive_parameter_bounds")

    return {
        "classification": "CODEC_GLITCH",
        "is_expressive": False,
        "reasons": reasons,
    }


def _to_mono_float64(audio: np.ndarray) -> np.ndarray:
    arr = np.asarray(audio, dtype=np.float64)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=-1) if arr.shape[-1] <= 8 else np.mean(arr, axis=0)
    return np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)


def _band_rms(spec_mag: np.ndarray, freqs: np.ndarray, f_lo: float, f_hi: float) -> float:
    mask = (freqs >= f_lo) & (freqs <= f_hi)
    if not np.any(mask):
        return 1e-12
    val = float(np.sqrt(np.mean(spec_mag[mask] ** 2)))
    return max(val, 1e-12)


def _estimate_f0_fft_peak(spec_mag: np.ndarray, freqs: np.ndarray) -> float | None:
    mask = (freqs >= 80.0) & (freqs <= 500.0)
    if not np.any(mask):
        return None
    band_mag = spec_mag[mask]
    band_freqs = freqs[mask]
    peak_idx = int(np.argmax(band_mag))
    if float(band_mag[peak_idx]) <= 1e-12:
        return None
    return float(band_freqs[peak_idx])


def audit_cry_warmth(
    audio: np.ndarray,
    sr: int,
    *,
    f0_hz: float | None = None,
    features: AudioFeatureBundle | None = None,
) -> dict[str, Any]:
    """Audit cry/sob warmth vs pressed strain under PAT-027.

    Measures low-to-high spectral tilt (120..500 Hz vs 2000..5000 Hz),
    presence glare ratio (2500..3500 Hz vs 200..1200 Hz), and harmonic
    open-quotient proxy ``H1 - H2`` in dB within ``±8%`` around ``f0`` and ``2*f0``.

    For multi-note clips (``f0_hz is None`` and ``len(audio) > 0.8 * sr``),
    uses ``extract_f0_yin_10ms`` and aggregates median ``H1 - H2`` across active
    voiced ``60 ms`` Hann frames every ``30 ms`` (falling back to global FFT if
    no voiced frames qualify).
    """
    y = _to_mono_float64(audio)
    if len(y) == 0 or int(sr) <= 0:
        return {
            "verdict": "BALANCED",
            "low_to_high_tilt_db": 0.0,
            "glare_2p5_3p5_ratio_db": -100.0,
            "h1_minus_h2_db": 0.0,
            "f0_hz": None,
        }

    freqs, spec_pow = features.get_psd() if features is not None else compute_welch_psd(y, int(sr))
    spec_mag = np.sqrt(spec_pow)

    rms_low = _band_rms(spec_mag, freqs, 120.0, 500.0)
    rms_high = _band_rms(spec_mag, freqs, 2000.0, 5000.0)
    low_to_high_tilt_db = float(20.0 * math.log10(rms_low / rms_high))

    rms_glare = _band_rms(spec_mag, freqs, 2500.0, 3500.0)
    rms_body = _band_rms(spec_mag, freqs, 200.0, 1200.0)
    glare_2p5_3p5_ratio_db = float(20.0 * math.log10(rms_glare / rms_body))

    resolved_f0: float | None = None
    h1_minus_h2_db: float | None = None

    if f0_hz is None and len(y) > int(0.8 * int(sr)):
        if features is not None:
            f0_10ms = features.get_f0_10ms(use_fcpe=False, archival_bandlimit=False)
        else:
            from .physics import extract_f0_yin_10ms

            f0_10ms = extract_f0_yin_10ms(y, int(sr))
        frame_len = max(int(round(0.060 * int(sr))), 64)
        hop_len = max(int(round(0.030 * int(sr))), 32)
        if frame_len <= len(y) and len(f0_10ms) > 0:
            n_fft_f = frame_len
            hann_f = np.hanning(frame_len)
            freqs_f = np.fft.rfftfreq(n_fft_f, d=1.0 / float(sr))
            frames_view = sliding_window_view(y, frame_len)[::hop_len]
            n_frames = frames_view.shape[0]
            chunk_sz = 256
            frame_rms = np.empty(n_frames, dtype=np.float64)
            for c0 in range(0, n_frames, chunk_sz):
                c1 = min(c0 + chunk_sz, n_frames)
                batch = frames_view[c0:c1]
                frame_rms[c0:c1] = np.sqrt(np.mean(batch * batch, axis=1))
            peak_rms = float(np.max(frame_rms)) if n_frames > 0 else 0.0
            rms_thresh = 0.15 * peak_rms

            frame_h1_h2: list[float] = []
            frame_f0s: list[float] = []
            if peak_rms > 1e-12:
                starts_arr = np.arange(n_frames, dtype=np.int64) * hop_len
                center_idx = np.rint((starts_arr + frame_len * 0.5) / float(sr) * 100.0).astype(np.int64)
                in_bounds = (frame_rms > rms_thresh) & (center_idx >= 0) & (center_idx < len(f0_10ms))
                cand_idx = np.flatnonzero(in_bounds)
                if cand_idx.size > 0:
                    cand_f0 = f0_10ms[center_idx[cand_idx]]
                    voiced_ok = np.isfinite(cand_f0) & (cand_f0 > 60.0)
                    voiced_idx = cand_idx[voiced_ok]
                    voiced_f0 = cand_f0[voiced_ok]
                    for c0 in range(0, voiced_idx.size, chunk_sz):
                        c1 = min(c0 + chunk_sz, voiced_idx.size)
                        batch_frames = frames_view[voiced_idx[c0:c1]] * hann_f
                        mag_batch = np.abs(np.fft.rfft(batch_frames, n=n_fft_f, axis=1))
                        f0_chunk = voiced_f0[c0:c1]
                        h1_lo = np.searchsorted(freqs_f, f0_chunk * 0.92, side="left")
                        h1_hi = np.searchsorted(freqs_f, f0_chunk * 1.08, side="right")
                        h2_lo = np.searchsorted(freqs_f, f0_chunk * 2.0 * 0.92, side="left")
                        h2_hi = np.searchsorted(freqs_f, f0_chunk * 2.0 * 1.08, side="right")
                        for row_i in range(c1 - c0):
                            i1_0, i1_1 = int(h1_lo[row_i]), int(h1_hi[row_i])
                            i2_0, i2_1 = int(h2_lo[row_i]), int(h2_hi[row_i])
                            if i1_1 <= i1_0 or i2_1 <= i2_0:
                                continue
                            mag_row = mag_batch[row_i]
                            h1_p = max(float(np.max(mag_row[i1_0:i1_1])), 1e-12)
                            h2_p = max(float(np.max(mag_row[i2_0:i2_1])), 1e-12)
                            frame_h1_h2.append(float(20.0 * math.log10(h1_p / h2_p)))
                            frame_f0s.append(float(f0_chunk[row_i]))

            if frame_h1_h2:
                h1_minus_h2_db = float(np.median(frame_h1_h2))
                resolved_f0 = float(np.median(frame_f0s))

    if h1_minus_h2_db is None:
        if f0_hz is not None and float(f0_hz) > 60.0:
            resolved_f0 = float(f0_hz)
        else:
            resolved_f0 = _estimate_f0_fft_peak(spec_mag, freqs)

        h1_minus_h2_db = 0.0
        if resolved_f0 is not None and resolved_f0 > 60.0:
            h1_mask = (freqs >= resolved_f0 * 0.92) & (freqs <= resolved_f0 * 1.08)
            h2_mask = (freqs >= resolved_f0 * 2.0 * 0.92) & (freqs <= resolved_f0 * 2.0 * 1.08)
            h1_peak = max(float(np.max(spec_mag[h1_mask])) if np.any(h1_mask) else 1e-12, 1e-12)
            h2_peak = max(float(np.max(spec_mag[h2_mask])) if np.any(h2_mask) else 1e-12, 1e-12)
            h1_minus_h2_db = float(20.0 * math.log10(h1_peak / h2_peak))

    if h1_minus_h2_db >= -1.0 and glare_2p5_3p5_ratio_db <= -6.0:
        verdict = "WARM_SOB"
    elif glare_2p5_3p5_ratio_db > -2.0 or (
        h1_minus_h2_db <= -5.0
        and not (glare_2p5_3p5_ratio_db <= -10.0 and low_to_high_tilt_db >= 10.0)
    ):
        verdict = "PRESSED_STRAIN"
    else:
        verdict = "BALANCED"

    return {
        "verdict": verdict,
        "low_to_high_tilt_db": round(low_to_high_tilt_db, 3),
        "glare_2p5_3p5_ratio_db": round(glare_2p5_3p5_ratio_db, 3),
        "h1_minus_h2_db": round(h1_minus_h2_db, 3),
        "f0_hz": round(resolved_f0, 3) if resolved_f0 is not None else None,
    }


def _band_rms_dbfs(y: np.ndarray, sr: int, f_lo: float, f_hi: float) -> float:
    if len(y) == 0 or int(sr) <= 0:
        return -120.0
    spec_mag = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    freqs = np.fft.rfftfreq(len(y), d=1.0 / float(sr))
    mask = (freqs >= f_lo) & (freqs <= f_hi)
    if not np.any(mask):
        return -120.0
    # Parseval-normalized band RMS relative to full-scale sine
    norm_factor = max(float(len(y)) / 2.0, 1.0)
    band_power = float(np.sum((spec_mag[mask] / norm_factor) ** 2))
    rms = max(math.sqrt(band_power), 1e-12)
    return float(20.0 * math.log10(rms))


def audit_mix_vocal_pocket(
    vocal_audio: np.ndarray,
    backing_audio: np.ndarray,
    sr: int,
) -> dict[str, Any]:
    """Audit vocal-to-backing midrange pocket separation under PAT-030.

    Returns ``PASS`` for ``3.5 <= mid_pocket_delta_db <= 7.0``,
    ``TOO_HOT_MASKING`` above ``7.0 dB``, and ``BURIED_VOCAL`` below ``3.5 dB``.
    """
    v = _to_mono_float64(vocal_audio)
    b = _to_mono_float64(backing_audio)
    vocal_mid_db = _band_rms_dbfs(v, sr, 200.0, 3000.0)
    backing_mid_db = _band_rms_dbfs(b, sr, 200.0, 3000.0)
    mid_pocket_delta_db = vocal_mid_db - backing_mid_db
    backing_sub_55_130_db = _band_rms_dbfs(b, sr, 55.0, 130.0)

    if 3.5 <= mid_pocket_delta_db <= 7.0:
        verdict = "PASS"
    elif mid_pocket_delta_db > 7.0:
        verdict = "TOO_HOT_MASKING"
    else:
        verdict = "BURIED_VOCAL"

    return {
        "verdict": verdict,
        "vocal_mid_db": round(vocal_mid_db, 3),
        "backing_mid_db": round(backing_mid_db, 3),
        "mid_pocket_delta_db": round(mid_pocket_delta_db, 3),
        "backing_sub_55_130_db": round(backing_sub_55_130_db, 3),
    }



def level_phrases_rms_before_contour(
    phrase_clips: list[np.ndarray],
    contour_db: list[float] | None = None,
    *,
    target_rms_db: float = -20.0,
    peak_ceiling: float = 0.95,
) -> list[np.ndarray]:
    """Normalize per-phrase active voiced RMS before applying emotional contour (PAT-032).

    Non-mutating: returns new ``np.float32`` arrays matching each input clip's
    original shape and length. Active voiced RMS is measured over non-overlapping
    frames whose RMS exceeds ``0.15 * peak_rms`` so leading/trailing ``<SP>``
    silence never skews the baseline. Each non-silent clip (``rms > 1e-6``) is
    scaled to ``target_rms_db`` first, then adjusted by ``contour_db[i]``
    (default ``0.0 dB`` when omitted), and finally clamped to ``peak_ceiling``
    if the peak sample would exceed it.
    """
    target_amp = 10.0 ** (float(target_rms_db) / 20.0)
    ceiling = float(peak_ceiling)
    out: list[np.ndarray] = []

    for idx, clip in enumerate(phrase_clips):
        arr = np.asarray(clip, dtype=np.float64)
        orig_shape = arr.shape
        if arr.size == 0:
            out.append(arr.astype(np.float32).copy())
            continue

        flat = arr.reshape(-1)
        frame_len = 160  # short frame so silence/onset edges barely bias active RMS
        if flat.size >= frame_len:
            n_frames = flat.size // frame_len
            frames = flat[: n_frames * frame_len].reshape(n_frames, frame_len)
            frame_rms = np.sqrt(np.mean(frames * frames, axis=1))
            peak_rms = float(np.max(frame_rms))
            active_mask = frame_rms > (0.15 * peak_rms)
            if peak_rms > 0.0 and np.any(active_mask):
                active_samples = frames[active_mask]
                rms = float(np.sqrt(np.mean(active_samples * active_samples)))
            else:
                rms = float(np.sqrt(np.mean(flat * flat)))
        else:
            rms = float(np.sqrt(np.mean(flat * flat)))

        if rms <= 1e-6 or not math.isfinite(rms):
            out.append(arr.astype(np.float32).copy())
            continue

        delta_db = float(contour_db[idx]) if contour_db is not None and idx < len(contour_db) else 0.0
        gain = (target_amp / rms) * (10.0 ** (delta_db / 20.0))
        scaled = arr * gain

        if ceiling > 0.0:
            max_abs = float(np.max(np.abs(scaled)))
            if max_abs > ceiling:
                scaled = scaled * (ceiling / max_abs)

        out.append(scaled.reshape(orig_shape).astype(np.float32))

    return out


def audit_synthetic_breath_swooshes(
    audio: np.ndarray,
    score: dict[str, Any],
    sr: int = 44100,
    *,
    max_gap_rms_db: float = -45.0,
    min_flagged_gaps: int = 3,
) -> dict[str, Any]:
    """Detect exposed synthetic noise breath swooshes in inter-phrase gaps (PAT-035).

    Accepts mono or stereo audio, scans inter-phrase silence gaps
    ``[prev_end + 0.05 .. cur_start - 0.05]`` across sorted ``score["phrases"]``
    (for gaps ``>= 0.06 s``), and flags any gap whose RMS exceeds ``max_gap_rms_db``.
    Returns ``SYNTHETIC_SWOOSH_EXPOSED`` whenever ``flagged_gap_count >= min_flagged_gaps``.
    """
    y = _to_mono_float64(audio)
    n_samples = len(y)
    total_dur_sec = n_samples / float(sr) if sr > 0 else 0.0
    threshold = float(max_gap_rms_db)

    if n_samples == 0 or sr <= 0:
        return {
            "verdict": "PASS",
            "flagged_gap_count": 0,
            "flagged_gaps": [],
            "max_gap_rms_db": -120.0,
            "threshold_db": threshold,
            "total_gaps_checked": 0,
        }

    spans = sorted(_extract_phrase_spans(score, total_dur_sec), key=lambda sp: sp[0])
    flagged_gaps: list[dict[str, float]] = []
    max_seen_db = -120.0
    checked = 0

    for i in range(1, len(spans)):
        gap_start = spans[i - 1][1] + 0.05
        gap_end = spans[i][0] - 0.05
        if (gap_end - gap_start) < 0.06:
            continue
        i0 = max(0, min(n_samples, int(round(gap_start * float(sr)))))
        i1 = max(i0, min(n_samples, int(round(gap_end * float(sr)))))
        if i1 <= i0:
            continue
        gap_db = _rms_db(y[i0:i1])
        checked += 1
        if gap_db > max_seen_db:
            max_seen_db = gap_db
        if gap_db > threshold:
            flagged_gaps.append(
                {
                    "gap_index": i - 1,
                    "start_sec": round(gap_start, 3),
                    "end_sec": round(gap_end, 3),
                    "rms_db": round(gap_db, 3),
                }
            )

    flagged_count = len(flagged_gaps)
    verdict = "SYNTHETIC_SWOOSH_EXPOSED" if flagged_count >= int(min_flagged_gaps) else "PASS"
    return {
        "verdict": verdict,
        "flagged_gap_count": flagged_count,
        "flagged_gaps": flagged_gaps,
        "max_gap_rms_db": round(max_seen_db, 3),
        "threshold_db": threshold,
        "total_gaps_checked": checked,
    }


def apply_wooden_chamber_deglare(
    audio: np.ndarray,
    sr: int = 44100,
    *,
    pre_delay_ms: float = 26.0,
    chamber_mix: float = 0.21,
    max_deglare_atten: float = 0.31,
) -> np.ndarray:
    """Apply PAT-036 dynamic 2.6-3.8 kHz de-glare and pre-delayed wooden chamber reverb.

    Accepts 1-D mono ``(N,)`` or 2-D stereo ``(N, 2)`` arrays and returns a new
    ``(N, 2)`` ``np.float64`` stereo array (``(0, 2)`` if empty).
    """
    arr = np.asarray(audio, dtype=np.float64)
    if arr.size == 0 or arr.shape[0] == 0:
        return np.zeros((0, 2), dtype=np.float64)

    if arr.ndim == 1:
        dry_st = np.column_stack([arr, arr]).astype(np.float64, copy=True)
    elif arr.ndim == 2 and arr.shape[1] == 2:
        dry_st = arr.copy()
    elif arr.ndim == 2 and arr.shape[1] == 1:
        dry_st = np.repeat(arr, 2, axis=1).astype(np.float64, copy=True)
    else:
        raise ValueError(f"Expected 1-D mono or 2-D stereo audio, got shape {arr.shape}")

    n_samples = dry_st.shape[0]
    proc = dry_st.copy()

    # Dynamic 2.6-3.8 kHz glare suppression (active threshold = p72 of env > 1e-4)
    if sr >= 8000 and float(max_deglare_atten) > 0.0:
        lo_hz = 2600.0
        hi_hz = min(3800.0, 0.45 * float(sr))
        if lo_hz < hi_hz:
            sos_gl = butter(2, [lo_hz, hi_hz], btype="bandpass", fs=float(sr), output="sos")
            env_win = max(1, int(round(0.015 * float(sr))))
            max_att = float(max_deglare_atten)
            for ch in range(2):
                chan = proc[:, ch]
                gl_band = sosfilt(sos_gl, chan)
                env = np.sqrt(
                    np.maximum(0.0, uniform_filter1d(gl_band * gl_band, size=env_win, mode="nearest"))
                )
                active = env[env > 1e-4]
                if active.size > 0:
                    thr = float(np.percentile(active, 72.0))
                    if thr > 1e-6:
                        atten = np.clip((env / thr - 1.0) * 0.22, 0.0, max_att)
                        proc[:, ch] = chan - gl_band * atten

    # Stereo pre-delayed 13-tap wooden early-reflection + 1.15 s decay network
    mix = float(chamber_mix)
    if mix <= 0.0 or sr <= 0:
        return proc

    pre_delay_samples = max(0, int(round(max(0.0, float(pre_delay_ms)) * 0.001 * float(sr))))
    tap_ms = (11.0, 17.0, 23.0, 31.0, 41.0, 53.0, 67.0, 83.0, 101.0, 121.0, 143.0, 169.0, 197.0)
    decay_sec = 1.15
    cross_gain = 0.84

    wet_st = np.zeros((n_samples, 2), dtype=np.float64)
    src_l = proc[:, 0]
    src_r = proc[:, 1]
    for idx, t_ms in enumerate(tap_ms):
        t_sec = t_ms * 0.001
        d = pre_delay_samples + int(round(t_sec * float(sr)))
        if d >= n_samples:
            continue
        gain = math.exp(-3.0 * t_sec / decay_sec) * (0.34 / math.sqrt(float(idx + 1)))
        if idx % 2 == 0:
            wet_st[d:, 0] += src_l[: n_samples - d] * gain
            wet_st[d:, 1] += src_r[: n_samples - d] * gain * cross_gain
        else:
            wet_st[d:, 1] += src_l[: n_samples - d] * gain * cross_gain
            wet_st[d:, 0] += src_r[: n_samples - d] * gain

    # Sparse late decay taps carrying the 1.15 s wooden tail
    tail_ms = (263.0, 349.0, 461.0, 607.0, 787.0, 997.0)
    for idx, t_ms in enumerate(tail_ms):
        t_sec = t_ms * 0.001
        d = pre_delay_samples + int(round(t_sec * float(sr)))
        if d >= n_samples:
            continue
        gain = math.exp(-3.0 * t_sec / decay_sec) * 0.14
        if idx % 2 == 0:
            wet_st[d:, 0] += src_r[: n_samples - d] * gain * cross_gain
            wet_st[d:, 1] += src_l[: n_samples - d] * gain
        else:
            wet_st[d:, 0] += src_l[: n_samples - d] * gain
            wet_st[d:, 1] += src_r[: n_samples - d] * gain * cross_gain

    # Band-limit wet chamber: 145 Hz HPF + min(3300 Hz, 0.45 * sr) LPF
    hp_hz = 145.0
    lp_hz = min(3300.0, 0.45 * float(sr))
    if hp_hz < lp_hz:
        sos_hp = butter(2, hp_hz, btype="highpass", fs=float(sr), output="sos")
        sos_lp = butter(2, lp_hz, btype="lowpass", fs=float(sr), output="sos")
        for ch in range(2):
            wet_st[:, ch] = sosfilt(sos_lp, sosfilt(sos_hp, wet_st[:, ch]))

    return (1.0 - mix) * proc + mix * wet_st
