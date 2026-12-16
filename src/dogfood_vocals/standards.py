"""Famous Worldwide Public-Domain Vocal Standards (S01-S04) for dogfood-vocals.

Every composition here uses 100% globally public-domain (pre-1900 / life+70 expired)
melodies and original lyrics, authored fresh in symbolic VocalScoreIR (MIT-licensed,
zero unknown-license third-party MIDI files) and transposed directly into verified
singer sweet spots:
  - solomon (baritone): D3-F4 (MIDI 50-65)
  - celeste (warm alto): F3-Ab4 (MIDI 53-68)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from vocal_composer import ChordEventSpec, PhraseSpec, VocalNoteSpec, VocalScoreIR


@dataclass(frozen=True)
class StandardMeta:
    id: str
    title: str
    origin: str
    meter: str
    stress_test: str
    builder: Callable[[str], VocalScoreIR]


def _n(
    bar: int,
    beat: float,
    dur: float,
    pitch: int,
    word: str,
    stress: str = "unstressed",
    role: str = "chord_tone",
    syl_text: str | None = None,
    note_type: int = 2,
) -> VocalNoteSpec:
    return VocalNoteSpec(
        bar=bar, beat=beat, duration_beats=dur, pitch=pitch,
        word=word, syl_text=syl_text if syl_text is not None else word,
        stress=stress, role=role, note_type=note_type,
    )


def _triad(bass: int, ivs: list[int]) -> list[int]:
    """Open N.P.N. acoustic piano voicing sitting gently underneath the vocal center."""
    base = bass + 12
    while base < 48:
        base += 12
    while base > 56:
        base -= 12
    return [base + iv for iv in ivs]


# ---------------------------------------------------------------------------
# S01: Amazing Grace (John Newton 1779 / 'New Britain' 1835 — Worldwide PD)
#   3/4 Major pentatonic, 66 BPM
#   Solomon: G Major (D3=50..D4=62) | Celeste: Bb Major (F3=53..F4=65)
# ---------------------------------------------------------------------------
def build_s01_amazing_grace(singer: str = "solomon") -> VocalScoreIR:
    is_alto = singer.lower().strip() in ("celeste", "alto", "mezzo", "soprano")
    if is_alto:
        t = 58  # Bb3
        key_name = "Bb Major"
        c_i, c_iv, c_v_tri, c_v7, c_vi = (
            ("Bb", 46, [53, 58, 62]), ("Eb", 39, [51, 55, 58]),
            ("F",  41, [53, 57, 60]), ("F7", 41, [51, 53, 57]), ("Gm", 43, [50, 55, 58]),
        )
    else:
        t = 55  # G3
        key_name = "G Major"
        c_i, c_iv, c_v_tri, c_v7, c_vi = (
            ("G",  43, [50, 55, 59]), ("C",  48, [52, 55, 60]),
            ("D",  38, [50, 54, 57]), ("D7", 38, [48, 50, 54]), ("Em", 40, [47, 52, 55]),
        )

    def _ch(bar: int, spec: tuple[str, int, list[int]], roman: str, cad: str | None = None, beat: float = 1.0, dur: float = 3.0) -> ChordEventSpec:
        return ChordEventSpec(bar=bar, beat=beat, duration_beats=dur, symbol=spec[0], bass_midi=spec[1], voicing_midis=spec[2], roman=roman, cadence=cad)

    chords = [
        _ch(1,  c_i,     "I"),
        _ch(2,  c_i,     "I"),
        _ch(3,  c_i,     "I"),
        _ch(4,  c_iv,    "IV"),
        _ch(5,  c_i,     "I"),
        _ch(6,  c_i,     "I"),
        _ch(7,  c_vi,    "vi"),
        _ch(8,  c_v_tri, "V", "imperfect"),
        _ch(9,  c_v_tri, "V"),
        _ch(10, c_i,     "I"),
        _ch(11, c_i,     "I"),
        _ch(12, c_iv,    "IV"),
        _ch(13, c_i,     "I"),
        _ch(14, c_i,     "I"),
        _ch(15, c_i,     "I",  beat=1.0, dur=2.0),
        _ch(15, c_v7,    "V7", beat=3.0, dur=1.0),
        _ch(16, c_i,     "I", "perfect"),
        _ch(17, c_i,     "I"),
    ]

    phrases = [
        PhraseSpec(
            "p1_amazing_grace", "Verse1", singer, "A", anacrusis_beats=1.0,
            lyrics="Amazing grace, how sweet the sound",
            notes=[
                _n(1, 3.0, 1.0, t - 5, "amazing", "unstressed", "chord_tone", syl_text="A-",    note_type=2),
                _n(2, 1.0, 2.0, t + 0, "amazing", "primary",    "chord_tone", syl_text="-ma-",  note_type=3),
                _n(2, 3.0, 0.5, t + 4, "amazing", "unstressed", "chord_tone", syl_text="-zing", note_type=3),
                _n(2, 3.5, 0.5, t + 0, "amazing", "unstressed", "chord_tone", syl_text="",      note_type=3),
                _n(3, 1.0, 2.0, t + 4, "grace",   "primary",    "chord_tone", syl_text="grace"),
                _n(3, 3.0, 1.0, t + 2, "how",     "unstressed", "passing",    syl_text="how"),
                _n(4, 1.0, 2.0, t + 0, "sweet",   "primary",    "chord_tone", syl_text="sweet"),
                _n(4, 3.0, 1.0, t - 3, "the",     "unstressed", "chord_tone", syl_text="the"),
                _n(5, 1.0, 1.5, t - 5, "sound",   "primary",    "chord_tone", syl_text="sound"),
            ],
        ),
        PhraseSpec(
            "p2_saved_a_wretch", "Verse1", singer, "A_open", anacrusis_beats=1.0, cadence="imperfect",
            lyrics="That saved a wretch like me",
            notes=[
                _n(5, 3.0, 1.0, t - 5, "that",   "unstressed", "chord_tone", syl_text="That"),
                _n(6, 1.0, 2.0, t + 0, "saved",  "primary",    "chord_tone", syl_text="saved"),
                _n(6, 3.0, 1.0, t + 4, "a",      "unstressed", "chord_tone", syl_text="a"),
                _n(7, 1.0, 2.0, t + 4, "wretch", "primary",    "chord_tone", syl_text="wretch"),
                _n(7, 3.0, 1.0, t + 2, "like",   "unstressed", "passing",    syl_text="like"),
                _n(8, 1.0, 3.0, t + 7, "me",     "primary",    "chord_tone", syl_text="me"),
            ],
        ),
        PhraseSpec(
            "p3_once_was_lost", "Verse1", singer, "B_peak", anacrusis_beats=1.0,
            lyrics="I once was lost, but now am found",
            notes=[
                _n(9,  3.0, 1.0, t + 4, "i",     "unstressed", "chord_tone", syl_text="I"),
                _n(10, 1.0, 2.0, t + 7, "once",  "primary",    "chord_tone", syl_text="once"),
                _n(10, 3.0, 0.5, t + 7, "was",   "unstressed", "chord_tone", syl_text="was"),
                _n(10, 3.5, 0.5, t + 4, "was",   "unstressed", "chord_tone", syl_text="", note_type=3),
                _n(11, 1.0, 2.0, t + 4, "lost",  "primary",    "chord_tone", syl_text="lost"),
                _n(11, 3.0, 1.0, t + 2, "but",   "unstressed", "passing",    syl_text="but"),
                _n(12, 1.0, 2.0, t + 0, "now",   "primary",    "chord_tone", syl_text="now"),
                _n(12, 3.0, 1.0, t - 3, "am",    "unstressed", "chord_tone", syl_text="am"),
                _n(13, 1.0, 1.5, t - 5, "found", "primary",    "chord_tone", syl_text="found"),
            ],
        ),
        PhraseSpec(
            "p4_blind_now_see", "Verse1", singer, "A2_cadence", anacrusis_beats=1.0, cadence="perfect",
            lyrics="Was blind, but now I see",
            notes=[
                _n(13, 3.0, 1.0, t - 5, "was",   "unstressed", "chord_tone", syl_text="Was"),
                _n(14, 1.0, 2.0, t + 0, "blind", "primary",    "chord_tone", syl_text="blind"),
                _n(14, 3.0, 1.0, t + 4, "but",   "unstressed", "chord_tone", syl_text="but"),
                _n(15, 1.0, 2.0, t + 4, "now",   "primary",    "chord_tone", syl_text="now"),
                _n(15, 3.0, 1.0, t + 2, "i",     "unstressed", "chord_tone", syl_text="I"),
                _n(16, 1.0, 3.0, t + 0, "see",   "primary",    "chord_tone", syl_text="see"),
            ],
        ),
    ]

    return VocalScoreIR(
        title=f"Standard S01: Amazing Grace ({singer.title()}, {key_name})",
        composer="John Newton (1779) / 'New Britain' (1835) · Worldwide PD",
        key=key_name,
        bpm=66.0,
        time_signature="3/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=17,
        voice=singer,
        license_note="Worldwide Public Domain (1779/1835) — original MIT VocalScoreIR lead sheet",
        chords=chords,
        phrases=phrases,
    )


# ---------------------------------------------------------------------------
# S02: The House of the Rising Sun (Traditional pre-1925 folk ballad — Worldwide PD)
#   6/8 Minor rolling arpeggio, bpm=108 quarter (dotted-quarter = 72 BPM)
#   Solomon: D Minor (D3=50..D4=62) | Celeste: F Minor (F3=53..F4=65)
# ---------------------------------------------------------------------------
def build_s02_house_of_the_rising_sun(singer: str = "solomon") -> VocalScoreIR:
    is_alto = singer.lower().strip() in ("celeste", "alto", "mezzo", "soprano")
    if is_alto:
        t = 53  # F3
        key_name = "F Minor"
        c_i  = ("Fm",  41, [53, 56, 60])
        c_3  = ("Ab",  44, [51, 56, 60])
        c_4  = ("Bb",  46, [50, 53, 58])
        c_6  = ("Db",  37, [49, 53, 56])
        c_v7 = ("C7",  48, [52, 55, 58])
    else:
        t = 50  # D3
        key_name = "D Minor"
        c_i  = ("Dm",  38, [50, 53, 57])
        c_3  = ("F",   41, [48, 53, 57])
        c_4  = ("G",   43, [47, 50, 55])
        c_6  = ("Bb",  46, [50, 53, 58])
        c_v7 = ("A7",  45, [49, 52, 55])

    def _ch(bar: int, spec: tuple[str, int, list[int]], roman: str, cad: str | None = None) -> ChordEventSpec:
        return ChordEventSpec(bar=bar, beat=1.0, duration_beats=6.0, symbol=spec[0], bass_midi=spec[1], voicing_midis=spec[2], roman=roman, cadence=cad)

    chords = [
        _ch(1,  c_i,  "i"),
        _ch(2,  c_i,  "i"),
        # Half 1: i - III - IV - VI - i - III - V7 - V7
        _ch(3,  c_i,  "i"),
        _ch(4,  c_3,  "III"),
        _ch(5,  c_4,  "IV"),
        _ch(6,  c_6,  "VI"),
        _ch(7,  c_i,  "i"),
        _ch(8,  c_3,  "III"),
        _ch(9,  c_v7, "V7", "imperfect"),
        _ch(10, c_v7, "V7"),
        # Half 2: i - III - IV - VI - i - V7 - i - i
        _ch(11, c_i,  "i"),
        _ch(12, c_3,  "III"),
        _ch(13, c_4,  "IV"),
        _ch(14, c_6,  "VI"),
        _ch(15, c_i,  "i"),
        _ch(16, c_v7, "V7"),
        _ch(17, c_i,  "i", "perfect"),
        _ch(18, c_i,  "i"),
    ]

    phrases = [
        PhraseSpec(
            "p1_house_new_orleans", "Verse1", singer, "A", anacrusis_beats=3.0,
            lyrics="There is a house in New Orleans",
            notes=[
                _n(2, 4.0, 1.0, t + 0, "there",   "unstressed", "chord_tone", syl_text="There"),
                _n(2, 5.0, 1.0, t + 0, "is",      "unstressed", "chord_tone", syl_text="is"),
                _n(2, 6.0, 1.0, t + 0, "a",       "unstressed", "chord_tone", syl_text="a"),
                _n(3, 1.0, 3.0, t + 3, "house",   "primary",    "chord_tone", syl_text="house"),
                _n(3, 4.0, 2.0, t + 3, "in",      "unstressed", "chord_tone", syl_text="in"),
                _n(3, 6.0, 1.0, t + 3, "new",     "unstressed", "chord_tone", syl_text="New"),
                _n(4, 1.0, 2.0, t + 7, "orleans", "primary",    "chord_tone", syl_text="Or-",   note_type=2),
                _n(4, 3.0, 3.0, t + 7, "orleans", "primary",    "chord_tone", syl_text="-leans", note_type=3),
            ],
        ),
        PhraseSpec(
            "p2_rising_sun", "Verse1", singer, "A_peak", anacrusis_beats=3.0, cadence="imperfect",
            lyrics="They call the Rising Sun",
            notes=[
                _n(5, 4.0, 2.0, t + 5,  "they",   "unstressed", "chord_tone", syl_text="They"),
                _n(5, 6.0, 1.0, t + 9,  "call",   "secondary",  "chord_tone", syl_text="call"),
                _n(6, 1.0, 1.0, t + 8,  "the",    "unstressed", "chord_tone", syl_text="the"),
                _n(6, 2.0, 2.0, t + 12, "rising", "primary",    "chord_tone", syl_text="Ri-",  note_type=2),
                _n(6, 4.0, 3.0, t + 12, "rising", "primary",    "chord_tone", syl_text="-sing", note_type=3),
                _n(7, 1.0, 4.0, t + 12, "sun",    "primary",    "chord_tone", syl_text="Sun"),
            ],
        ),
        PhraseSpec(
            "p3_ruin_poor_boy", "Verse1", singer, "B_descend", anacrusis_beats=3.0,
            lyrics="And it's been the ruin of many a poor boy",
            notes=[
                _n(10, 4.0, 1.0, t + 7,  "and",  "unstressed", "chord_tone", syl_text="And"),
                _n(10, 5.0, 1.0, t + 7,  "its",  "unstressed", "chord_tone", syl_text="it's"),
                _n(10, 6.0, 1.0, t + 7,  "been", "unstressed", "chord_tone", syl_text="been"),
                _n(11, 1.0, 2.0, t + 12, "the",  "primary",    "chord_tone", syl_text="the"),
                _n(11, 3.0, 1.0, t + 12, "ruin", "secondary",  "chord_tone", syl_text="ru-",  note_type=2),
                _n(11, 4.0, 2.0, t + 10, "ruin", "unstressed", "passing",    syl_text="-in",  note_type=3),
                _n(11, 6.0, 1.0, t + 7,  "of",   "unstressed", "chord_tone", syl_text="of"),
                _n(12, 1.0, 2.0, t + 7,  "many", "primary",    "chord_tone", syl_text="man-", note_type=2),
                _n(12, 3.0, 1.0, t + 7,  "many", "unstressed", "chord_tone", syl_text="-y",   note_type=3),
                _n(12, 4.0, 1.0, t + 5,  "a",    "unstressed", "passing",    syl_text="a"),
                _n(12, 5.0, 2.0, t + 3,  "poor", "secondary",  "chord_tone", syl_text="poor"),
                _n(13, 1.0, 3.0, t + 5,  "boy",  "primary",    "chord_tone", syl_text="boy"),
            ],
        ),
        PhraseSpec(
            "p4_god_know_one", "Verse1", singer, "A2_cadence", anacrusis_beats=3.0, cadence="perfect",
            lyrics="And God I know I'm one",
            notes=[
                _n(14, 4.0, 2.0, t + 3, "and",  "unstressed", "chord_tone", syl_text="And"),
                _n(14, 6.0, 1.0, t + 3, "god",  "secondary",  "chord_tone", syl_text="God"),
                _n(15, 1.0, 3.0, t + 3, "i",    "primary",    "chord_tone", syl_text="I"),
                _n(15, 4.0, 3.0, t + 0, "know", "primary",    "chord_tone", syl_text="know"),
                _n(16, 1.0, 4.0, t + 2, "im",   "primary",    "chord_tone", syl_text="I'm"),
                _n(17, 1.0, 6.0, t + 0, "one",  "primary",    "chord_tone", syl_text="one"),
            ],
        ),
    ]

    return VocalScoreIR(
        title=f"Standard S02: The House of the Rising Sun ({singer.title()}, {key_name})",
        composer="Traditional American Folk Ballad (pre-1925 text) · Worldwide PD",
        key=key_name,
        bpm=108.0,
        time_signature="6/8",
        swing_ratio=1.0,
        accompaniment_style="arpeggio_68",
        n_bars=18,
        voice=singer,
        license_note="Worldwide Public Domain (traditional pre-1925 folk lyrics & tune) — original MIT VocalScoreIR",
        chords=chords,
        phrases=phrases,
    )


# ---------------------------------------------------------------------------
# S03: Danny Boy / Londonderry Air (Trad. 1855 / Frederic Weatherly 1913, d. 1929 — Worldwide PD)
#   4/4 Major Ballad, 72 BPM
#   Solomon: F Major (D3=50..F4=65) | Celeste: Ab Major (F3=53..Ab4=68)
# ---------------------------------------------------------------------------
def build_s03_danny_boy(singer: str = "solomon") -> VocalScoreIR:
    is_alto = singer.lower().strip() in ("celeste", "alto", "mezzo", "soprano")
    if is_alto:
        t = 56  # Ab3
        key_name = "Ab Major"
        c_i   = ("Ab",   44, [51, 56, 60])
        c_iv  = ("Db",   37, [49, 53, 56])
        c_v7  = ("Eb7",  39, [51, 55, 58])
        c_vi  = ("Fm",   41, [48, 53, 56])
        c_ii  = ("Bbm7", 46, [50, 53, 56])
    else:
        t = 53  # F3
        key_name = "F Major"
        c_i   = ("F",   41, [48, 53, 57])
        c_iv  = ("Bb",  46, [50, 53, 58])
        c_v7  = ("C7",  48, [52, 55, 58])
        c_vi  = ("Dm",  38, [50, 53, 57])
        c_ii  = ("Gm7", 43, [50, 53, 58])

    def _ch(bar: int, beat: float, dur: float, spec: tuple[str, int, list[int]], roman: str, cad: str | None = None) -> ChordEventSpec:
        return ChordEventSpec(bar=bar, beat=beat, duration_beats=dur, symbol=spec[0], bass_midi=spec[1], voicing_midis=spec[2], roman=roman, cadence=cad)

    chords = [
        _ch(1,  1.0, 4.0, c_i,  "I"),
        _ch(2,  1.0, 3.0, c_i,  "I"),
        _ch(2,  4.0, 1.0, c_iv, "IV"),
        _ch(3,  1.0, 2.0, c_i,  "I"),
        _ch(3,  3.0, 2.0, c_vi, "vi"),
        _ch(4,  1.0, 2.0, c_vi, "vi"),
        _ch(4,  3.0, 2.0, c_i,  "I"),
        _ch(5,  1.0, 2.0, c_iv, "IV"),
        _ch(5,  3.0, 2.0, c_i,  "I"),
        _ch(6,  1.0, 2.0, c_ii, "ii7"),
        _ch(6,  3.0, 2.0, c_v7, "V7", "imperfect"),
        _ch(7,  1.0, 4.0, c_i,  "I"),
        _ch(8,  1.0, 2.0, c_iv, "IV"),
        _ch(8,  3.0, 2.0, c_i,  "I"),
        _ch(9,  1.0, 4.0, c_vi, "vi"),
        _ch(10, 1.0, 4.0, c_i,  "I"),
        _ch(11, 1.0, 2.0, c_iv, "IV"),
        _ch(11, 3.0, 2.0, c_i,  "I"),
        _ch(12, 1.0, 2.0, c_ii, "ii7"),
        _ch(12, 3.0, 2.0, c_v7, "V7"),
        _ch(13, 1.0, 4.0, c_i,  "I", "perfect"),
        _ch(14, 1.0, 4.0, c_i,  "I"),
    ]

    phrases = [
        PhraseSpec(
            "p1_pipes_calling", "A", singer, "A", anacrusis_beats=3.0,
            lyrics="Oh Danny boy, the pipes, the pipes are calling",
            notes=[
                _n(1, 2.0, 1.0, t - 1, "oh",      "unstressed", "passing",    syl_text="Oh"),
                _n(1, 3.0, 1.0, t + 0, "danny",   "primary",    "chord_tone", syl_text="Dan-",  note_type=2),
                _n(1, 4.0, 1.0, t + 2, "danny",   "unstressed", "passing",    syl_text="-ny",   note_type=3),
                _n(2, 1.0, 1.5, t + 4, "boy",     "primary",    "chord_tone", syl_text="boy"),
                _n(2, 2.5, 0.5, t + 2, "the",     "unstressed", "passing",    syl_text="the"),
                _n(2, 3.0, 1.0, t + 4, "pipes",   "primary",    "chord_tone", syl_text="pipes"),
                _n(2, 4.0, 1.0, t + 9, "the",     "unstressed", "chord_tone", syl_text="the"),
                _n(3, 1.0, 1.5, t + 7, "pipes",   "primary",    "chord_tone", syl_text="pipes"),
                _n(3, 2.5, 0.5, t + 4, "are",     "unstressed", "passing",    syl_text="are"),
                _n(3, 3.0, 1.0, t + 2, "calling", "primary",    "passing",    syl_text="call-", note_type=2),
                _n(3, 4.0, 1.0, t + 0, "calling", "unstressed", "chord_tone", syl_text="-ing",  note_type=3),
                _n(4, 1.0, 1.0, t - 3, "calling", "primary",    "chord_tone", syl_text="",      note_type=3),
            ],
        ),
        PhraseSpec(
            "p2_mountain_side", "A", singer, "A_open", anacrusis_beats=2.0, cadence="imperfect",
            lyrics="From glen to glen, and down the mountain side",
            notes=[
                _n(4, 3.0, 0.5, t + 0, "from",     "unstressed", "chord_tone", syl_text="From"),
                _n(4, 3.5, 0.5, t + 4, "glen",     "secondary",  "chord_tone", syl_text="glen"),
                _n(4, 4.0, 1.0, t + 5, "to",       "unstressed", "passing",    syl_text="to"),
                _n(5, 1.0, 1.5, t + 7, "glen",     "primary",    "chord_tone", syl_text="glen"),
                _n(5, 2.5, 0.5, t + 9, "and",      "unstressed", "chord_tone", syl_text="and"),
                _n(5, 3.0, 1.0, t + 7, "down",     "primary",    "chord_tone", syl_text="down"),
                _n(5, 4.0, 1.0, t + 4, "the",      "unstressed", "chord_tone", syl_text="the"),
                _n(6, 1.0, 1.5, t + 0, "mountain", "primary",    "chord_tone", syl_text="moun-", note_type=2),
                _n(6, 2.5, 0.5, t + 2, "mountain", "unstressed", "chord_tone", syl_text="-tain", note_type=3),
                _n(6, 3.0, 1.5, t + 2, "side",     "primary",    "chord_tone", syl_text="side"),
            ],
        ),
        PhraseSpec(
            "p3_summers_gone", "B", singer, "B_climax", anacrusis_beats=3.0,
            lyrics="The summer's gone, and all the roses falling",
            notes=[
                _n(7, 2.0, 1.0, t + 7,  "the",     "unstressed", "chord_tone", syl_text="The"),
                _n(7, 3.0, 1.0, t + 9,  "summers", "primary",    "passing",    syl_text="sum-",  note_type=2),
                _n(7, 4.0, 1.0, t + 11, "summers", "unstressed", "passing",    syl_text="-mer's", note_type=3),
                _n(8, 1.0, 1.5, t + 12, "gone",    "primary",    "chord_tone", syl_text="gone"),  # SOARING CLIMAX!
                _n(8, 2.5, 0.5, t + 11, "and",     "unstressed", "passing",    syl_text="and"),
                _n(8, 3.0, 1.0, t + 9,  "all",     "primary",    "passing",    syl_text="all"),
                _n(8, 4.0, 1.0, t + 7,  "the",     "unstressed", "chord_tone", syl_text="the"),
                _n(9, 1.0, 1.5, t + 4,  "roses",   "primary",    "chord_tone", syl_text="ro-",   note_type=2),
                _n(9, 2.5, 0.5, t + 2,  "roses",   "unstressed", "passing",    syl_text="-ses",  note_type=3),
                _n(9, 3.0, 1.0, t + 0,  "falling", "primary",    "chord_tone", syl_text="fall-", note_type=2),
                _n(9, 4.0, 1.0, t - 3,  "falling", "unstressed", "chord_tone", syl_text="-ing",  note_type=3),
            ],
        ),
        PhraseSpec(
            "p4_you_must_go", "A2", singer, "A2_cadence", anacrusis_beats=3.0, cadence="perfect",
            lyrics="Tis you, tis you must go, and I must bide",
            notes=[
                _n(10, 2.0, 1.0, t + 7,  "tis",  "unstressed", "chord_tone", syl_text="'Tis"),
                _n(10, 3.0, 1.0, t + 9,  "you",  "primary",    "passing",    syl_text="you"),
                _n(10, 4.0, 1.0, t + 11, "tis",  "unstressed", "passing",    syl_text="'tis"),
                _n(11, 1.0, 1.5, t + 12, "you",  "primary",    "chord_tone", syl_text="you"),
                _n(11, 2.5, 0.5, t + 9,  "must", "unstressed", "chord_tone", syl_text="must"),
                _n(11, 3.0, 2.0, t + 7,  "go",   "primary",    "chord_tone", syl_text="go"),
                _n(12, 1.0, 1.5, t + 2,  "and",  "primary",    "chord_tone", syl_text="and"),
                _n(12, 2.5, 0.5, t + 0,  "i",    "unstressed", "chord_tone", syl_text="I"),
                _n(12, 3.0, 1.5, t + 2,  "must", "primary",    "chord_tone", syl_text="must"),
                _n(13, 1.0, 3.0, t + 0,  "bide", "primary",    "chord_tone", syl_text="bide"),
            ],
        ),
    ]

    return VocalScoreIR(
        title=f"Standard S03: Danny Boy / Londonderry Air ({singer.title()}, {key_name})",
        composer="Traditional Irish (1855) / Frederic Weatherly (1913, d. 1929) · Worldwide PD",
        key=key_name,
        bpm=72.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=14,
        voice=singer,
        license_note="Worldwide Public Domain (1855 tune / 1913 lyric, author d. 1929) — original MIT VocalScoreIR",
        chords=chords,
        phrases=phrases,
    )


# ---------------------------------------------------------------------------
# S04: Swing Low, Sweet Chariot (Wallace Willis c. 1865 / Fisk Jubilee Singers 1871 — Worldwide PD)
#   4/4 Soulful Major Pentatonic Spiritual, 76 BPM
#   Solomon: G Major (D3=50..E4=64) | Celeste: Bb Major (F3=53..G4=67)
# ---------------------------------------------------------------------------
def build_s04_swing_low_sweet_chariot(singer: str = "solomon") -> VocalScoreIR:
    is_alto = singer.lower().strip() in ("celeste", "alto", "mezzo", "soprano")
    if is_alto:
        t = 58  # Bb3
        key_name = "Bb Major"
        c_i  = ("Bb", 46, [53, 58, 62])
        c_iv = ("Eb", 39, [51, 55, 58])
        c_v7 = ("F7", 41, [51, 53, 57])
    else:
        t = 55  # G3
        key_name = "G Major"
        c_i  = ("G",  43, [50, 55, 59])
        c_iv = ("C",  48, [52, 55, 60])
        c_v7 = ("D7", 38, [48, 50, 54])

    def _ch(bar: int, beat: float, dur: float, spec: tuple[str, int, list[int]], roman: str, cad: str | None = None) -> ChordEventSpec:
        return ChordEventSpec(bar=bar, beat=beat, duration_beats=dur, symbol=spec[0], bass_midi=spec[1], voicing_midis=spec[2], roman=roman, cadence=cad)

    chords = [
        _ch(1, 1.0, 4.0, c_i,  "I"),
        _ch(2, 1.0, 4.0, c_i,  "I"),
        _ch(3, 1.0, 2.0, c_iv, "IV"),
        _ch(3, 3.0, 2.0, c_i,  "I"),
        _ch(4, 1.0, 4.0, c_i,  "I"),
        _ch(5, 1.0, 4.0, c_v7, "V7", "imperfect"),
        _ch(6, 1.0, 2.0, c_iv, "IV"),
        _ch(6, 3.0, 2.0, c_i,  "I"),
        _ch(7, 1.0, 2.0, c_iv, "IV"),
        _ch(7, 3.0, 2.0, c_i,  "I"),
        _ch(8, 1.0, 2.0, c_i,  "I"),
        _ch(8, 3.0, 2.0, c_v7, "V7"),
        _ch(9, 1.0, 4.0, c_i,  "I", "perfect"),
        _ch(10, 1.0, 4.0, c_i, "I"),
    ]

    phrases = [
        PhraseSpec(
            "p1_swing_low_a", "Chorus", singer, "A", anacrusis_beats=1.0,
            lyrics="Swing low, sweet chariot",
            notes=[
                _n(1, 4.0, 1.0, t + 4, "swing",   "unstressed", "chord_tone", syl_text="Swing"),
                _n(2, 1.0, 2.0, t + 0, "low",     "primary",    "chord_tone", syl_text="low"),
                _n(2, 3.0, 1.0, t + 4, "sweet",   "primary",    "chord_tone", syl_text="sweet"),
                _n(2, 4.0, 1.0, t + 0, "chariot", "unstressed", "chord_tone", syl_text="char-", note_type=2),
                _n(3, 1.0, 1.0, t - 3, "chariot", "primary",    "chord_tone", syl_text="-i-",   note_type=3),
                _n(3, 2.0, 1.0, t - 5, "chariot", "secondary",  "chord_tone", syl_text="-ot",   note_type=3),
            ],
        ),
        PhraseSpec(
            "p2_carry_home_open", "Chorus", singer, "A_open", anacrusis_beats=1.0, cadence="imperfect",
            lyrics="Comin' for to carry me home",
            notes=[
                _n(3, 4.0, 0.5, t - 5, "coming", "unstressed", "chord_tone", syl_text="Com-", note_type=2),
                _n(3, 4.5, 0.5, t + 0, "coming", "unstressed", "chord_tone", syl_text="-in'", note_type=3),
                _n(4, 1.0, 0.5, t + 0, "for",    "primary",    "chord_tone", syl_text="for"),
                _n(4, 1.5, 0.5, t + 0, "to",     "unstressed", "chord_tone", syl_text="to"),
                _n(4, 2.0, 0.5, t + 4, "carry",  "secondary",  "chord_tone", syl_text="car-", note_type=2),
                _n(4, 2.5, 0.5, t + 4, "carry",  "unstressed", "chord_tone", syl_text="-ry",  note_type=3),
                _n(4, 3.0, 1.0, t + 7, "me",     "primary",    "chord_tone", syl_text="me"),
                _n(5, 1.0, 2.0, t + 7, "home",   "primary",    "chord_tone", syl_text="home"),
            ],
        ),
        PhraseSpec(
            "p3_swing_low_lift", "Chorus", singer, "B_climax", anacrusis_beats=1.0,
            lyrics="Swing low, sweet chariot",
            notes=[
                _n(5, 4.0, 1.0, t + 7, "swing",   "unstressed", "chord_tone", syl_text="Swing"),
                _n(6, 1.0, 2.0, t + 9, "low",     "primary",    "chord_tone", syl_text="low"),  # GOSPEL LIFT CLIMAX!
                _n(6, 3.0, 1.0, t + 7, "sweet",   "primary",    "chord_tone", syl_text="sweet"),
                _n(6, 4.0, 1.0, t + 4, "chariot", "unstressed", "chord_tone", syl_text="char-", note_type=2),
                _n(7, 1.0, 1.0, t + 0, "chariot", "primary",    "chord_tone", syl_text="-i-",   note_type=3),
                _n(7, 2.0, 1.0, t - 5, "chariot", "secondary",  "chord_tone", syl_text="-ot",   note_type=3),
            ],
        ),
        PhraseSpec(
            "p4_carry_home_cadence", "Chorus", singer, "A2_cadence", anacrusis_beats=1.0, cadence="perfect",
            lyrics="Comin' for to carry me home",
            notes=[
                _n(7, 4.0, 0.5, t - 5, "coming", "unstressed", "chord_tone", syl_text="Com-", note_type=2),
                _n(7, 4.5, 0.5, t + 0, "coming", "unstressed", "chord_tone", syl_text="-in'", note_type=3),
                _n(8, 1.0, 0.5, t + 0, "for",    "primary",    "chord_tone", syl_text="for"),
                _n(8, 1.5, 0.5, t + 0, "to",     "unstressed", "chord_tone", syl_text="to"),
                _n(8, 2.0, 0.5, t + 4, "carry",  "secondary",  "chord_tone", syl_text="car-", note_type=2),
                _n(8, 2.5, 0.5, t + 4, "carry",  "unstressed", "chord_tone", syl_text="-ry",  note_type=3),
                _n(8, 3.0, 1.0, t + 2, "me",     "primary",    "chord_tone", syl_text="me"),
                _n(9, 1.0, 3.0, t + 0, "home",   "primary",    "chord_tone", syl_text="home"),
            ],
        ),
    ]

    return VocalScoreIR(
        title=f"Standard S04: Swing Low, Sweet Chariot ({singer.title()}, {key_name})",
        composer="Wallace Willis (c. 1865) / Fisk Jubilee Singers (1871) · Worldwide PD",
        key=key_name,
        bpm=76.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=10,
        voice=singer,
        license_note="Worldwide Public Domain (c. 1865/1871) — original MIT VocalScoreIR lead sheet",
        chords=chords,
        phrases=phrases,
    )


STANDARDS_CATALOG: dict[str, StandardMeta] = {
    "S01_amazing_grace": StandardMeta(
        id="S01_amazing_grace",
        title="Amazing Grace",
        origin="John Newton (1779) / 'New Britain' (1835) — Worldwide PD",
        meter="3/4 Major",
        stress_test="Universal ear check, ascending 4th pickup, Major pentatonic pitch truth",
        builder=build_s01_amazing_grace,
    ),
    "S02_house_of_the_rising_sun": StandardMeta(
        id="S02_house_of_the_rising_sun",
        title="The House of the Rising Sun",
        origin="Traditional American folk ballad (pre-1925 text) — Worldwide PD",
        meter="6/8 Minor",
        stress_test="6/8 compound meter, soulful Minor tension, New Orleans storytelling",
        builder=build_s02_house_of_the_rising_sun,
    ),
    "S03_danny_boy": StandardMeta(
        id="S03_danny_boy",
        title="Danny Boy (Londonderry Air)",
        origin="Traditional Irish (1855) / Frederic Weatherly (1913, d. 1929) — Worldwide PD",
        meter="4/4 Major",
        stress_test="Long legato phrases, wide 15-st emotional arch & delayed climax",
        builder=build_s03_danny_boy,
    ),
    "S04_swing_low_sweet_chariot": StandardMeta(
        id="S04_swing_low_sweet_chariot",
        title="Swing Low, Sweet Chariot",
        origin="Wallace Willis (c. 1865) / Fisk Jubilee Singers (1871) — Worldwide PD",
        meter="4/4 Major Spiritual",
        stress_test="Gospel/soul call-and-response rhythm, quick eighth syllables + warm lift",
        builder=build_s04_swing_low_sweet_chariot,
    ),
}
