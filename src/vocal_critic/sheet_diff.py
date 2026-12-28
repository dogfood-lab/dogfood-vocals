"""3-Staff 'Intended vs. Performed' Audio-to-Sheet-Music Diff Engine for vocal-critic.

Turns dry vocal stems + intended scores into:
  1. Vibrato-safe note transcription (Spotify Basic Pitch ONNX [Apache-2.0] + torchfcpe/YIN F0 cross-check)
  2. Formal MIREX note-level diff metrics (mir_eval Precision/Recall/F1, wrong-pitch rate,
     warble-split fragmentation ratio, rhythmic drift, and per-note microtonal cents error)
  3. Standards-compliant 3-staff MusicXML 4.0 (Staff 1: Intended Vocal + Lyrics + Chords,
     Staff 2: Performed Vocal with green/amber/red color-coded noteheads & exact cents tags,
     Staff 3: Bass & Harmony)
  4. Publication-grade SVG + interactive timemap.json (Verovio [LGPLv3]) + high-res PNG (resvg-py)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import math
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np

from .physics import extract_f0_10ms, read_wav_mono

_PITCH_SPELLINGS_SHARP: tuple[tuple[str, int], ...] = (
    ("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0),
    ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("A", 1), ("B", 0),
)
_PITCH_SPELLINGS_FLAT: tuple[tuple[str, int], ...] = (
    ("C", 0), ("D", -1), ("D", 0), ("E", -1), ("E", 0), ("F", 0),
    ("G", -1), ("G", 0), ("A", -1), ("A", 0), ("B", -1), ("B", 0),
)
# Key signature fifths map (positive = sharps, negative = flats)
_KEY_FIFTHS: dict[str, tuple[int, str]] = {
    "C": (0, "major"), "G": (1, "major"), "D": (2, "major"), "A": (3, "major"),
    "E": (4, "major"), "B": (5, "major"), "F#": (6, "major"), "F": (-1, "major"),
    "Bb": (-2, "major"), "Eb": (-3, "major"), "Ab": (-4, "major"), "Db": (-5, "major"), "Gb": (-6, "major"),
    "Am": (0, "minor"), "Em": (1, "minor"), "Bm": (2, "minor"), "F#m": (3, "minor"),
    "C#m": (4, "minor"), "Dm": (-1, "minor"), "Gm": (-2, "minor"), "Cm": (-3, "minor"),
    "Fm": (-4, "minor"), "Bbm": (-5, "minor"), "Ebm": (-6, "minor"),
}
_ROOT_TO_PC: dict[str, int] = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
    "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}


@dataclass
class TranscribedNote:
    start_sec: float
    end_sec: float
    midi: int
    amplitude: float = 0.8
    median_f0_midi: float | None = None
    cents_offset: float = 0.0


@dataclass
class NoteDiffRecord:
    phrase_id: str
    singer: str
    word: str
    bar: int
    beat: float
    start_sec: float
    duration_sec: float
    duration_beats: float
    target_midi: int
    interval_in_st: int
    performed_midi: int | None
    performed_start_sec: float | None
    performed_end_sec: float | None
    err_cents: float | None
    timing_err_ms: float | None
    scoop_ms: float | None
    overlap_count: int
    status: str  # "OK" | "WARN_PITCH" | "WRONG_PITCH" | "SPLIT" | "MISSED" | "SOUR" | "BLEED" | "CHOPPED"
    label: str   # Compact engraving tag under Staff 2 notehead (e.g. "+4c", "-38c", "WRG+2", "SPLx3")
    color: str   # "#16a34a" green | "#d97706" amber | "#dc2626" red
    in_tune_sustain_ratio: float = 1.0
    realized_dur_sec: float = 0.0
    barline_bleed: bool = False


@dataclass
class SheetDiffReport:
    schema_version: str = "vocal-critic-sheet-diff/v1"
    title: str = ""
    transcriber: str = "basic_pitch_onnx"
    bpm: float = 82.0
    time_signature: str = "4/4"
    key_fifths: int = 0
    key_mode: str = "minor"
    verdict: str = "PASS"
    metrics: dict[str, Any] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    prescriptions: list[str] = field(default_factory=list)
    note_diffs: list[NoteDiffRecord] = field(default_factory=list)
    transcribed_notes: list[TranscribedNote] = field(default_factory=list)
    musicxml_path: str | None = None
    svg_paths: list[str] = field(default_factory=list)
    png_paths: list[str] = field(default_factory=list)
    timemap_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _infer_key_signature(key_text: str) -> tuple[int, str, bool]:
    """Return (fifths, mode, prefer_flats) from a score key string like 'Dm9 -> Gm9 ...'."""
    txt = (key_text or "").strip()
    if not txt:
        return 0, "minor", True
    first = txt.split("->")[0].split("/")[0].split("(")[0].strip()
    tok = first.split()[0] if first else ""
    # Normalize e.g. Dm9 -> Dm, Fm7 -> Fm, Ebmaj9 -> Eb, G -> G
    root = ""
    rest = ""
    if len(tok) >= 2 and tok[1] in ("#", "b"):
        root, rest = tok[:2], tok[2:]
    elif tok:
        root, rest = tok[:1], tok[1:]
    rest_l = rest.lower()
    is_minor = (
        ("minor" in first.lower())
        or ("dorian" in first.lower())
        or ("blues" in first.lower())
        or (rest_l.startswith("m") and not rest_l.startswith("maj"))
    )
    lookup = f"{root}m" if is_minor else root
    fifths, mode = _KEY_FIFTHS.get(lookup, (0, "minor" if is_minor else "major"))
    prefer_flats = fifths <= 0 and root not in ("G", "D", "A", "E", "B", "F#")
    if is_minor and root in ("D", "G", "C", "F", "Bb", "Eb"):
        prefer_flats = True
    return fifths, mode, prefer_flats


def _spell_midi(
    midi: int,
    prefer_flats: bool = True,
    *,
    leading_tone_pc: int | None = None,
) -> tuple[str, int, int]:
    """Return (step, alter, octave) for MusicXML pitch representation."""
    pc = int(midi) % 12
    # In minor keys, always spell the raised leading tone (e.g. C# in Dm, F# in Gm) using sharp spelling
    use_flats = False if (leading_tone_pc is not None and pc == leading_tone_pc) else prefer_flats
    table = _PITCH_SPELLINGS_FLAT if use_flats else _PITCH_SPELLINGS_SHARP
    step, alter = table[pc]
    octave = int(midi) // 12 - 1
    return step, alter, octave


def _extract_f0_stats(
    f0_10ms: np.ndarray,
    t0: float,
    t1: float,
    target_midi: int | None = None,
) -> tuple[float | None, float | None, float | None]:
    """Return (median_midi, err_cents_vs_target, scoop_ms) over [t0, t1] from 10 ms F0 track."""
    n = len(f0_10ms)
    if n == 0 or t1 <= t0:
        return None, None, None
    i0 = max(0, int(round(t0 * 100.0)))
    i1 = min(n, int(round(t1 * 100.0)))
    seg = f0_10ms[i0:i1]
    voiced = seg[seg > 65.0]
    if len(voiced) < 2:
        return None, None, None
    m_all = 69.0 + 12.0 * np.log2(voiced / 440.0)
    # Trim first & last 15% for steady-state core pitch if enough frames
    if len(m_all) >= 8:
        k = max(1, int(len(m_all) * 0.15))
        core = m_all[k:-k] if len(m_all) > 2 * k else m_all
    else:
        core = m_all
    med_m = float(np.median(core))
    if target_midi is None:
        return med_m, None, None
    err_c = (med_m - float(target_midi)) * 100.0
    # Scoop ms: time from first voiced frame in note until F0 reaches within ±35c of steady core
    scoop_ms = 0.0
    voiced_idx = np.where(seg > 65.0)[0]
    if len(voiced_idx) >= 3:
        m_voiced = 69.0 + 12.0 * np.log2(seg[voiced_idx] / 440.0)
        settled = np.where(np.abs(m_voiced - med_m) <= 0.35)[0]
        if len(settled) > 0:
            scoop_ms = float((voiced_idx[int(settled[0])] - voiced_idx[0]) * 10.0)
    return med_m, err_c, scoop_ms


def _segment_notes_from_f0_fallback(
    f0_10ms: np.ndarray,
    min_note_sec: float = 0.11,
) -> list[TranscribedNote]:
    """Pure-NumPy/SciPy vibrato-safe note segmenter from 10 ms F0 contour (zero-dep fallback)."""
    n = len(f0_10ms)
    if n == 0:
        return []
    midi = np.where(f0_10ms > 65.0, 69.0 + 12.0 * np.log2(np.maximum(65.0, f0_10ms) / 440.0), np.nan)
    # 7-frame (70 ms) median smooth to average out 5-7 Hz vibrato oscillations
    sm = np.full(n, np.nan, dtype=np.float64)
    for i in range(n):
        if math.isfinite(midi[i]):
            w = midi[max(0, i - 3) : min(n, i + 4)]
            w = w[np.isfinite(w)]
            if len(w) >= 2:
                sm[i] = float(np.median(w))

    notes: list[TranscribedNote] = []
    cur_start: int | None = None
    cur_vals: list[float] = []
    cur_q: int | None = None

    def flush(end_idx: int) -> None:
        nonlocal cur_start, cur_vals, cur_q
        if cur_start is not None and cur_vals and cur_q is not None:
            dur = (end_idx - cur_start) * 0.010
            if dur >= min_note_sec:
                med = float(np.median(cur_vals))
                notes.append(TranscribedNote(
                    start_sec=round(cur_start * 0.010, 4),
                    end_sec=round(end_idx * 0.010, 4),
                    midi=int(round(med)),
                    amplitude=0.75,
                    median_f0_midi=round(med, 3),
                    cents_offset=round((med - round(med)) * 100.0, 1),
                ))
        cur_start, cur_vals, cur_q = None, [], None

    for i in range(n):
        v = sm[i]
        if not math.isfinite(v):
            flush(i)
            continue
        q = int(round(v))
        if cur_start is None:
            cur_start = i
            cur_q = q
            cur_vals = [v]
        elif abs(v - float(cur_q)) <= 0.62:
            cur_vals.append(v)
        else:
            flush(i)
            cur_start = i
            cur_q = q
            cur_vals = [v]
    flush(n)
    return notes


def merge_vibrato_fragments(
    notes: list[TranscribedNote],
    f0_10ms: np.ndarray,
    *,
    min_glitch_sec: float = 0.075,
    same_pitch_gap_sec: float = 0.095,
    vibrato_neighbor_sec: float = 0.130,
) -> list[TranscribedNote]:
    """Merge false vibrato note-splits without hiding genuine wrong pitches or drunk warbles."""
    if not notes:
        return []
    # Sort chronologically and drop tiny low-amplitude blips
    ordered = sorted(
        [n for n in notes if (n.end_sec - n.start_sec) >= min_glitch_sec or n.amplitude >= 0.45],
        key=lambda n: (n.start_sec, -n.amplitude),
    )
    if not ordered:
        return []

    # 0. Snap Basic Pitch octave/fifth harmonic ghosts back to torchfcpe vocal fundamental when clear
    snapped: list[TranscribedNote] = []
    for n in ordered:
        med_f0, _, _ = _extract_f0_stats(f0_10ms, n.start_sec, n.end_sec)
        p_midi = n.midi
        if med_f0 is not None and abs(p_midi - med_f0) >= 6.5:
            # Harmonic ghost (e.g. +12 st octave or +19 st 12th) — replace with fundamental
            p_midi = int(round(med_f0))
        snapped.append(TranscribedNote(
            start_sec=n.start_sec, end_sec=n.end_sec, midi=p_midi,
            amplitude=n.amplitude, median_f0_midi=round(med_f0, 3) if med_f0 is not None else None,
        ))
    ordered = snapped

    # 1. Remove simultaneous polyphonic harmonic ghosts (vocal stems are monophonic — keep strongest pitch)
    mono: list[TranscribedNote] = []
    for n in ordered:
        if mono and n.start_sec < mono[-1].end_sec - 0.04:
            prev = mono[-1]
            # Check F0 median over the overlap to decide which pitch is the real vocal fundamental
            ov_a = max(prev.start_sec, n.start_sec)
            ov_b = min(prev.end_sec, n.end_sec)
            med_f0, _, _ = _extract_f0_stats(f0_10ms, ov_a, ov_b)
            if med_f0 is not None:
                if abs(n.midi - med_f0) + 0.25 < abs(prev.midi - med_f0):
                    mono[-1] = n
            elif n.amplitude > prev.amplitude:
                mono[-1] = n
            continue
        mono.append(n)

    # 2. Merge consecutive same-pitch fragments separated by <= same_pitch_gap_sec
    merged: list[TranscribedNote] = []
    for n in mono:
        if merged:
            prev = merged[-1]
            gap = n.start_sec - prev.end_sec
            if gap <= same_pitch_gap_sec and n.midi == prev.midi:
                # Verify gap is voiced (not an intentional breath re-attack)
                if gap <= 0.015:
                    voiced_bridge = True
                else:
                    ga = max(0, int(round(prev.end_sec * 100.0)))
                    gb = min(len(f0_10ms), int(round(n.start_sec * 100.0)) + 1)
                    bridge = f0_10ms[ga:gb]
                    voiced_bridge = len(bridge) > 0 and float(np.mean(bridge > 65.0)) >= 0.6
                if voiced_bridge:
                    prev.end_sec = max(prev.end_sec, n.end_sec)
                    prev.amplitude = max(prev.amplitude, n.amplitude)
                    continue
        merged.append(TranscribedNote(
            start_sec=n.start_sec, end_sec=n.end_sec, midi=n.midi,
            amplitude=n.amplitude, median_f0_midi=n.median_f0_midi, cents_offset=n.cents_offset,
        ))

    # 3. Absorb brief <=115 ms ±1 st vibrato excursions whose F0 core belongs to an adjacent held note
    cleaned: list[TranscribedNote] = []
    for idx, n in enumerate(merged):
        dur = n.end_sec - n.start_sec
        if cleaned and dur <= vibrato_neighbor_sec:
            prev = cleaned[-1]
            prev_dur = prev.end_sec - prev.start_sec
            gap = n.start_sec - prev.end_sec
            if gap <= 0.045 and prev_dur >= 0.22 and abs(n.midi - prev.midi) == 1:
                med_f0, _, _ = _extract_f0_stats(f0_10ms, n.start_sec, n.end_sec)
                if med_f0 is not None and abs(med_f0 - float(prev.midi)) <= 0.48:
                    prev.end_sec = max(prev.end_sec, n.end_sec)
                    continue
        cleaned.append(n)

    # 4. Recompute F0 median and cents offset for every final note
    for n in cleaned:
        med_f0, _, _ = _extract_f0_stats(f0_10ms, n.start_sec, n.end_sec)
        if med_f0 is not None:
            n.median_f0_midi = round(med_f0, 3)
            n.cents_offset = round((med_f0 - float(n.midi)) * 100.0, 1)
    return cleaned


def transcribe_vocal_stem(
    vocal_wav: Path | str,
    *,
    f0_10ms: np.ndarray | None = None,
    use_basic_pitch: bool = True,
    onset_threshold: float = 0.55,
    frame_threshold: float = 0.25,
    minimum_note_length_ms: float = 135.0,
    min_freq_hz: float = 75.0,
    max_freq_hz: float = 780.0,
    use_fcpe: bool = True,
) -> tuple[list[TranscribedNote], np.ndarray, str]:
    """Transcribe a dry mono vocal WAV into vibrato-safe TranscribedNote events."""
    vp = Path(vocal_wav)
    if f0_10ms is None:
        mono, sr = read_wav_mono(vp)
        f0_10ms = extract_f0_10ms(mono, sr, use_fcpe=use_fcpe)

    if use_basic_pitch:
        try:
            from basic_pitch import ICASSP_2022_MODEL_PATH
            from basic_pitch.inference import predict

            # Prefer ONNX model path explicitly so zero TensorFlow is ever invoked
            model_path = Path(str(ICASSP_2022_MODEL_PATH))
            onnx_candidate = model_path.with_suffix(".onnx")
            if onnx_candidate.exists():
                model_path = onnx_candidate
            _, _, note_events = predict(
                str(vp),
                model_or_model_path=str(model_path),
                onset_threshold=onset_threshold,
                frame_threshold=frame_threshold,
                minimum_note_length=minimum_note_length_ms,
                minimum_frequency=min_freq_hz,
                maximum_frequency=max_freq_hz,
                melodia_trick=True,
            )
            raw = [
                TranscribedNote(
                    start_sec=round(float(ev[0]), 4),
                    end_sec=round(float(ev[1]), 4),
                    midi=int(ev[2]),
                    amplitude=round(float(ev[3]), 4),
                )
                for ev in note_events
            ]
            merged = merge_vibrato_fragments(raw, f0_10ms)
            return merged, f0_10ms, "basic_pitch_onnx"
        except Exception:
            pass

    fallback_notes = _segment_notes_from_f0_fallback(f0_10ms, min_note_sec=minimum_note_length_ms / 1000.0)
    return merge_vibrato_fragments(fallback_notes, f0_10ms), f0_10ms, "f0_segmenter_fallback"


def _compute_mirex_f1(
    ref_notes: list[tuple[float, float, int]],
    est_notes: list[TranscribedNote],
    onset_tol_sec: float = 0.120,
    pitch_tol_cents: float = 50.0,
) -> dict[str, float]:
    """Compute note-level Precision, Recall, F1 via mir_eval (with pure-Python fallback)."""
    if not ref_notes:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "matched": 0}
    if not est_notes:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "matched": 0}

    try:
        import mir_eval

        ref_iv = np.array([[a, max(a + 0.02, b)] for a, b, _ in ref_notes], dtype=np.float64)
        ref_hz = np.array([440.0 * (2.0 ** ((m - 69.0) / 12.0)) for _, _, m in ref_notes], dtype=np.float64)
        est_iv = np.array([[n.start_sec, max(n.start_sec + 0.02, n.end_sec)] for n in est_notes], dtype=np.float64)
        est_hz = np.array([440.0 * (2.0 ** ((n.midi - 69.0) / 12.0)) for n in est_notes], dtype=np.float64)
        p, r, f1, _ = mir_eval.transcription.precision_recall_f1_overlap(
            ref_iv, ref_hz, est_iv, est_hz,
            onset_tolerance=onset_tol_sec,
            pitch_tolerance=pitch_tol_cents,
            offset_ratio=None,
        )
        return {"precision": round(float(p), 4), "recall": round(float(r), 4), "f1": round(float(f1), 4)}
    except Exception:
        # Greedy bipartite match fallback
        used: set[int] = set()
        hits = 0
        for rs, _, rm in ref_notes:
            for j, en in enumerate(est_notes):
                if j in used:
                    continue
                if abs(en.start_sec - rs) <= onset_tol_sec and abs(en.midi - rm) * 100.0 <= pitch_tol_cents:
                    used.add(j)
                    hits += 1
                    break
        p = hits / max(1, len(est_notes))
        r = hits / max(1, len(ref_notes))
        f1 = (2.0 * p * r / (p + r)) if (p + r) > 0 else 0.0
        return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}


def _extract_intended_notes(score: dict[str, Any], singer_filter: str | None = None) -> list[dict[str, Any]]:
    """Flatten score phrases into timed intended note dicts with bar/beat/interval metadata."""
    bpm = float(score.get("bpm", 82.0))
    ts = str(score.get("time_signature", "4/4"))
    beats_per_bar = int(ts.split("/")[0]) if "/" in ts else 4
    beat_type = int(ts.split("/")[1]) if "/" in ts else 4
    beat_sec = (60.0 / bpm) * (4.0 / max(1, beat_type))
    t0 = float(score.get("t0_sec", 0.50))
    sf = singer_filter.lower().strip() if singer_filter else None

    out: list[dict[str, Any]] = []
    for ph in score.get("phrases", []):
        if str(ph.get("role", "solo")) == "harmony_support":
            continue
        singer = str(ph.get("singer", score.get("voice", "lead"))).lower()
        if sf and singer != sf:
            continue
        pid = str(ph.get("pid", "p"))
        cur = float(ph.get("start_sec", 0.0))
        notes = ph.get("syllables") or ph.get("sembridge_notes") or ph.get("notes") or []
        prev_pitch: int | None = None
        for n in notes:
            p = int(n.get("pitch", 0))
            dur = float(n.get("duration_sec", n.get("duration", 0.0)))
            st = float(n["start_sec"]) if "start_sec" in n else cur
            cur = st + dur
            if p <= 0 or dur <= 0.0:
                continue
            has_sym = ("bar" in n and "beat" in n and "duration_beats" in n)
            g_beat = max(0.0, (st - t0) / beat_sec)
            if has_sym:
                bar_idx = int(n["bar"])
                beat_in_bar = round(float(n["beat"]), 3)
                dur_beats = round(float(n["duration_beats"]), 3)
            else:
                bar_idx = int(g_beat // beats_per_bar) + 1
                beat_in_bar = round((g_beat % beats_per_bar) + 1.0, 3)
                dur_beats = round(dur / beat_sec, 3)
            iv = (p - prev_pitch) if prev_pitch is not None else 0
            prev_pitch = p
            out.append({
                "phrase_id": pid,
                "singer": singer,
                "word": str(n["syl_text"]) if "syl_text" in n else str(n.get("word") or n.get("text") or ""),
                "start_sec": round(st, 4),
                "end_sec": round(st + dur, 4),
                "duration_sec": round(dur, 4),
                "duration_beats": dur_beats,
                "bar": bar_idx,
                "beat": beat_in_bar,
                "has_symbolic_grid": has_sym,
                "global_beat": round(g_beat, 4),
                "pitch": p,
                "interval_in_st": iv,
                "note_type": int(n.get("note_type", 2)),
                "stress": str(n.get("stress", "primary" if abs(beat_in_bar - 1.0) < 0.1 else "unstressed")),
            })
    out.sort(key=lambda x: x["start_sec"])
    return out


def align_and_score_diff(
    *,
    score: dict[str, Any],
    transcribed: list[TranscribedNote],
    f0_10ms: np.ndarray,
    singer_filter: str | None = None,
    transcriber: str = "basic_pitch_onnx",
) -> SheetDiffReport:
    """Align intended vocal notes against dry-stem transcribed notes + 10 ms F0 truth."""
    bpm = float(score.get("bpm", 82.0))
    ts = str(score.get("time_signature", "4/4"))
    fifths, key_mode, _ = _infer_key_signature(str(score.get("key", "")))
    intended = _extract_intended_notes(score, singer_filter=singer_filter)

    # Filter transcribed notes to the active sung region (exclude spoken pickup intro)
    if intended:
        win_lo = intended[0]["start_sec"] - 0.35
        win_hi = intended[-1]["end_sec"] + 0.50
        active_est = [n for n in transcribed if n.end_sec >= win_lo and n.start_sec <= win_hi]
    else:
        active_est = list(transcribed)

    ref_tuples = [(n["start_sec"], n["end_sec"], n["pitch"]) for n in intended]
    mirex = _compute_mirex_f1(ref_tuples, active_est, onset_tol_sec=0.140, pitch_tol_cents=50.0)
    mirex_wide = _compute_mirex_f1(ref_tuples, active_est, onset_tol_sec=0.250, pitch_tol_cents=50.0)

    diffs: list[NoteDiffRecord] = []
    abs_cents_list: list[float] = []
    abs_timing_list: list[float] = []
    scoop_list: list[float] = []
    n_pitch_match = 0
    n_wrong_pitch = 0
    n_missed = 0
    n_split = 0
    n_sour_gt50 = 0
    n_barline_bleed = 0
    n_chopped_long = 0
    n_long_targets = 0
    long_realized_durs: list[float] = []
    short_pickup_realized_durs: list[float] = []

    for idx_i, item in enumerate(intended):
        st, en, tgt = item["start_sec"], item["end_sec"], item["pitch"]
        dur_t = max(0.05, en - st)
        # Measure fraction of [st, en] actually voiced within ±48 cents of target_midi
        i0_f = max(0, int(round(st * 100.0)))
        i1_f = min(len(f0_10ms), int(round(en * 100.0)))
        seg_f = f0_10ms[i0_f:i1_f] if i1_f > i0_f else np.zeros(0, dtype=np.float64)
        if len(seg_f) > 0:
            v_f = seg_f[seg_f > 65.0]
            if len(v_f) > 0:
                m_f = 69.0 + 12.0 * np.log2(v_f / 440.0)
                in_tune_frames = int(np.sum(np.abs(m_f - float(tgt)) <= 0.48))
            else:
                in_tune_frames = 0
            sustain_ratio = round(float(in_tune_frames) / float(len(seg_f)), 3)
            realized_in_slot = round(in_tune_frames * 0.010, 4)
        else:
            sustain_ratio = 0.0
            realized_in_slot = 0.0

        # Find transcribed notes overlapping [st, en]
        overlaps = [
            tn for tn in active_est
            if (min(en, tn.end_sec) - max(st, tn.start_sec)) >= min(0.05, 0.25 * dur_t)
        ]
        # Primary overlapping note = maximum overlap duration
        best: TranscribedNote | None = None
        if overlaps:
            best = max(overlaps, key=lambda tn: min(en, tn.end_sec) - max(st, tn.start_sec))

        # Detect weak pickup bleeding unbroken across a barline into a strong downbeat
        next_item = intended[idx_i + 1] if (idx_i + 1) < len(intended) else None
        bleeds_barline = False
        if (
            best is not None
            and next_item is not None
            and item["phrase_id"] == next_item["phrase_id"]
            and item["duration_beats"] <= 1.05
            and next_item["duration_beats"] >= 1.75
            and next_item["bar"] > item["bar"]
            and best.start_sec <= st + 0.25 * dur_t
            and best.end_sec >= next_item["start_sec"] + 0.30 * max(0.1, next_item["duration_sec"])
        ):
            bleeds_barline = True
            n_barline_bleed += 1

        if item["duration_beats"] >= 1.85 and dur_t >= 1.15:
            n_long_targets += 1
            long_realized_durs.append(realized_in_slot)
            if sustain_ratio < 0.46:
                n_chopped_long += 1
        elif item["duration_beats"] <= 1.05 and item.get("stress") == "unstressed":
            short_pickup_realized_durs.append(
                (best.end_sec - best.start_sec) if (best is not None and bleeds_barline) else realized_in_slot
            )

        med_f0, err_c, scoop_ms = _extract_f0_stats(f0_10ms, st, en, target_midi=tgt)
        if err_c is not None:
            abs_cents_list.append(abs(err_c))
            if abs(err_c) > 50.0:
                n_sour_gt50 += 1
        if scoop_ms is not None:
            scoop_list.append(scoop_ms)

        if best is None:
            n_missed += 1
            diffs.append(NoteDiffRecord(
                phrase_id=item["phrase_id"], singer=item["singer"], word=item["word"],
                bar=item["bar"], beat=item["beat"], start_sec=st, duration_sec=item["duration_sec"],
                duration_beats=item["duration_beats"], target_midi=tgt, interval_in_st=item["interval_in_st"],
                performed_midi=None, performed_start_sec=None, performed_end_sec=None,
                err_cents=round(err_c, 1) if err_c is not None else None,
                timing_err_ms=None, scoop_ms=round(scoop_ms, 1) if scoop_ms is not None else None,
                overlap_count=0, status="MISSED", label="MISS", color="#dc2626",
                in_tune_sustain_ratio=sustain_ratio, realized_dur_sec=realized_in_slot, barline_bleed=False,
            ))
            continue

        timing_ms = (best.start_sec - st) * 1000.0
        abs_timing_list.append(abs(timing_ms))
        st_diff = best.midi - tgt
        # Distinct pitches within overlapping notes (counts warble fractures on this syllable)
        distinct_overlaps = len(overlaps)

        if st_diff != 0 and (err_c is None or abs(err_c) > 55.0):
            n_wrong_pitch += 1
            status = "WRONG_PITCH"
            label = f"WRG{st_diff:+d}st"
            color = "#dc2626"
        elif distinct_overlaps >= 3:
            n_split += 1
            status = "SPLIT"
            label = f"SPLx{distinct_overlaps}"
            color = "#dc2626"
        elif err_c is not None and abs(err_c) > 50.0:
            status = "SOUR"
            label = f"{err_c:+.0f}c"
            color = "#dc2626"
        elif bleeds_barline:
            status = "BLEED"
            label = "BLD"
            color = "#d97706"
            n_pitch_match += 1
        elif err_c is not None and abs(err_c) > 25.0:
            n_pitch_match += 1
            status = "WARN_PITCH"
            label = f"{err_c:+.0f}c"
            color = "#d97706"
        else:
            n_pitch_match += 1
            status = "OK"
            label = f"{err_c:+.0f}c" if err_c is not None else "OK"
            color = "#16a34a"

        diffs.append(NoteDiffRecord(
            phrase_id=item["phrase_id"], singer=item["singer"], word=item["word"],
            bar=item["bar"], beat=item["beat"], start_sec=st, duration_sec=item["duration_sec"],
            duration_beats=item["duration_beats"], target_midi=tgt, interval_in_st=item["interval_in_st"],
            performed_midi=best.midi, performed_start_sec=best.start_sec, performed_end_sec=best.end_sec,
            err_cents=round(err_c, 1) if err_c is not None else None,
            timing_err_ms=round(timing_ms, 1),
            scoop_ms=round(scoop_ms, 1) if scoop_ms is not None else None,
            overlap_count=distinct_overlaps, status=status, label=label, color=color,
            in_tune_sustain_ratio=sustain_ratio,
            realized_dur_sec=round(best.end_sec - best.start_sec, 4),
            barline_bleed=bleeds_barline,
        ))

    n_int = max(1, len(intended))
    pitch_match_pct = round(100.0 * n_pitch_match / n_int, 1)
    wrong_pitch_pct = round(100.0 * n_wrong_pitch / n_int, 1)
    missed_pct = round(100.0 * n_missed / n_int, 1)
    warble_split_ratio = round(len(active_est) / n_int, 2)
    signed_cents = [d.err_cents for d in diffs if d.err_cents is not None]
    global_bias_c = round(float(np.median(signed_cents)), 1) if signed_cents else 0.0
    med_abs_c = round(float(np.median(abs_cents_list)), 1) if abs_cents_list else 0.0
    # Bias-aware interval shape check: how many consecutive note-to-note intervals match within ±1 st?
    iv_total = 0
    iv_match = 0
    for i in range(1, len(diffs)):
        a, b = diffs[i - 1], diffs[i]
        if a.phrase_id == b.phrase_id and a.performed_midi is not None and b.performed_midi is not None:
            iv_total += 1
            tgt_iv = b.target_midi - a.target_midi
            perf_iv = b.performed_midi - a.performed_midi
            if abs(perf_iv - tgt_iv) <= 1:
                iv_match += 1
    interval_match_pct = round(100.0 * iv_match / max(1, iv_total), 1)
    mean_abs_t = round(float(np.mean(abs_timing_list)), 1) if abs_timing_list else 0.0
    med_scoop = round(float(np.median(scoop_list)), 1) if scoop_list else 0.0
    sour_pct = round(100.0 * n_sour_gt50 / n_int, 1)
    red_note_count = sum(1 for d in diffs if d.status in ("WRONG_PITCH", "SPLIT", "SOUR", "MISSED"))
    red_note_pct = round(100.0 * red_note_count / n_int, 1)
    chopped_long_pct = round(100.0 * n_chopped_long / max(1, n_long_targets), 1) if n_long_targets > 0 else 0.0
    sustain_contrast_ratio = (
        round(float(np.mean(long_realized_durs)) / max(0.10, float(np.mean(short_pickup_realized_durs))), 2)
        if (long_realized_durs and short_pickup_realized_durs)
        else 2.0
    )
    is_major = (key_mode == "major")

    flags: list[str] = []
    prescriptions: list[str] = []
    if (is_major and wrong_pitch_pct > 14.0) or (not is_major and interval_match_pct < 76.0) or mirex_wide["f1"] < 0.25:
        flags.append("SHEET_WRONG_NOTES")
        prescriptions.append(
            f"Transcribed dry vocal missed {wrong_pitch_pct:.1f}% of target pitches "
            f"(interval match={interval_match_pct:.1f}%, global bias={global_bias_c:+.1f}c); "
            "simplify large interval leaps and lock singer inside verified pitch sweet spot."
        )
    if is_major and red_note_pct > 13.5:
        flags.append("SHEET_RED_NOTE_EXCESS")
        prescriptions.append(
            f"{red_note_pct:.1f}% of Major-key syllables suffered red pitch/split/sour/missed errors (>13.5% ceiling); "
            "enforce per-phrase seed gating on split-free in-tune sustain."
        )
    if (
        n_barline_bleed >= max(2, int(round(0.06 * n_int)))
        or (n_long_targets >= 3 and chopped_long_pct > 28.0)
        or (n_long_targets >= 3 and short_pickup_realized_durs and sustain_contrast_ratio < 1.35)
    ):
        flags.append("SHEET_SUSTAIN_INVERSION")
        prescriptions.append(
            f"Wrong notes emphasized/sustained: {n_barline_bleed} weak pickup(s) bled across barlines into downbeats, "
            f"{chopped_long_pct:.1f}% of long sustains chopped early, sustain contrast={sustain_contrast_ratio:.2f}x (<1.35x). "
            "Shorten weak Beat-3 pickups with a crisp <SP> re-onset before repeated-pitch barlines and hold cadence notes."
        )
    if warble_split_ratio > 1.50 or n_split >= max(3, int(0.12 * n_int)):
        flags.append("SHEET_WARBLE_SPLITS")
        prescriptions.append(
            f"Dry vocal fractured into {len(active_est)} transcribed notes for {n_int} intended syllables "
            f"(split ratio={warble_split_ratio:.2f}x, {n_split} split syllables); reduce leaps and slow-motion drawls."
        )
    if mean_abs_t > 240.0:
        flags.append("SHEET_RHYTHMIC_DRIFT")
        prescriptions.append(
            f"Mean onset drift is {mean_abs_t:.0f} ms (>240 ms); author score strictly on beat-grid subdivisions with consistent pickups."
        )
    if missed_pct > 18.0:
        flags.append("SHEET_SWALLOWED_SYLLABLES")
        prescriptions.append(
            f"{missed_pct:.1f}% of intended syllables were swallowed/inaudible on dry-stem transcription."
        )

    verdict = "FAIL" if (
        ("SHEET_WRONG_NOTES" in flags and (is_major or interval_match_pct < 74.0))
        or ("SHEET_RED_NOTE_EXCESS" in flags)
        or ("SHEET_SUSTAIN_INVERSION" in flags)
        or ("SHEET_WARBLE_SPLITS" in flags and warble_split_ratio > 1.70)
        or len(flags) >= 2
    ) else ("WARN" if flags else "PASS")
    return SheetDiffReport(
        title=str(score.get("title", "Vocal Sheet Diff")),
        transcriber=transcriber,
        bpm=bpm,
        time_signature=ts,
        key_fifths=fifths,
        key_mode=key_mode,
        verdict=verdict,
        metrics={
            "n_intended": len(intended),
            "n_transcribed": len(active_est),
            "mirex_f1_140ms": mirex["f1"],
            "mirex_precision_140ms": mirex["precision"],
            "mirex_recall_140ms": mirex["recall"],
            "mirex_f1_250ms": mirex_wide["f1"],
            "pitch_match_pct": pitch_match_pct,
            "interval_match_pct": interval_match_pct,
            "global_bias_cents": global_bias_c,
            "wrong_pitch_pct": wrong_pitch_pct,
            "missed_pct": missed_pct,
            "red_note_pct": red_note_pct,
            "barline_bleed_count": n_barline_bleed,
            "chopped_long_sustain_pct": chopped_long_pct,
            "sustain_contrast_ratio": sustain_contrast_ratio,
            "warble_split_ratio": warble_split_ratio,
            "split_syllable_count": n_split,
            "median_abs_cents": med_abs_c,
            "pct_sour_gt50c": sour_pct,
            "mean_abs_timing_err_ms": mean_abs_t,
            "median_scoop_ms": med_scoop,
        },
        flags=flags,
        prescriptions=prescriptions,
        note_diffs=diffs,
        transcribed_notes=active_est,
    )


def _split_duration_divs(divs: int, divisions: int = 12) -> list[tuple[int, str, bool]]:
    """Decompose an integer duration in MusicXML divisions (12 = 1 quarter) into legal note types (dur, type, dotted)."""
    # Table sorted largest -> smallest for divisions=12 (quarter=12, eighth=6, 16th=3, triplet-8th=4)
    choices = [
        (4 * divisions, "whole", False),
        (3 * divisions, "half", True),
        (2 * divisions, "half", False),
        ((3 * divisions) // 2, "quarter", True),
        (divisions, "quarter", False),
        ((3 * divisions) // 4, "eighth", True),
        (divisions // 2, "eighth", False),
        (divisions // 3, "eighth", False),  # triplet handled cleanly if exact 4
        (divisions // 4, "16th", False),
    ]
    rem = max(1, int(divs))
    out: list[tuple[int, str, bool]] = []
    while rem > 0:
        picked = False
        for d_val, ntype, dotted in choices:
            if d_val == 4 and rem % 4 != 0:
                continue
            if rem >= d_val and d_val > 0:
                out.append((d_val, ntype, dotted))
                rem -= d_val
                picked = True
                break
        if not picked:
            out.append((rem, "16th", False))
            break
    return out


_SHARP_ORDER = ("F", "C", "G", "D", "A", "E", "B")
_FLAT_ORDER = ("B", "E", "A", "D", "G", "C", "F")


def _key_sig_alters(fifths: int) -> dict[str, int]:
    alters: dict[str, int] = {s: 0 for s in _SHARP_ORDER}
    if fifths > 0:
        for s in _SHARP_ORDER[:fifths]:
            alters[s] = 1
    elif fifths < 0:
        for s in _FLAT_ORDER[:-fifths]:
            alters[s] = -1
    return alters


def _append_note_xml(
    meas: ET.Element,
    *,
    midi: int | None,
    divs: int,
    divisions: int = 12,
    prefer_flats: bool = True,
    leading_tone_pc: int | None = None,
    bar_alters: dict[str, int] | None = None,
    lyric: str | None = None,
    color: str | None = None,
    note_id: str | None = None,
    tie_from_prev: bool = False,
    tie_to_next: bool = False,
) -> None:
    """Append one (or tied) MusicXML <note> elements totaling `divs` divisions."""
    pieces = _split_duration_divs(divs, divisions=divisions)
    for pi, (d_val, ntype, dotted) in enumerate(pieces):
        ne = ET.SubElement(meas, "note")
        if note_id and pi == 0:
            ne.set("id", note_id)
        if color and midi is not None:
            ne.set("color", color)
        acc_txt: str | None = None
        if midi is None:
            ET.SubElement(ne, "rest")
        else:
            step, alter, octv = _spell_midi(midi, prefer_flats=prefer_flats, leading_tone_pc=leading_tone_pc)
            pe = ET.SubElement(ne, "pitch")
            ET.SubElement(pe, "step").text = step
            if alter != 0:
                ET.SubElement(pe, "alter").text = str(alter)
            ET.SubElement(pe, "octave").text = str(octv)
            if bar_alters is not None and pi == 0 and not tie_from_prev:
                cur_a = bar_alters.get(step, 0)
                if alter != cur_a:
                    acc_txt = "sharp" if alter == 1 else ("flat" if alter == -1 else "natural")
                    bar_alters[step] = alter
        ET.SubElement(ne, "duration").text = str(d_val)
        has_stop = midi is not None and (pi > 0 or (pi == 0 and tie_from_prev))
        has_start = midi is not None and (pi < len(pieces) - 1 or (pi == len(pieces) - 1 and tie_to_next))
        if has_stop:
            ET.SubElement(ne, "tie", type="stop")
        if has_start:
            ET.SubElement(ne, "tie", type="start")
        ET.SubElement(ne, "type").text = ntype
        if dotted:
            ET.SubElement(ne, "dot")
        if acc_txt:
            ET.SubElement(ne, "accidental").text = acc_txt
        if d_val == divisions // 3:
            tm = ET.SubElement(ne, "time-modification")
            ET.SubElement(tm, "actual-notes").text = "3"
            ET.SubElement(tm, "normal-notes").text = "2"
        if has_stop or has_start:
            notations = ET.SubElement(ne, "notations")
            if has_stop:
                ET.SubElement(notations, "tied", type="stop")
            if has_start:
                ET.SubElement(notations, "tied", type="start")
        if lyric and pi == 0 and not tie_from_prev and midi is not None:
            le = ET.SubElement(ne, "lyric", number="1")
            ET.SubElement(le, "syllabic").text = "single"
            ET.SubElement(le, "text").text = lyric


def _fill_measure_events(
    meas: ET.Element,
    events: list[dict[str, Any]],
    *,
    bar_start_div: int,
    bar_divs: int,
    divisions: int = 12,
    prefer_flats: bool = True,
    leading_tone_pc: int | None = None,
    fifths: int = 0,
    chord_labels: dict[int, str] | None = None,
) -> None:
    """Quantize events onto [bar_start_div, bar_start_div + bar_divs] filling gaps with exact rests."""
    bar_end_div = bar_start_div + bar_divs
    labels = dict(chord_labels or {})
    bar_alters = _key_sig_alters(fifths)

    def _emit_label_at(pos_div: int) -> None:
        lbl = labels.pop(pos_div, None)
        if lbl:
            d_ch = ET.SubElement(meas, "direction", placement="above")
            dt_ch = ET.SubElement(d_ch, "direction-type")
            w_el = ET.SubElement(dt_ch, "words")
            w_el.set("font-weight", "bold")
            w_el.text = lbl

    def _emit_rest_segment(start_d: int, end_d: int) -> None:
        # Split rest at any intermediate chord label so chords align cleanly over beats
        pts = sorted(d for d in labels if start_d < d < end_d)
        c = start_d
        for p_d in pts:
            if p_d > c:
                _emit_label_at(c)
                _append_note_xml(meas, midi=None, divs=p_d - c, divisions=divisions)
                c = p_d
        if end_d > c:
            _emit_label_at(c)
            _append_note_xml(meas, midi=None, divs=end_d - c, divisions=divisions)

    cur = bar_start_div
    for ev in events:
        orig_s = int(ev["start_div"])
        orig_e = int(ev["end_div"])
        es = max(bar_start_div, orig_s)
        ee = min(bar_end_div, orig_e)
        if ee <= es:
            continue
        if es > cur:
            _emit_rest_segment(cur, es)
            cur = es
        elif es < cur:
            es = cur
            if ee <= es:
                continue
        _emit_label_at(es)
        _append_note_xml(
            meas,
            midi=ev["midi"],
            divs=ee - es,
            divisions=divisions,
            prefer_flats=prefer_flats,
            leading_tone_pc=leading_tone_pc,
            bar_alters=bar_alters,
            lyric=ev.get("lyric"),
            color=ev.get("color"),
            note_id=ev.get("id") if orig_s >= bar_start_div else None,
            tie_from_prev=(orig_s < bar_start_div),
            tie_to_next=(orig_e > bar_end_div),
        )
        cur = ee
    if cur < bar_end_div:
        _emit_rest_segment(cur, bar_end_div)


def build_diff_musicxml(
    score: dict[str, Any],
    diff_report: SheetDiffReport | None = None,
    *,
    singer_filter: str | None = None,
) -> str:
    """Serialize a 2- or 3-staff MusicXML 4.0 score (Intended Vocal, Performed Audited Vocal, Bass/Chords)."""
    divisions = 12  # Quarter note = 12 (supports 16ths=3, 8ths=6, triplet-8ths=4)
    bpm = float(score.get("bpm", 82.0))
    ts = str(score.get("time_signature", "4/4"))
    beats_num, beat_type = (int(ts.split("/")[0]), int(ts.split("/")[1])) if "/" in ts else (4, 4)
    beat_divs = max(1, (divisions * 4) // max(1, beat_type))  # 12 for x/4, 6 for x/8
    beat_sec = (60.0 / bpm) * (4.0 / max(1, beat_type))
    t0 = float(score.get("t0_sec", 0.50))
    bar_divs = beats_num * beat_divs
    fifths, key_mode, prefer_flats = _infer_key_signature(str(score.get("key", "")))
    leading_tone_pc: int | None = None
    if key_mode == "minor":
        first_k = str(score.get("key", "")).split("->")[0].split("/")[0].split("(")[0].strip()
        tok_k = first_k.split()[0] if first_k else ""
        root_k = tok_k[:2] if (len(tok_k) >= 2 and tok_k[1] in ("#", "b")) else tok_k[:1]
        if root_k in _ROOT_TO_PC:
            leading_tone_pc = (_ROOT_TO_PC[root_k] + 11) % 12

    intended = _extract_intended_notes(score, singer_filter=singer_filter)
    n_bars = int(score.get("n_bars", 0))
    if n_bars <= 0:
        last_sec = max((n["end_sec"] for n in intended), default=t0 + 4 * beat_sec)
        n_bars = max(4, int(math.ceil((last_sec - t0) / (beats_num * beat_sec))))

    # Decide vocal clef: G2 with octave-change -1 (treble-8vb) if median pitch < 60 (baritone/tenor)
    med_p = float(np.median([n["pitch"] for n in intended])) if intended else 60.0
    vocal_oct_change = -1 if med_p < 59.5 else 0

    # Quantize intended events onto divisions grid (snapping to nearest 3 divs = 16th note)
    def sec_to_div(sec: float) -> int:
        raw = ((sec - t0) / beat_sec) * beat_divs
        return max(0, int(round(raw / 3.0) * 3))

    p1_events: list[dict[str, Any]] = []
    for idx, n in enumerate(intended):
        if n.get("has_symbolic_grid"):
            sd = max(0, (int(n["bar"]) - 1) * bar_divs + int(round((float(n["beat"]) - 1.0) * beat_divs)))
            ed = sd + max(3, int(round(float(n["duration_beats"]) * beat_divs)))
        else:
            sd = sec_to_div(n["start_sec"])
            ed = max(sd + 3, sec_to_div(n["end_sec"]))
        p1_events.append({
            "start_div": sd, "end_div": ed, "midi": n["pitch"],
            "lyric": n["word"], "id": f"int_{idx + 1}",
        })

    # Quantize performed events (Staff 2) with exact color & cents/diff tags
    p2_events: list[dict[str, Any]] = []
    if diff_report is not None:
        # Match performed notes back to diff_report annotations for color & cents tags
        diffs = diff_report.note_diffs
        for idx, tn in enumerate(diff_report.transcribed_notes):
            sd = sec_to_div(tn.start_sec)
            ed = max(sd + 3, sec_to_div(tn.end_sec))
            # Find nearest overlapping NoteDiffRecord
            color, lbl = "#64748b", f"{tn.cents_offset:+.0f}c"
            best_d: NoteDiffRecord | None = None
            best_ov = 0.0
            for d in diffs:
                ov = min(d.start_sec + d.duration_sec, tn.end_sec) - max(d.start_sec, tn.start_sec)
                if ov > best_ov:
                    best_ov = ov
                    best_d = d
            if best_d is not None:
                color = best_d.color
                lbl = best_d.label if best_d.performed_midi == tn.midi else f"SPL({tn.cents_offset:+.0f}c)"
                if best_d.performed_midi != tn.midi:
                    color = "#dc2626"
            p2_events.append({
                "start_div": sd, "end_div": ed, "midi": tn.midi,
                "lyric": lbl, "color": color, "id": f"perf_{idx + 1}",
            })

    # Chord & bass events (supports 1 or 2+ chords per bar cleanly!)
    bass_evs: list[dict[str, Any]] = []
    chord_labels_by_bar: dict[int, dict[int, str]] = {}
    prev_chord_name = ""
    for ch in score.get("chords") or []:
        if not isinstance(ch, dict):
            continue
        cname = str(ch.get("name") or ch.get("chord") or ch.get("symbol") or "")
        raw_p = ch.get("pitches") or ch.get("midi_pitches") or []
        bass_m = int(ch.get("bass_midi", min(raw_p) if raw_p else 38))
        if "bar" in ch and "beat" in ch and "duration_beats" in ch:
            b_i = int(ch["bar"])
            sd = max(0, (b_i - 1) * bar_divs + int(round((float(ch["beat"]) - 1.0) * beat_divs)))
            ed = sd + max(beat_divs, int(round(float(ch["duration_beats"]) * beat_divs)))
        elif "bar" in ch:
            b_i = int(ch["bar"])
            sd = max(0, (b_i - 1) * bar_divs)
            ed = sd + bar_divs
        elif "start_sec" in ch:
            sd = sec_to_div(float(ch["start_sec"]))
            ed = sec_to_div(float(ch.get("end_sec", float(ch["start_sec"]) + beats_num * beat_sec)))
            ed = max(sd + beat_divs, ed)
            b_i = (sd // bar_divs) + 1
        else:
            continue
        bass_evs.append({"start_div": sd, "end_div": ed, "midi": bass_m, "lyric": cname})
        if cname and cname != prev_chord_name:
            chord_labels_by_bar.setdefault(b_i, {})[sd] = cname
            prev_chord_name = cname

    # Determine first & last active bar
    first_bar = 1
    last_bar = n_bars

    root_el = ET.Element("score-partwise", version="4.0")
    work = ET.SubElement(root_el, "work")
    raw_title = str(score.get("title", "Vocal Craft Audit Score"))
    ET.SubElement(work, "work-title").text = raw_title if len(raw_title) <= 52 else (raw_title[:49] + "...")
    ident = ET.SubElement(root_el, "identification")
    enc = ET.SubElement(ident, "encoding")
    ET.SubElement(enc, "software").text = "vocal-critic v3 (dogfood-vocals)"

    part_list = ET.SubElement(root_el, "part-list")
    parts_spec = [("P1", "Intended Vocal", "G", 2, vocal_oct_change, p1_events)]
    if diff_report is not None:
        parts_spec.append(("P2", "Performed Vocal (Audited)", "G", 2, vocal_oct_change, p2_events))
    if bass_evs:
        parts_spec.append(("P3", "Bass / Chords", "F", 4, 0, bass_evs))

    for pid_s, pname, _, _, _, _ in parts_spec:
        sp = ET.SubElement(part_list, "score-part", id=pid_s)
        ET.SubElement(sp, "part-name").text = pname

    swing_ratio = float(score.get("swing_ratio", 1.0) or 1.0)
    for pid_s, _, clef_sign, clef_line, oct_chg, evs in parts_spec:
        part_el = ET.SubElement(root_el, "part", id=pid_s)
        for b_i in range(first_bar, last_bar + 1):
            meas = ET.SubElement(part_el, "measure", number=str(b_i))
            if b_i == first_bar:
                attr = ET.SubElement(meas, "attributes")
                ET.SubElement(attr, "divisions").text = str(divisions)
                ke = ET.SubElement(attr, "key")
                ET.SubElement(ke, "fifths").text = str(fifths)
                ET.SubElement(ke, "mode").text = key_mode
                te = ET.SubElement(attr, "time")
                ET.SubElement(te, "beats").text = str(beats_num)
                ET.SubElement(te, "beat-type").text = str(beat_type)
                ce = ET.SubElement(attr, "clef")
                ET.SubElement(ce, "sign").text = clef_sign
                ET.SubElement(ce, "line").text = str(clef_line)
                if oct_chg != 0:
                    ET.SubElement(ce, "clef-octave-change").text = str(oct_chg)
                if pid_s == "P1":
                    d_el = ET.SubElement(meas, "direction", placement="above")
                    dt = ET.SubElement(d_el, "direction-type")
                    w_bpm = ET.SubElement(dt, "words")
                    w_bpm.set("font-weight", "bold")
                    swing_tag = " (Swing feel)" if swing_ratio > 1.05 else ""
                    w_bpm.text = f"Tempo: {int(round(bpm))} BPM{swing_tag}"
                    ET.SubElement(d_el, "sound", tempo=str(round(bpm, 2)))

            b_start = (b_i - 1) * bar_divs
            b_end = b_start + bar_divs
            bar_evs = [e for e in evs if e["end_div"] > b_start and e["start_div"] < b_end]
            _fill_measure_events(
                meas, bar_evs,
                bar_start_div=b_start, bar_divs=bar_divs,
                divisions=divisions, prefer_flats=prefer_flats,
                leading_tone_pc=leading_tone_pc,
                fifths=fifths,
                chord_labels=chord_labels_by_bar.get(b_i) if pid_s == "P1" else None,
            )

    xml_body = ET.tostring(root_el, encoding="unicode")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" '
        '"http://www.musicxml.org/dtds/partwise.dtd">\n'
        + xml_body
        + "\n"
    )


def _validate_output_stem(stem: str) -> str:
    """Validate that an output filename stem is a single safe path component."""
    if not isinstance(stem, str) or not stem:
        raise ValueError("Output stem must be a non-empty single filename component.")
    if "\x00" in stem:
        raise ValueError("Output stem must not contain NUL bytes.")
    if "/" in stem or "\\" in stem:
        raise ValueError(f"Output stem {stem!r} must not contain path separators.")
    if stem in (".", ".."):
        raise ValueError(f"Output stem {stem!r} must not be a relative directory segment.")
    p = Path(stem)
    if p.is_absolute() or p.name != stem:
        raise ValueError(f"Output stem {stem!r} must be a single relative filename component.")
    return stem


def _ensure_within_dir(base_dir: Path, target: Path) -> Path:
    """Verify that the resolved target path stays inside resolved base_dir."""
    resolved_target = target.resolve()
    if not resolved_target.is_relative_to(base_dir):
        raise ValueError(
            f"Refusing to write output outside out_dir: {resolved_target} is not within {base_dir}"
        )
    return target


def engrave_musicxml(
    musicxml_str: str,
    out_dir: Path | str,
    stem: str = "audit_sheet",
    *,
    title: str = "",
    subtitle: str = "",
    render_png: bool = True,
    page_width: int = 2200,
    scale: int = 42,
) -> dict[str, Any]:
    """Engrave MusicXML into publication-grade SVG(s), timemap.json, and optional PNG(s) via Verovio + resvg-py."""
    import html as _html
    import re as _re

    stem = _validate_output_stem(stem)
    od = Path(out_dir)
    od.mkdir(parents=True, exist_ok=True)
    base_dir = od.resolve()
    xml_path = _ensure_within_dir(base_dir, od / f"{stem}.musicxml")
    xml_path.write_text(musicxml_str, encoding="utf-8")

    result: dict[str, Any] = {
        "musicxml_path": str(xml_path),
        "svg_paths": [],
        "png_paths": [],
        "timemap_path": None,
        "page_count": 0,
        "engraver": "musicxml_only",
    }
    try:
        import verovio
    except ImportError:
        return result

    tk = verovio.toolkit()
    tk.setOptions({
        "pageWidth": page_width,
        "pageHeight": 2970,
        "pageMarginLeft": 75,
        "pageMarginRight": 75,
        "pageMarginTop": 215 if title else 75,
        "pageMarginBottom": 65,
        "scale": scale,
        "adjustPageHeight": True,
        "footer": "none",
        "header": "none",
        "breaks": "auto",
        "svgViewBox": True,
        "svgHtml5": False,
    })
    tk.loadData(musicxml_str)
    n_pages = int(tk.getPageCount())
    result["page_count"] = n_pages
    result["engraver"] = f"verovio-{tk.getVersion()}"

    # Export exact playhead timemap for Listening Review Studio sync
    timemap_raw = tk.renderToTimemap({"includeMeasures": True, "includeRests": False})
    tm_path = _ensure_within_dir(base_dir, od / f"{stem}_timemap.json")
    tm_text = timemap_raw if isinstance(timemap_raw, str) else json.dumps(timemap_raw, indent=2)
    tm_path.write_text(tm_text, encoding="utf-8")
    result["timemap_path"] = str(tm_path)

    resvg_mod = None
    if render_png:
        try:
            import resvg_py
            resvg_mod = resvg_py
        except ImportError:
            resvg_mod = None

    for p_idx in range(1, n_pages + 1):
        svg_str = tk.renderToSVG(p_idx)
        svg_str = svg_str.replace("<svg ", '<svg style="background:#ffffff" ', 1)
        vb_m = _re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', svg_str)
        vb_w = float(vb_m.group(1)) if vb_m else float(page_width * scale / 100.0)
        t_fs = max(12.0, min(28.0, vb_w * 0.022))
        s_fs = max(8.5, min(15.0, vb_w * 0.0115))
        t_y = round(t_fs * 1.45, 1)
        s_y = round(t_y + s_fs * 1.55, 1)
        header_svg = '<rect width="100%" height="100%" fill="#ffffff"/>'
        if title and p_idx == 1:
            t_esc = _html.escape(title)
            s_esc = _html.escape(subtitle)
            header_svg += (
                f'<text x="{vb_w * 0.5:.1f}" y="{t_y}" text-anchor="middle" '
                f'font-family="Segoe UI,Arial,sans-serif" font-size="{t_fs:.1f}" font-weight="700" fill="#0f172a">{t_esc}</text>'
            )
            if s_esc:
                header_svg += (
                    f'<text x="{vb_w * 0.5:.1f}" y="{s_y}" text-anchor="middle" '
                    f'font-family="Consolas,monospace" font-size="{s_fs:.1f}" fill="#475569">{s_esc}</text>'
                )
        gt_pos = svg_str.find(">")
        if gt_pos != -1:
            svg_str = svg_str[: gt_pos + 1] + header_svg + svg_str[gt_pos + 1 :]
        suffix = f"_p{p_idx}" if n_pages > 1 else ""
        svg_p = _ensure_within_dir(base_dir, od / f"{stem}{suffix}.svg")
        svg_p.write_text(svg_str, encoding="utf-8")
        result["svg_paths"].append(str(svg_p))

        if resvg_mod is not None:
            png_bytes = resvg_mod.svg_to_bytes(svg_string=svg_str)
            png_p = _ensure_within_dir(base_dir, od / f"{stem}{suffix}.png")
            png_p.write_bytes(png_bytes)
            result["png_paths"].append(str(png_p))

    return result


def run_sheet_diff_audit(
    *,
    vocal_wav: Path | str,
    score: dict[str, Any],
    out_dir: Path | str | None = None,
    stem: str = "audit_sheet",
    singer_filter: str | None = None,
    use_basic_pitch: bool = True,
    use_fcpe: bool = True,
    render_png: bool = True,
) -> SheetDiffReport:
    """Full end-to-end Intended-vs-Performed Sheet-Music Diff & Engraving entrypoint."""
    stem = _validate_output_stem(stem)
    transcribed, f0_10ms, t_name = transcribe_vocal_stem(
        vocal_wav, use_basic_pitch=use_basic_pitch, use_fcpe=use_fcpe,
    )
    report = align_and_score_diff(
        score=score,
        transcribed=transcribed,
        f0_10ms=f0_10ms,
        singer_filter=singer_filter,
        transcriber=t_name,
    )
    if out_dir is not None:
        mxml = build_diff_musicxml(score, report, singer_filter=singer_filter)
        m = report.metrics
        sub = (
            f"Verdict: {report.verdict} | ivMatch={m['interval_match_pct']}% | "
            f"pitchMatch={m['pitch_match_pct']}% | red={m['red_note_pct']}% | "
            f"bleed={m['barline_bleed_count']} | sustain={m['sustain_contrast_ratio']:.2f}x | "
            f"med|c|={m['median_abs_cents']}c | split={m['warble_split_ratio']:.2f}x"
        )
        eng = engrave_musicxml(
            mxml, out_dir, stem=stem, title=report.title, subtitle=sub, render_png=render_png,
        )
        report.musicxml_path = eng["musicxml_path"]
        report.svg_paths = eng["svg_paths"]
        report.png_paths = eng["png_paths"]
        report.timemap_path = eng["timemap_path"]
        base_dir = Path(out_dir).resolve()
        diff_path = _ensure_within_dir(base_dir, Path(out_dir) / f"{stem}_diff.json")
        diff_path.write_text(
            json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8",
        )
    return report
