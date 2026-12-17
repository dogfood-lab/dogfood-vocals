---
title: Drills & Public-Domain Standards
description: Detailed breakdown of Bel Canto vocal mechanics drills M01-M07, worldwide public-domain song benchmarks S01-S04, and verified singer sweet spots.
sidebar:
  order: 2
---

Every benchmark in `dogfood-vocals` is authored from scratch in symbolic `VocalScoreIR` under the MIT license. No third-party MIDI rips or uncertain lyric arrangements are bundled.

## Verified Singer Sweet-Spot Anchors

Speech-conditioned and flow-matching SVS decoders degrade sharply when driven outside a voice's natural resonance core: dropping too low causes speech-timbre models to fall out of tonal phonation into unpitched chest fry, while leaping abruptly across the *passaggio* triggers metallic chest-belt lock.

`dogfood-vocals` transposes every drill and song standard automatically into verified sweet spots:

| Singer ID | Voice Type | Functional Sweet Spot | MIDI Range | Major Center | Minor Center |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `solomon` | Baritone | `D3 – F4` | `50 – 65` | `G Major` (`G3=55`) | `D Minor` (`D3=50`) |
| `celeste` | Warm Alto / Mezzo | `F3 – Ab4` | `53 – 68` | `Bb Major` (`Bb3=58`) | `F Minor` (`F3=53`) |

---

## Bel Canto Mechanics & Lyric Drills (`M01–M07`)

Inspired by Nicola Vaccai's *Metodo pratico di canto italiano* (1832) and Giuseppe Concone's *50 Leçons de chant, Op. 9* (1848), each drill changes **one** musical variable while holding accompaniment and register constant:

### `M01_vowel_sustain` — Pure Vowel Sustain & Vibrato Bloom
Five 3-beat sustained whole-bar tones separated by full 4-beat breath rests across the five pure Italian cardinal vowels (`Ah`, `Eh`, `Ee`, `Oh`, `Oo`) over an open non-clustered tonic triad. Measures steady-state spectral flatness (metallic buzz detection), onset scoop depth, diphthong stability, and delayed vibrato bloom (`> 250 ms` after vowel onset).

### `M02_five_note_scales` — 5-Note Major & Minor Stepwise Scales
Ascending and descending `Do–Re–Mi–Fa–Sol–Fa–Mi–Re–Do` phrases in both parallel Major and Minor keys. Tests `1–2 semitone` stepwise pitch tracking and verifies whether the synthesis engine cleanly differentiates the Major 3rd (`+400 cents`) from the Minor 3rd (`+300 cents`) without neutral-third drift.

### `M03_interval_leap_ladder` — Controlled Interval Leap Ladder (`2nd → Octave`)
Pairs of sustained notes stepping systematically from a Major 2nd (`2 st`) up to a Perfect Octave (`12 st`) and back down. Feeding `M03` renders into `vocal-critic sheet-diff --ledger lever_matrix.json` maps the exact semitone leap cliff where a model begins under-shooting targets or fracturing phoneme alignment.

### `M04_duration_agility` — Duration & Rhythmic Agility Staircase
Steps note durations systematically from whole notes (`4.0 beats`) through halves (`2.0`), quarters (`1.0`), and eighths (`0.5`) at fixed pitch and stepwise neighbors. Measures two failure boundaries simultaneously:
- **Short-note swallowing floor** (`< 0.38 s`), where SVS duration predictors drop consonants or fail to reach target $F_0$.
- **Long-hold warble ceiling** (`> 2.5 s`), where flow-matching ODE trajectories drift, flat-line, or re-articulate (`IY-IY-IY`).

### `M05_diction_clarity` — Consonant-Vowel Diction & Lyric Clarity
Stepwise narrow-range English lyric lines packed with plosive onsets (`/p/`, `/t/`, `/k/`, `/b/`, `/d/`, `/g/`), fricatives (`/s/`, `/f/`, `/v/`), liquids (`/l/`, `/r/`), and nasal codas. Isolates G2P phoneme accuracy, vowel-onset synchronization (P-center pre-roll), and Whisper Phoneme/Word Error Rate without confounding wide interval leaps.

### `M06_register_sweep` — Register Sweet-Spot Sweep
Gradual ascending and descending triad arpeggios traversing the singer's low chest anchor, *primo passaggio*, and upper mix (`MIDI 50–65` for `solomon`; `MIDI 53–68` for `celeste`). Pinpoints the exact pitch where speech-prompt leakage or upper-register glare appears.

### `M07_vaccai_cantabile` — Vaccai-Style Cantabile Vocalise
An 8-bar pedagogical etude combining anacrusis pickup, stepwise passing tones, a single bar-6 melodic climax, and a tapered Perfect Authentic Cadence (`V7 → I`). Serves as the graduation gate between isolated mechanics drills and full multi-verse songs.

---

## Worldwide Public-Domain Vocal Standards (`S01–S04`)

All four song benchmarks default to **full multi-verse performances (`2:00 – 2:50`)** so section-to-section endurance, stanzaic dynamic build, and breath pacing are measured realistically:

### `S01_amazing_grace` — *Amazing Grace* (Full 4 Verses)
- **Provenance:** John Newton (1779 text) / *New Britain* (*Virginia Harmony*, 1831 / *Southern Harmony*, 1835) — Worldwide Public Domain.
- **Arrangement:** `3/4` Major pentatonic at `82 BPM` (`A Major` `E3–E4` for `solomon`; `Db Major` `Ab3–Ab4` for `celeste`).
- **SVS Hygiene Built In:** Pure `8.6.8.6` Common Meter with **zero function-word melismas** (eliminating unnatural bounces on `"was"`, `"did"`, `"hath"`), preserved contractions (`"'Twas"`, `"'Tis"`, `"we'd"`), paired 8-bar half-verse breath phrasing, and syllable-anchored cross-bar tokens preventing `> 2.35 s` alignment collapse.

### `S02_house_of_the_rising_sun` — *The House of the Rising Sun* (Full 4 Verses)
- **Provenance:** Traditional American folk ballad (pre-1925 public-domain text and melody).
- **Arrangement:** `6/8` Minor arpeggiated ballad testing compound-meter swing feel, minor-key third/sixth intonation, and narrative stanza contrast.

### `S03_danny_boy` — *Danny Boy / Londonderry Air* (Full 2 Verses)
- **Provenance:** Traditional Irish melody (1855) / Frederic Weatherly lyrics (1913; author died 1929, life+70 expired worldwide).
- **Arrangement:** `4/4` Major cantabile ballad spanning a wide `15-semitone` arch with long sustained legato phrases and an intense Verse-2 high climax (`"Oh Danny boy, oh Danny boy"`).

### `S04_swing_low_sweet_chariot` — *Swing Low, Sweet Chariot* (Full Chorus & Verses)
- **Provenance:** Wallace Willis (c. 1865) / Jubilee Songs (1871) — Worldwide Public Domain.
- **Arrangement:** `4/4` Major spiritual at `76 BPM` across 5 refrain-and-verse sections testing call-and-response syncopation, warm pentatonic soul phrasing, and cadential release.
