"""Song-craft engine: SVS diction hazard sanitizer, progressive vibrato arc & tessitura matcher.

Pure Python stdlib (zero external dependencies) implementing:
- ``sanitize_svs_diction_hazards``: non-mutating phonetic respelling / syllable splitting
  for known SVS G2P hazards while preserving pitch, ``note_type``, and exact total duration.
- ``plan_progressive_vibrato_arc``: Wave 19 Law XII ("Less Is More" Progressive Vibrato Arc)
  with intimate Verse 1 opening lines, emotional climax bloom, and smooth cadential release taper.
- ``match_reference_tessitura``: compares compiled vocal score MIDI bounds against a reference
  singer's recorded prompt tessitura and recommends safe integer transposition.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


SVS_DICTION_HAZARDS: dict[str, list[str]] = {
    # Multi-syllable splits: eliminate mis-stressed / swallowed schwa onsets.
    "appear": ["uh", "peer"],
    "away": ["uh", "way"],
    "again": ["uh", "gen"],
    "about": ["uh", "bout"],
    "alone": ["uh", "lone"],
    "along": ["uh", "long"],
    "around": ["uh", "round"],
    "awake": ["uh", "wake"],
    "believe": ["buh", "leev"],
    # Single-token phonetic respellings: eliminate hard /h/ artifacts ("hower").
    "hour": ["our"],
    "hours": ["ours"],
    "honest": ["onest"],
    "honor": ["oner"],
    "honors": ["oners"],
    "heir": ["air"],
    "heirs": ["airs"],
}

# Pre-split hyphenated hazard pairs (first token, second token) -> (replacement 1, replacement 2).
_HYPHENATED_HAZARD_PAIRS: dict[tuple[str, str], tuple[str, str]] = {
    ("ap-", "-pear"): ("uh", "peer"),
    ("a-", "-way"): ("uh", "way"),
    ("a-", "-gain"): ("uh", "gen"),
    ("a-", "-bout"): ("uh", "bout"),
    ("a-", "-lone"): ("uh", "lone"),
    ("a-", "-long"): ("uh", "long"),
    ("a-", "-round"): ("uh", "round"),
    ("a-", "-wake"): ("uh", "wake"),
    ("be-", "-lieve"): ("buh", "leev"),
}

_VALID_VIBRATO_STYLES = frozenset({"ballad", "intimate", "gospel_climax"})
_PID_RE = re.compile(r"^v(?P<verse>\d+)_p(?P<phrase>\d+)$", re.IGNORECASE)
_PUNCT_SPLIT_RE = re.compile(r"^([^A-Za-z0-9'-]*)([A-Za-z0-9'-]+?)([^A-Za-z0-9'-]*)$")


def _apply_case(template: str, token: str) -> str:
    if not template or not token:
        return token
    if template.isupper() and len(template) > 1:
        return token.upper()
    if template[0].isupper():
        return token[0].upper() + token[1:]
    return token


def _split_word_punctuation(raw: str) -> tuple[str, str, str]:
    m = _PUNCT_SPLIT_RE.match(raw)
    if not m:
        return "", raw, ""
    return m.group(1), m.group(2), m.group(3)


def _split_durations(total_dur: float, count: int) -> list[float]:
    if count <= 1:
        return [total_dur]
    if count == 2:
        d0 = round(total_dur * 0.32, 6)
        d1 = round(total_dur - d0, 6)
        return [d0, d1]
    weights = [0.24] + [0.76 / (count - 1)] * (count - 1)
    durs: list[float] = []
    used = 0.0
    for idx in range(count - 1):
        di = round(total_dur * weights[idx], 6)
        durs.append(di)
        used += di
    durs.append(round(total_dur - used, 6))
    return durs


def sanitize_svs_diction_hazards(
    notes: list[dict[str, Any]],
    *,
    extra_hazards: dict[str, list[str]] | None = None,
) -> list[dict[str, Any]]:
    """Rewrite known SVS G2P diction hazards without mutating ``notes``.

    Preserves each note's ``pitch``, ``note_type``, and exact total duration.
    Supports both SemBridge note dicts (``"text"`` / ``"duration"``) and compiled
    syllable dicts (``"word"`` / ``"duration_sec"``).
    """
    hazards: dict[str, list[str]] = {k.lower(): list(v) for k, v in SVS_DICTION_HAZARDS.items()}
    if extra_hazards:
        for k, v in extra_hazards.items():
            if v:
                hazards[k.lower()] = list(v)

    out: list[dict[str, Any]] = []
    idx = 0
    n_notes = len(notes)

    while idx < n_notes:
        note = dict(notes[idx])
        key_text = "text" if "text" in note else ("word" if "word" in note else "text")
        key_dur = "duration" if "duration" in note else ("duration_sec" if "duration_sec" in note else "duration")
        raw_text = str(note.get(key_text, ""))

        if raw_text == "<SP>":
            out.append(note)
            idx += 1
            continue

        lead, core, trail = _split_word_punctuation(raw_text)
        core_low = core.lower()

        # Check pre-split consecutive hyphenated pairs (e.g. "ap-" + "-pear").
        if idx + 1 < n_notes:
            nxt = dict(notes[idx + 1])
            nxt_key_text = "text" if "text" in nxt else ("word" if "word" in nxt else "text")
            nxt_raw = str(nxt.get(nxt_key_text, ""))
            n_lead, n_core, n_trail = _split_word_punctuation(nxt_raw)
            pair_rep = _HYPHENATED_HAZARD_PAIRS.get((core_low, n_core.lower()))
            if pair_rep is not None:
                note[key_text] = f"{lead}{_apply_case(core, pair_rep[0])}{trail}"
                nxt[nxt_key_text] = f"{n_lead}{_apply_case(n_core, pair_rep[1])}{n_trail}"
                out.append(note)
                out.append(nxt)
                idx += 2
                continue

        replacement = hazards.get(core_low)
        if not replacement:
            out.append(note)
            idx += 1
            continue

        total_dur = float(note.get(key_dur, 0.0))
        parts = _split_durations(total_dur, len(replacement))
        base_start = note.get("start_sec")
        elapsed = 0.0

        for part_idx, (rep_tok, part_dur) in enumerate(zip(replacement, parts)):
            cloned = dict(note)
            tok_cased = _apply_case(core, rep_tok) if part_idx == 0 else (
                rep_tok.upper() if core.isupper() and len(core) > 1 else rep_tok
            )
            tok_lead = lead if part_idx == 0 else ""
            tok_trail = trail if part_idx == len(replacement) - 1 else ""
            cloned[key_text] = f"{tok_lead}{tok_cased}{tok_trail}"
            if key_dur in note:
                cloned[key_dur] = part_dur
            if base_start is not None:
                cloned["start_sec"] = round(float(base_start) + elapsed, 4)
            elapsed += part_dur
            out.append(cloned)

        idx += 1

    return out


@dataclass(frozen=True)
class PhraseVibratoPlan:
    """Per-phrase vibrato depth and release taper plan (Wave 19 Law XII)."""

    pid: str
    verse_idx: int
    phrase_in_verse: int
    prompt_mode: str            # "straight" | "hybrid" | "vibrato"
    target_extent_cents: float
    min_extent_cents: float
    max_extent_cents: float
    release_fade_sec: float     # 0.22s on cadential/long sustains >= 1.2s, 0.10s otherwise
    is_climax: bool
    style: str
    rationale: str


def _parse_phrase_coords(phrase: dict[str, Any], fallback_idx: int) -> tuple[str, int, int]:
    pid = str(phrase.get("pid", f"v{fallback_idx // 4}_p{fallback_idx % 4}"))
    m = _PID_RE.match(pid)
    if m:
        return pid, int(m.group("verse")), int(m.group("phrase"))
    v_idx = phrase.get("verse_idx")
    p_idx = phrase.get("phrase_in_verse")
    if isinstance(v_idx, int) and isinstance(p_idx, int):
        return pid, v_idx, p_idx
    return pid, fallback_idx // 4, fallback_idx % 4


def _max_note_duration_sec(phrase: dict[str, Any]) -> float:
    max_dur = 0.0
    for key in ("sembridge_notes", "syllables", "notes"):
        items = phrase.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if int(item.get("pitch", 0)) <= 0 or item.get("text") == "<SP>":
                continue
            dur = float(item.get("duration", item.get("duration_sec", 0.0)))
            if dur > max_dur:
                max_dur = dur
    if max_dur <= 0.0:
        max_dur = float(phrase.get("max_sustain_sec", phrase.get("duration_sec", 0.0)))
    return max_dur


def plan_progressive_vibrato_arc(
    phrases: list[dict[str, Any]],
    *,
    style: str = "ballad",
) -> list[PhraseVibratoPlan]:
    """Plan per-phrase vibrato arc following Wave 19 Law XII ('Less Is More').

    Opening Verse 1 lines (``v0_p0``, ``v0_p1``, ``v0_p3``) stay intimate at 20–28 cents;
    climax lines (``p_in_v == 2``) and Verse 3+ peaks bloom to 38–48 cents.
    Cadential or long sustained phrases (>= 1.2 s) receive a 0.22 s smooth exponential
    release taper; shorter transitions use 0.10 s.
    """
    style_key = style.strip().lower()
    if style_key not in _VALID_VIBRATO_STYLES:
        raise ValueError(
            f"Unsupported vibrato arc style '{style}'. Expected one of {sorted(_VALID_VIBRATO_STYLES)}."
        )

    plans: list[PhraseVibratoPlan] = []
    for idx, phrase in enumerate(phrases):
        pid, v_idx, p_in_v = _parse_phrase_coords(phrase, idx)
        is_climax = p_in_v == 2
        is_cadential = bool(phrase.get("cadence")) or bool(phrase.get("is_cadential"))
        max_sustain = _max_note_duration_sec(phrase)
        release_fade_sec = 0.22 if (is_cadential or max_sustain >= 1.2) else 0.10

        if v_idx == 0:
            if p_in_v == 0:
                mode, target, lo, hi = "straight", 22.0, 18.0, 26.0
                rationale = "Opening Verse 1 line: intimate straight-tone entry."
            elif p_in_v == 1:
                mode, target, lo, hi = "straight", 24.0, 20.0, 28.0
                rationale = "Verse 1 continuation: restrained warmth."
            elif p_in_v == 2:
                mode, target, lo, hi = "hybrid", 38.0, 32.0, 44.0
                rationale = "Verse 1 climax (p2): first emotional bloom."
            else:
                mode, target, lo, hi = "straight", 25.0, 20.0, 28.0
                rationale = "Verse 1 resolution: return to intimate stillness."
        elif v_idx == 1:
            if p_in_v == 0:
                mode, target, lo, hi = "hybrid", 29.0, 24.0, 34.0
                rationale = "Verse 2 opening: gentle lift over Verse 1."
            elif p_in_v == 1:
                mode, target, lo, hi = "hybrid", 32.0, 26.0, 38.0
                rationale = "Verse 2 build: progressive vibrato introduction."
            elif p_in_v == 2:
                mode, target, lo, hi = "vibrato", 41.0, 35.0, 47.0
                rationale = "Verse 2 climax (p2): fuller lyric bloom."
            else:
                mode, target, lo, hi = "hybrid", 30.0, 24.0, 36.0
                rationale = "Verse 2 cadence: controlled settle."
        elif v_idx == 2:
            if p_in_v == 0:
                mode, target, lo, hi = "hybrid", 33.0, 27.0, 39.0
                rationale = "Verse 3 opening: sustained emotional presence."
            elif p_in_v == 1:
                mode, target, lo, hi = "vibrato", 36.0, 30.0, 42.0
                rationale = "Verse 3 build: resonant vibrato lead-in."
            elif p_in_v == 2:
                mode, target, lo, hi = "vibrato", 45.0, 38.0, 52.0
                rationale = "Verse 3 climax (p2): primary peak emotional bloom."
            else:
                mode, target, lo, hi = "hybrid", 34.0, 28.0, 40.0
                rationale = "Verse 3 cadence: warm controlled release."
        else:
            if p_in_v == 0:
                mode, target, lo, hi = "vibrato", 36.0, 30.0, 42.0
                rationale = "Late-verse opening: elevated warmth."
            elif p_in_v == 1:
                mode, target, lo, hi = "vibrato", 39.0, 33.0, 45.0
                rationale = "Late-verse build: soaring phrase energy."
            elif p_in_v == 2:
                mode, target, lo, hi = "vibrato", 47.0, 40.0, 54.0
                rationale = "Final climax (p2): maximum expressive bloom."
            else:
                mode, target, lo, hi = "vibrato", 35.0, 29.0, 41.0
                rationale = "Closing cadence: glowing taper to rest."

        if style_key == "intimate":
            target = round(min(40.0, target * 0.85), 1)
            lo = round(min(34.0, lo * 0.85), 1)
            hi = round(min(44.0, hi * 0.85), 1)
            if v_idx == 0 and p_in_v != 2:
                mode = "straight"
            elif mode == "vibrato" and not is_climax:
                mode = "hybrid"
        elif style_key == "gospel_climax" and v_idx >= 2:
            target = round(target + 5.0, 1)
            lo = round(lo + 4.0, 1)
            hi = round(hi + 6.0, 1)
            mode = "vibrato"

        plans.append(
            PhraseVibratoPlan(
                pid=pid,
                verse_idx=v_idx,
                phrase_in_verse=p_in_v,
                prompt_mode=mode,
                target_extent_cents=target,
                min_extent_cents=lo,
                max_extent_cents=hi,
                release_fade_sec=release_fade_sec,
                is_climax=is_climax,
                style=style_key,
                rationale=rationale,
            )
        )

    return plans


@dataclass(frozen=True)
class TessituraMatchReport:
    """Comparison of a compiled score's vocal range against a reference singer's prompt range."""

    song_low_midi: int
    song_high_midi: int
    prompt_low_midi: int
    prompt_high_midi: int
    max_headroom_semitones: int
    ceiling_midi: int
    floor_midi: int
    overshoot_semitones: int
    undershoot_semitones: int
    recommended_transpose_semitones: int
    verdict: str                # "OPTIMAL" | "STRETCH_RISK" | "LOW_CHEST_RISK"
    summary: str


def _extract_song_pitches(score: dict[str, Any]) -> list[int]:
    pitches: list[int] = []
    for phrase in score.get("phrases", []):
        if not isinstance(phrase, dict):
            continue
        source = phrase.get("syllables") or phrase.get("sembridge_notes") or phrase.get("notes") or []
        for item in source:
            if not isinstance(item, dict):
                continue
            p = int(item.get("pitch", 0))
            if p > 0:
                pitches.append(p)
    return pitches


def match_reference_tessitura(
    score: dict[str, Any],
    *,
    prompt_low_midi: int,
    prompt_high_midi: int,
    max_headroom_semitones: int = 4,
) -> TessituraMatchReport:
    """Evaluate whether a compiled score fits comfortably inside a reference singer's tessitura.

    Flags ``STRETCH_RISK`` when the peak MIDI pitch exceeds ``prompt_high_midi + max_headroom_semitones``,
    or ``LOW_CHEST_RISK`` when the lowest MIDI pitch drops below ``prompt_low_midi - 3``.
    """
    if prompt_high_midi < prompt_low_midi:
        raise ValueError("prompt_high_midi must be >= prompt_low_midi.")
    pitches = _extract_song_pitches(score)
    if not pitches:
        raise ValueError("Score contains no pitched vocal notes (pitch > 0).")

    song_low = min(pitches)
    song_high = max(pitches)
    ceiling = prompt_high_midi + max_headroom_semitones
    floor = prompt_low_midi - 3

    overshoot = max(0, song_high - ceiling)
    undershoot = max(0, floor - song_low)

    if overshoot > 0 and undershoot == 0:
        transpose = max(-12, -overshoot)
        verdict = "STRETCH_RISK"
        summary = (
            f"Peak MIDI {song_high} exceeds safe ceiling {ceiling} "
            f"(+{overshoot} st overshoot). Transpose by {transpose:+d} st."
        )
    elif undershoot > 0 and overshoot == 0:
        transpose = min(12, undershoot)
        verdict = "LOW_CHEST_RISK"
        summary = (
            f"Low MIDI {song_low} drops below safe floor {floor} "
            f"(-{undershoot} st undershoot). Transpose by {transpose:+d} st."
        )
    elif overshoot > 0 and undershoot > 0:
        prompt_center = 0.5 * (prompt_low_midi + prompt_high_midi)
        song_center = 0.5 * (song_low + song_high)
        transpose = max(-12, min(12, int(round(prompt_center - song_center))))
        verdict = "STRETCH_RISK"
        summary = (
            f"Song span MIDI {song_low}-{song_high} exceeds prompt envelope "
            f"({floor}-{ceiling}). Center shift: {transpose:+d} st."
        )
    else:
        transpose = 0
        verdict = "OPTIMAL"
        summary = (
            f"Song span MIDI {song_low}-{song_high} sits comfortably inside "
            f"prompt resonance envelope ({floor}-{ceiling})."
        )

    return TessituraMatchReport(
        song_low_midi=song_low,
        song_high_midi=song_high,
        prompt_low_midi=prompt_low_midi,
        prompt_high_midi=prompt_high_midi,
        max_headroom_semitones=max_headroom_semitones,
        ceiling_midi=ceiling,
        floor_midi=floor,
        overshoot_semitones=overshoot,
        undershoot_semitones=undershoot,
        recommended_transpose_semitones=transpose,
        verdict=verdict,
        summary=summary,
    )


_SIBILANT_SUFFIXES = ("sh", "ce", "s", "z", "x")
_VOWEL_CHARS = frozenset("aeiou")


def insert_sibilant_vowel_micro_rests(
    notes: list[dict[str, Any]],
    gap_sec: float = 0.130,
) -> list[dict[str, Any]]:
    """Insert a clean ``<SP>`` micro-rest between sibilant endings and vowel-initial next words.

    Non-mutating helper preventing liaisons such as ``"grace appear"`` -> ``"grace-yuh-pear"``
    (PAT-017). Supports both SemBridge note dicts (``"text"`` / ``"duration"``) and compiled
    syllable dicts (``"word"`` / ``"duration_sec"``).
    """
    gap = max(0.0, float(gap_sec))
    out: list[dict[str, Any]] = []
    n_notes = len(notes)

    for idx, raw_note in enumerate(notes):
        note = dict(raw_note)
        out.append(note)
        if gap <= 0.0 or idx + 1 >= n_notes:
            continue

        key_text = "text" if "text" in note else ("word" if "word" in note else "text")
        key_dur = "duration" if "duration" in note else ("duration_sec" if "duration_sec" in note else "duration")
        cur_raw = str(note.get(key_text, ""))
        if cur_raw == "<SP>" or int(note.get("pitch", 1)) <= 0:
            continue

        nxt = notes[idx + 1]
        nxt_key_text = "text" if "text" in nxt else ("word" if "word" in nxt else "text")
        nxt_raw = str(nxt.get(nxt_key_text, ""))
        if nxt_raw == "<SP>" or int(nxt.get("pitch", 1)) <= 0:
            continue

        _, cur_core, cur_trail = _split_word_punctuation(cur_raw)
        _, nxt_core, _ = _split_word_punctuation(nxt_raw)
        cur_low = cur_core.lower()
        nxt_low = nxt_core.lower()
        if not cur_low or not nxt_low:
            continue

        ends_sibilant = cur_low.endswith(_SIBILANT_SUFFIXES)
        ends_pause_punct = ("," in cur_trail) or (";" in cur_trail)
        starts_vowel = nxt_low[0] in _VOWEL_CHARS
        if not ((ends_sibilant or ends_pause_punct) and starts_vowel):
            continue

        rest: dict[str, Any] = {
            key_text: "<SP>",
            "pitch": 0,
            key_dur: round(gap, 6),
            "note_type": 1,
        }
        cur_start = note.get("start_sec")
        if cur_start is not None:
            rest["start_sec"] = round(float(cur_start) + float(note.get(key_dur, 0.0)), 4)
        out.append(rest)

    return out


def apply_agogic_rubato_lag(
    notes: list[dict[str, Any]],
    *,
    lag_ms: float = 45.0,
    min_final_dur_sec: float = 0.35,
) -> list[dict[str, Any]]:
    """Shift a phrase's vocal onset behind the downbeat without changing total phrase duration (PAT-028).

    Pure stdlib, non-mutating helper. Inserts a leading ``<SP>`` rest of ``lag_sec = lag_ms / 1000.0``
    (or extends an existing leading ``<SP>``) and borrows that exact ``lag_sec`` from the phrase's
    final sung note only when ``final_dur - lag_sec >= min_final_dur_sec``.
    """
    out = [dict(n) for n in notes]
    lag_sec = round(max(0.0, float(lag_ms)) / 1000.0, 6)
    if not out or lag_sec <= 0.0:
        return out

    def _keys(note: dict[str, Any]) -> tuple[str, str]:
        kt = "text" if "text" in note else ("word" if "word" in note else "text")
        kd = "duration" if "duration" in note else ("duration_sec" if "duration_sec" in note else "duration")
        return kt, kd

    final_idx: int | None = None
    for i in range(len(out) - 1, -1, -1):
        kt, _ = _keys(out[i])
        if str(out[i].get(kt, "")) != "<SP>" and int(out[i].get("pitch", 1)) > 0:
            final_idx = i
            break
    if final_idx is None:
        return out

    _, final_kd = _keys(out[final_idx])
    final_dur = float(out[final_idx].get(final_kd, 0.0))
    if final_dur - lag_sec < float(min_final_dur_sec):
        return out

    out[final_idx][final_kd] = round(final_dur - lag_sec, 6)

    first_kt, first_kd = _keys(out[0])
    if str(out[0].get(first_kt, "")) == "<SP>" or int(out[0].get("pitch", 1)) <= 0:
        out[0][first_kd] = round(float(out[0].get(first_kd, 0.0)) + lag_sec, 6)
        shift_from = 1
    else:
        lead_start = out[0].get("start_sec")
        rest: dict[str, Any] = {
            first_kt: "<SP>",
            "pitch": 0,
            first_kd: lag_sec,
            "note_type": 1,
        }
        if lead_start is not None:
            rest["start_sec"] = round(float(lead_start), 4)
        out.insert(0, rest)
        shift_from = 1

    for i in range(shift_from, len(out)):
        if "start_sec" in out[i] and out[i]["start_sec"] is not None:
            out[i]["start_sec"] = round(float(out[i]["start_sec"]) + lag_sec, 4)

    return out


def apply_coda_safe_release_taper(
    audio: Any,
    sr: int,
    fade_sec: float = 0.14,
) -> Any:
    """Apply a smooth exponential release taper strictly AFTER trailing coda consonant closure.

    Scans backward from the end of ``audio`` using frame RMS and high-band (> 2.5 kHz) energy
    so phrase-final consonants (``-s``, ``-d``, ``-r``, ``-v``, ``-m``) are never clipped (PAT-017).
    Returns a new NumPy array with the same shape and float64 precision.
    """
    import numpy as np

    arr = np.asarray(audio, dtype=np.float64)
    if arr.size == 0 or fade_sec <= 0.0 or sr <= 0:
        return arr.copy()

    out = arr.copy()
    is_stereo = out.ndim == 2
    mono = np.mean(out, axis=1) if is_stereo else out
    n_samples = mono.shape[0]
    if n_samples < 32:
        return out

    win = max(16, min(n_samples, int(round(0.010 * sr))))  # 10 ms frame
    hop = max(8, win // 2)
    peak_rms = 0.0
    frames: list[tuple[int, int, float, float]] = []
    for start in range(0, n_samples, hop):
        end = min(n_samples, start + win)
        seg = mono[start:end]
        if seg.size == 0:
            continue
        rms = float(np.sqrt(np.mean(seg * seg) + 1e-18))
        if rms > peak_rms:
            peak_rms = rms
        if seg.size >= 8:
            spec = np.fft.rfft(seg)
            freqs = np.fft.rfftfreq(seg.size, d=1.0 / sr)
            hf_mask = freqs >= 2500.0
            hf_rms = float(np.sqrt(np.mean(np.abs(spec[hf_mask]) ** 2) / max(1, seg.size))) if np.any(hf_mask) else 0.0
        else:
            hf_rms = 0.0
        frames.append((start, end, rms, hf_rms))

    if peak_rms < 1e-7 or not frames:
        return out

    rms_thresh = peak_rms * (10.0 ** (-38.0 / 20.0))
    hf_thresh = peak_rms * 0.03
    coda_end = n_samples
    for start, end, rms, hf_rms in reversed(frames):
        if rms >= rms_thresh or hf_rms >= hf_thresh:
            coda_end = end
            break

    # Leave a small 10 ms safety pad after detected coda closure before tapering.
    safety_pad = int(round(0.010 * sr))
    fade_start = min(n_samples, coda_end + safety_pad)
    if fade_start >= n_samples:
        return out

    fade_len = min(n_samples - fade_start, max(1, int(round(fade_sec * sr))))
    fade_end = fade_start + fade_len
    t_norm = np.linspace(0.0, 1.0, fade_len, dtype=np.float64)
    # Smooth exponential curve reaching exact 0.0 at the end of the taper window.
    curve = (np.exp(-5.0 * t_norm) - np.exp(-5.0)) / (1.0 - np.exp(-5.0))
    if is_stereo:
        out[fade_start:fade_end, :] *= curve[:, None]
        if fade_end < n_samples:
            out[fade_end:, :] = 0.0
    else:
        out[fade_start:fade_end] *= curve
        if fade_end < n_samples:
            out[fade_end:] = 0.0
    return out


def passes_cadence_pitch_gate(
    phrase_mae_c: float,
    final_hold_mae_c: float,
    max_phrase_c: float = 18.0,
    max_cadence_c: float = 15.0,
) -> bool:
    """Return True iff overall phrase MAE and sustained cadence-hold MAE clear PAT-019 bounds."""
    import math

    p_val = float(phrase_mae_c)
    c_val = float(final_hold_mae_c)
    if not (math.isfinite(p_val) and math.isfinite(c_val)):
        return False
    return 0.0 <= p_val <= float(max_phrase_c) and 0.0 <= c_val <= float(max_cadence_c)
