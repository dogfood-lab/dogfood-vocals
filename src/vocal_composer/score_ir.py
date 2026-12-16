"""Notation-First VocalScoreIR & Beat-Grid Compiler (supports 4/4, 3/4, and 6/8).

All melodies and vocal drills are authored strictly in musical bars, beats, and standard
rhythmic subdivisions (never arbitrary hand-typed decimal seconds), with explicit lexical
stress, harmonic role, and cadence markers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Any


def swing_beat_to_sec(
    global_beat: float,
    *,
    bpm: float,
    beat_type: int = 4,
    t0_sec: float = 0.50,
    swing_ratio: float = 1.0,
) -> float:
    """Convert a musical global beat (0-indexed from Bar 1 Beat 1) into wall-clock seconds.

    `bpm` is always quarter-note BPM. For `4/4` or `3/4` (`beat_type=4`), 1 beat = 1 quarter;
    for `6/8` (`beat_type=8`), 1 beat = 1 eighth (`(60/bpm) * (4/8)`).
    """
    beat_sec = (60.0 / bpm) * (4.0 / max(1, beat_type))
    whole = math.floor(global_beat + 1e-9)
    frac = global_beat - whole
    if beat_type == 4 and swing_ratio > 1.01 and abs(frac - 0.5) < 0.04:
        swung_frac = swing_ratio / (swing_ratio + 1.0)
        adj_beat = whole + swung_frac
    else:
        adj_beat = global_beat
    return round(t0_sec + adj_beat * beat_sec, 4)


@dataclass(frozen=True)
class VocalNoteSpec:
    """Single musical vocal note authored strictly in bar/beat coordinates."""

    bar: int                     # 1-indexed bar
    beat: float                  # 1-indexed beat within bar (1..4 in 4/4, 1..3 in 3/4, 1..6 in 6/8)
    duration_beats: float        # Duration in time-signature beats
    pitch: int                   # MIDI pitch (0 = explicit breath/rest <SP>)
    word: str                    # Full word sent to singing-voice G2P
    syl_text: str | None = None  # Syllable label for sheet music (e.g. "A-", "-ma-", "-zing")
    stress: str = "unstressed"   # "primary" | "secondary" | "unstressed"
    role: str = "chord_tone"     # "chord_tone" | "guide_tone" | "passing" | "auxiliary" | "appoggiatura" | "suspension" | "blue_note"
    note_type: int = 2           # 1=<SP>, 2=syllable attack, 3=continuation syllable / melisma


@dataclass(frozen=True)
class ChordEventSpec:
    """Harmonic chord event with clean N.P.N. piano voicing and explicit bass note."""

    bar: int
    symbol: str
    bass_midi: int
    voicing_midis: list[int]
    beat: float = 1.0
    duration_beats: float = 4.0
    roman: str = ""
    cadence: str | None = None   # "imperfect" | "perfect" | "relative_major" | "plagal" | "deceptive" | None


@dataclass(frozen=True)
class PhraseSpec:
    """Named vocal phrase built from notation-first VocalNoteSpec events."""

    pid: str
    section: str
    singer: str
    motif_role: str
    lyrics: str
    notes: list[VocalNoteSpec]
    anacrusis_beats: float = 0.0
    cadence: str | None = None
    role: str = "solo"           # "solo" | "harmony_support"
    harmony_of: str | None = None


@dataclass
class VocalScoreIR:
    """Complete notation-first vocal + harmony score compiling to SVS JSON & MusicXML."""

    title: str
    composer: str
    key: str
    bpm: float
    time_signature: str = "4/4"
    swing_ratio: float = 1.0
    accompaniment_style: str = "piano_ballad"  # "piano_ballad" | "arpeggio_68" | "drone_and_guide"
    t0_sec: float = 0.50
    tail_sec: float = 2.50
    n_bars: int = 16
    voice: str = "solomon"
    is_modal: bool = False
    is_drill: bool = False
    license_note: str = "Worldwide Public Domain (original MIT VocalScoreIR arrangement)"
    spoken_pickup: dict[str, Any] | None = None
    chords: list[ChordEventSpec] = field(default_factory=list)
    phrases: list[PhraseSpec] = field(default_factory=list)

    @property
    def beats_per_bar(self) -> int:
        return int(self.time_signature.split("/")[0]) if "/" in self.time_signature else 4

    @property
    def beat_type(self) -> int:
        return int(self.time_signature.split("/")[1]) if "/" in self.time_signature else 4

    def to_global_beat(self, bar: int, beat: float) -> float:
        return (bar - 1) * self.beats_per_bar + (beat - 1.0)

    def compile_score(self) -> dict[str, Any]:
        """Compile symbolic bar/beat notation into exact wall-clock SVS + vocal-critic JSON."""
        beat_sec = (60.0 / self.bpm) * (4.0 / max(1, self.beat_type))
        bar_sec = self.beats_per_bar * beat_sec
        total_sec = round(self.t0_sec + self.n_bars * bar_sec + self.tail_sec, 4)

        compiled_chords: list[dict[str, Any]] = []
        for ch in self.chords:
            gb0 = self.to_global_beat(ch.bar, ch.beat)
            gb1 = gb0 + ch.duration_beats
            st = round(self.t0_sec + gb0 * beat_sec, 4)
            en = round(self.t0_sec + gb1 * beat_sec, 4)
            compiled_chords.append({
                "bar": ch.bar,
                "beat": ch.beat,
                "duration_beats": ch.duration_beats,
                "name": ch.symbol,
                "roman": ch.roman,
                "cadence": ch.cadence,
                "start_sec": st,
                "end_sec": en,
                "bass_midi": ch.bass_midi,
                "voicing_midis": list(ch.voicing_midis),
                "pitches": [ch.bass_midi] + list(ch.voicing_midis),
            })

        compiled_phrases: list[dict[str, Any]] = []
        for ci, ph in enumerate(self.phrases):
            if not ph.notes:
                continue
            sb_notes: list[dict[str, Any]] = []
            syllables: list[dict[str, Any]] = []
            prev_end_gb: float | None = None
            phrase_start_sec: float | None = None
            phrase_end_sec: float = 0.0

            for n in ph.notes:
                gb0 = self.to_global_beat(n.bar, n.beat)
                gb1 = gb0 + n.duration_beats
                t_start = swing_beat_to_sec(
                    gb0, bpm=self.bpm, beat_type=self.beat_type,
                    t0_sec=self.t0_sec, swing_ratio=self.swing_ratio,
                )
                t_end = swing_beat_to_sec(
                    gb1, bpm=self.bpm, beat_type=self.beat_type,
                    t0_sec=self.t0_sec, swing_ratio=self.swing_ratio,
                )
                if prev_end_gb is not None and gb0 > prev_end_gb + 0.05:
                    gap_t0 = swing_beat_to_sec(
                        prev_end_gb, bpm=self.bpm, beat_type=self.beat_type,
                        t0_sec=self.t0_sec, swing_ratio=self.swing_ratio,
                    )
                    gap_d = round(t_start - gap_t0, 4)
                    if gap_d >= 0.08:
                        sb_notes.append({"text": "<SP>", "pitch": 0, "duration": gap_d, "note_type": 1})
                dur_sec = round(max(0.10, t_end - t_start), 4)
                if phrase_start_sec is None:
                    phrase_start_sec = t_start
                phrase_end_sec = max(phrase_end_sec, round(t_start + dur_sec, 4))
                prev_end_gb = gb1

                sb_notes.append({
                    "text": n.word,
                    "pitch": int(n.pitch),
                    "duration": dur_sec,
                    "note_type": int(n.note_type),
                    "bar": n.bar,
                    "beat": n.beat,
                    "duration_beats": n.duration_beats,
                    "stress": n.stress,
                    "role": n.role,
                    "start_sec": t_start,
                })
                if n.pitch > 0:
                    syllables.append({
                        "word": n.word,
                        "syl_text": n.syl_text if n.syl_text is not None else n.word,
                        "pitch": int(n.pitch),
                        "bar": n.bar,
                        "beat": n.beat,
                        "duration_beats": n.duration_beats,
                        "stress": n.stress,
                        "role": n.role,
                        "start_sec": t_start,
                        "duration_sec": dur_sec,
                        "note_type": int(n.note_type),
                    })

            first_gb = self.to_global_beat(ph.notes[0].bar, ph.notes[0].beat)
            compiled_phrases.append({
                "pid": ph.pid,
                "singer": ph.singer,
                "role": ph.role,
                "harmony_of": ph.harmony_of,
                "section": ph.section,
                "motif_role": ph.motif_role,
                "anacrusis_beats": ph.anacrusis_beats,
                "cadence": ph.cadence,
                "chunk_idx": ci,
                "start_beat_global": round(first_gb, 4),
                "start_sec": round(phrase_start_sec or 0.0, 4),
                "end_sec": round(phrase_end_sec, 4),
                "active_dur_sec": round(phrase_end_sec - (phrase_start_sec or 0.0), 4),
                "lyrics": ph.lyrics,
                "syllables": syllables,
                "sembridge_notes": sb_notes,
            })

        return {
            "schema_version": "vocal-score-ir/v3",
            "title": self.title,
            "composer": self.composer,
            "voice": self.voice,
            "key": self.key,
            "is_modal": self.is_modal,
            "is_drill": self.is_drill,
            "license_note": self.license_note,
            "accompaniment_style": self.accompaniment_style,
            "bpm": self.bpm,
            "time_signature": self.time_signature,
            "swing_ratio": self.swing_ratio,
            "n_bars": self.n_bars,
            "t0_sec": self.t0_sec,
            "total_sec": total_sec,
            "spoken_pickup": self.spoken_pickup,
            "chords": compiled_chords,
            "phrases": compiled_phrases,
        }


def render_bare_melody_preview(
    score: dict[str, Any],
    out_wav: Path | str,
    *,
    melody_octave_shift: int = 12,
    include_guide_melody: bool = True,
    sr: int = 44_100,
    use_salamander: bool = True,
) -> dict[str, Any]:
    """Convenience wrapper delegating to `dogfood_vocals.accompaniment.render_clean_vocal_guide`."""
    from dogfood_vocals.accompaniment import render_clean_vocal_guide

    return render_clean_vocal_guide(
        score,
        out_wav,
        melody_octave_shift=melody_octave_shift,
        include_guide_melody=include_guide_melody,
        sr=sr,
        use_salamander=use_salamander,
    )
