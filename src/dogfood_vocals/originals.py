"""Declarative Original Song Score Compiler for dogfood-vocals & SemBridge SVS.

Pure Python stdlib (zero external dependencies). Compiles structured song specs
into standard ``score.json`` dictionaries ready for both
``render_clean_vocal_guide(..., stanza_pyramid=True, tail_sec=4.5)`` and
``SemBridge`` synthesis, automatically running the ``vocal_composer.song_craft``
pipeline (diction hazard sanitization, 55 ms sibilant-vowel micro-rests,
progressive vibrato arc planning, and reference tessitura matching).
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

from vocal_composer.song_craft import (
    insert_sibilant_vowel_micro_rests,
    match_reference_tessitura,
    plan_progressive_vibrato_arc,
    sanitize_svs_diction_hazards,
)

VALID_METERS: dict[str, int] = {"3/4": 3, "4/4": 4}
MIDI_MIN = 36
MIDI_MAX = 88
BASS_MIDI_MIN = 24
BASS_MIDI_MAX = 88
MICRO_REST_GAP_SEC = 0.130

_NOTE_TO_PC: dict[str, int] = {
    "C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3,
    "E": 4, "F": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8,
    "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11,
}
_KEY_RE = re.compile(r"^\s*([A-Ga-g][#b]?)")
_MAJOR_INTERVALS = (0, 2, 4, 5, 7, 9, 11)
_MINOR_INTERVALS = (0, 2, 3, 5, 7, 8, 10)


@dataclass(frozen=True)
class SyllableNoteSpec:
    """Single syllable or rest event inside an original song phrase."""

    text: str
    midi: int
    beats: float
    note_type: int = 2


@dataclass(frozen=True)
class PhraseSpec:
    """One vocal phrase anchored at ``start_beat`` inside a verse/stanza."""

    pid: str
    verse: int
    start_beat: float
    syllables: tuple[SyllableNoteSpec, ...]
    cadence: bool = False
    singer: str = "lead"


@dataclass(frozen=True)
class ChordSpanSpec:
    """Single backing harmony chord span in beats."""

    symbol: str
    start_beat: float
    beats: float
    bass_midi: int
    voicing_midis: tuple[int, ...]
    bar: int | None = None


@dataclass(frozen=True)
class OriginalSongSpec:
    """Complete declarative specification for compiling an original song score."""

    song_id: str
    title: str
    key: str
    phrases: tuple[PhraseSpec, ...]
    chords: tuple[ChordSpanSpec, ...] = ()
    mode: str = "major"
    bpm: float = 76.0
    meter: str = "4/4"
    accompaniment_style: str = "studio_piano_bass"
    scale_pcs: tuple[int, ...] | None = None


def load_original_song_spec(path_or_dict: str | Path | dict[str, Any]) -> OriginalSongSpec:
    """Load and parse an ``OriginalSongSpec`` from a JSON path or mapping."""
    if isinstance(path_or_dict, (str, Path)):
        raw = json.loads(Path(path_or_dict).read_text(encoding="utf-8"))
    elif isinstance(path_or_dict, dict):
        raw = path_or_dict
    else:
        raise ValueError("path_or_dict must be a JSON file path or dict.")
    if not isinstance(raw, dict):
        raise ValueError("Original song spec JSON root must be an object.")

    phrases_out: list[PhraseSpec] = []
    for p in raw.get("phrases", []):
        sylls = tuple(
            SyllableNoteSpec(
                text=str(n["text"]),
                midi=int(n["midi"]),
                beats=float(n["beats"]),
                note_type=int(n.get("note_type", 2)),
            )
            for n in p.get("syllables", [])
        )
        phrases_out.append(
            PhraseSpec(
                pid=str(p["pid"]),
                verse=int(p.get("verse", 0)),
                start_beat=float(p["start_beat"]),
                syllables=sylls,
                cadence=bool(p.get("cadence", False)),
                singer=str(p.get("singer", "lead")),
            )
        )

    chords_out = tuple(
        ChordSpanSpec(
            symbol=str(c["symbol"]),
            start_beat=float(c["start_beat"]),
            beats=float(c["beats"]),
            bass_midi=int(c["bass_midi"]),
            voicing_midis=tuple(int(m) for m in c.get("voicing_midis", [])),
            bar=int(c["bar"]) if c.get("bar") is not None else None,
        )
        for c in raw.get("chords", [])
    )
    raw_scale = raw.get("scale_pcs")
    scale_pcs = tuple(int(pc) for pc in raw_scale) if raw_scale is not None else None

    return OriginalSongSpec(
        song_id=str(raw["song_id"]),
        title=str(raw["title"]),
        key=str(raw["key"]),
        phrases=tuple(phrases_out),
        chords=chords_out,
        mode=str(raw.get("mode", "major")),
        bpm=float(raw.get("bpm", 76.0)),
        meter=str(raw.get("meter", "4/4")),
        accompaniment_style=str(raw.get("accompaniment_style", "studio_piano_bass")),
        scale_pcs=scale_pcs,
    )


def _resolve_scale_pcs(spec: OriginalSongSpec) -> frozenset[int] | None:
    if spec.scale_pcs is not None:
        return frozenset(int(pc) % 12 for pc in spec.scale_pcs)
    m = _KEY_RE.match(spec.key)
    if not m:
        return None
    tonic = _NOTE_TO_PC.get(m.group(1).upper())
    if tonic is None:
        return None
    mode_low = spec.mode.strip().lower()
    if "min" in mode_low or "dor" in mode_low or "aeol" in mode_low:
        intervals = _MINOR_INTERVALS
    else:
        intervals = _MAJOR_INTERVALS
    return frozenset((tonic + iv) % 12 for iv in intervals)


def _validate_spec(spec: OriginalSongSpec) -> int:
    if not spec.song_id.strip():
        raise ValueError("OriginalSongSpec.song_id must be a non-empty string.")
    if not spec.title.strip():
        raise ValueError("OriginalSongSpec.title must be a non-empty string.")
    if not spec.key.strip():
        raise ValueError("OriginalSongSpec.key must be a non-empty string.")
    if spec.meter not in VALID_METERS:
        raise ValueError(
            f"Unsupported meter '{spec.meter}'. Expected one of {sorted(VALID_METERS)}."
        )
    if spec.bpm <= 0.0:
        raise ValueError(f"OriginalSongSpec.bpm must be > 0; got {spec.bpm}.")
    if not spec.phrases:
        raise ValueError("OriginalSongSpec.phrases must contain at least one phrase.")

    prev_phrase_start = -1.0
    for ph in spec.phrases:
        if not ph.pid.strip():
            raise ValueError("PhraseSpec.pid must be a non-empty string.")
        if ph.verse < 0:
            raise ValueError(f"Phrase '{ph.pid}' verse must be >= 0; got {ph.verse}.")
        if ph.start_beat < 0.0:
            raise ValueError(
                f"Phrase '{ph.pid}' start_beat must be >= 0; got {ph.start_beat}."
            )
        if ph.start_beat < prev_phrase_start:
            raise ValueError(
                f"Phrase timestamps must be monotonic; '{ph.pid}' starts at beat "
                f"{ph.start_beat} < previous {prev_phrase_start}."
            )
        prev_phrase_start = ph.start_beat

        if not ph.syllables:
            raise ValueError(f"Phrase '{ph.pid}' must contain at least one syllable.")
        for note in ph.syllables:
            if note.beats <= 0.0:
                raise ValueError(
                    f"Phrase '{ph.pid}' note '{note.text}' beats must be > 0; got {note.beats}."
                )
            is_rest = note.midi == 0 or note.text == "<SP>"
            if is_rest:
                if note.midi != 0:
                    raise ValueError(
                        f"Rest token '{note.text}' in phrase '{ph.pid}' must have midi == 0; got {note.midi}."
                    )
            elif not (MIDI_MIN <= note.midi <= MIDI_MAX):
                raise ValueError(
                    f"Phrase '{ph.pid}' note '{note.text}' midi {note.midi} "
                    f"outside valid range {MIDI_MIN}..{MIDI_MAX}."
                )

    prev_chord_start = -1.0
    for ch in spec.chords:
        if not ch.symbol.strip():
            raise ValueError("ChordSpanSpec.symbol must be a non-empty string.")
        if ch.start_beat < 0.0:
            raise ValueError(
                f"Chord '{ch.symbol}' start_beat must be >= 0; got {ch.start_beat}."
            )
        if ch.start_beat < prev_chord_start:
            raise ValueError(
                f"Chord timestamps must be monotonic; '{ch.symbol}' starts at beat "
                f"{ch.start_beat} < previous {prev_chord_start}."
            )
        prev_chord_start = ch.start_beat
        if ch.beats <= 0.0:
            raise ValueError(f"Chord '{ch.symbol}' beats must be > 0; got {ch.beats}.")
        if not (BASS_MIDI_MIN <= ch.bass_midi <= BASS_MIDI_MAX):
            raise ValueError(
                f"Chord '{ch.symbol}' bass_midi {ch.bass_midi} "
                f"outside valid range {BASS_MIDI_MIN}..{BASS_MIDI_MAX}."
            )
        if not ch.voicing_midis:
            raise ValueError(f"Chord '{ch.symbol}' voicing_midis must be non-empty.")
        for vm in ch.voicing_midis:
            if not (MIDI_MIN <= vm <= MIDI_MAX):
                raise ValueError(
                    f"Chord '{ch.symbol}' voicing MIDI {vm} "
                    f"outside valid range {MIDI_MIN}..{MIDI_MAX}."
                )

    return VALID_METERS[spec.meter]


def compile_original_song_score(
    spec: OriginalSongSpec,
    *,
    prompt_low_midi: int = 52,
    prompt_high_midi: int = 64,
    vibrato_style: str = "ballad",
) -> dict[str, Any]:
    """Compile an ``OriginalSongSpec`` into a ``dogfood-vocals`` + ``SemBridge`` score dict."""
    beats_per_bar = _validate_spec(spec)
    sec_per_beat = 60.0 / float(spec.bpm)
    scale_pcs = _resolve_scale_pcs(spec)

    compiled_phrases: list[dict[str, Any]] = []
    total_hazards_sanitized = 0
    total_micro_rests_inserted = 0
    total_out_of_scale = 0
    max_end_sec = 0.0

    for ph in spec.phrases:
        phrase_start_sec = round(ph.start_beat * sec_per_beat, 4)
        cursor_sec = phrase_start_sec
        raw_notes: list[dict[str, Any]] = []

        for note in ph.syllables:
            dur_sec = round(float(note.beats) * sec_per_beat, 6)
            is_rest = note.midi == 0 or note.text == "<SP>"
            raw_notes.append(
                {
                    "text": "<SP>" if is_rest else note.text,
                    "pitch": 0 if is_rest else int(note.midi),
                    "duration": dur_sec,
                    "note_type": 1 if is_rest else int(note.note_type),
                    "start_sec": round(cursor_sec, 4),
                }
            )
            cursor_sec += dur_sec

        sanitized = sanitize_svs_diction_hazards(raw_notes)
        total_hazards_sanitized += max(0, len(sanitized) - len(raw_notes))
        # Count single-token respellings as well (same length, altered text).
        if len(sanitized) == len(raw_notes):
            for before, after in zip(raw_notes, sanitized):
                if before["text"] != after["text"]:
                    total_hazards_sanitized += 1

        crafted_notes = insert_sibilant_vowel_micro_rests(
            sanitized, gap_sec=MICRO_REST_GAP_SEC
        )
        total_micro_rests_inserted += max(0, len(crafted_notes) - len(sanitized))

        # Beat-locked duration-preserving micro-rest borrowing: keep downstream
        # syllables locked to chord barlines instead of drifting +130 ms late.
        if len(crafted_notes) > len(sanitized):
            san_i = 0
            locked_notes: list[dict[str, Any]] = []
            for item in crafted_notes:
                if (
                    san_i < len(sanitized)
                    and item.get("text") == sanitized[san_i].get("text")
                    and int(item.get("pitch", 0)) == int(sanitized[san_i].get("pitch", 0))
                ):
                    locked_notes.append(dict(item))
                    san_i += 1
                else:
                    rest_item = dict(item)
                    if rest_item.get("text") == "<SP>" and locked_notes:
                        gap = float(rest_item["duration"])
                        prev = locked_notes[-1]
                        if prev.get("text") != "<SP>" and int(prev.get("pitch", 0)) > 0:
                            prev_dur = float(prev["duration"])
                            borrow = min(gap, max(0.0, prev_dur - 0.22))
                            prev["duration"] = round(prev_dur - borrow, 6)
                    locked_notes.append(rest_item)
            crafted_notes = locked_notes

        syllables_out: list[dict[str, Any]] = []
        sembridge_out: list[dict[str, Any]] = []
        lyric_tokens: list[str] = []
        t_cur = phrase_start_sec

        for item in crafted_notes:
            tok = str(item["text"])
            pitch = int(item["pitch"])
            dur = round(float(item["duration"]), 6)
            ntype = int(item.get("note_type", 1 if pitch == 0 else 2))
            if pitch > 0 and scale_pcs is not None and (pitch % 12) not in scale_pcs:
                total_out_of_scale += 1
            if tok != "<SP>" and pitch > 0:
                if not (ntype == 3 and lyric_tokens and lyric_tokens[-1] == tok):
                    lyric_tokens.append(tok)
            sembridge_out.append(
                {
                    "text": tok,
                    "pitch": pitch,
                    "duration": dur,
                    "note_type": ntype,
                    "start_sec": round(t_cur, 4),
                }
            )
            if pitch > 0 and tok != "<SP>":
                syllables_out.append(
                    {
                        "word": tok,
                        "pitch": pitch,
                        "duration_sec": dur,
                        "start_sec": round(t_cur, 4),
                        "note_type": ntype,
                    }
                )
            t_cur += dur

        phrase_end_sec = round(t_cur, 4)
        if phrase_end_sec > max_end_sec:
            max_end_sec = phrase_end_sec

        compiled_phrases.append(
            {
                "pid": ph.pid,
                "verse": ph.verse,
                "singer": ph.singer,
                "cadence": bool(ph.cadence),
                "lyrics": " ".join(lyric_tokens),
                "start_sec": phrase_start_sec,
                "end_sec": phrase_end_sec,
                "syllables": syllables_out,
                "sembridge_notes": sembridge_out,
            }
        )

    compiled_chords: list[dict[str, Any]] = []
    for ch in spec.chords:
        ch_start = round(ch.start_beat * sec_per_beat, 4)
        ch_end = round((ch.start_beat + ch.beats) * sec_per_beat, 4)
        bar_num = ch.bar if ch.bar is not None else int(ch.start_beat // beats_per_bar) + 1
        if ch_end > max_end_sec:
            max_end_sec = ch_end
        compiled_chords.append(
            {
                "start_sec": ch_start,
                "end_sec": ch_end,
                "bar": int(bar_num),
                "bass_midi": int(ch.bass_midi),
                "voicing_midis": [int(m) for m in ch.voicing_midis],
                "symbol": ch.symbol,
            }
        )

    vibrato_plans = plan_progressive_vibrato_arc(compiled_phrases, style=vibrato_style)
    for ph_dict, vplan in zip(compiled_phrases, vibrato_plans):
        ph_dict["vibrato_plan"] = {
            "prompt_mode": vplan.prompt_mode,
            "target_extent_cents": vplan.target_extent_cents,
            "min_extent_cents": vplan.min_extent_cents,
            "max_extent_cents": vplan.max_extent_cents,
            "release_fade_sec": vplan.release_fade_sec,
            "is_climax": vplan.is_climax,
        }

    score: dict[str, Any] = {
        "schema_version": "dogfood-vocals-score/v1",
        "song_id": spec.song_id,
        "title": spec.title,
        "key": spec.key,
        "mode": spec.mode,
        "bpm": float(spec.bpm),
        "meter": spec.meter,
        "time_signature": spec.meter,
        "t0_sec": 0.0,
        "accompaniment_style": spec.accompaniment_style,
        "total_sec": round(max_end_sec, 4),
        "phrases": compiled_phrases,
        "chords": compiled_chords,
    }

    tessitura = match_reference_tessitura(
        score,
        prompt_low_midi=prompt_low_midi,
        prompt_high_midi=prompt_high_midi,
    )

    from vocal_critic.preflight import audit_score_preflight

    pf = audit_score_preflight(score)
    pf_metrics = pf.metrics
    harmony_preflight = {
        "verdict": pf.verdict,
        "score_0_100": round(float(pf.score_0_100), 2),
        "chord_clashes": int(pf_metrics.get("chord_clashes", 0)),
        "severe_chord_clashes": int(pf_metrics.get("severe_chord_clashes", 0)),
        "voicing_clashes": int(pf_metrics.get("voicing_clashes", 0)),
        "wide_leaps_ge8st": int(pf_metrics.get("wide_leaps_ge8st", 0)),
        "on_grid_pct": round(float(pf_metrics.get("on_grid_pct", 100.0)), 2),
        "off_grid_phrase_starts": int(pf_metrics.get("off_grid_phrase_starts", 0)),
        "overheld_routine_endings": int(pf_metrics.get("overheld_routine_endings", 0)),
        "routine_ending_mean_beats": round(float(pf_metrics.get("routine_ending_mean_beats", 0.0)), 2),
        "issue_codes": [issue.code for issue in pf.issues],
    }

    score["craft_preflight"] = {
        "tessitura": {
            "verdict": tessitura.verdict,
            "song_low_midi": tessitura.song_low_midi,
            "song_high_midi": tessitura.song_high_midi,
            "prompt_low_midi": tessitura.prompt_low_midi,
            "prompt_high_midi": tessitura.prompt_high_midi,
            "recommended_transpose_semitones": tessitura.recommended_transpose_semitones,
            "summary": tessitura.summary,
        },
        "vibrato_plan": [
            {
                "pid": vp.pid,
                "prompt_mode": vp.prompt_mode,
                "target_extent_cents": vp.target_extent_cents,
                "release_fade_sec": vp.release_fade_sec,
                "is_climax": vp.is_climax,
            }
            for vp in vibrato_plans
        ],
        "micro_rests_inserted": total_micro_rests_inserted,
        "diction_hazards_sanitized": total_hazards_sanitized,
        "out_of_scale_count": total_out_of_scale,
        "harmony_preflight": harmony_preflight,
    }
    return score
