"""Standardized Vocal Mechanics & Lyric Drills (M01-M07) for dogfood-vocals.

Each drill isolates a single vocal synthesis or performance lever (vowel sustain, stepwise
scale intonation, interval leap cliff, rhythmic duration staircase, consonant-vowel diction,
register sweet-spot sweep, and Vaccai-style cantabile phrasing) so any singing model can be
calibrated objectively without genre-specific arrangement confounders.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from vocal_composer import ChordEventSpec, PhraseSpec, VocalNoteSpec, VocalScoreIR

# Singer center keys so every drill sits comfortably inside verified sweet spots:
#   solomon: baritone D3-F4 (MIDI 50-65) -> tonic G3 (55) or D3 (50)
#   celeste: warm alto F3-Ab4 (MIDI 53-68) -> tonic Bb3 (58) or F3 (53)
SINGER_DRILL_ANCHORS: dict[str, dict[str, int | str]] = {
    "solomon": {
        "major_tonic": 55, "major_key": "G Major", "major_bass": 43,
        "minor_tonic": 50, "minor_key": "D Minor", "minor_bass": 38,
        "low_tonic": 50, "low_key": "D Major", "low_bass": 38,
        "center_pitch": 55, "center_key": "G Major",
        "sweep_low": 50, "sweep_hi": 65,
    },
    "celeste": {
        "major_tonic": 58, "major_key": "Bb Major", "major_bass": 46,
        "minor_tonic": 53, "minor_key": "F Minor", "minor_bass": 41,
        "low_tonic": 53, "low_key": "F Major", "low_bass": 41,
        "center_pitch": 58, "center_key": "Bb Major",
        "sweep_low": 53, "sweep_hi": 68,
    },
}


@dataclass(frozen=True)
class DrillMeta:
    id: str
    title: str
    lever: str
    pedagogy: str
    builder: Callable[[str], VocalScoreIR]


def _anchor(singer: str) -> dict[str, int | str]:
    return SINGER_DRILL_ANCHORS.get(singer.lower().strip(), SINGER_DRILL_ANCHORS["solomon"])


def _major_triad(tonic: int, bass: int) -> tuple[int, list[int]]:
    # Open N.P.N. triad below/around vocal center (zero internal semitone clusters)
    t_lo = tonic - 12 if tonic - 12 >= 45 else tonic
    return bass, [t_lo, t_lo + 4, t_lo + 7]


def _minor_triad(tonic: int, bass: int) -> tuple[int, list[int]]:
    t_lo = tonic - 12 if tonic - 12 >= 45 else tonic
    return bass, [t_lo, t_lo + 3, t_lo + 7]


def _dom7_voicing(tonic: int, bass: int) -> tuple[int, list[int]]:
    # V7 over tonic
    v_bass = bass + 7
    while v_bass > 48:
        v_bass -= 12
    t_lo = tonic - 12 if tonic - 12 >= 45 else tonic
    return v_bass, [t_lo - 1, t_lo + 2, t_lo + 5]


def _note(bar: int, beat: float, dur: float, pitch: int, word: str,
          stress: str = "unstressed", role: str = "chord_tone",
          syl_text: str | None = None, note_type: int = 2) -> VocalNoteSpec:
    return VocalNoteSpec(
        bar=bar, beat=beat, duration_beats=dur, pitch=pitch,
        word=word, syl_text=syl_text or word, stress=stress, role=role, note_type=note_type,
    )


def build_m01_vowel_sustain(singer: str = "solomon") -> VocalScoreIR:
    """M01: Pure Italian-style 5-vowel sustain & vibrato bloom (Ah / Eh / Ee / Oh / Oo)."""
    a = _anchor(singer)
    p = int(a["center_pitch"])
    bm, voic = _major_triad(p, int(a["major_bass"]))
    key_name = str(a["center_key"])
    sym = key_name.split()[0]

    vowels = [
        ("p1_ah", "ah", "Ah"),
        ("p2_eh", "eh", "Eh"),
        ("p3_ee", "ee", "Ee"),
        ("p4_oh", "oh", "Oh"),
        ("p5_oo", "oo", "Oo"),
    ]
    chords = [
        ChordEventSpec(bar=b, beat=1.0, duration_beats=4.0, symbol=sym, bass_midi=bm, voicing_midis=voic, roman="I")
        for b in range(1, 12)
    ]
    phrases: list[PhraseSpec] = []
    for idx, (pid, word, label) in enumerate(vowels):
        bar = 2 + idx * 2  # Bars 2, 4, 6, 8, 10 (1-bar breath rest between each vowel)
        phrases.append(PhraseSpec(
            pid=pid, section="M01", singer=singer, motif_role=f"vowel_{word}",
            lyrics=label,
            notes=[_note(bar, 1.0, 3.0, p, word, stress="primary", syl_text=label)],
        ))

    return VocalScoreIR(
        title=f"Drill M01: Pure Vowel Sustain & Vibrato Bloom ({singer.title()}, {key_name})",
        composer="dogfood-vocals · Bel Canto Mechanics",
        key=key_name,
        bpm=72.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="drone_and_guide",
        n_bars=11,
        voice=singer,
        is_drill=True,
        license_note="MIT (original vocal mechanics drill)",
        chords=chords,
        phrases=phrases,
    )


def build_m02_five_note_scales(singer: str = "solomon") -> VocalScoreIR:
    """M02: 5-Note Major & Minor Stepwise Scales (Do-Re-Mi-Fa-Sol-Fa-Mi-Re-Do)."""
    a = _anchor(singer)
    t_maj = int(a["major_tonic"])
    bm_maj, v_maj = _major_triad(t_maj, int(a["major_bass"]))
    maj_sym = str(a["major_key"]).split()[0]
    min_sym = f"{maj_sym}m"
    bm_min, v_min = _minor_triad(t_maj, int(a["major_bass"]))

    # Bars 1 intro; Bars 2-4 Major Solfege; Bars 6-8 Major pure 'La'; Bars 10-12 Minor Solfege
    chords = [
        *[ChordEventSpec(bar=b, beat=1.0, duration_beats=4.0, symbol=maj_sym, bass_midi=bm_maj, voicing_midis=v_maj, roman="I") for b in range(1, 10)],
        *[ChordEventSpec(bar=b, beat=1.0, duration_beats=4.0, symbol=min_sym, bass_midi=bm_min, voicing_midis=v_min, roman="i") for b in range(10, 14)],
    ]
    maj_ivs = [0, 2, 4, 5, 7, 5, 4, 2, 0]
    min_ivs = [0, 2, 3, 5, 7, 5, 3, 2, 0]
    solfege_maj = ["Do", "Re", "Mi", "Fa", "Sol", "Fa", "Mi", "Re", "Do"]
    solfege_min = ["Do", "Re", "Me", "Fa", "Sol", "Fa", "Me", "Re", "Do"]

    def _scale_notes(start_bar: int, ivs: list[int], words: list[str]) -> list[VocalNoteSpec]:
        coords = [
            (start_bar, 1.0, 1.0, "primary"),
            (start_bar, 2.0, 1.0, "unstressed"),
            (start_bar, 3.0, 1.0, "primary"),
            (start_bar, 4.0, 1.0, "unstressed"),
            (start_bar + 1, 1.0, 1.0, "primary"),
            (start_bar + 1, 2.0, 1.0, "unstressed"),
            (start_bar + 1, 3.0, 1.0, "primary"),
            (start_bar + 1, 4.0, 1.0, "unstressed"),
            (start_bar + 2, 1.0, 2.0, "primary"),
        ]
        return [
            _note(b, bt, d, t_maj + iv, w.lower(), stress=st, role="chord_tone" if iv in (0, 3, 4, 7) else "passing", syl_text=w)
            for (b, bt, d, st), iv, w in zip(coords, ivs, words)
        ]

    phrases = [
        PhraseSpec("p1_maj_solfege", "M02_Major", singer, "scale_maj_solfege", " ".join(solfege_maj), _scale_notes(2, maj_ivs, solfege_maj)),
        PhraseSpec("p2_maj_la",      "M02_Major", singer, "scale_maj_la",      "La " * 9,               _scale_notes(6, maj_ivs, ["La"] * 9)),
        PhraseSpec("p3_min_solfege", "M02_Minor", singer, "scale_min_solfege", " ".join(solfege_min), _scale_notes(10, min_ivs, solfege_min)),
    ]
    return VocalScoreIR(
        title=f"Drill M02: 5-Note Major & Minor Stepwise Scales ({singer.title()}, {a['major_key']})",
        composer="dogfood-vocals · Intonation Calibration",
        key=str(a["major_key"]),
        bpm=84.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="drone_and_guide",
        n_bars=13,
        voice=singer,
        is_drill=True,
        license_note="MIT (original vocal mechanics drill)",
        chords=chords,
        phrases=phrases,
    )


def build_m03_interval_leap_ladder(singer: str = "solomon") -> VocalScoreIR:
    """M03: Controlled Interval Leap Ladder (2nd -> 3rd -> 4th -> 5th -> 6th -> 7th -> Octave)."""
    a = _anchor(singer)
    t = int(a["low_tonic"])  # D3 (50) for Solomon -> D4 (62); F3 (53) for Celeste -> F4 (65)
    bm = int(a["low_bass"])
    t_lo = t - 12 if t - 12 >= 45 else t
    # Open tonic-fifth drone (no 3rd) so 4th/7th leap targets never clash with a static triad 3rd
    voic = [t_lo, t_lo + 7]
    key_name = str(a["low_key"])
    sym = f"{key_name.split()[0]}5"

    # 7 isolated leaps, 2 bars each (Bar N: root -> target -> root; Bar N+1: clean breath)
    steps = [
        ("iv_2nd", "one two one",   2,  "two"),
        ("iv_3rd", "one three one", 4,  "three"),
        ("iv_4th", "one four one",  5,  "four"),
        ("iv_5th", "one five one",  7,  "five"),
        ("iv_6th", "one six one",   9,  "six"),
        ("iv_7th", "one sev-en",    11, "high"),
        ("iv_8ve", "one eight one", 12, "eight"),
    ]
    n_bars = 2 + len(steps) * 2
    chords = [
        ChordEventSpec(bar=b, beat=1.0, duration_beats=4.0, symbol=sym, bass_midi=bm, voicing_midis=voic, roman="I")
        for b in range(1, n_bars + 1)
    ]
    phrases: list[PhraseSpec] = []
    for idx, (pid, lyr, iv, lbl) in enumerate(steps):
        bar = 2 + idx * 2
        phrases.append(PhraseSpec(
            pid=pid, section="M03", singer=singer, motif_role=pid, lyrics=lyr,
            notes=[
                _note(bar, 1.0, 1.0, t,      "one", stress="primary", syl_text="One"),
                _note(bar, 2.0, 1.5, t + iv, lbl,   stress="secondary", role="chord_tone" if iv in (4, 7, 12) else "passing", syl_text=lbl.title()),
                _note(bar, 3.5, 1.5, t,      "one", stress="unstressed", syl_text="one"),
            ],
        ))
    return VocalScoreIR(
        title=f"Drill M03: Interval Leap Ladder 2nd to Octave ({singer.title()}, {key_name})",
        composer="dogfood-vocals · Lever Discovery Matrix",
        key=key_name,
        bpm=76.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="drone_and_guide",
        n_bars=n_bars,
        voice=singer,
        is_drill=True,
        license_note="MIT (original vocal mechanics drill)",
        chords=chords,
        phrases=phrases,
    )


def build_m04_duration_agility_staircase(singer: str = "solomon") -> VocalScoreIR:
    """M04: Duration & Rhythmic Agility Staircase (Whole -> Half -> Quarter -> Eighth)."""
    a = _anchor(singer)
    t = int(a["major_tonic"])
    bm, voic = _major_triad(t, int(a["major_bass"]))
    key_name = str(a["major_key"])
    sym = key_name.split()[0]

    chords = [
        ChordEventSpec(bar=b, beat=1.0, duration_beats=4.0, symbol=sym, bass_midi=bm, voicing_midis=voic, roman="I")
        for b in range(1, 12)
    ]
    phrases = [
        # Bar 2: Whole note (3.0 s at 80 BPM)
        PhraseSpec("p1_whole", "M04", singer, "whole", "Long", [
            _note(2, 1.0, 4.0, t, "long", stress="primary", syl_text="Long"),
        ]),
        # Bar 4: Half notes (1.50 s each)
        PhraseSpec("p2_half", "M04", singer, "half", "Slow breath", [
            _note(4, 1.0, 2.0, t,     "slow",   stress="primary", syl_text="Slow"),
            _note(4, 3.0, 2.0, t + 4, "breath", stress="primary", syl_text="breath"),
        ]),
        # Bar 6: Quarter notes (0.75 s each)
        PhraseSpec("p3_quarter", "M04", singer, "quarter", "Walk down the road", [
            _note(6, 1.0, 1.0, t,     "walk", stress="primary",    syl_text="Walk"),
            _note(6, 2.0, 1.0, t + 2, "down", stress="unstressed", role="passing", syl_text="down"),
            _note(6, 3.0, 1.0, t + 4, "the",  stress="primary",    syl_text="the"),
            _note(6, 4.0, 1.0, t + 2, "road", stress="unstressed", role="passing", syl_text="road"),
        ]),
        # Bar 8: Eighth notes (0.375 s each) + Bar 9 Beat 1 landing
        PhraseSpec("p4_eighth", "M04", singer, "eighth", "Step light-ly on the stone and stay", [
            _note(8, 1.0, 0.5, t,     "step",  stress="primary",    syl_text="Step"),
            _note(8, 1.5, 0.5, t + 2, "light", stress="unstressed", role="passing", syl_text="light"),
            _note(8, 2.0, 0.5, t + 4, "on",    stress="unstressed", syl_text="on"),
            _note(8, 2.5, 0.5, t + 5, "the",   stress="unstressed", role="passing", syl_text="the"),
            _note(8, 3.0, 0.5, t + 7, "warm",  stress="primary",    syl_text="warm"),
            _note(8, 3.5, 0.5, t + 5, "bright", stress="unstressed", role="passing", syl_text="bright"),
            _note(8, 4.0, 0.5, t + 4, "stone", stress="unstressed", syl_text="stone"),
            _note(8, 4.5, 0.5, t + 2, "and",   stress="unstressed", role="passing", syl_text="and"),
            _note(9, 1.0, 2.0, t,     "stay",  stress="primary",    syl_text="stay"),
        ]),
    ]
    return VocalScoreIR(
        title=f"Drill M04: Duration & Agility Staircase ({singer.title()}, {key_name})",
        composer="dogfood-vocals · Rhythmic Floor/Ceiling",
        key=key_name,
        bpm=80.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=11,
        voice=singer,
        is_drill=True,
        license_note="MIT (original vocal mechanics drill)",
        chords=chords,
        phrases=phrases,
    )


def build_m05_diction_clarity(singer: str = "solomon") -> VocalScoreIR:
    """M05: Consonant-Vowel Diction & Lyric Clarity (nasals, plosives, fricatives, clusters)."""
    a = _anchor(singer)
    t = int(a["major_tonic"])
    bm, voic = _major_triad(t, int(a["major_bass"]))
    key_name = str(a["major_key"])
    sym = key_name.split()[0]

    chords = [
        ChordEventSpec(bar=b, beat=1.0, duration_beats=4.0, symbol=sym, bass_midi=bm, voicing_midis=voic, roman="I")
        for b in range(1, 13)
    ]
    phrases = [
        # Phrase 1: Classic Bel Canto labial/vowel alignment "May me my mo moo"
        PhraseSpec("p1_labials", "M05", singer, "labials", "May me my mo moo", [
            _note(2, 1.0, 1.0, t,     "may", stress="primary",    syl_text="May"),
            _note(2, 2.0, 1.0, t + 2, "me",  stress="unstressed", role="passing", syl_text="me"),
            _note(2, 3.0, 1.0, t + 4, "my",  stress="primary",    syl_text="my"),
            _note(2, 4.0, 1.0, t + 2, "mo",  stress="unstressed", role="passing", syl_text="mo"),
            _note(3, 1.0, 2.0, t,     "moo", stress="primary",    syl_text="moo"),
        ]),
        # Phrase 2: Plosives (b/p/t/d/k) on clear English monosyllables
        PhraseSpec("p2_plosives", "M05", singer, "plosives", "Bright bells ring deep past dark pine trees", [
            _note(5, 1.0, 1.0, t,     "bright", stress="primary",    syl_text="Bright"),
            _note(5, 2.0, 0.5, t + 2, "bells",  stress="unstressed", role="passing", syl_text="bells"),
            _note(5, 2.5, 0.5, t + 4, "ring",   stress="secondary",  syl_text="ring"),
            _note(5, 3.0, 1.0, t + 5, "deep",   stress="primary",    role="passing", syl_text="deep"),
            _note(5, 4.0, 0.5, t + 4, "past",   stress="unstressed", syl_text="past"),
            _note(5, 4.5, 0.5, t + 2, "dark",   stress="unstressed", role="passing", syl_text="dark"),
            _note(6, 1.0, 2.0, t,     "trees",  stress="primary",    syl_text="trees"),
        ]),
        # Phrase 3: Fricatives & liquids (s/sh/f/l/r)
        PhraseSpec("p3_fricatives", "M05", singer, "fricatives", "Soft silver rain falls slow on glass", [
            _note(8, 1.0, 1.0, t + 4, "soft",   stress="primary",    syl_text="Soft"),
            _note(8, 2.0, 0.5, t + 5, "sil-",   stress="unstressed", role="passing", syl_text="sil-", note_type=2),
            _note(8, 2.5, 0.5, t + 4, "-ver",   stress="unstressed", syl_text="-ver", note_type=3),
            _note(8, 3.0, 1.0, t + 2, "rain",   stress="primary",    role="passing", syl_text="rain"),
            _note(8, 4.0, 0.5, t + 4, "falls",  stress="unstressed", syl_text="falls"),
            _note(8, 4.5, 0.5, t + 2, "on",     stress="unstressed", role="passing", syl_text="on"),
            _note(9, 1.0, 2.0, t,     "glass",  stress="primary",    syl_text="glass"),
        ]),
    ]
    # Fix multi-syllable G2P word for "silver"
    phrases[2].notes[1] = _note(8, 2.0, 0.5, t + 5, "silver", stress="unstressed", role="passing", syl_text="sil-", note_type=2)
    phrases[2].notes[2] = _note(8, 2.5, 0.5, t + 4, "silver", stress="unstressed", syl_text="-ver", note_type=3)

    return VocalScoreIR(
        title=f"Drill M05: Consonant-Vowel Diction & Clarity ({singer.title()}, {key_name})",
        composer="dogfood-vocals · English Articulation",
        key=key_name,
        bpm=80.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=11,
        voice=singer,
        is_drill=True,
        license_note="MIT (original vocal mechanics drill)",
        chords=chords,
        phrases=phrases,
    )


def build_m06_register_sweet_spot_sweep(singer: str = "solomon") -> VocalScoreIR:
    """M06: Register Sweet-Spot Sweep (low -> passaggio -> high diatonic ladder)."""
    a = _anchor(singer)
    t = int(a["low_tonic"])  # Solomon D3(50)..F4(65); Celeste F3(53)..Ab4(68)
    bm = int(a["low_bass"])
    t_lo = t - 12 if t - 12 >= 45 else t
    # Open tonic-fifth drone so Fa (4th) and Ti (7th) sweep cleanly without static triad rubs
    voic = [t_lo, t_lo + 7]
    key_name = str(a["low_key"])
    sym = f"{key_name.split()[0]}5"

    # Diatonic ladder spanning 14 semitones (0, 2, 4, 5, 7, 9, 11, 12, 14) across 3 breathing phrases
    groups = [
        ("p1_chest",     "Low chest register",     2, [0, 2, 4, 5],   ["Do", "Re", "Mi", "Fa"]),
        ("p2_passaggio", "Middle passaggio zone",  5, [5, 7, 9, 11],  ["Fa", "Sol", "La", "Ti"]),
        ("p3_head",      "Upper head extension",   8, [11, 12, 14, 12], ["Ti", "Do", "Re", "Do"]),
    ]
    chords = [
        ChordEventSpec(bar=b, beat=1.0, duration_beats=4.0, symbol=sym, bass_midi=bm, voicing_midis=voic, roman="I")
        for b in range(1, 12)
    ]
    phrases: list[PhraseSpec] = []
    for pid, lyr, start_bar, ivs, words in groups:
        notes = [
            _note(start_bar,     1.0, 2.0, t + ivs[0], words[0].lower(), stress="primary", syl_text=words[0]),
            _note(start_bar,     3.0, 2.0, t + ivs[1], words[1].lower(), stress="primary", syl_text=words[1]),
            _note(start_bar + 1, 1.0, 2.0, t + ivs[2], words[2].lower(), stress="primary", syl_text=words[2]),
            _note(start_bar + 1, 3.0, 2.0, t + ivs[3], words[3].lower(), stress="primary", syl_text=words[3]),
        ]
        phrases.append(PhraseSpec(pid=pid, section="M06", singer=singer, motif_role=pid, lyrics=lyr, notes=notes))

    return VocalScoreIR(
        title=f"Drill M06: Register Sweet-Spot Sweep ({singer.title()}, {key_name})",
        composer="dogfood-vocals · Range & Passaggio Mapping",
        key=key_name,
        bpm=76.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="drone_and_guide",
        n_bars=11,
        voice=singer,
        is_drill=True,
        license_note="MIT (original vocal mechanics drill)",
        chords=chords,
        phrases=phrases,
    )


def build_m07_vaccai_cantabile_vocalise(singer: str = "solomon") -> VocalScoreIR:
    """M07: Vaccai-Style 8-Bar Cantabile Vocalise (anacrusis, passing notes, single climax, V7->I cadence).

    Unlike M01-M06, M07 is a full miniature art-song etude (`is_drill=False`) designed to score
    100/100 on all Vocal Craft v3 composition preflight laws.
    """
    a = _anchor(singer)
    t = int(a["low_tonic"])  # D3 (50) for Solomon (D3..E4 = 50..62); F3 (53) for Celeste (F3..G4 = 53..65)
    bm_i, v_i = _major_triad(t, int(a["low_bass"]))
    key_name = str(a["low_key"])
    root_sym = key_name.split()[0]

    # Chord symbols for D Major (Solomon) or F Major (Celeste)
    if t == 50:
        s_i, s_iv, s_ii, s_v7, s_vi = "D", "G", "Em", "A7", "Bm"
        b_i, b_iv, b_ii, b_v, b_vi = 38, 43, 40, 45, 47
    else:
        s_i, s_iv, s_ii, s_v7, s_vi = "F", "Bb", "Gm", "C7", "Dm"
        b_i, b_iv, b_ii, b_v, b_vi = 41, 46, 43, 48, 38

    def _voic(bass_r: int, ivs: list[int]) -> list[int]:
        base = bass_r + 12
        while base < 50:
            base += 12
        while base > 57:
            base -= 12
        return [base + iv for iv in ivs]

    v_iv = _voic(b_iv, [0, 4, 7])
    v_ii = _voic(b_ii, [0, 3, 7])
    v_vi = _voic(b_vi, [0, 3, 7])
    _, v_v7 = _dom7_voicing(t, b_i)

    chords = [
        ChordEventSpec(1, s_i,  b_i,  v_i,  1.0, 4.0, "I"),
        ChordEventSpec(2, s_i,  b_i,  v_i,  1.0, 4.0, "I"),
        ChordEventSpec(3, s_iv, b_iv, v_iv, 1.0, 4.0, "IV"),
        ChordEventSpec(4, s_ii, b_ii, v_ii, 1.0, 2.0, "ii"),
        ChordEventSpec(4, s_v7, b_v,  v_v7, 3.0, 2.0, "V7", cadence="imperfect"),
        ChordEventSpec(5, s_i,  b_i,  v_i,  1.0, 4.0, "I"),
        ChordEventSpec(6, s_vi, b_vi, v_vi, 1.0, 2.0, "vi"),
        ChordEventSpec(6, s_iv, b_iv, v_iv, 3.0, 2.0, "IV"),
        ChordEventSpec(7, s_ii, b_ii, v_ii, 1.0, 2.0, "ii"),
        ChordEventSpec(7, s_v7, b_v,  v_v7, 3.0, 2.0, "V7"),
        ChordEventSpec(8, s_i,  b_i,  v_i,  1.0, 4.0, "I", cadence="perfect"),
        ChordEventSpec(9, s_i,  b_i,  v_i,  1.0, 4.0, "I"),
    ]

    # Scale degrees above tonic `t`: 0=1, 2=2, 4=3, 5=4, 7=5, 9=6, 11=7, 12=8
    phrases = [
        # Phrase 1 (Antecedent -> open half-cadence on V7): stepwise lyrical climb
        PhraseSpec("p1_antecedent", "A", singer, "A", anacrusis_beats=0.5, cadence="imperfect",
                   lyrics="The morning light shines soft and clear",
                   notes=[
                       _note(1, 4.5, 0.5, t + 4, "the",     "unstressed", "chord_tone", syl_text="The"),
                       _note(2, 1.0, 1.0, t + 4, "morn-",   "primary",    "chord_tone", syl_text="morn-", note_type=2),
                       _note(2, 2.0, 0.5, t + 5, "-ing",    "unstressed", "passing",    syl_text="-ing",  note_type=3),
                       _note(2, 2.5, 0.5, t + 7, "light",   "secondary",  "chord_tone", syl_text="light"),
                       _note(2, 3.0, 1.0, t + 7, "shines",  "primary",    "chord_tone", syl_text="shines"),
                       _note(2, 4.0, 0.5, t + 9, "soft",    "unstressed", "passing",    syl_text="soft"),
                       _note(2, 4.5, 0.5, t + 7, "and",     "unstressed", "chord_tone", syl_text="and"),
                       _note(3, 1.0, 2.0, t + 9, "clear",   "primary",    "chord_tone", syl_text="clear"),
                   ]),
        PhraseSpec("p2_half_cadence", "A", singer, "A_open", anacrusis_beats=0.5, cadence="imperfect",
                   lyrics="A gentle breeze wakes all the trees",
                   notes=[
                       _note(3, 4.5, 0.5, t + 7, "a",      "unstressed", "passing",    syl_text="A"),
                       _note(4, 1.0, 1.0, t + 7, "gen-",   "primary",    "chord_tone", syl_text="gen-", note_type=2),
                       _note(4, 2.0, 0.5, t + 5, "-tle",   "unstressed", "passing",    syl_text="-tle", note_type=3),
                       _note(4, 2.5, 0.5, t + 4, "breeze", "secondary",  "chord_tone", syl_text="breeze"),
                       _note(4, 3.0, 1.5, t + 2, "calls",  "primary",    "chord_tone", syl_text="calls"),
                   ]),
        # Phrase 3 (Climax on octave 8 -> descending stepwise resolution to Perfect Cadence)
        PhraseSpec("p3_climax", "B", singer, "B_climax", anacrusis_beats=0.5,
                   lyrics="And lifts my heart up to the sky",
                   notes=[
                       _note(5, 4.5, 0.5, t + 7,  "and",   "unstressed", "chord_tone", syl_text="And"),
                       _note(6, 1.0, 1.0, t + 9,  "lifts", "primary",    "chord_tone", syl_text="lifts"),
                       _note(6, 2.0, 0.5, t + 11, "my",    "unstressed", "passing",    syl_text="my"),
                       _note(6, 2.5, 0.5, t + 9,  "heart", "secondary",  "chord_tone", syl_text="heart"),
                       _note(6, 3.0, 1.5, t + 12, "high",  "primary",    "chord_tone", syl_text="high"),  # SINGLE CLIMAX (octave)!
                       _note(6, 4.5, 0.5, t + 9,  "in",    "unstressed", "chord_tone", syl_text="in"),
                   ]),
        PhraseSpec("p4_cadence", "A2", singer, "A2_cadence", anacrusis_beats=0.0, cadence="perfect",
                   lyrics="Peace falls soft and still at home",
                   notes=[
                       _note(7, 1.0, 1.0, t + 7, "peace",  "primary",    "chord_tone", syl_text="Peace"),
                       _note(7, 2.0, 0.5, t + 5, "falls",  "unstressed", "chord_tone", syl_text="falls"),
                       _note(7, 2.5, 0.5, t + 4, "soft",   "secondary",  "passing",    syl_text="soft"),
                       _note(7, 3.0, 1.0, t + 5, "and",    "primary",    "guide_tone", syl_text="and"),
                       _note(7, 4.0, 0.5, t + 4, "still",  "unstressed", "passing",    syl_text="still"),
                       _note(7, 4.5, 0.5, t + 2, "at",     "unstressed", "chord_tone", syl_text="at"),
                       _note(8, 1.0, 3.0, t + 0, "home",   "primary",    "chord_tone", syl_text="home"),  # re -> do perfect cadence!
                   ]),
    ]
    # Clean G2P full words for 2-syllable words
    phrases[0].notes[1] = _note(2, 1.0, 1.0, t + 4, "morning", "primary",    "chord_tone", syl_text="morn-", note_type=2)
    phrases[0].notes[2] = _note(2, 2.0, 0.5, t + 5, "morning", "unstressed", "passing",    syl_text="-ing",  note_type=3)
    phrases[1].notes[1] = _note(4, 1.0, 1.0, t + 7, "gentle",  "primary",    "chord_tone", syl_text="gen-",  note_type=2)
    phrases[1].notes[2] = _note(4, 2.0, 0.5, t + 5, "gentle",  "unstressed", "passing",    syl_text="-tle",  note_type=3)
    # Give p3 -> p4 clean breath gap by starting p4 on Bar 7 Beat 2.0? Better: end p3 cleanly on Bar 6 Beat 4.5 (`high` at b3.0 dur 1.5 -> ends Beat 4.5, drop extra pickup `"in"` so gap = 0.5 beat? Make `high` dur=1.0 -> ends Beat 4.0 -> 1.0 beat = 0.81 s clean breath!)
    phrases[2].notes[:] = [
        _note(5, 4.5, 0.5, t + 7,  "and",   "unstressed", "chord_tone", syl_text="And"),
        _note(6, 1.0, 1.0, t + 9,  "lifts", "primary",    "chord_tone", syl_text="lifts"),
        _note(6, 2.0, 0.5, t + 11, "my",    "unstressed", "passing",    syl_text="my"),
        _note(6, 2.5, 0.5, t + 9,  "heart", "secondary",  "chord_tone", syl_text="heart"),
        _note(6, 3.0, 1.0, t + 12, "high",  "primary",    "chord_tone", syl_text="high"),
    ]
    phrases[2] = PhraseSpec(
        "p3_climax", "B", singer, "B_climax", anacrusis_beats=0.5,
        lyrics="And lifts my heart high", notes=phrases[2].notes,
    )

    return VocalScoreIR(
        title=f"Drill M07: Vaccai-Style Cantabile Vocalise ({singer.title()}, {key_name})",
        composer="dogfood-vocals · Cantabile Phrasing Etude",
        key=key_name,
        bpm=74.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=9,
        voice=singer,
        is_drill=False,  # Graded as a real song under full Vocal Craft v3 preflight!
        license_note="MIT (original vocal etude)",
        chords=chords,
        phrases=phrases,
    )


DRILL_CATALOG: dict[str, DrillMeta] = {
    "M01_vowel_sustain": DrillMeta(
        id="M01_vowel_sustain",
        title="Pure Vowel Sustain & Vibrato Bloom (Ah/Eh/Ee/Oh/Oo)",
        lever="Timbre purity, metallic SFM check, onset scoop, vibrato ribbon bloom",
        pedagogy="Bel Canto pure Italian vowels / TVET M01",
        builder=build_m01_vowel_sustain,
    ),
    "M02_five_note_scales": DrillMeta(
        id="M02_five_note_scales",
        title="5-Note Major & Minor Stepwise Scales (Do-Re-Mi-Fa-Sol)",
        lever="1-2 st stepwise pitch accuracy & Major 3rd vs Minor 3rd tuning lock",
        pedagogy="Vaccai Lesson 1 / Solfege",
        builder=build_m02_five_note_scales,
    ),
    "M03_interval_leap_ladder": DrillMeta(
        id="M03_interval_leap_ladder",
        title="Interval Leap Ladder (2nd through Octave)",
        lever="Isolates exact semitone leap cliff (2..12 st) for lever_matrix.json",
        pedagogy="Vaccai Lessons 2-6 / Empirical Lever Discovery",
        builder=build_m03_interval_leap_ladder,
    ),
    "M04_duration_agility": DrillMeta(
        id="M04_duration_agility",
        title="Duration & Rhythmic Agility Staircase (Whole to Eighth)",
        lever="Short-note swallowing floor (<0.38s) vs long-hold warble ceiling",
        pedagogy="Concone Op. 9 / SemBridge duration envelope",
        builder=build_m04_duration_agility_staircase,
    ),
    "M05_diction_clarity": DrillMeta(
        id="M05_diction_clarity",
        title="Consonant-Vowel Diction & Lyric Clarity",
        lever="G2P pronunciation, plosive/fricative clarity, Whisper PER without hard leaps",
        pedagogy="Bel Canto articulation & English diction",
        builder=build_m05_diction_clarity,
    ),
    "M06_register_sweep": DrillMeta(
        id="M06_register_sweep",
        title="Register Sweet-Spot Sweep (Chest -> Passaggio -> Head)",
        lever="Empirical MIDI pitch-lock sweet spot per voice/model",
        pedagogy="Vocal range mapping",
        builder=build_m06_register_sweet_spot_sweep,
    ),
    "M07_vaccai_cantabile": DrillMeta(
        id="M07_vaccai_cantabile",
        title="Vaccai-Style Cantabile Vocalise (8-Bar Phrasing & Climax)",
        lever="Anacrusis, passing notes, single climax, and Perfect Cadence integration",
        pedagogy="Vaccai (1832) / Cameron / McCormick",
        builder=build_m07_vaccai_cantabile_vocalise,
    ),
}
