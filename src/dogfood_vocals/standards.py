"""Famous Worldwide Public-Domain Vocal Standards (S01-S04) for dogfood-vocals.

Every composition here uses 100% globally public-domain (pre-1900 / life+70 expired)
melodies and original lyrics, authored fresh in symbolic VocalScoreIR (MIT-licensed,
zero unknown-license third-party MIDI files) and transposed directly into verified
singer sweet spots:
  - solomon (baritone): D3-F4 (MIDI 50-65)
  - celeste (warm alto): F3-Ab4 (MIDI 53-68)

All four standards default to `full=True` (complete multi-verse songs, ~2:00-2:50 each)
for realistic long-form endurance, section-to-section drift, and breath-pacing evaluation.
Pass `full=False` for a fast 1-verse excerpt.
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
    builder: Callable[..., VocalScoreIR]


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


# ---------------------------------------------------------------------------
# S01: Amazing Grace (John Newton 1779 / 'New Britain' 1835 — Worldwide PD)
#   3/4 Major Hymn, 82 BPM (flowing slow-1 hymn pulse) | Full 4 Complete Verses (~2:15)
#   Paired 8-bar half-verse phrasing with natural mid-verse <SP> breath & syllable-anchored
#   cross-bar tokens (prevents >2.35s single-token SVS alignment collapse & cold-start chest drops).
#   Solomon: A Major (E3=52..E4=64) | Celeste: Db Major (Ab3=56..Ab4=68)
# ---------------------------------------------------------------------------
def build_s01_amazing_grace(singer: str = "solomon", *, full: bool = True) -> VocalScoreIR:
    is_alto = singer.lower().strip() in ("celeste", "alto", "mezzo", "soprano")
    if is_alto:
        t = 61  # Db4 tonic (range Ab3=56 .. Ab4=68 — centered in warm mezzo/alto singing core)
        key_name = "Db Major"
        c_i, c_iv, c_v_tri, c_v7, c_vi = (
            ("Db",  49, [56, 61, 65]), ("Gb",  42, [54, 58, 61]),
            ("Ab",  44, [56, 60, 63]), ("Ab7", 44, [54, 56, 60]), ("Bbm", 46, [53, 58, 61]),
        )
    else:
        t = 57  # A3 tonic (range E3=52 .. E4=64 — centered in baritone singing core)
        key_name = "A Major"
        c_i, c_iv, c_v_tri, c_v7, c_vi = (
            ("A",   45, [52, 57, 61]), ("D",   50, [54, 57, 62]),
            ("E",   40, [52, 56, 59]), ("E7",  40, [50, 56, 59]), ("F#m", 42, [54, 57, 61]),
        )

    def _ch(bar: int, spec: tuple[str, int, list[int]], roman: str, cad: str | None = None, beat: float = 1.0, dur: float = 3.0) -> ChordEventSpec:
        return ChordEventSpec(bar=bar, beat=beat, duration_beats=dur, symbol=spec[0], bass_midi=spec[1], voicing_midis=spec[2], roman=roman, cadence=cad)

    # Pure 8-6-8-6 Common Meter (canonical New Britain, zero function-word melismas,
    # preserved apostrophes, and syllable-anchored tokens on >2.35s cross-bar words).
    verses_spec = [
        (
            "Verse1",
            ("Amazing grace, how sweet the sound",
             [("a", "A-", 2), ("may", "-ma-", 2), ("zing", "-zing", 2),
              ("grace", "grace", 2), ("how", "how", 2), ("sweet", "sweet", 2), ("the", "the", 2), ("sound", "sound", 2)]),
            ("That saved a wretch like me",
             [("that", "That", 2), ("saved", "saved", 2), ("a", "a", 2), ("wretch", "wretch", 2), ("like", "like", 2), ("me", "me", 2)]),
            ("I once was lost, but now am found",
             [("i", "I", 2), ("once", "once", 2), ("was", "was", 2),
              ("lost", "lost", 2), ("but", "but", 2), ("now", "now", 2), ("am", "am", 2), ("found", "found", 2)]),
            ("Was blind, but now I see",
             [("was", "Was", 2), ("blind", "blind", 2), ("but", "but", 2), ("now", "now", 2), ("i", "I", 2), ("see", "see", 2)]),
        ),
        (
            "Verse2",
            ("'Twas grace that taught my heart to fear",
             [("twas", "'Twas", 2), ("grace", "grace", 2), ("that", "that", 2),
              ("taught", "taught", 2), ("my", "my", 2), ("heart", "heart", 2), ("to", "to", 2), ("fear", "fear", 2)]),
            ("And grace my fears relieved",
             [("and", "And", 2), ("grace", "grace", 2), ("my", "my", 2), ("fears", "fears", 2), ("re", "re-", 2), ("lieved", "-lieved", 2)]),
            ("How precious did that grace appear",
             [("how", "How", 2), ("precious", "pre-", 2), ("precious", "-cious", 3), ("did", "did", 2),
              ("that", "that", 2), ("grace", "grace", 2), ("appear", "ap-", 2), ("appear", "-pear", 3)]),
            ("The hour I first believed",
             [("the", "The", 2), ("hour", "hour", 2), ("i", "I", 2), ("first", "first", 2), ("be", "be-", 2), ("lieved", "-lieved", 2)]),
        ),
        (
            "Verse3",
            ("Through many dangers, toils and snares",
             [("through", "Through", 2), ("many", "man-", 2), ("many", "-y", 3),
              ("dangers", "dan-", 2), ("dangers", "-gers", 3), ("toils", "toils", 2), ("and", "and", 2), ("snares", "snares", 2)]),
            ("I have already come",
             [("i", "I", 2), ("have", "have", 2), ("all", "al-", 2), ("ready", "-read-", 2), ("ready", "-y", 3), ("come", "come", 2)]),
            ("'Tis grace hath brought me safe thus far",
             [("tis", "'Tis", 2), ("grace", "grace", 2), ("hath", "hath", 2),
              ("brought", "brought", 2), ("me", "me", 2), ("safe", "safe", 2), ("thus", "thus", 2), ("far", "far", 2)]),
            ("And grace will lead me home",
             [("and", "And", 2), ("grace", "grace", 2), ("will", "will", 2), ("lead", "lead", 2), ("me", "me", 2), ("home", "home", 2)]),
        ),
        (
            "Verse4",
            ("When we've been there ten thousand years",
             [("when", "When", 2), ("we've", "we've", 2), ("been", "been", 2),
              ("there", "there", 2), ("ten", "ten", 2), ("thousand", "thou-", 2), ("thousand", "-sand", 3), ("years", "years", 2)]),
            ("Bright shining as the sun",
             [("bright", "Bright", 2), ("shining", "shi-", 2), ("shining", "-ning", 3), ("as", "as", 2), ("the", "the", 2), ("sun", "sun", 2)]),
            ("We've no less days to sing God's praise",
             [("we've", "We've", 2), ("no", "no", 2), ("less", "less", 2),
              ("days", "days", 2), ("to", "to", 2), ("sing", "sing", 2), ("god's", "God's", 2), ("praise", "praise", 2)]),
            ("Than when we'd first begun",
             [("than", "Than", 2), ("when", "when", 2), ("we'd", "we'd", 2), ("first", "first", 2), ("be", "be-", 2), ("gun", "-gun", 2)]),
        ),
    ]

    active_verses = verses_spec if full else verses_spec[:1]
    chords: list[ChordEventSpec] = [_ch(1, c_i, "I")]
    phrases: list[PhraseSpec] = []

    def _b3_same_pitch_dur(next_spec: tuple[str, str, int]) -> float:
        # Insert a crisp 0.25-beat (<SP>) articulatory re-onset before a same-pitch barline downbeat,
        # unless the downbeat is a note_type=3 continuation of the same multi-syllable word.
        return 1.0 if int(next_spec[2]) == 3 else 0.75

    cur_bar = 1  # Pickup sits in cur_bar Beat 3.25; spacious 18-bar fermata hymn verse (cur_bar+1 .. cur_bar+18)
    for vi, (sec, l1, l2, l3, l4) in enumerate(active_verses):
        b = cur_bar
        # 18 bars of canonical New Britain chords per verse (with natural phrase-cadence fermata bars on "sound", "me", "found", "see")
        chords.extend([
            _ch(b + 1,  c_i,     "I"),
            _ch(b + 2,  c_i,     "I"),
            _ch(b + 3,  c_iv,    "IV"),
            _ch(b + 4,  c_i,     "I"),
            _ch(b + 5,  c_i,     "I"),
            _ch(b + 6,  c_i,     "I"),
            _ch(b + 7,  c_vi,    "vi"),
            _ch(b + 8,  c_v_tri, "V", "imperfect"),
            _ch(b + 9,  c_v_tri, "V"),
            _ch(b + 10, c_i,     "I"),
            _ch(b + 11, c_i,     "I"),
            _ch(b + 12, c_iv,    "IV"),
            _ch(b + 13, c_i,     "I"),
            _ch(b + 14, c_i,     "I"),
            _ch(b + 15, c_i,     "I"),
            _ch(b + 16, c_i,     "I",  beat=1.0, dur=2.0),
            _ch(b + 16, c_v7,    "V7", beat=3.0, dur=1.0),
            _ch(b + 17, c_i,     "I",  "perfect"),
            _ch(b + 18, c_i,     "I"),
        ])

        w1, w2, w3, w4 = l1[1], l2[1], l3[1], l4[1]
        # Pure unhurried 3/4 hymn rhythm (half-note 2.0b downbeats, calm single-quarter 1.0b Beat-3 passing steps 1->2->3,
        # and 2.50-2.75b phrase-cadence holds — zero 8th-note rushes, zero function-word melismas, zero same-pitch barlines!)
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p1", sec, singer, "A_open", anacrusis_beats=1.0, cadence="plagal",
            lyrics=l1[0],
            notes=[
                _n(b,     3.00, 1.00, t - 5, w1[0][0], "unstressed", "chord_tone", syl_text=w1[0][1], note_type=w1[0][2]),
                _n(b + 1, 1.00, 2.00, t + 0, w1[1][0], "primary",    "chord_tone", syl_text=w1[1][1], note_type=w1[1][2]),
                _n(b + 1, 3.00, 1.00, t + 2, w1[2][0], "unstressed", "passing",    syl_text=w1[2][1], note_type=w1[2][2]),
                _n(b + 2, 1.00, 2.00, t + 4, w1[3][0], "primary",    "chord_tone", syl_text=w1[3][1], note_type=w1[3][2]),
                _n(b + 2, 3.00, 1.00, t + 2, w1[4][0], "unstressed", "passing",    syl_text=w1[4][1], note_type=w1[4][2]),
                _n(b + 3, 1.00, 2.00, t + 0, w1[5][0], "primary",    "chord_tone", syl_text=w1[5][1], note_type=w1[5][2]),
                _n(b + 3, 3.00, 1.00, t - 3, w1[6][0], "unstressed", "chord_tone", syl_text=w1[6][1], note_type=w1[6][2]),
                _n(b + 4, 1.00, 2.50, t - 5, w1[7][0], "primary",    "chord_tone", syl_text=w1[7][1], note_type=w1[7][2]),
            ],
        ))
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p2", sec, singer, "A_half_cad", anacrusis_beats=1.0, cadence="imperfect",
            lyrics=l2[0],
            notes=[
                _n(b + 5, 3.00, 1.00, t - 5, w2[0][0], "unstressed", "chord_tone", syl_text=w2[0][1], note_type=w2[0][2]),
                _n(b + 6, 1.00, 2.00, t + 0, w2[1][0], "primary",    "chord_tone", syl_text=w2[1][1], note_type=w2[1][2]),
                _n(b + 6, 3.00, 1.00, t + 2, w2[2][0], "unstressed", "passing",    syl_text=w2[2][1], note_type=w2[2][2]),
                _n(b + 7, 1.00, 2.00, t + 4, w2[3][0], "primary",    "chord_tone", syl_text=w2[3][1], note_type=w2[3][2]),
                _n(b + 7, 3.00, 1.00, t + 2, w2[4][0], "unstressed", "passing",    syl_text=w2[4][1], note_type=w2[4][2]),
                _n(b + 8, 1.00, 2.50, t + 7, w2[5][0], "primary",    "chord_tone", syl_text=w2[5][1], note_type=w2[5][2]),
            ],
        ))
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p3", sec, singer, "B_peak", anacrusis_beats=1.0, cadence="plagal",
            lyrics=l3[0],
            notes=[
                _n(b + 9,  3.00, 1.00, t + 4, w3[0][0], "unstressed", "chord_tone", syl_text=w3[0][1], note_type=w3[0][2]),
                _n(b + 10, 1.00, 2.00, t + 7, w3[1][0], "primary",    "chord_tone", syl_text=w3[1][1], note_type=w3[1][2]),
                _n(b + 10, 3.00, 1.00, t + 4, w3[2][0], "unstressed", "chord_tone", syl_text=w3[2][1], note_type=w3[2][2]),
                _n(b + 11, 1.00, 2.00, t + 0, w3[3][0], "primary",    "chord_tone", syl_text=w3[3][1], note_type=w3[3][2]),
                _n(b + 11, 3.00, 1.00, t - 5, w3[4][0], "unstressed", "chord_tone", syl_text=w3[4][1], note_type=w3[4][2]),
                _n(b + 12, 1.00, 2.00, t - 3, w3[5][0], "primary",    "chord_tone", syl_text=w3[5][1], note_type=w3[5][2]),
                _n(b + 12, 3.00, 1.00, t + 0, w3[6][0], "unstressed", "chord_tone", syl_text=w3[6][1], note_type=w3[6][2]),
                _n(b + 13, 1.00, 2.50, t - 5, w3[7][0], "primary",    "chord_tone", syl_text=w3[7][1], note_type=w3[7][2]),
            ],
        ))
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p4", sec, singer, "A_resolve", anacrusis_beats=1.0, cadence="perfect",
            lyrics=l4[0],
            notes=[
                _n(b + 14, 3.00, 1.00, t - 5, w4[0][0], "unstressed", "chord_tone", syl_text=w4[0][1], note_type=w4[0][2]),
                _n(b + 15, 1.00, 2.00, t + 0, w4[1][0], "primary",    "chord_tone", syl_text=w4[1][1], note_type=w4[1][2]),
                _n(b + 15, 3.00, 1.00, t + 2, w4[2][0], "unstressed", "passing",    syl_text=w4[2][1], note_type=w4[2][2]),
                _n(b + 16, 1.00, 2.00, t + 4, w4[3][0], "primary",    "chord_tone", syl_text=w4[3][1], note_type=w4[3][2]),
                _n(b + 16, 3.00, 1.00, t + 2, w4[4][0], "unstressed", "chord_tone", syl_text=w4[4][1], note_type=w4[4][2]),
                _n(b + 17, 1.00, 2.75, t + 0, w4[5][0], "primary",    "chord_tone", syl_text=w4[5][1], note_type=w4[5][2]),
            ],
        ))

        if vi + 1 < len(active_verses):
            if vi == 1:
                chords.append(_ch(b + 19, c_iv, "IV"))
                chords.append(_ch(b + 20, c_i,  "I"))
                cur_bar = b + 20
            else:
                chords.append(_ch(b + 19, c_i,  "I"))
                cur_bar = b + 19
        else:
            chords.append(_ch(b + 19, c_i, "I"))
            cur_bar = b + 19

    tag = "Full 4 Verses" if full else "Verse 1"
    return VocalScoreIR(
        title=f"Standard S01: Amazing Grace — {tag} ({singer.title()}, {key_name})",
        composer="John Newton (1779) / 'New Britain' (1835) · Worldwide PD",
        key=key_name,
        bpm=84.0,
        time_signature="3/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=cur_bar,
        voice=singer,
        license_note="Worldwide Public Domain (1779/1835) — original MIT VocalScoreIR lead sheet",
        chords=chords,
        phrases=phrases,
    )


# ---------------------------------------------------------------------------
# S02: The House of the Rising Sun (Traditional pre-1925 folk ballad — Worldwide PD)
#   6/8 Minor rolling arpeggio, bpm=108 quarter (dotted-quarter = 72 BPM)
#   Full 4 traditional folk verses (~2:15) + 2-bar rolling interlude
#   Solomon: D Minor (D3=50..D4=62) | Celeste: F Minor (F3=53..F4=65)
# ---------------------------------------------------------------------------
def build_s02_house_of_the_rising_sun(singer: str = "solomon", *, full: bool = True) -> VocalScoreIR:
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

    # 4 traditional Worldwide Public-Domain Appalachian/New Orleans folk verses
    verses_spec = [
        (
            "Verse1",
            ("There is a house in New Orleans",
             [("there", "There", 2), ("is", "is", 2), ("a", "a", 2), ("house", "house", 2),
              ("in", "in", 2), ("new", "New", 2), ("orleans", "Or-", 2), ("orleans", "-leans", 3)]),
            ("They call the Rising Sun",
             [("they", "They", 2), ("call", "call", 2), ("the", "the", 2),
              ("rising", "Ri-", 2), ("rising", "-sing", 3), ("sun", "Sun", 2)]),
            ("And it's been the ruin of many a poor boy",
             [("and", "And", 2), ("it's", "it's", 2), ("been", "been", 2), ("the", "the", 2),
              ("ruin", "ru-", 2), ("ruin", "-in", 3), ("of", "of", 2),
              ("many", "man-", 2), ("many", "-y", 3), ("a", "a", 2), ("poor", "poor", 2), ("boy", "boy", 2)]),
            ("And God I know I'm one",
             [("and", "And", 2), ("god", "God", 2), ("i", "I", 2), ("know", "know", 2), ("i'm", "I'm", 2), ("one", "one", 2)]),
        ),
        (
            "Verse2",
            ("My mother was a tailor",
             [("my", "My", 2), ("mother", "moth-", 2), ("mother", "-er", 3), ("was", "was", 2),
              ("a", "a", 2), ("tailor", "tai-", 2), ("tailor", "-lor", 3)]),
            ("She sewed my new blue jeans",
             [("she", "She", 2), ("sewed", "sewed", 2), ("my", "my", 2),
              ("new", "new", 2), ("blue", "blue", 2), ("jeans", "jeans", 2)]),
            ("My father was a gambling man down in old town",
             [("my", "My", 2), ("father", "fa-", 2), ("father", "-ther", 3), ("was", "was", 2),
              ("a", "a", 2), ("gambling", "gam-", 2), ("gambling", "-bling", 3),
              ("man", "man", 2), ("down", "down", 2), ("in", "in", 2), ("old", "old", 2), ("town", "town", 2)]),
            ("Way down in New Orleans",
             [("way", "Way", 2), ("down", "down", 2), ("in", "in", 2), ("new", "New", 2), ("orleans", "Or-", 2), ("orleans", "-leans", 2)]),
        ),
        (
            "Verse3",
            ("Well I got one foot on the train",
             [("well", "Well", 2), ("i", "I", 2), ("got", "got", 2), ("one", "one", 2),
              ("foot", "foot", 2), ("on", "on", 2), ("the", "the", 2), ("train", "train", 2)]),
            ("The other on the track",
             [("the", "The", 2), ("other", "oth-", 2), ("other", "-er", 3),
              ("on", "on", 2), ("the", "the", 2), ("track", "track", 2)]),
            ("I'm going back to New Orleans to wear that chain",
             [("i'm", "I'm", 2), ("going", "go-", 2), ("going", "-ing", 3), ("back", "back", 2),
              ("to", "to", 2), ("new", "New", 2), ("orleans", "Or-", 2),
              ("orleans", "-leans", 3), ("to", "to", 2), ("wear", "wear", 2), ("that", "that", 2), ("chain", "chain", 2)]),
            ("To wear that ball and chain",
             [("to", "To", 2), ("wear", "wear", 2), ("that", "that", 2), ("ball", "ball", 2), ("and", "and", 2), ("chain", "chain", 2)]),
        ),
        (
            "Verse4",
            ("There is a house in New Orleans",
             [("there", "There", 2), ("is", "is", 2), ("a", "a", 2), ("house", "house", 2),
              ("in", "in", 2), ("new", "New", 2), ("orleans", "Or-", 2), ("orleans", "-leans", 3)]),
            ("They call the Rising Sun",
             [("they", "They", 2), ("call", "call", 2), ("the", "the", 2),
              ("rising", "Ri-", 2), ("rising", "-sing", 3), ("sun", "Sun", 2)]),
            ("And it's been the ruin of many a poor boy",
             [("and", "And", 2), ("it's", "it's", 2), ("been", "been", 2), ("the", "the", 2),
              ("ruin", "ru-", 2), ("ruin", "-in", 3), ("of", "of", 2),
              ("many", "man-", 2), ("many", "-y", 3), ("a", "a", 2), ("poor", "poor", 2), ("boy", "boy", 2)]),
            ("And God I know I'm one",
             [("and", "And", 2), ("god", "God", 2), ("i", "I", 2), ("know", "know", 2), ("i'm", "I'm", 2), ("one", "one", 2)]),
        ),
    ]

    active_verses = verses_spec if full else verses_spec[:1]
    chords: list[ChordEventSpec] = [_ch(1, c_i, "i"), _ch(2, c_i, "i")]
    phrases: list[PhraseSpec] = []

    cur_bar = 2  # Pickup sits in cur_bar beats 4-6; Verse spans cur_bar+1 .. cur_bar+15
    for vi, (sec, l1, l2, l3, l4) in enumerate(active_verses):
        b = cur_bar
        chords.extend([
            _ch(b + 1,  c_i,  "i"),
            _ch(b + 2,  c_3,  "III"),
            _ch(b + 3,  c_4,  "IV"),
            _ch(b + 4,  c_6,  "VI"),
            _ch(b + 5,  c_i,  "i"),
            _ch(b + 6,  c_3,  "III"),
            _ch(b + 7,  c_v7, "V7", "imperfect"),
            _ch(b + 8,  c_v7, "V7"),
            _ch(b + 9,  c_i,  "i"),
            _ch(b + 10, c_3,  "III"),
            _ch(b + 11, c_4,  "IV"),
            _ch(b + 12, c_6,  "VI"),
            _ch(b + 13, c_i,  "i"),
            _ch(b + 14, c_v7, "V7"),
            _ch(b + 15, c_i,  "i", "perfect"),
        ])

        w1 = l1[1]
        if len(w1) == 7:
            p1_notes = [
                _n(b,     4.0, 1.0, t + 0, w1[0][0], "unstressed", "chord_tone", syl_text=w1[0][1], note_type=w1[0][2]),
                _n(b,     5.0, 1.0, t + 0, w1[1][0], "unstressed", "chord_tone", syl_text=w1[1][1], note_type=w1[1][2]),
                _n(b,     6.0, 1.0, t + 0, w1[2][0], "unstressed", "chord_tone", syl_text=w1[2][1], note_type=w1[2][2]),
                _n(b + 1, 1.0, 3.0, t + 3, w1[3][0], "primary",    "chord_tone", syl_text=w1[3][1], note_type=w1[3][2]),
                _n(b + 1, 4.0, 3.0, t + 3, w1[4][0], "unstressed", "chord_tone", syl_text=w1[4][1], note_type=w1[4][2]),
                _n(b + 2, 1.0, 2.0, t + 7, w1[5][0], "primary",    "chord_tone", syl_text=w1[5][1], note_type=w1[5][2]),
                _n(b + 2, 3.0, 3.0, t + 7, w1[6][0], "primary",    "chord_tone", syl_text=w1[6][1], note_type=w1[6][2]),
            ]
        else:
            p1_notes = [
                _n(b,     4.0, 1.0, t + 0, w1[0][0], "unstressed", "chord_tone", syl_text=w1[0][1], note_type=w1[0][2]),
                _n(b,     5.0, 1.0, t + 0, w1[1][0], "unstressed", "chord_tone", syl_text=w1[1][1], note_type=w1[1][2]),
                _n(b,     6.0, 1.0, t + 0, w1[2][0], "unstressed", "chord_tone", syl_text=w1[2][1], note_type=w1[2][2]),
                _n(b + 1, 1.0, 3.0, t + 3, w1[3][0], "primary",    "chord_tone", syl_text=w1[3][1], note_type=w1[3][2]),
                _n(b + 1, 4.0, 2.0, t + 3, w1[4][0], "unstressed", "chord_tone", syl_text=w1[4][1], note_type=w1[4][2]),
                _n(b + 1, 6.0, 1.0, t + 3, w1[5][0], "unstressed", "chord_tone", syl_text=w1[5][1], note_type=w1[5][2]),
                _n(b + 2, 1.0, 2.0, t + 7, w1[6][0], "primary",    "chord_tone", syl_text=w1[6][1], note_type=w1[6][2]),
                _n(b + 2, 3.0, 3.0, t + 7, w1[7][0], "primary",    "chord_tone", syl_text=w1[7][1], note_type=w1[7][2]),
            ]
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p1", sec, singer, "A", anacrusis_beats=3.0, lyrics=l1[0],
            notes=p1_notes,
        ))
        w2 = l2[1]
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p2", sec, singer, "A_peak", anacrusis_beats=3.0, cadence="imperfect", lyrics=l2[0],
            notes=[
                _n(b + 3, 4.0, 2.0, t + 5,  w2[0][0], "unstressed", "chord_tone", syl_text=w2[0][1], note_type=w2[0][2]),
                _n(b + 3, 6.0, 1.0, t + 9,  w2[1][0], "secondary",  "chord_tone", syl_text=w2[1][1], note_type=w2[1][2]),
                _n(b + 4, 1.0, 1.0, t + 8,  w2[2][0], "unstressed", "chord_tone", syl_text=w2[2][1], note_type=w2[2][2]),
                _n(b + 4, 2.0, 2.0, t + 12, w2[3][0], "primary",    "chord_tone", syl_text=w2[3][1], note_type=w2[3][2]),
                _n(b + 4, 4.0, 3.0, t + 10, w2[4][0], "primary",    "passing",    syl_text=w2[4][1], note_type=w2[4][2]),
                _n(b + 5, 1.0, 4.0, t + 7,  w2[5][0], "primary",    "chord_tone", syl_text=w2[5][1], note_type=w2[5][2]),
            ],
        ))
        w3 = l3[1]
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p3", sec, singer, "B_descend", anacrusis_beats=3.0, lyrics=l3[0],
            notes=[
                _n(b + 8,  4.0, 1.0, t + 7,  w3[0][0],  "unstressed", "chord_tone", syl_text=w3[0][1],  note_type=w3[0][2]),
                _n(b + 8,  5.0, 1.0, t + 7,  w3[1][0],  "unstressed", "chord_tone", syl_text=w3[1][1],  note_type=w3[1][2]),
                _n(b + 8,  6.0, 1.0, t + 7,  w3[2][0],  "unstressed", "chord_tone", syl_text=w3[2][1],  note_type=w3[2][2]),
                _n(b + 9,  1.0, 2.0, t + 12, w3[3][0],  "primary",    "chord_tone", syl_text=w3[3][1],  note_type=w3[3][2]),
                _n(b + 9,  3.0, 1.0, t + 12, w3[4][0],  "secondary",  "chord_tone", syl_text=w3[4][1],  note_type=w3[4][2]),
                _n(b + 9,  4.0, 2.0, t + 10, w3[5][0],  "unstressed", "passing",    syl_text=w3[5][1],  note_type=w3[5][2]),
                _n(b + 9,  6.0, 1.0, t + 7,  w3[6][0],  "unstressed", "chord_tone", syl_text=w3[6][1],  note_type=w3[6][2]),
                _n(b + 10, 1.0, 2.0, t + 7,  w3[7][0],  "primary",    "chord_tone", syl_text=w3[7][1],  note_type=w3[7][2]),
                _n(b + 10, 3.0, 1.0, t + 7,  w3[8][0],  "unstressed", "chord_tone", syl_text=w3[8][1],  note_type=w3[8][2]),
                _n(b + 10, 4.0, 1.0, t + 5,  w3[9][0],  "unstressed", "passing",    syl_text=w3[9][1],  note_type=w3[9][2]),
                _n(b + 10, 5.0, 2.0, t + 3,  w3[10][0], "secondary",  "chord_tone", syl_text=w3[10][1], note_type=w3[10][2]),
                _n(b + 11, 1.0, 3.0, t + 5,  w3[11][0], "primary",    "chord_tone", syl_text=w3[11][1], note_type=w3[11][2]),
            ],
        ))
        w4 = l4[1]
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p4", sec, singer, "A2_cadence", anacrusis_beats=3.0, cadence="perfect", lyrics=l4[0],
            notes=[
                _n(b + 12, 4.0, 2.0, t + 3, w4[0][0], "unstressed", "chord_tone", syl_text=w4[0][1], note_type=w4[0][2]),
                _n(b + 12, 6.0, 1.0, t + 3, w4[1][0], "secondary",  "chord_tone", syl_text=w4[1][1], note_type=w4[1][2]),
                _n(b + 13, 1.0, 3.0, t + 3, w4[2][0], "primary",    "chord_tone", syl_text=w4[2][1], note_type=w4[2][2]),
                _n(b + 13, 4.0, 3.0, t + 0, w4[3][0], "primary",    "chord_tone", syl_text=w4[3][1], note_type=w4[3][2]),
                _n(b + 14, 1.0, 6.0, t + 2, w4[4][0], "primary",    "chord_tone", syl_text=w4[4][1], note_type=w4[4][2]),
                _n(b + 15, 1.0, 6.0, t + 0, w4[5][0], "primary",    "chord_tone", syl_text=w4[5][1], note_type=w4[5][2]),
            ],
        ))

        if vi + 1 < len(active_verses):
            if vi == 1:
                # 4-bar rolling 6/8 turnaround interlude between Verses 2 & 3
                chords.extend([_ch(b + 16, c_3, "III"), _ch(b + 17, c_4, "IV"), _ch(b + 18, c_v7, "V7"), _ch(b + 19, c_i, "i")])
                cur_bar = b + 19
            else:
                chords.append(_ch(b + 16, c_i, "i"))
                cur_bar = b + 16
        else:
            chords.append(_ch(b + 16, c_i, "i"))
            cur_bar = b + 16

    tag = "Full 4 Verses" if full else "Verse 1"
    return VocalScoreIR(
        title=f"Standard S02: The House of the Rising Sun — {tag} ({singer.title()}, {key_name})",
        composer="Traditional American Folk Ballad (pre-1925 text) · Worldwide PD",
        key=key_name,
        bpm=108.0,
        time_signature="6/8",
        swing_ratio=1.0,
        accompaniment_style="arpeggio_68",
        n_bars=cur_bar,
        voice=singer,
        license_note="Worldwide Public Domain (traditional pre-1925 folk lyrics & tune) — original MIT VocalScoreIR",
        chords=chords,
        phrases=phrases,
    )


# ---------------------------------------------------------------------------
# S03: Danny Boy / Londonderry Air (Trad. 1855 / Frederic Weatherly 1913, d. 1929 — Worldwide PD)
#   4/4 Major Ballad, 72 BPM | Full 2 Complete Verses (~2:00)
#   Solomon: F Major (D3=50..F4=65) | Celeste: Ab Major (F3=53..Ab4=68)
# ---------------------------------------------------------------------------
def build_s03_danny_boy(singer: str = "solomon", *, full: bool = True) -> VocalScoreIR:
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

    verses_spec = [
        (
            "Verse1",
            ("Oh Danny boy, the pipes, the pipes are calling",
             [("oh", "Oh", 2), ("danny", "Dan-", 2), ("danny", "-ny", 3), ("boy", "boy", 2),
              ("the", "the", 2), ("pipes", "pipes", 2), ("the", "the", 2), ("pipes", "pipes", 2),
              ("are", "are", 2), ("call", "call-", 2), ("ing", "-ing", 2)]),
            ("From glen to glen, and down the mountain side",
             [("from", "From", 2), ("glen", "glen", 2), ("to", "to", 2), ("glen", "glen", 2),
              ("and", "and", 2), ("down", "down", 2), ("the", "the", 2),
              ("mountain", "moun-", 2), ("mountain", "-tain", 3), ("side", "side", 2)]),
            ("The summer's gone, and all the roses falling",
             [("the", "The", 2), ("summer's", "sum-", 2), ("summer's", "-mer's", 3), ("gone", "gone", 2),
              ("and", "and", 2), ("all", "all", 2), ("the", "the", 2),
              ("roses", "ro-", 2), ("roses", "-ses", 3), ("falling", "fall-", 2), ("falling", "-ing", 3)]),
            ("'Tis you, 'tis you must go, and I must bide",
             [("'tis", "'Tis", 2), ("you", "you", 2), ("'tis", "'tis", 2), ("you", "you", 2),
              ("must", "must", 2), ("go", "go", 2), ("and", "and", 2), ("i", "I", 2), ("must", "must", 2), ("bide", "bide", 2)]),
        ),
        (
            "Verse2",
            ("But come ye back when summer's in the meadow",
             [("but", "But", 2), ("come", "come", 2), ("ye", "ye", 2), ("back", "back", 2),
              ("when", "when", 2), ("summer's", "sum-", 2), ("summer's", "-mer's", 3), ("in", "in", 2),
              ("the", "the", 2), ("mea", "mea-", 2), ("dow", "-dow", 2)]),
            ("Or when the valley's hushed and white with snow",
             [("or", "Or", 2), ("when", "when", 2), ("the", "the", 2), ("valley's", "val-", 2),
              ("valley's", "-ley's", 3), ("hushed", "hushed", 2), ("and", "and", 2),
              ("white", "white", 2), ("with", "with", 2), ("snow", "snow", 2)]),
            ("'Tis I'll be here in sunshine or in shadow",
             [("'tis", "'Tis", 2), ("i'll", "I'll", 2), ("be", "be", 2), ("here", "here", 2),
              ("in", "in", 2), ("sunshine", "sun-", 2), ("sunshine", "-shine", 3),
              ("or", "or", 2), ("in", "in", 2), ("shadow", "sha-", 2), ("shadow", "-dow", 3)]),
            ("Oh Danny boy, oh Danny boy I love you so",
             [("oh", "Oh", 2), ("danny", "Dan-", 2), ("danny", "-ny", 3), ("boy", "boy", 2),
              ("oh", "oh", 2), ("danny", "Dan-", 2), ("danny", "-ny", 3), ("boy", "boy", 2), ("i", "I", 2), ("love", "love", 2), ("you", "you", 2), ("so", "so", 2)]),
        ),
    ]

    active_verses = verses_spec if full else verses_spec[:1]
    chords: list[ChordEventSpec] = []
    phrases: list[PhraseSpec] = []
    cur_bar = 1
    for vi, (sec, l1, l2, l3, l4) in enumerate(active_verses):
        b = cur_bar
        chords.extend([
            _ch(b + 0,  1.0, 4.0, c_i,  "I"),
            _ch(b + 1,  1.0, 3.0, c_i,  "I"),
            _ch(b + 1,  4.0, 1.0, c_iv, "IV"),
            _ch(b + 2,  1.0, 2.0, c_i,  "I"),
            _ch(b + 2,  3.0, 2.0, c_vi, "vi"),
            _ch(b + 3,  1.0, 2.0, c_vi, "vi"),
            _ch(b + 3,  3.0, 2.0, c_i,  "I"),
            _ch(b + 4,  1.0, 2.0, c_iv, "IV"),
            _ch(b + 4,  3.0, 2.0, c_i,  "I"),
            _ch(b + 5,  1.0, 2.0, c_ii, "ii7"),
            _ch(b + 5,  3.0, 2.0, c_v7, "V7", "imperfect"),
            _ch(b + 6,  1.0, 4.0, c_i,  "I"),
            _ch(b + 7,  1.0, 2.0, c_iv, "IV"),
            _ch(b + 7,  3.0, 2.0, c_i,  "I"),
            _ch(b + 8,  1.0, 4.0, c_vi, "vi"),
            _ch(b + 9,  1.0, 4.0, c_i,  "I"),
            _ch(b + 10, 1.0, 2.0, c_iv, "IV"),
            _ch(b + 10, 3.0, 2.0, c_i,  "I"),
            _ch(b + 11, 1.0, 2.0, c_ii, "ii7"),
            _ch(b + 11, 3.0, 2.0, c_v7, "V7"),
            _ch(b + 12, 1.0, 4.0, c_i,  "I", "perfect"),
        ])

        w1 = l1[1]
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p1", sec, singer, "A", anacrusis_beats=3.0, lyrics=l1[0],
            notes=[
                _n(b + 0, 2.0, 1.0, t - 1, w1[0][0],  "unstressed", "passing",    syl_text=w1[0][1],  note_type=w1[0][2]),
                _n(b + 0, 3.0, 1.0, t + 0, w1[1][0],  "primary",    "chord_tone", syl_text=w1[1][1],  note_type=w1[1][2]),
                _n(b + 0, 4.0, 1.0, t + 2, w1[2][0],  "unstressed", "passing",    syl_text=w1[2][1],  note_type=w1[2][2]),
                _n(b + 1, 1.0, 1.5, t + 4, w1[3][0],  "primary",    "chord_tone", syl_text=w1[3][1],  note_type=w1[3][2]),
                _n(b + 1, 2.5, 0.5, t + 2, w1[4][0],  "unstressed", "passing",    syl_text=w1[4][1],  note_type=w1[4][2]),
                _n(b + 1, 3.0, 1.0, t + 4, w1[5][0],  "primary",    "chord_tone", syl_text=w1[5][1],  note_type=w1[5][2]),
                _n(b + 1, 4.0, 1.0, t + 9, w1[6][0],  "unstressed", "chord_tone", syl_text=w1[6][1],  note_type=w1[6][2]),
                _n(b + 2, 1.0, 1.5, t + 7, w1[7][0],  "primary",    "chord_tone", syl_text=w1[7][1],  note_type=w1[7][2]),
                _n(b + 2, 2.5, 0.5, t + 4, w1[8][0],  "unstressed", "passing",    syl_text=w1[8][1],  note_type=w1[8][2]),
                _n(b + 2, 3.0, 2.0, t + 2, w1[9][0],  "primary",    "passing",    syl_text=w1[9][1],  note_type=w1[9][2]),
                _n(b + 3, 1.0, 1.0, t - 3, w1[10][0], "unstressed", "chord_tone", syl_text=w1[10][1], note_type=w1[10][2]),
            ],
        ))
        w2 = l2[1]
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p2", sec, singer, "A_open", anacrusis_beats=2.0, cadence="imperfect", lyrics=l2[0],
            notes=[
                _n(b + 3, 3.0, 0.5, t + 0, w2[0][0], "unstressed", "chord_tone", syl_text=w2[0][1], note_type=w2[0][2]),
                _n(b + 3, 3.5, 0.5, t + 4, w2[1][0], "secondary",  "chord_tone", syl_text=w2[1][1], note_type=w2[1][2]),
                _n(b + 3, 4.0, 1.0, t + 5, w2[2][0], "unstressed", "passing",    syl_text=w2[2][1], note_type=w2[2][2]),
                _n(b + 4, 1.0, 1.5, t + 7, w2[3][0], "primary",    "chord_tone", syl_text=w2[3][1], note_type=w2[3][2]),
                _n(b + 4, 2.5, 0.5, t + 9, w2[4][0], "unstressed", "chord_tone", syl_text=w2[4][1], note_type=w2[4][2]),
                _n(b + 4, 3.0, 1.0, t + 7, w2[5][0], "primary",    "chord_tone", syl_text=w2[5][1], note_type=w2[5][2]),
                _n(b + 4, 4.0, 1.0, t + 4, w2[6][0], "unstressed", "chord_tone", syl_text=w2[6][1], note_type=w2[6][2]),
                _n(b + 5, 1.0, 1.5, t + 0, w2[7][0], "primary",    "chord_tone", syl_text=w2[7][1], note_type=w2[7][2]),
                _n(b + 5, 2.5, 0.5, t + 2, w2[8][0], "unstressed", "chord_tone", syl_text=w2[8][1], note_type=w2[8][2]),
                _n(b + 5, 3.0, 1.5, t + 2, w2[9][0], "primary",    "chord_tone", syl_text=w2[9][1], note_type=w2[9][2]),
            ],
        ))
        w3 = l3[1]
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p3", sec, singer, "B_climax", anacrusis_beats=3.0, lyrics=l3[0],
            notes=[
                _n(b + 6, 2.0, 1.0, t + 7,  w3[0][0],  "unstressed", "chord_tone", syl_text=w3[0][1],  note_type=w3[0][2]),
                _n(b + 6, 3.0, 1.0, t + 9,  w3[1][0],  "primary",    "passing",    syl_text=w3[1][1],  note_type=w3[1][2]),
                _n(b + 6, 4.0, 1.0, t + 11, w3[2][0],  "unstressed", "passing",    syl_text=w3[2][1],  note_type=w3[2][2]),
                _n(b + 7, 1.0, 1.5, t + 12, w3[3][0],  "primary",    "chord_tone", syl_text=w3[3][1],  note_type=w3[3][2]),
                _n(b + 7, 2.5, 0.5, t + 11, w3[4][0],  "unstressed", "passing",    syl_text=w3[4][1],  note_type=w3[4][2]),
                _n(b + 7, 3.0, 1.0, t + 9,  w3[5][0],  "primary",    "passing",    syl_text=w3[5][1],  note_type=w3[5][2]),
                _n(b + 7, 4.0, 1.0, t + 7,  w3[6][0],  "unstressed", "chord_tone", syl_text=w3[6][1],  note_type=w3[6][2]),
                _n(b + 8, 1.0, 1.5, t + 4,  w3[7][0],  "primary",    "chord_tone", syl_text=w3[7][1],  note_type=w3[7][2]),
                _n(b + 8, 2.5, 0.5, t + 2,  w3[8][0],  "unstressed", "passing",    syl_text=w3[8][1],  note_type=w3[8][2]),
                _n(b + 8, 3.0, 1.0, t + 0,  w3[9][0],  "primary",    "chord_tone", syl_text=w3[9][1],  note_type=w3[9][2]),
                _n(b + 8, 4.0, 1.0, t - 3,  w3[10][0], "unstressed", "chord_tone", syl_text=w3[10][1], note_type=w3[10][2]),
            ],
        ))
        w4 = l4[1]
        if len(w4) == 12:
            p4_notes = [
                _n(b + 9,  2.0, 1.0, t + 7,  w4[0][0],  "unstressed", "chord_tone", syl_text=w4[0][1],  note_type=w4[0][2]),
                _n(b + 9,  3.0, 1.0, t + 9,  w4[1][0],  "primary",    "passing",    syl_text=w4[1][1],  note_type=w4[1][2]),
                _n(b + 9,  4.0, 1.0, t + 11, w4[2][0],  "unstressed", "passing",    syl_text=w4[2][1],  note_type=w4[2][2]),
                _n(b + 10, 1.0, 1.5, t + 12, w4[3][0],  "primary",    "chord_tone", syl_text=w4[3][1],  note_type=w4[3][2]),
                _n(b + 10, 2.5, 0.5, t + 9,  w4[4][0],  "unstressed", "chord_tone", syl_text=w4[4][1],  note_type=w4[4][2]),
                _n(b + 10, 3.0, 1.0, t + 7,  w4[5][0],  "primary",    "chord_tone", syl_text=w4[5][1],  note_type=w4[5][2]),
                _n(b + 10, 4.0, 1.0, t + 7,  w4[6][0],  "unstressed", "chord_tone", syl_text=w4[6][1],  note_type=w4[6][2]),
                _n(b + 11, 1.0, 1.5, t + 2,  w4[7][0],  "primary",    "chord_tone", syl_text=w4[7][1],  note_type=w4[7][2]),
                _n(b + 11, 2.5, 0.5, t + 0,  w4[8][0],  "unstressed", "chord_tone", syl_text=w4[8][1],  note_type=w4[8][2]),
                _n(b + 11, 3.0, 1.0, t + 2,  w4[9][0],  "primary",    "chord_tone", syl_text=w4[9][1],  note_type=w4[9][2]),
                _n(b + 11, 4.0, 1.0, t + 2,  w4[10][0], "unstressed", "chord_tone", syl_text=w4[10][1], note_type=w4[10][2]),
                _n(b + 12, 1.0, 3.0, t + 0,  w4[11][0], "primary",    "chord_tone", syl_text=w4[11][1], note_type=w4[11][2]),
            ]
        else:
            p4_notes = [
                _n(b + 9,  2.0, 1.0, t + 7,  w4[0][0], "unstressed", "chord_tone", syl_text=w4[0][1], note_type=w4[0][2]),
                _n(b + 9,  3.0, 1.0, t + 9,  w4[1][0], "primary",    "passing",    syl_text=w4[1][1], note_type=w4[1][2]),
                _n(b + 9,  4.0, 1.0, t + 11, w4[2][0], "unstressed", "passing",    syl_text=w4[2][1], note_type=w4[2][2]),
                _n(b + 10, 1.0, 1.5, t + 12, w4[3][0], "primary",    "chord_tone", syl_text=w4[3][1], note_type=w4[3][2]),
                _n(b + 10, 2.5, 0.5, t + 9,  w4[4][0], "unstressed", "chord_tone", syl_text=w4[4][1], note_type=w4[4][2]),
                _n(b + 10, 3.0, 2.0, t + 7,  w4[5][0], "primary",    "chord_tone", syl_text=w4[5][1], note_type=w4[5][2]),
                _n(b + 11, 1.0, 1.5, t + 2,  w4[6][0], "primary",    "chord_tone", syl_text=w4[6][1], note_type=w4[6][2]),
                _n(b + 11, 2.5, 0.5, t + 0,  w4[7][0], "unstressed", "chord_tone", syl_text=w4[7][1], note_type=w4[7][2]),
                _n(b + 11, 3.0, 1.5, t + 2,  w4[8][0], "primary",    "chord_tone", syl_text=w4[8][1], note_type=w4[8][2]),
                _n(b + 12, 1.0, 3.0, t + 0,  w4[9][0], "primary",    "chord_tone", syl_text=w4[9][1], note_type=w4[9][2]),
            ]
        phrases.append(PhraseSpec(
            f"v{vi + 1}_p4", sec, singer, "A2_cadence", anacrusis_beats=3.0, cadence="perfect", lyrics=l4[0],
            notes=p4_notes,
        ))

        if vi + 1 < len(active_verses):
            chords.extend([_ch(b + 13, 1.0, 2.0, c_iv, "IV"), _ch(b + 13, 3.0, 2.0, c_v7, "V7")])
            cur_bar = b + 14
        else:
            chords.append(_ch(b + 13, 1.0, 4.0, c_i, "I"))
            cur_bar = b + 13

    tag = "Full 2 Verses" if full else "Verse 1"
    return VocalScoreIR(
        title=f"Standard S03: Danny Boy — {tag} ({singer.title()}, {key_name})",
        composer="Traditional Irish (1855) / Frederic Weatherly (1913, d. 1929) · Worldwide PD",
        key=key_name,
        bpm=72.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=cur_bar,
        voice=singer,
        license_note="Worldwide Public Domain (1855 tune / 1913 lyric, author d. 1929) — original MIT VocalScoreIR",
        chords=chords,
        phrases=phrases,
    )


# ---------------------------------------------------------------------------
# S04: Swing Low, Sweet Chariot (Wallace Willis c. 1865 / Fisk Jubilee Singers 1871 — Worldwide PD)
#   4/4 Soulful Major Pentatonic Spiritual, 76 BPM | Full Chorus-V1-Chorus-V2-Chorus (~2:15)
#   Solomon: G Major (D3=50..E4=64) | Celeste: Bb Major (F3=53..G4=67)
# ---------------------------------------------------------------------------
def build_s04_swing_low_sweet_chariot(singer: str = "solomon", *, full: bool = True) -> VocalScoreIR:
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

    chorus_a = (
        "Swing low, sweet chariot",
        [("swing", "Swing", 2), ("low", "low", 2), ("sweet", "sweet", 2),
         ("chariot", "char-", 2), ("chariot", "-i-", 3), ("chariot", "-ot", 3)],
    )
    carry_home = (
        "Coming for to carry me home",
        [("coming", "Com-", 2), ("coming", "-ing", 3), ("for", "for", 2), ("to", "to", 2),
         ("carry", "car-", 2), ("carry", "-ry", 3), ("me", "me", 2), ("home", "home", 2)],
    )
    sections_spec = [
        ("Chorus1", chorus_a, carry_home, chorus_a, carry_home),
        (
            "Verse1",
            ("I looked over Jordan, and what did I see",
             [("i", "I", 2), ("looked", "looked", 2), ("over", "o-", 2),
              ("jordan", "Jor-", 2), ("jordan", "-dan", 3), ("see", "see", 2)]),
            carry_home,
            ("A band of angels coming after me",
             [("a", "A", 2), ("band", "band", 2), ("of", "of", 2),
              ("angels", "an-", 2), ("angels", "-gels", 3), ("me", "me", 2)]),
            carry_home,
        ),
        ("Chorus2", chorus_a, carry_home, chorus_a, carry_home),
        (
            "Verse2",
            ("If you get there before I do",
             [("if", "If", 2), ("you", "you", 2), ("get", "get", 2),
              ("there", "there", 2), ("before", "be-", 2), ("do", "do", 2)]),
            carry_home,
            ("Tell all my friends I'm coming too",
             [("tell", "Tell", 2), ("all", "all", 2), ("my", "my", 2),
              ("friends", "friends", 2), ("coming", "com-", 2), ("too", "too", 2)]),
            carry_home,
        ),
        ("Chorus3", chorus_a, carry_home, chorus_a, carry_home),
    ]

    active_sections = sections_spec if full else sections_spec[:1]
    chords: list[ChordEventSpec] = [_ch(1, 1.0, 4.0, c_i, "I")]
    phrases: list[PhraseSpec] = []
    cur_bar = 1
    for si, (sec, l1, l2, l3, l4) in enumerate(active_sections):
        b = cur_bar
        chords.extend([
            _ch(b + 1, 1.0, 4.0, c_i,  "I"),
            _ch(b + 2, 1.0, 2.0, c_iv, "IV"),
            _ch(b + 2, 3.0, 2.0, c_i,  "I"),
            _ch(b + 3, 1.0, 4.0, c_i,  "I"),
            _ch(b + 4, 1.0, 4.0, c_v7, "V7", "imperfect"),
            _ch(b + 5, 1.0, 2.0, c_iv, "IV"),
            _ch(b + 5, 3.0, 2.0, c_i,  "I"),
            _ch(b + 6, 1.0, 2.0, c_iv, "IV"),
            _ch(b + 6, 3.0, 2.0, c_i,  "I"),
            _ch(b + 7, 1.0, 2.0, c_i,  "I"),
            _ch(b + 7, 3.0, 2.0, c_v7, "V7"),
            _ch(b + 8, 1.0, 4.0, c_i,  "I", "perfect"),
        ])

        w1 = l1[1]
        phrases.append(PhraseSpec(
            f"s{si + 1}_p1", sec, singer, "A", anacrusis_beats=1.0, lyrics=l1[0],
            notes=[
                _n(b + 0, 4.0, 1.0, t + 4, w1[0][0], "unstressed", "chord_tone", syl_text=w1[0][1], note_type=w1[0][2]),
                _n(b + 1, 1.0, 2.0, t + 0, w1[1][0], "primary",    "chord_tone", syl_text=w1[1][1], note_type=w1[1][2]),
                _n(b + 1, 3.0, 1.0, t + 4, w1[2][0], "primary",    "chord_tone", syl_text=w1[2][1], note_type=w1[2][2]),
                _n(b + 1, 4.0, 1.0, t + 0, w1[3][0], "unstressed", "chord_tone", syl_text=w1[3][1], note_type=w1[3][2]),
                _n(b + 2, 1.0, 1.0, t - 3, w1[4][0], "primary",    "chord_tone", syl_text=w1[4][1], note_type=w1[4][2]),
                _n(b + 2, 2.0, 1.0, t - 5, w1[5][0], "secondary",  "chord_tone", syl_text=w1[5][1], note_type=w1[5][2]),
            ],
        ))
        w2 = l2[1]
        phrases.append(PhraseSpec(
            f"s{si + 1}_p2", sec, singer, "A_open", anacrusis_beats=1.0, cadence="imperfect", lyrics=l2[0],
            notes=[
                _n(b + 2, 4.0, 0.5, t - 5, w2[0][0], "unstressed", "chord_tone", syl_text=w2[0][1], note_type=w2[0][2]),
                _n(b + 2, 4.5, 0.5, t + 0, w2[1][0], "unstressed", "chord_tone", syl_text=w2[1][1], note_type=w2[1][2]),
                _n(b + 3, 1.0, 0.5, t + 0, w2[2][0], "primary",    "chord_tone", syl_text=w2[2][1], note_type=w2[2][2]),
                _n(b + 3, 1.5, 0.5, t + 0, w2[3][0], "unstressed", "chord_tone", syl_text=w2[3][1], note_type=w2[3][2]),
                _n(b + 3, 2.0, 0.5, t + 4, w2[4][0], "secondary",  "chord_tone", syl_text=w2[4][1], note_type=w2[4][2]),
                _n(b + 3, 2.5, 0.5, t + 4, w2[5][0], "unstressed", "chord_tone", syl_text=w2[5][1], note_type=w2[5][2]),
                _n(b + 3, 3.0, 1.0, t + 7, w2[6][0], "primary",    "chord_tone", syl_text=w2[6][1], note_type=w2[6][2]),
                _n(b + 4, 1.0, 2.0, t + 7, w2[7][0], "primary",    "chord_tone", syl_text=w2[7][1], note_type=w2[7][2]),
            ],
        ))
        w3 = l3[1]
        phrases.append(PhraseSpec(
            f"s{si + 1}_p3", sec, singer, "B_climax", anacrusis_beats=1.0, lyrics=l3[0],
            notes=[
                _n(b + 4, 4.0, 1.0, t + 7, w3[0][0], "unstressed", "chord_tone", syl_text=w3[0][1], note_type=w3[0][2]),
                _n(b + 5, 1.0, 2.0, t + 9, w3[1][0], "primary",    "chord_tone", syl_text=w3[1][1], note_type=w3[1][2]),
                _n(b + 5, 3.0, 1.0, t + 7, w3[2][0], "primary",    "chord_tone", syl_text=w3[2][1], note_type=w3[2][2]),
                _n(b + 5, 4.0, 1.0, t + 4, w3[3][0], "unstressed", "chord_tone", syl_text=w3[3][1], note_type=w3[3][2]),
                _n(b + 6, 1.0, 1.0, t + 0, w3[4][0], "primary",    "chord_tone", syl_text=w3[4][1], note_type=w3[4][2]),
                _n(b + 6, 2.0, 1.0, t - 5, w3[5][0], "secondary",  "chord_tone", syl_text=w3[5][1], note_type=w3[5][2]),
            ],
        ))
        w4 = l4[1]
        phrases.append(PhraseSpec(
            f"s{si + 1}_p4", sec, singer, "A2_cadence", anacrusis_beats=1.0, cadence="perfect", lyrics=l4[0],
            notes=[
                _n(b + 6, 4.0, 0.5, t - 5, w4[0][0], "unstressed", "chord_tone", syl_text=w4[0][1], note_type=w4[0][2]),
                _n(b + 6, 4.5, 0.5, t + 0, w4[1][0], "unstressed", "chord_tone", syl_text=w4[1][1], note_type=w4[1][2]),
                _n(b + 7, 1.0, 0.5, t + 0, w4[2][0], "primary",    "chord_tone", syl_text=w4[2][1], note_type=w4[2][2]),
                _n(b + 7, 1.5, 0.5, t + 0, w4[3][0], "unstressed", "chord_tone", syl_text=w4[3][1], note_type=w4[3][2]),
                _n(b + 7, 2.0, 0.5, t + 4, w4[4][0], "secondary",  "chord_tone", syl_text=w4[4][1], note_type=w4[4][2]),
                _n(b + 7, 2.5, 0.5, t + 4, w4[5][0], "unstressed", "chord_tone", syl_text=w4[5][1], note_type=w4[5][2]),
                _n(b + 7, 3.0, 1.0, t + 2, w4[6][0], "primary",    "chord_tone", syl_text=w4[6][1], note_type=w4[6][2]),
                _n(b + 8, 1.0, 3.0, t + 0, w4[7][0], "primary",    "chord_tone", syl_text=w4[7][1], note_type=w4[7][2]),
            ],
        ))

        chords.append(_ch(b + 9, 1.0, 4.0, c_i, "I"))
        cur_bar = b + 9

    tag = "Full Chorus & Verses" if full else "Chorus"
    return VocalScoreIR(
        title=f"Standard S04: Swing Low, Sweet Chariot — {tag} ({singer.title()}, {key_name})",
        composer="Wallace Willis (c. 1865) / Fisk Jubilee Singers (1871) · Worldwide PD",
        key=key_name,
        bpm=76.0,
        time_signature="4/4",
        swing_ratio=1.0,
        accompaniment_style="piano_ballad",
        n_bars=cur_bar,
        voice=singer,
        license_note="Worldwide Public Domain (c. 1865/1871) — original MIT VocalScoreIR lead sheet",
        chords=chords,
        phrases=phrases,
    )


STANDARDS_CATALOG: dict[str, StandardMeta] = {
    "S01_amazing_grace": StandardMeta(
        id="S01_amazing_grace",
        title="Amazing Grace (Full 4 Verses)",
        origin="John Newton (1779) / 'New Britain' (1835) — Worldwide PD",
        meter="3/4 Major",
        stress_test="Universal ear check, 4-verse endurance, Major pentatonic pitch truth",
        builder=build_s01_amazing_grace,
    ),
    "S02_house_of_the_rising_sun": StandardMeta(
        id="S02_house_of_the_rising_sun",
        title="The House of the Rising Sun (Full 4 Verses)",
        origin="Traditional American folk ballad (pre-1925 text) — Worldwide PD",
        meter="6/8 Minor",
        stress_test="6/8 compound meter, 4-verse Minor storytelling, New Orleans soul",
        builder=build_s02_house_of_the_rising_sun,
    ),
    "S03_danny_boy": StandardMeta(
        id="S03_danny_boy",
        title="Danny Boy / Londonderry Air (Full 2 Verses)",
        origin="Traditional Irish (1855) / Frederic Weatherly (1913, d. 1929) — Worldwide PD",
        meter="4/4 Major",
        stress_test="Long legato phrases, 2-verse wide 15-st emotional arch & delayed climax",
        builder=build_s03_danny_boy,
    ),
    "S04_swing_low_sweet_chariot": StandardMeta(
        id="S04_swing_low_sweet_chariot",
        title="Swing Low, Sweet Chariot (Full Chorus & Verses)",
        origin="Wallace Willis (c. 1865) / Fisk Jubilee Singers (1871) — Worldwide PD",
        meter="4/4 Major Spiritual",
        stress_test="5-section gospel/soul call-and-response rhythm & endurance",
        builder=build_s04_swing_low_sweet_chariot,
    ),
}
