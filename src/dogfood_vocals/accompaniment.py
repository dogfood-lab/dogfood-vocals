"""Genre-agnostic $0 acoustic accompaniment & bare-melody preview renderer for dogfood-vocals.

Supports four clean pedagogical & concert styles (zero jazz drums/swing unless requested):
  - `piano_ballad`: Acoustic Salamander Concert Grand (or pure-NumPy grand fallback) + warm bass root
  - `studio_piano_bass`: Gospel/Soul Concert Grand + acoustic pizzicato upright double bass duo (zero drums)
  - `arpeggio_68`: Rolling 6/8 broken-chord acoustic accompaniment (ideal for House of the Rising Sun, etc.)
  - `drone_and_guide`: Sustained warm cello/organ tonic drone + gentle piano guide (Bel Canto drills M01-M06)
"""

from __future__ import annotations

import math
from pathlib import Path
import re
from typing import Any
import wave

import numpy as np
from scipy.signal import butter, sosfilt

from .salamander_piano import PianoNote, SalamanderGrandSampler, default_salamander_dir
from .upright_bass import BassNote, peaking_eq_sos, render_upright_bass

SAMPLE_RATE = 44_100
_SALAMANDER_SINGLETON: SalamanderGrandSampler | None = None


def _get_salamander() -> SalamanderGrandSampler:
    global _SALAMANDER_SINGLETON
    if _SALAMANDER_SINGLETON is None:
        _SALAMANDER_SINGLETON = SalamanderGrandSampler()
    return _SALAMANDER_SINGLETON


_NOTE_TO_PC: dict[str, int] = {
    "C": 0, "B#": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3,
    "E": 4, "FB": 4, "E#": 5, "F": 5, "F#": 6, "GB": 6, "G": 7,
    "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11, "CB": 11,
}
_KEY_ROOT_RE = re.compile(r"^\s*([A-Ga-g](?:[#b])?)")
_MAJOR_SCALE_IVS = (0, 2, 4, 5, 7, 9, 11)
_MINOR_SCALE_IVS = (0, 2, 3, 5, 7, 8, 10)
_DORIAN_SCALE_IVS = (0, 2, 3, 5, 7, 9, 10)
_MIXOLYDIAN_SCALE_IVS = (0, 2, 4, 5, 7, 9, 10)


def _resolve_score_scale_pcs(score: dict[str, Any]) -> frozenset[int] | None:
    """Resolve diatonic pitch classes (0..11) from score key/mode (Motif scales.ts invariant)."""
    key_txt = str(score.get("key") or "").strip()
    if not key_txt:
        return None
    m = _KEY_ROOT_RE.match(key_txt)
    if not m:
        return None
    tonic = _NOTE_TO_PC.get(m.group(1).upper())
    if tonic is None:
        return None
    mode_txt = f"{key_txt} {score.get('mode') or ''}".lower()
    if "dorian" in mode_txt:
        ivs = _DORIAN_SCALE_IVS
    elif "mixolydian" in mode_txt:
        ivs = _MIXOLYDIAN_SCALE_IVS
    elif any(tok in mode_txt for tok in ("minor", "min", "aeolian")):
        ivs = _MINOR_SCALE_IVS
    else:
        ivs = _MAJOR_SCALE_IVS
    return frozenset((tonic + iv) % 12 for iv in ivs)


def _parse_chord_root_pc(chord: dict[str, Any], fallback_pc: int) -> int:
    """Parse chord root pitch class separately from slash-chord bass (Motif chords.ts invariant)."""
    sym = str(chord.get("symbol") or chord.get("name") or chord.get("chord") or "").strip()
    if sym:
        base = sym.split("/", 1)[0].strip()
        m = _KEY_ROOT_RE.match(base)
        if m:
            pc = _NOTE_TO_PC.get(m.group(1).upper())
            if pc is not None:
                return pc
    return int(fallback_pc) % 12


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _fit_midi_range(midi: int, lo: int, hi: int) -> int:
    """Fold MIDI note by octaves into [lo, hi] WITHOUT ever altering pitch class."""
    m = int(midi)
    while m < lo:
        m += 12
    while m > hi:
        m -= 12
    if m < lo:
        # Only possible if hi - lo < 11: pick the nearest octave preserving pitch class
        return m + 12 if (m + 12 - hi) <= (lo - m) else m
    return m


def _diatonic_approach_midi(
    cur_midi: int,
    target_midi: int,
    scale_pcs: frozenset[int] | None,
    lo: int,
    hi: int,
) -> int:
    """Choose a strictly diatonic stepwise bass approach note toward target_midi."""
    if scale_pcs is None:
        step = -1 if target_midi > cur_midi else 1
        return _fit_midi_range(target_midi + step, lo, hi)
    # Prefer stepwise diatonic neighbor (1 or 2 semitones) in the direction of motion
    pref_offsets = (-1, -2, 1, 2) if target_midi > cur_midi else (1, 2, -1, -2)
    for off in pref_offsets:
        cand = target_midi + off
        if (cand % 12) in scale_pcs and cand != cur_midi and lo <= cand <= hi:
            return cand
    for off in pref_offsets:
        cand = _fit_midi_range(target_midi + off, lo, hi)
        if (cand % 12) in scale_pcs and cand != cur_midi:
            return cand
    return cur_midi


def _velocity_arc_scale(t_norm: float, *, arrangement_arc: str = "pyramid") -> float:
    """Dynamic verse/climax velocity arc.

    - ``pyramid`` (default, gospel/hymn): sparse V1 (0.74) -> V2 bass entry (0.94) -> V3 lift (1.14) -> V4 climax (1.24).
    - ``homecoming_ballad`` (PAT-033): intimate V1 (0.74) -> warm V2 (0.92) -> V3/Bridge climax (1.12) -> tender V4 pullback (0.84).
    """
    if t_norm < 0.28:
        return 0.74
    if t_norm < 0.54:
        return 0.92 if arrangement_arc == "homecoming_ballad" else 0.94
    if t_norm < 0.78:
        return 1.12 if arrangement_arc == "homecoming_ballad" else 1.14
    return 0.84 if arrangement_arc == "homecoming_ballad" else 1.24


def _clamp_vel(vel: float) -> int:
    return max(1, min(127, int(round(vel))))


def _apply_piano_studio_eq(stereo: np.ndarray, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Glass-clear studio separation on the piano bus for upright bass + center vocal pocket.

    Applies:
      - 120 Hz 2nd-order high-pass filter (clears 55-120 Hz wood foundation for upright bass)
      - -2.5 dB @ 250 Hz mud carve
      - -2.2 dB @ 1800 Hz vocal-pocket carve
    """
    if stereo.shape[0] == 0:
        return stereo
    nyq = 0.5 * sr
    sos_hp = butter(2, min(0.45 * sr, 120.0) / nyq, btype="high", output="sos")
    sos_mud = peaking_eq_sos(250.0, -2.5, 1.4, sr)
    sos_vox = peaking_eq_sos(1800.0, -2.2, 1.6, sr)
    out = np.empty_like(stereo, dtype=np.float64)
    for ch in range(stereo.shape[1]):
        x = sosfilt(sos_hp, stereo[:, ch])
        x = sosfilt(sos_mud, x)
        x = sosfilt(sos_vox, x)
        out[:, ch] = x
    return out


def _detect_stanza_spans(score: dict[str, Any], total_sec: float) -> list[tuple[int, float, float]]:
    """Return sorted ``(stanza_idx, start_sec, end_sec)`` spans for multi-verse scores."""
    import re

    pid_re = re.compile(r"^[vs](\d+)_p\d+", re.IGNORECASE)
    buckets: dict[int, list[tuple[float, float]]] = {}
    for ph in score.get("phrases") or []:
        if str(ph.get("role", "solo")) == "harmony_support":
            continue
        pid = str(ph.get("pid") or "")
        m = pid_re.match(pid)
        if m is None:
            continue
        s_num = int(m.group(1))
        st = float(ph.get("start_sec", 0.0))
        en = float(ph.get("end_sec", st))
        buckets.setdefault(s_num, []).append((st, en))
    if len(buckets) < 2:
        return []
    ordered_keys = sorted(buckets.keys())
    spans: list[tuple[int, float, float]] = []
    starts = [min(s for s, _ in buckets[k]) if i > 0 else 0.0 for i, k in enumerate(ordered_keys)]
    for i in range(len(ordered_keys)):
        st = starts[i]
        en = starts[i + 1] if i + 1 < len(ordered_keys) else total_sec
        spans.append((i, st, en))
    return spans


def _stanza_index_for_time(t: float, spans: list[tuple[int, float, float]]) -> int:
    for idx, st, en in spans:
        if t < en or idx == len(spans) - 1:
            return idx
    return 0


def build_studio_piano_bass_events(
    score: dict[str, Any],
    *,
    seed: int = 2026,
    stanza_pyramid: bool = True,
    tail_sec: float = 4.5,
    arrangement_arc: str = "pyramid",
) -> tuple[list[PianoNote], list[BassNote]]:
    """Build Gospel/Soul Concert Grand + acoustic upright bass duo events (zero drums).

    Separates registers cleanly:
      - Upright bass: roots strictly in MIDI 33..46, entering from bar 2 (or Verse 2
        when ``stanza_pyramid=True`` on multi-verse scores) with beat-3 walking/approach tones.
      - Piano left hand: lifted into warm open-fifth tenor range (MIDI 43..55).
      - Piano right hand: rolled add9 voicings with flowing 3/4 or 4/4 beat-2 inner
        pulses, V3 lifted register/arpeggio movement, V4 climax chord roll, and tender
        3-note cadence answer fills during phrase endings.
    """
    rng = np.random.default_rng(seed)
    bpm = float(score.get("bpm", 78.0))
    ts = str(score.get("time_signature", "4/4"))
    beats_num, beat_type = (int(ts.split("/")[0]), int(ts.split("/")[1])) if "/" in ts else (4, 4)
    beat_sec = (60.0 / bpm) * (4.0 / beat_type)
    bar_sec = beats_num * beat_sec
    total_sec = float(score.get("total_sec", 30.0))
    eff_tail_sec = max(0.0, float(tail_sec))

    chords = list(score.get("chords") or [])
    scale_pcs = _resolve_score_scale_pcs(score)
    stanza_spans = _detect_stanza_spans(score, total_sec) if stanza_pyramid else []
    use_pyramid = bool(stanza_spans)

    piano_notes: list[PianoNote] = []
    bass_notes: list[BassNote] = []

    def _jitter(t: float) -> float:
        return max(0.0, t + float(rng.uniform(-0.011, 0.011)))

    def _vel_human(v: float) -> int:
        return _clamp_vel(v + float(rng.uniform(-4.0, 4.0)))

    is_homecoming = str(arrangement_arc).lower() == "homecoming_ballad"

    for idx, ch in enumerate(chords):
        st = float(ch["start_sec"])
        en = float(ch["end_sec"])
        raw_dur = max(0.25, en - st)
        dur = (
            raw_dur + min(eff_tail_sec * 0.75, 3.0)
            if (idx == len(chords) - 1 and eff_tail_sec > 0.0)
            else raw_dur
        )
        t_norm = max(0.0, min(1.0, st / max(1e-6, total_sec)))
        arc = _velocity_arc_scale(t_norm, arrangement_arc="homecoming_ballad" if is_homecoming else "pyramid")
        stanza_idx = _stanza_index_for_time(st, stanza_spans) if use_pyramid else 1
        in_homecoming_v4 = is_homecoming and use_pyramid and stanza_idx >= 3

        raw_bm = int(ch.get("bass_midi", min(ch.get("pitches", [43]))))
        bass_root = _fit_midi_range(raw_bm, 33, 46)
        bass_pc = raw_bm % 12
        chord_root_pc = _parse_chord_root_pc(ch, bass_pc)
        raw_voicings = sorted(
            int(m) for m in (ch.get("voicing_midis") or [m for m in ch.get("pitches", []) if m != raw_bm])
        )
        if not raw_voicings:
            raw_voicings = [raw_bm + 12, raw_bm + 16, raw_bm + 19]

        bar_num = ch.get("bar")
        in_bar_one = (int(bar_num) == 1) if bar_num is not None else (st < bar_sec - 0.05)
        allow_bass = (stanza_idx >= 1) if use_pyramid else (not in_bar_one)

        # 1) Piano left hand: full-octave MIDI 48..59 (C3..B3) when bass is active, zero pitch-class corruption
        lh_lo, lh_hi = (48, 59) if allow_bass else (43, 54)
        lh_root = _fit_midi_range(raw_bm, lh_lo, lh_hi)
        lh_partner: int | None = None
        if bass_pc != chord_root_pc:
            # Slash chord (e.g. E/G#, A/C#, D/A): pair bass with chord root above it
            cand_root = lh_root + ((chord_root_pc - bass_pc) % 12)
            if cand_root > lh_root and cand_root <= lh_hi + 7:
                lh_partner = cand_root
        if lh_partner is None:
            fifth_up = lh_root + 7
            fifth_ok = scale_pcs is None or ((fifth_up % 12) in scale_pcs)
            if fifth_ok and fifth_up <= lh_hi + 4:
                lh_partner = fifth_up
            else:
                # Fall back to the lowest chord tone above lh_root from the chord's own voicing
                for vm in raw_voicings:
                    cand = _fit_midi_range(vm, lh_root + 3, lh_root + 14)
                    if cand > lh_root and (scale_pcs is None or (cand % 12) in scale_pcs):
                        lh_partner = cand
                        break
        lh_voicing = sorted((lh_root, lh_partner)) if lh_partner is not None else [lh_root]
        lh_vel = _vel_human((44 if (use_pyramid and (stanza_idx == 0 or in_homecoming_v4)) else 48) * arc)
        lh_notes_this = lh_voicing[:1] if (use_pyramid and (stanza_idx == 0 or in_homecoming_v4)) else lh_voicing
        for im, lm in enumerate(lh_notes_this):
            piano_notes.append(PianoNote(_jitter(st + 0.014 * im), dur * 0.90, lm, lh_vel))

        # 2) Piano right hand: rolled diatonic add9 voicings using chord_root_pc (never slash bass or muddy clusters!)
        ch_sym_low = str(ch.get("symbol") or ch.get("name") or ch.get("chord") or "").lower()
        skip_add9 = any(tok in ch_sym_low for tok in ("7", "sus", "dim", "aug"))
        rh_voicing: list[int] = []
        seen_pcs: set[int] = set()
        for vm in raw_voicings:
            placed = _fit_midi_range(vm, 55, 74)
            if placed % 12 not in seen_pcs:
                rh_voicing.append(placed)
                seen_pcs.add(placed % 12)
        ninth_pc = (chord_root_pc + 2) % 12
        ninth_in_scale = scale_pcs is None or (ninth_pc in scale_pcs)
        if not skip_add9 and ninth_in_scale and ninth_pc not in seen_pcs:
            ninth_midi = 64 + ((ninth_pc - 64) % 12)
            ninth_midi = min(76, ninth_midi)
            # Only add color 9th in upper-mid air (>= E4) with >= 2 semitones clearance from all RH voices
            if ninth_midi >= 64 and all(abs(ninth_midi - v) >= 2 for v in rh_voicing):
                rh_voicing.append(ninth_midi)
        rh_voicing = sorted(rh_voicing)[:4]

        # V1 sparse piano-only (3 voices max), V3 lifted register/arpeggio, V4 climax roll (or tender pullback in homecoming_ballad)
        if use_pyramid and (stanza_idx == 0 or in_homecoming_v4):
            rh_voicing = rh_voicing[:3]
        elif use_pyramid and stanza_idx == 2:
            rh_voicing = [min(79, v + (12 if v < 64 else 0)) for v in rh_voicing]
            rh_voicing = sorted(rh_voicing)

        rh_base_vel = (45 if (use_pyramid and (stanza_idx == 0 or in_homecoming_v4)) else 50) * arc
        roll_step = 0.036 if (use_pyramid and stanza_idx >= 3) else 0.026
        for im, vm in enumerate(rh_voicing):
            vel_v = _vel_human(rh_base_vel + (4 if (use_pyramid and stanza_idx >= 3 and not in_homecoming_v4) else (3 if im == len(rh_voicing) - 1 else 0)))
            piano_notes.append(PianoNote(_jitter(st + roll_step * im), dur * 0.88, vm, vel_v))

        # 3) Living waltz/ballad momentum (skip busy pulses in sparse V1 and tender homecoming V4)
        if not (use_pyramid and (stanza_idx == 0 or in_homecoming_v4)) and beats_num >= 3 and dur >= 2.2 * beat_sec:
            inner_voices = rh_voicing[:2] if len(rh_voicing) >= 2 else rh_voicing
            pulse_t = st + beat_sec
            if pulse_t < en - 0.18:
                pulse_dur = max(0.24, min(beat_sec * 1.35, en - pulse_t - 0.04))
                pulse_vel = _clamp_vel(38 * arc)
                for im, vm in enumerate(inner_voices):
                    piano_notes.append(PianoNote(_jitter(pulse_t + 0.010 * im), pulse_dur, vm, pulse_vel))
            # Verse 2 (stanza_idx == 1): soft beat-3 tenor/inner glue note in 3/4 for continuous pulse
            if use_pyramid and stanza_idx == 1 and beats_num == 3 and rh_voicing:
                b3_t = st + 2.0 * beat_sec
                if b3_t < en - 0.14:
                    glue_note = inner_voices[-1] if inner_voices else rh_voicing[0]
                    piano_notes.append(
                        PianoNote(_jitter(b3_t), max(0.22, en - b3_t - 0.04), glue_note, _clamp_vel(34 * arc))
                    )
            # Verse 3 (stanza_idx == 2): lush rolling 8th-note broken piano arpeggio across 1.5, 2.0, 2.5, 3.0
            if use_pyramid and stanza_idx == 2 and rh_voicing:
                arp_pattern = (
                    [rh_voicing[0], rh_voicing[min(1, len(rh_voicing) - 1)], rh_voicing[-1], rh_voicing[min(1, len(rh_voicing) - 1)]]
                )
                for step_i, beat_off in enumerate((0.5, 1.0, 1.5, 2.0)):
                    arp_t = st + beat_off * beat_sec
                    if arp_t < en - 0.10:
                        arp_dur = max(0.18, min(0.85 * beat_sec, en - arp_t - 0.03))
                        arp_vel = _clamp_vel((36 + (3 if step_i in (1, 2) else 0)) * arc)
                        piano_notes.append(PianoNote(_jitter(arp_t), arp_dur, min(81, arp_pattern[step_i]), arp_vel))
            elif use_pyramid and stanza_idx >= 3 and rh_voicing:
                arp_t = st + 2.0 * beat_sec
                if arp_t < en - 0.14:
                    top_note = min(81, rh_voicing[-1])
                    piano_notes.append(
                        PianoNote(_jitter(arp_t), max(0.20, en - arp_t - 0.04), top_note, _clamp_vel(40 * arc))
                    )
            # Gentle secondary shimmer on beat 4 for full 4/4 bars
            if beats_num == 4 and dur >= 3.6 * beat_sec:
                p4_t = st + 3.0 * beat_sec
                if p4_t < en - 0.15 and inner_voices:
                    piano_notes.append(
                        PianoNote(_jitter(p4_t), max(0.20, en - p4_t - 0.04), inner_voices[-1], _clamp_vel(34 * arc))
                    )

        # 4) Warm acoustic upright bass with walking counter-motion from Verse 2 onward
        if allow_bass:
            bass_vel = _clamp_vel(74 * arc)
            do_walk = (dur >= 2.2 * beat_sec) and (idx + 1 < len(chords))
            if do_walk:
                walk_t = st + 2.0 * beat_sec
                pass_t = st + beat_sec
                do_v3_passing = use_pyramid and stanza_idx == 2 and dur >= 2.8 * beat_sec and pass_t < walk_t - 0.16
                if walk_t < en - 0.20:
                    if do_v3_passing:
                        r_dur = max(0.22, (pass_t - st) * 0.92)
                        bass_notes.append(BassNote(_jitter(st), r_dur, bass_root, bass_vel))
                        fifth_cand = _fit_midi_range(bass_root + 7 if bass_root + 7 <= 46 else bass_root - 5, 33, 46)
                        if scale_pcs is not None and (fifth_cand % 12) not in scale_pcs:
                            fifth_cand = _fit_midi_range(36 + chord_root_pc, 33, 46)
                        p_dur = max(0.20, (walk_t - pass_t) * 0.92)
                        bass_notes.append(BassNote(_jitter(pass_t), p_dur, fifth_cand, _clamp_vel(60 * arc)))
                    else:
                        root_dur = max(0.25, (walk_t - st) * 0.92)
                        bass_notes.append(BassNote(_jitter(st), root_dur, bass_root, bass_vel))

                    next_raw = int(chords[idx + 1].get("bass_midi", bass_root))
                    next_root = _fit_midi_range(next_raw, 33, 46)
                    if next_root != bass_root:
                        approach = _diatonic_approach_midi(bass_root, next_root, scale_pcs, 33, 46)
                    else:
                        fifth_cand = _fit_midi_range(bass_root + 7 if bass_root + 7 <= 46 else bass_root - 5, 33, 46)
                        if scale_pcs is not None and (fifth_cand % 12) not in scale_pcs:
                            fifth_cand = _fit_midi_range(36 + chord_root_pc, 33, 46)
                        approach = fifth_cand
                    walk_dur = max(0.22, (en - walk_t) * 0.90)
                    bass_notes.append(BassNote(_jitter(walk_t), walk_dur, approach, _clamp_vel(62 * arc)))
                else:
                    bass_notes.append(BassNote(_jitter(st), dur * 0.90, bass_root, bass_vel))
            else:
                bass_notes.append(BassNote(_jitter(st), dur * 0.90, bass_root, bass_vel))

    # 5) Sparse, non-repetitive cadence answer fills ONLY at stanza boundaries / wide breathing gaps (PAT-033)
    solo_phrases = [
        ph
        for ph in (score.get("phrases") or [])
        if str(ph.get("role", "solo")) != "harmony_support" and ph.get("end_sec") is not None
    ]
    solo_phrases.sort(key=lambda p: float(p["end_sec"]))
    fill_count = 0
    for pi, ph in enumerate(solo_phrases):
        if pi + 1 >= len(solo_phrases):
            continue
        ph_end = float(ph["end_sec"])
        next_start = float(solo_phrases[pi + 1]["start_sec"])
        gap = next_start - ph_end
        if gap < 0.75:
            continue
        cur_stanza = _stanza_index_for_time(ph_end, stanza_spans) if use_pyramid else 0
        next_stanza = _stanza_index_for_time(next_start, stanza_spans) if use_pyramid else 0
        is_stanza_turn = use_pyramid and (next_stanza != cur_stanza)
        is_wide_dramatic_gap = gap >= 1.35 and (pi % 4 == 3 or (len(solo_phrases) <= 4 and pi == 0))
        if not (is_stanza_turn or is_wide_dramatic_gap):
            continue
        # Find active chord near the phrase ending
        active_ch = None
        for ch in chords:
            if float(ch["start_sec"]) <= ph_end + 0.05 <= float(ch["end_sec"]) + 0.05:
                active_ch = ch
                break
        if active_ch is None and chords:
            active_ch = chords[-1]
        if active_ch is None:
            continue

        raw_bm = int(active_ch.get("bass_midi", 43))
        fill_root_pc = _parse_chord_root_pc(active_ch, raw_bm % 12)
        v_tones = sorted(
            _fit_midi_range(int(m), 60, 79)
            for m in (active_ch.get("voicing_midis") or [raw_bm + 12, raw_bm + 16, raw_bm + 19])
        )
        fill_ninth_pc = (fill_root_pc + 2) % 12
        if scale_pcs is None or fill_ninth_pc in scale_pcs:
            mid_fill = _fit_midi_range(60 + fill_ninth_pc, 64, 79)
        elif len(v_tones) >= 2:
            mid_fill = v_tones[len(v_tones) // 2]
        else:
            mid_fill = v_tones[0]
        top_tone = v_tones[-1] if len(v_tones) >= 2 else min(79, v_tones[0] + 12)
        # Rotate across 3 natural musical answer shapes so no two fills sound mechanically stamped
        motif_idx = fill_count % 3
        if motif_idx == 0:
            fill_pitches = [v_tones[0], mid_fill, top_tone]       # gentle ascending lift
        elif motif_idx == 1:
            fill_pitches = [top_tone, mid_fill, v_tones[0]]       # tender descending sigh
        else:
            fill_pitches = [mid_fill, top_tone, v_tones[0]]       # lyrical arch answer
        fill_count += 1

        t_norm = max(0.0, min(1.0, ph_end / max(1e-6, total_sec)))
        arc = _velocity_arc_scale(t_norm, arrangement_arc="homecoming_ballad" if is_homecoming else "pyramid")
        step_sec = min(0.36, max(0.18, (gap - 0.22) / 3.4))
        fill_start = ph_end + 0.12
        for fi, fp in enumerate(fill_pitches):
            ft = fill_start + fi * step_sec
            if ft >= next_start - 0.14 or ft >= total_sec - 0.08:
                break
            fdur = max(0.22, step_sec * (1.8 if fi == len(fill_pitches) - 1 else 1.2))
            fvel = _vel_human((40 + 2 * fi) * arc)
            piano_notes.append(PianoNote(_jitter(ft), fdur, fp, fvel))

    return piano_notes, bass_notes




def _chord_tone_pcs(chord: dict[str, Any], root_pc: int) -> list[int]:
    """Derive distinct chord tone pitch classes (3rd, 5th, b7th/6th) for walking bass."""
    tones: list[int] = []
    for m in chord.get("voicing_midis") or chord.get("pitches") or []:
        pc = int(m) % 12
        if pc != root_pc and pc not in tones:
            tones.append(pc)
    if len(tones) < 3:
        sym = str(chord.get("symbol") or chord.get("name") or "").lower()
        is_minor = "m" in sym and "maj" not in sym
        third_iv = 3 if is_minor else 4
        for iv in (third_iv, 7, 10, 9):
            pc = (root_pc + iv) % 12
            if pc not in tones:
                tones.append(pc)
    return tones


def build_swung_jazz_blues_events(
    score: dict[str, Any],
    *,
    swing_ratio: float = 1.67,
    seed: int = 2026,
    tail_sec: float = 4.5,
) -> tuple[list[PianoNote], list[BassNote]]:
    """Build swung jazz-blues 4-to-the-bar walking upright bass & Charleston piano comping."""
    rng = np.random.default_rng(seed)
    bpm = float(score.get("bpm", 112.0))
    ts = str(score.get("time_signature", "4/4"))
    _, beat_type = (int(ts.split("/")[0]), int(ts.split("/")[1])) if "/" in ts else (4, 4)
    beat_sec = max(0.15, (60.0 / bpm) * (4.0 / beat_type))
    total_sec = float(score.get("total_sec", 30.0))
    eff_tail_sec = max(0.0, float(tail_sec))
    swing_r = max(1.0, float(swing_ratio))
    swing_pos = max(0.50, min(0.75, swing_r / (swing_r + 1.0)))

    chords = list(score.get("chords") or [])
    piano_notes: list[PianoNote] = []
    bass_notes: list[BassNote] = []

    def _vel_human(v: float) -> int:
        return _clamp_vel(v + float(rng.uniform(-4.0, 4.0)))

    def _fit_bass(pc: int, ref_midi: int) -> int:
        cands = [m for m in range(33, 47) if m % 12 == pc]
        if not cands:
            return _fit_midi_range(ref_midi, 33, 46)
        return min(cands, key=lambda m: abs(m - ref_midi))

    for idx, ch in enumerate(chords):
        st = float(ch["start_sec"])
        en = float(ch["end_sec"])
        dur = max(0.25, en - st)
        is_final = idx == len(chords) - 1
        t_norm = min(1.0, max(0.0, st / max(1.0, total_sec)))
        arc = _velocity_arc_scale(t_norm, arrangement_arc="pyramid")

        root_pc = _parse_chord_root_pc(ch, 0)
        raw_bm = int(ch.get("bass_midi", min(ch.get("pitches", [40]))))
        bass_root = _fit_bass(root_pc, raw_bm)

        # Build open shell + upper voicing strictly in MIDI 48..77 with zero minor-2nd rubs
        raw_voicings = sorted(
            int(m) for m in (ch.get("voicing_midis") or [m for m in ch.get("pitches", []) if m != raw_bm])
        )
        if not raw_voicings:
            raw_voicings = [bass_root + 16, bass_root + 22, bass_root + 26]
        shell: list[int] = []
        for vm in raw_voicings:
            m_fit = _fit_midi_range(vm, 48, 77)
            if all(abs(m_fit - prev) != 1 and m_fit != prev for prev in shell):
                shell.append(m_fit)
        if not shell:
            shell = [_fit_midi_range(bass_root + 16, 48, 77)]
        shell.sort()

        n_beats = max(1, int(round(dur / beat_sec)))

        # 4-to-the-bar Walking Upright Bass (MIDI 33..46, active from Bar 1)
        if is_final:
            bass_notes.append(
                BassNote(
                    st,
                    dur + min(eff_tail_sec * 0.78, 3.2),
                    bass_root,
                    _vel_human(76.0 * arc),
                )
            )
        else:
            tones_pc = _chord_tone_pcs(ch, root_pc)
            next_ch = chords[idx + 1] if idx + 1 < len(chords) else None
            next_root = (
                _fit_bass(_parse_chord_root_pc(next_ch, root_pc), int(next_ch.get("bass_midi", bass_root)))
                if next_ch is not None
                else bass_root
            )
            prev_bass = bass_root
            for b in range(n_beats):
                bt = st + b * beat_sec
                if bt >= en - 0.03:
                    break
                bdur = min(beat_sec * 0.94, max(0.10, en - bt - 0.01))
                if b == 0:
                    note_m = bass_root
                    bvel = 78.0 * arc
                elif b == n_beats - 1 and n_beats >= 2 and next_ch is not None:
                    # Chromatic approach (next_root +/- 1) folded into 33..46, distinct from next_root
                    cands = [next_root - 1, next_root + 1]
                    cands = [c for c in cands if 33 <= c <= 46 and c != next_root]
                    if not cands:
                        cands = [c for c in (next_root - 2, next_root + 2) if 33 <= c <= 46 and c != next_root]
                    note_m = min(cands, key=lambda m: abs(m - prev_bass)) if cands else bass_root
                    bvel = 70.0 * arc
                else:
                    tpc = tones_pc[(b - 1) % len(tones_pc)] if tones_pc else root_pc
                    note_m = _fit_bass(tpc, prev_bass)
                    bvel = 72.0 * arc
                bass_notes.append(BassNote(bt, bdur, note_m, _vel_human(bvel)))
                prev_bass = note_m

        # Swung Salamander Grand Comping (MIDI >= 48 strictly above bass 33..46)
        if is_final:
            sustain_dur = dur + min(eff_tail_sec * 0.78, 3.2)
            for im, vm in enumerate(shell):
                piano_notes.append(PianoNote(st + 0.022 * im, sustain_dur, vm, _vel_human(54.0 * arc)))
        else:
            if dur >= 1.8 * beat_sec:
                # (a) Crisp rolled Beat-1 chord leaving staccato pocket before Beat 2-and
                b1_dur = min(dur * 0.85, 1.10 * beat_sec)
                for im, vm in enumerate(shell):
                    piano_notes.append(PianoNote(st + 0.022 * im, b1_dur, vm, _vel_human(58.0 * arc)))
                # (b) Charleston swung "2-and" off-beat stab
                stab2_t = st + (1.0 + swing_pos) * beat_sec
                if stab2_t < en - 0.18:
                    for im, vm in enumerate(shell):
                        piano_notes.append(PianoNote(stab2_t + 0.012 * im, 0.52 * beat_sec, vm, _vel_human(50.0 * arc)))
                # (c) Odd chord indices with n_beats >= 4: light swung "4-and" 2-note upper horn stab
                if (idx % 2 == 1) and n_beats >= 4:
                    stab4_t = st + (3.0 + swing_pos) * beat_sec
                    if stab4_t < en - 0.10:
                        upper_two = shell[-2:] if len(shell) >= 2 else shell
                        for im, vm in enumerate(upper_two):
                            piano_notes.append(PianoNote(stab4_t + 0.010 * im, 0.34 * beat_sec, vm, _vel_human(46.0 * arc)))
            else:
                for im, vm in enumerate(shell):
                    piano_notes.append(PianoNote(st + 0.018 * im, dur * 0.82, vm, _vel_human(54.0 * arc)))

    # Sparse 3-note blues-pentatonic piano fills in inter-phrase gaps >= 0.85 s (never after final phrase)
    phrases = list(score.get("phrases") or [])
    blues_ivs = (0, 3, 5, 6, 7, 10)
    for pi in range(len(phrases) - 1):
        p_end = float(phrases[pi].get("end_sec", 0.0))
        n_start = float(phrases[pi + 1].get("start_sec", 0.0))
        gap = n_start - p_end
        if gap >= 0.85:
            root_pc = _parse_chord_root_pc(chords[min(pi, len(chords) - 1)], 0) if chords else 0
            f_start = p_end + 0.18
            step_d = min(0.20, (gap - 0.28) / 3.0)
            if step_d >= 0.08:
                base_m = _fit_midi_range(60 + root_pc, 60, 72)
                for k, iv in enumerate((blues_ivs[0], blues_ivs[1], blues_ivs[3])):
                    fm = _fit_midi_range(base_m + iv, 58, 77)
                    piano_notes.append(PianoNote(f_start + k * step_d, step_d * 1.15, fm, _vel_human(44.0)))

    piano_notes.sort(key=lambda n: (n.start_sec, n.midi))
    bass_notes.sort(key=lambda n: (n.start_sec, n.midi))
    return piano_notes, bass_notes


def _render_synth_piano(notes: list[PianoNote], total_sec: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Pure-NumPy harmonic acoustic piano fallback (zero external samples required, great for CI)."""
    n_tot = int(round(total_sec * sr))
    out = np.zeros((n_tot, 2), dtype=np.float64)
    for note in notes:
        ia = max(0, int(round(note.start_sec * sr)))
        dur = max(0.08, note.duration_sec + note.sustain_tail_sec)
        ib = min(n_tot, ia + int(round(dur * sr)))
        if ib <= ia:
            continue
        t = np.arange(ib - ia, dtype=np.float64) / sr
        f0 = _midi_to_hz(note.midi)
        vel_g = (max(1, min(127, note.velocity)) / 127.0) ** 1.35
        sig = np.zeros_like(t)
        # Mild string inharmonicity + velocity-dependent brightness
        b_inharm = 0.00018
        max_h = min(14, int((sr * 0.42) / max(30.0, f0)))
        for k in range(1, max_h + 1):
            fk = k * f0 * math.sqrt(1.0 + b_inharm * k * k)
            decay = max(0.18, (2.2 / (k ** 0.72)) * (60.0 / max(36.0, float(note.midi))))
            amp = (1.0 / (k ** (1.35 - 0.30 * vel_g))) * np.exp(-t / decay)
            sig += amp * np.sin(2.0 * math.pi * fk * t + 0.17 * k)
        # Fast hammer attack + smooth damper release after duration_sec
        att = np.minimum(1.0, t / 0.007)
        rel = np.where(t <= note.duration_sec, 1.0, np.exp(-(t - note.duration_sec) / 0.14))
        sig = sig * att * rel * vel_g * 0.28
        # Gentle stereo keyboard image (low left -> high right)
        pan = max(-0.45, min(0.45, (note.midi - 60.0) / 36.0))
        gl = math.sqrt(0.5 * (1.0 - pan))
        gr = math.sqrt(0.5 * (1.0 + pan))
        out[ia:ib, 0] += sig * gl
        out[ia:ib, 1] += sig * gr
    return out


def _render_cello_drone(
    chords: list[dict[str, Any]],
    total_sec: float,
    sr: int = SAMPLE_RATE,
    gain: float = 0.24,
) -> np.ndarray:
    """Warm bowed cello/organ harmonic drone for pure-pitch vocal drills & ballads."""
    n_tot = int(round(total_sec * sr))
    out = np.zeros((n_tot, 2), dtype=np.float64)
    for ch in chords:
        st = float(ch.get("start_sec", 0.0))
        en = float(ch.get("end_sec", st + 2.0))
        bm = int(ch.get("bass_midi", min(ch.get("pitches", [45]))))
        # Place drone gently in cello register (MIDI 40..55)
        while bm < 40:
            bm += 12
        while bm > 55:
            bm -= 12
        ia = max(0, int(round(st * sr)))
        ib = min(n_tot, int(round(en * sr)))
        if ib <= ia:
            continue
        t = np.arange(ib - ia, dtype=np.float64) / sr
        fade_in = np.minimum(1.0, t / 0.18)
        fade_out = np.minimum(1.0, (t[-1] - t + 1e-6) / 0.22)
        env = fade_in * fade_out
        sig = np.zeros_like(t)
        # Root + soft open 5th cello harmonic bed
        for pitch_m, wt in ((bm, 1.0), (bm + 7, 0.34)):
            f0 = _midi_to_hz(pitch_m)
            for k in range(1, 7):
                if k * f0 > 2400.0:
                    break
                sig += (wt / (k ** 1.45)) * np.sin(2.0 * math.pi * k * f0 * t + 0.3 * k)
        sig *= env * gain * 0.30
        out[ia:ib, 0] += sig * 0.72
        out[ia:ib, 1] += sig * 0.72
    sos = butter(2, 1600.0 / (0.5 * sr), btype="low", output="sos")
    out[:, 0] = sosfilt(sos, out[:, 0])
    out[:, 1] = sosfilt(sos, out[:, 1])
    return out


def _apply_hall_reverb(stereo: np.ndarray, sr: int = SAMPLE_RATE, mix: float = 0.18) -> np.ndarray:
    """Clean studio concert-hall early reflections + warm low-passed tail."""
    n = stereo.shape[0]
    if n == 0 or mix <= 0.0:
        return stereo
    wet = np.zeros_like(stereo)
    taps_ms = ((19.0, 0.34), (37.0, 0.26), (61.0, 0.21), (89.0, 0.16), (131.0, 0.12), (181.0, 0.09))
    for i, (ms, g) in enumerate(taps_ms):
        d = int(round(ms * sr / 1000.0))
        if d < n:
            if i % 2 == 0:
                wet[d:, 0] += stereo[:-d, 0] * g
                wet[d:, 1] += stereo[:-d, 1] * (g * 0.85)
            else:
                wet[d:, 0] += stereo[:-d, 1] * (g * 0.85)
                wet[d:, 1] += stereo[:-d, 0] * g
    sos = butter(2, 3200.0 / (0.5 * sr), btype="low", output="sos")
    wet[:, 0] = sosfilt(sos, wet[:, 0])
    wet[:, 1] = sosfilt(sos, wet[:, 1])
    return (1.0 - mix) * stereo + mix * wet


def _write_wav_stereo(path: Path, stereo: np.ndarray, sr: int = SAMPLE_RATE) -> None:
    clipped = np.clip(stereo, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_clean_vocal_guide(
    score: dict[str, Any],
    out_wav: Path | str,
    *,
    melody_octave_shift: int = 12,
    include_guide_melody: bool = True,
    sr: int = SAMPLE_RATE,
    use_salamander: bool = True,
    bass_gain_db: float = 4.0,
    stanza_pyramid: bool = True,
    tail_sec: float = 4.5,
    arrangement_arc: str = "pyramid",
) -> dict[str, Any]:
    """Render a $0 genre-agnostic acoustic piano/drone/duo bare-melody guide (or backing-only track).

    Set `include_guide_melody=False` to produce a clean studio backing WAV for sung vocals.
    Extends the output by `tail_sec` (default 4.5s) with a smooth final 1.5s exponential
    fade-out so renders never chop mid-chord (PAT-018).
    """
    out_p = Path(out_wav)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    bpm = float(score.get("bpm", 78.0))
    ts = str(score.get("time_signature", "4/4"))
    beats_num, beat_type = (int(ts.split("/")[0]), int(ts.split("/")[1])) if "/" in ts else (4, 4)
    beat_sec = (60.0 / bpm) * (4.0 / beat_type)
    score_sec = float(score.get("total_sec", 30.0))
    eff_tail_sec = max(0.0, float(tail_sec))
    total_sec = score_sec + eff_tail_sec
    style = str(score.get("accompaniment_style", "piano_ballad")).lower()

    melody_notes: list[PianoNote] = []
    comp_notes: list[PianoNote] = []
    bass_notes: list[BassNote] = []

    all_syls = [
        s
        for ph in score.get("phrases", [])
        if str(ph.get("role", "solo")) != "harmony_support"
        for s in (ph.get("syllables") or [])
        if int(s.get("pitch", 0)) > 0 and str(s.get("word") or s.get("text") or "") != "<SP>"
    ]
    p_min = min((int(s["pitch"]) for s in all_syls), default=52)
    p_max = max((int(s["pitch"]) for s in all_syls), default=64)
    p_span = max(1, p_max - p_min)

    if include_guide_melody:
        for s in all_syls:
            p = int(s["pitch"]) + melody_octave_shift
            st = float(s["start_sec"])
            dur = float(s["duration_sec"])
            norm = (int(s["pitch"]) - p_min) / p_span
            stress_b = 7 if s.get("stress") == "primary" else (2 if s.get("stress") == "secondary" else -4)
            vel = int(max(56, min(92, round(68 + 15 * norm + stress_b))))
            melody_notes.append(PianoNote(st, max(0.08, dur * 0.95), p, vel))

    chords = score.get("chords") or []
    if style == "studio_piano_bass":
        comp_notes, bass_notes = build_studio_piano_bass_events(
            score,
            stanza_pyramid=stanza_pyramid,
            tail_sec=eff_tail_sec,
            arrangement_arc=arrangement_arc,
        )
    elif style == "swung_jazz_blues":
        comp_notes, bass_notes = build_swung_jazz_blues_events(
            score,
            swing_ratio=float(score.get("swing_ratio", 1.67)),
            tail_sec=eff_tail_sec,
        )
    else:
        for ch in chords:
            st = float(ch["start_sec"])
            en = float(ch["end_sec"])
            dur = max(0.25, en - st)
            bm = int(ch.get("bass_midi", min(ch.get("pitches", [43]))))
            voicings = sorted(int(m) for m in (ch.get("voicing_midis") or [m for m in ch.get("pitches", []) if m != bm]))
            if not voicings:
                voicings = [bm + 12, bm + 16, bm + 19]

            if style == "arpeggio_68" and beat_type == 8:
                # Classic rolling 6/8 acoustic arpeggio: bass -> chord up -> chord down across the 6 eighths
                arp_seq = [bm] + voicings[:3]
                if len(arp_seq) < 4:
                    arp_seq.append(voicings[-1] + 12 if voicings else bm + 12)
                pattern = [arp_seq[0], arp_seq[1], arp_seq[2], arp_seq[3], arp_seq[2], arp_seq[1]]
                n_steps = max(1, int(round(dur / beat_sec)))
                for step_i in range(n_steps):
                    t_step = st + step_i * beat_sec
                    if t_step >= en - 0.02:
                        break
                    pitch_s = pattern[step_i % len(pattern)]
                    vel_s = 56 if (step_i % 6 == 0) else (48 if (step_i % 6 == 3) else 42)
                    comp_notes.append(PianoNote(t_step, min(en - t_step, beat_sec * 1.9), pitch_s, vel_s))
            elif style == "drone_and_guide":
                # Soft piano harmonic anchor on Beat 1 alongside sustained cello drone
                comp_notes.append(PianoNote(st, min(dur * 0.92, 2.2), bm, 46))
                for im, vm in enumerate(voicings):
                    comp_notes.append(PianoNote(st + 0.018 * im, min(dur * 0.88, 2.0), vm, 38))
            else:
                # Clean concert piano ballad: warm bass on beat 1 + gently rolled upper triad
                comp_notes.append(PianoNote(st, dur * 0.94, bm, 54))
                for im, vm in enumerate(voicings):
                    comp_notes.append(PianoNote(st + 0.020 * im, dur * 0.92, vm, 46))
                # Gentle inner-voice pulse on mid-bar for long 4-beat or 3-beat chords
                if beats_num >= 3 and dur >= 2.8 * beat_sec:
                    mid_t = st + (2.0 if beats_num == 4 else 1.0) * beat_sec
                    for vm in voicings[:2]:
                        comp_notes.append(PianoNote(mid_t, max(0.3, en - mid_t - 0.05), vm, 36))

    salamander_ok = use_salamander and (default_salamander_dir() / "SalamanderGrandPianoV3.sfz").exists()
    engine_name = "salamander_grand" if salamander_ok else "synth_grand_fallback"
    if salamander_ok:
        sampler = _get_salamander()
        mel_44k = sampler.render(melody_notes, total_sec, sr=sr) if melody_notes else np.zeros((int(round(total_sec * sr)), 2))
        comp_44k = sampler.render(comp_notes, total_sec, sr=sr) if comp_notes else np.zeros((int(round(total_sec * sr)), 2))
    else:
        mel_44k = _render_synth_piano(melody_notes, total_sec, sr=sr) if melody_notes else np.zeros((int(round(total_sec * sr)), 2))
        comp_44k = _render_synth_piano(comp_notes, total_sec, sr=sr) if comp_notes else np.zeros((int(round(total_sec * sr)), 2))

    # Align shapes & mix cleanly
    n_tot = max(len(mel_44k), len(comp_44k), int(round(total_sec * sr)))
    mix = np.zeros((n_tot, 2), dtype=np.float64)
    mix[: len(mel_44k)] += mel_44k * 1.15

    if style in ("studio_piano_bass", "swung_jazz_blues"):
        comp_44k = _apply_piano_studio_eq(comp_44k, sr=sr)
        mix[: len(comp_44k)] += comp_44k * (0.64 if include_guide_melody else 0.90)
        bass_44k = render_upright_bass(bass_notes, total_sec, sr=sr, pan=-0.12) if bass_notes else np.zeros((n_tot, 2))
        bass_gain_lin = 10.0 ** (float(bass_gain_db) / 20.0)
        mix[: len(bass_44k)] += bass_44k * ((0.52 if include_guide_melody else 0.72) * bass_gain_lin)
    else:
        mix[: len(comp_44k)] += comp_44k * (0.62 if include_guide_melody else 0.92)
        if style == "drone_and_guide" and chords:
            drone = _render_cello_drone(chords, total_sec, sr=sr, gain=0.22)
            mix[: len(drone)] += drone

    mix = _apply_hall_reverb(mix, sr=sr, mix=0.14 if style in ("studio_piano_bass", "swung_jazz_blues") else 0.18)

    # Normalize cleanly to ~ -16.5 dB RMS (with -1.5 dBFS peak ceiling)
    rms = float(np.sqrt(np.mean(mix * mix) + 1e-12))
    target_rms = 10.0 ** (-16.5 / 20.0)
    gain_scale = target_rms / max(1e-6, rms)
    mix *= gain_scale
    peak = float(np.max(np.abs(mix)))
    ceiling = 10.0 ** (-1.5 / 20.0)
    if peak > ceiling:
        mix *= ceiling / peak
        peak = ceiling

    # Natural cadence fade-out: smooth final 1.5s exponential decay to exact zero (PAT-018)
    fade_len = min(len(mix), int(round(1.5 * sr)))
    if eff_tail_sec > 0.0 and fade_len > 1:
        t_norm = np.linspace(0.0, 1.0, fade_len, dtype=np.float64)
        exp_fade = (np.exp(-6.0 * t_norm) - np.exp(-6.0)) / (1.0 - np.exp(-6.0))
        mix[-fade_len:, :] *= exp_fade[:, None]

    _write_wav_stereo(out_p, mix, sr=sr)
    final_rms_db = round(20.0 * math.log10(max(1e-9, float(np.sqrt(np.mean(mix * mix))))), 2)
    final_peak_db = round(20.0 * math.log10(max(1e-9, float(np.max(np.abs(mix))))), 2)
    return {
        "wav_path": str(out_p),
        "engine": engine_name,
        "style": style,
        "duration_sec": round(len(mix) / sr, 3),
        "rms_dbfs": final_rms_db,
        "peak_dbfs": final_peak_db,
        "n_melody_notes": len(melody_notes),
        "n_comp_notes": len(comp_notes),
        "n_bass_notes": len(bass_notes),
        "n_chords": len(chords),
        "bass_gain_db": float(bass_gain_db),
        "stanza_pyramid": bool(stanza_pyramid),
        "arrangement_arc": str(arrangement_arc),
        "tail_sec": float(eff_tail_sec),
    }
