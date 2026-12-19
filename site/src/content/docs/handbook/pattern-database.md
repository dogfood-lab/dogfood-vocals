---
title: Pattern Knowledge Database
description: How catalog/patterns.json, the stdlib SQLite FTS5 store, and the patterns CLI turn empirical vocal audits into reusable songwriting briefs.
sidebar:
  order: 5
---

The **Pattern Knowledge Database** (`vocal_critic.pattern_db`) is a zero-dependency SQLite FTS5 knowledge base and critique ledger built with Python stdlib (`sqlite3`, `json`, `dataclasses`). It captures empirical vocal craft findings across Waves 1–21 so every original song, reference analysis, and blind ear audit informs the next songwriting brief.

## 1. Seed Catalog (`catalog/patterns.json`)

The bundled seed catalog lives at `catalog/patterns.json` under schema `"vocal-patterns/v1"`. Each pattern record captures a concrete, falsifiable rule:

| Field | Type | Description |
| :--- | :--- | :--- |
| `pattern_id` | `string` | Stable identifier (e.g., `PAT-001`). |
| `title` | `string` | Concise pattern name. |
| `domain` | `string` | Craft domain (`melody`, `diction`, `evaluation`, `prompting`, `mixing`, etc.). |
| `status` | `enum` | `PROVEN`, `FALSIFIED`, or `CANDIDATE`. |
| `wave` | `string` | Research wave provenance (e.g., `Waves 1-18`, `Wave 19`, `Wave 21`). |
| `summary` | `string` | One-sentence empirical finding. |
| `evidence` | `string` | Controlled A/B or audit evidence backing the status. |
| `actionable_rule` | `string` | Direct rule applied during composition, synthesis, or QA. |
| `tags` | `string[]` | Searchable keywords indexed by SQLite FTS5. |
| `applies_to_original_songs` | `boolean` | Whether the pattern is included in original-song briefs. |

## 2. SQLite FTS5 Store & `patterns` CLI

`PatternDatabase` initializes two core tables (`patterns` and `critiques`) plus an FTS5 virtual table over titles, domains, summaries, rules, and tags. User queries are safely tokenized into prefix `AND` matches.

Use the `vocal-critic patterns` subcommands to query the knowledge base and log critiques:

```bash
# List all empirical patterns (filter optionally by domain or status)
vocal-critic patterns list
vocal-critic patterns list --domain prompting --status PROVEN --json

# Full-text FTS5 search across titles, summaries, rules, and tags
vocal-critic patterns search "baritone octave"
vocal-critic patterns search "whisper wer" --json

# Export a genre-scoped Markdown songwriting brief from PROVEN and FALSIFIED rules
vocal-critic patterns brief --genre ballad --out briefs/ballad-brief.md

# Record a timestamped critique linked to one or more pattern IDs
vocal-critic patterns record-critique \
  --song-id orig_001 \
  --song-kind original \
  --reviewer director \
  --patterns PAT-001,PAT-005 \
  --scores-json '{"naturalness": 4.5, "diction": 5.0}' \
  --summary "Tight ballad onsets with clean scale-locked ornament on phrase 3."

# Promote or update a pattern's lifecycle status (zero-NumPy)
dogfood-vocals patterns promote PAT-021 --status PROVEN --db data/patterns.db \
  --evidence-note "Confirmed on Original Song #1 blind ear audit." --json

# List recorded critiques newest-first with optional filters (zero-NumPy)
dogfood-vocals patterns critiques --db data/patterns.db --song-id orig_001 --reviewer director --json

# Inspect aggregate database counts by status and reviewer (zero-NumPy)
dogfood-vocals patterns stats --db data/patterns.db --json

# Extract cross-version vocal shape candidates from 2+ recording contour JSONs
dogfood-vocals patterns extract-shape \
  --in-json contours/amazing-grace.json \
  --out-json candidates/amazing-grace-candidates.json \
  --report-md reports/amazing-grace-shape-comparison.md \
  --json

# Import extracted candidates into patterns.db (preserves existing PROVEN patterns unless --promote-proven)
dogfood-vocals patterns import-candidates \
  --db data/patterns.db \
  --in-json candidates/amazing-grace-candidates.json \
  --json

# Run the entire multi-WAV reference study flywheel in one command
dogfood-vocals studies analyze \
  --study-id REF-003 \
  --manifest manifests/wayfaring-stranger.json \
  --out-dir reports/ref-003 \
  --db data/patterns.db \
  --json
```

Valid critique metadata values are:
- **`song_kind`**: `original`, `reference`, `standard`
- **`reviewer`**: `director`, `ai_studio`, `gemini_agent`, `white_box`

## 3. Wave 19–21 Proven Studio Patterns (`PAT-015`–`PAT-025`)

Matched Director and Blind AI Studio (`Gemini 4 Carbon`) audits of `v45_sirwill_full4v_master`, `v46`, and Original Song #1 (*Porch Light Still On*) promoted eleven additional `PROVEN` rules (bringing the bundled seed to **25 patterns: 20 `PROVEN`, 5 `FALSIFIED`**):

- **`PAT-015` — V1->V4 Dynamic Pyramid (`arrangement`)**: Escalate density and dynamics across stanzas with the steeper Wave 20 arc (`0.74` -> `0.94` -> `1.14` -> `1.24`: V1 sparse solo piano, V2 upright bass enters, V3 lifted register/arpeggio, V4 climax chord roll) and aligned stanza end boundaries.
- **`PAT-016` — Woody Upright Double Bass (`accompaniment`)**: Soften Karplus-Strong pluck excitation, add `90 Hz` hollow wood body resonance, boost `+2.2 dB @ 420 Hz` (`Q=1.6`) fingerboard articulation, default `bass_gain_db=4.0`, and roll off output with a `<= 1.8 kHz` 4th-order LPF.
- **`PAT-017` — Coda-Safe Release Taper & 130 ms Micro-Rests (`diction`)**: Upgraded in Wave 20 to `130 ms` glottal `<SP>` micro-rests between sibilant endings and vowel-initial next words (`insert_sibilant_vowel_micro_rests`, clearing a full `80 ms` codec frame), paired with `-54 dB + 260 ms` coda-safe release tapers (`apply_coda_safe_release_taper`) so `-s/-d/-r/-v/-m` endings stay intact.
- **`PAT-018` — Natural `+4.5s` Chord Decay Tail (`mixing`)**: Extend backing and master renders with `tail_sec=4.5`, suppress cadence answer fills after the final solo phrase, sustain the final tonic chord into the tail (`min(tail_sec * 0.75, 3.0)`), and apply a smooth final `1.5s` exponential fade-out (final `0.1s` RMS `< -55 dBFS`).
- **`PAT-019` — Strict `<= 15c` Cadence Pitch Gate (`evaluation`)**: Reject candidate takes above `18.0c` overall phrase MAE or above `15.0c` sustained cadence-hold MAE via `passes_cadence_pitch_gate`.
- **`PAT-020` — Zero-Clash Harmony, Open Voicings & Bar-Aligned Preflight Gate (`harmony`)**: Run pure-stdlib `audit_score_preflight` automatically inside `compile_original_song_score` (emitting `time_signature` and `t0_sec=0.0`, with fixed `add2`/`add9`/`add11`/`add13` chord parsing) to catch minor-2nd chord clashes, close-position voicing rubs, and bar-grid offsets before GPU synthesis.
- **`PAT-021` — `-ing` Two-Syllable Slur Split & Plosive/Comma-to-Vowel 130 ms Micro-Rests (`diction`)**: Split duplicated slurred `-ing` words into stem + `ing` (both `note_type=2`, with a silent-e map) to eliminate 3-syllable stutters, and extend `insert_sibilant_vowel_micro_rests` (`gap_sec=0.130`) to trigger after alveolar stops (`t`/`d`) and commas/semicolons before vowel-initial words.
- **`PAT-022` — Cross-Phrase Vocal Timbre & RMS Continuity Guard (`mixing`)**: Level-match and screen adjacent phrase takes for spectral tilt and RMS continuity so whisper-soft and full-belt renders are never spliced directly back-to-back.
- **`PAT-023` — Psychoacoustic Upright Bass Fingerboard Definition & Continuous 3/4 Waltz Arpeggios (`accompaniment`)**: Raise Karplus-Strong thumb LPF to `1150 Hz` with an `18 ms` `750–1050 Hz` woody fingerboard snap and `+2.5 dB @ 800 Hz` (`Q=1.5`) EQ while keeping the `1.8 kHz` 4th-order LPF; lift piano LH to `MIDI 48–58` (`C3–Bb3`) when upright bass is active; add V2 beat-3 glue pulses in `3/4`, V3 rolling 8th-note broken arpeggios, and walking bass counter-motion from V2.
- **`PAT-024` — Cadence Hold Restraint & A-A-B-A Contrasting Bridge Form (`composition`)**: Reserve `2.5–3.0` beat holds for emotional peaks and final cadences while keeping routine endings around `1.5–2.0` beats. Automatically audited inside `audit_score_preflight` (`OVERHELD_ROUTINE_ENDING` when `>= 2` non-cadence endings exceed `2.25` beats, `EXCESSIVE_ALL_LINE_HOLDS` when `>= 4` solo phrases have `>= 75%` endings `>= 2.75` beats) and surfaced in `craft_preflight.harmony_preflight`.
- **`PAT-025` — Motif Diatonic Scale-Lock, Full-Octave LH & Guide Rest Filter (`accompaniment`)**: Enforce strict diatonic scale-lock on piano accompaniment and walking bass (PR `#37`, `0/707` off-key notes), filter `<SP>` tokens from guide melodies, and borrow inserted `130 ms` micro-rest duration from the preceding non-rest note inside `compile_original_song_score` (PR `#39`). Backed by pure-Python zero-NumPy `vocal_composer.motif_bridge` (including `audit_accompaniment_diatonic`).

## 4. The Empirical Flywheel

Every production cycle closes a three-stage feedback loop:

1. **Original Song** — Export a songwriting brief (`patterns brief`) that pulls `PROVEN` levers forward and explicitly warns against `FALSIFIED` traps (such as Whisper-only WER checks or synthetic self-bootstrap prompting).
2. **Honest Critique** — Run white-box acoustics (`glitch-scan`, `sheet-diff`, `expression-scan`) alongside blind human or multimodal ear audits, then persist linked findings with `patterns record-critique`.
3. **Reference Shape Atlas** — Extract cross-version candidate rules (`patterns extract-shape`), review the Markdown comparison report, import them into `patterns.db` (`patterns import-candidates`), and promote verified winners to `PROVEN` in `catalog/patterns.json` so future originals start from verified craft baselines rather than guesswork.
