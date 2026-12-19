---
title: Pattern Knowledge Database
description: How catalog/patterns.json, the stdlib SQLite FTS5 store, and the patterns CLI turn empirical vocal audits into reusable songwriting briefs.
sidebar:
  order: 5
---

The **Pattern Knowledge Database** (`vocal_critic.pattern_db`) is a zero-dependency SQLite FTS5 knowledge base and critique ledger built with Python stdlib (`sqlite3`, `json`, `dataclasses`). It captures empirical vocal craft findings across Waves 1–24 so every original song, reference analysis, and blind ear audit informs the next songwriting brief.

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

## 3. Wave 19–26 Proven, Falsified & Candidate Studio Patterns (`PAT-015`–`PAT-046`)

Matched Director, Blind AI Studio (`Gemini 4 Carbon`), and Wave 19–26 vocology audits brought the bundled seed to **46 patterns: 35 `PROVEN`, 7 `FALSIFIED`, 4 `CANDIDATE`**:

- **`PAT-015` — V1->V4 Dynamic Pyramid (`arrangement`)**: Escalate density and dynamics across stanzas with the steeper Wave 20 arc (`0.74` -> `0.94` -> `1.14` -> `1.24`: V1 sparse solo piano, V2 upright bass enters, V3 lifted register/arpeggio, V4 climax chord roll) and aligned stanza end boundaries.
- **`PAT-016` — Woody Upright Double Bass (`accompaniment`)**: Soften Karplus-Strong pluck excitation, add `90 Hz` hollow wood body resonance, boost `+2.2 dB @ 420 Hz` (`Q=1.6`) fingerboard articulation, default `bass_gain_db=4.0`, and roll off output with a `<= 1.8 kHz` 4th-order LPF.
- **`PAT-017` — Coda-Safe Release Taper & 130 ms Micro-Rests (`diction`)**: Upgraded in Wave 20 to `130 ms` glottal `<SP>` micro-rests between sibilant endings and vowel-initial next words (`insert_sibilant_vowel_micro_rests`, clearing a full `80 ms` codec frame), paired with `-54 dB + 260 ms` coda-safe release tapers (`apply_coda_safe_release_taper`) so `-s/-d/-r/-v/-m` endings stay intact.
- **`PAT-018` — Natural `+4.5s` Chord Decay Tail (`mixing`)**: Extend backing and master renders with `tail_sec=4.5`, suppress cadence answer fills after the final solo phrase, sustain the final tonic chord into the tail (`min(tail_sec * 0.75, 3.0)`), and apply a smooth final `1.5s` exponential fade-out (final `0.1s` RMS `< -55 dBFS`).
- **`PAT-019` — Strict `<= 15c` Cadence Pitch Gate (`evaluation`)**: Reject candidate takes above `18.0c` overall phrase MAE or above `15.0c` sustained cadence-hold MAE via `passes_cadence_pitch_gate`.
- **`PAT-020` — Zero-Clash Harmony, Open Voicings & Bar-Aligned Preflight Gate (`harmony`)**: Run pure-stdlib `audit_score_preflight` automatically inside `compile_original_song_score` (emitting `time_signature` and `t0_sec=0.0`, with fixed `add2`/`add9`/`add11`/`add13` chord parsing) to catch minor-2nd chord clashes, close-position voicing rubs, and bar-grid offsets before GPU synthesis.
- **`PAT-021` — Refined Sibilant & Explicit Comma/Semicolon 130 ms Micro-Rests (`diction`, `PROVEN`)**: Limit `insert_sibilant_vowel_micro_rests` (`gap_sec=0.130`) strictly to sibilants (`-s`, `-ce`, `-sh`, `-z`, `-x`) and explicit `,`/`;` before vowel-initial words; keep `-ing` single-note in `sanitize_svs_diction_hazards` and keep ordinary `t`/`d` transitions legato (`"light on"`, `"coat on"`).
- **`PAT-022` — Cross-Phrase Vocal Timbre & RMS Continuity Guard (`mixing`)**: Level-match and screen adjacent phrase takes for spectral tilt and RMS continuity so whisper-soft and full-belt renders are never spliced directly back-to-back.
- **`PAT-023` — Psychoacoustic Upright Bass Fingerboard Definition & Continuous 3/4 Waltz Arpeggios (`accompaniment`)**: Raise Karplus-Strong thumb LPF to `1150 Hz` with an `18 ms` `750–1050 Hz` woody fingerboard snap and `+2.5 dB @ 800 Hz` (`Q=1.5`) EQ while keeping the `1.8 kHz` 4th-order LPF; lift piano LH to `MIDI 48–58` (`C3–Bb3`) when upright bass is active; add V2 beat-3 glue pulses in `3/4`, V3 rolling 8th-note broken arpeggios, and walking bass counter-motion from V2.
- **`PAT-024` — Cadence Hold Restraint & A-A-B-A Contrasting Bridge Form (`composition`)**: Reserve `2.5–3.0` beat holds for emotional peaks and final cadences while keeping routine endings around `1.5–2.0` beats. Automatically audited inside `audit_score_preflight` (`OVERHELD_ROUTINE_ENDING` when `>= 2` non-cadence endings exceed `2.25` beats, `EXCESSIVE_ALL_LINE_HOLDS` when `>= 4` solo phrases have `>= 75%` endings `>= 2.75` beats) and surfaced in `craft_preflight.harmony_preflight`.
- **`PAT-025` — Motif Diatonic Scale-Lock, Full-Octave LH & Guide Rest Filter (`accompaniment`)**: Enforce strict diatonic scale-lock on piano accompaniment and walking bass (PR `#37`, `0/707` off-key notes), filter `<SP>` tokens from guide melodies, and borrow inserted `130 ms` micro-rest duration from the preceding non-rest note inside `compile_original_song_score` (PR `#39`). Backed by pure-Python zero-NumPy `vocal_composer.motif_bridge` (including `audit_accompaniment_diatonic`).
- **`PAT-026` — Bounded Emotional Crack (`M1->M2`) vs Codec Glitch Gate (`vocology`, `CANDIDATE`)**: Implemented by `vocal_critic.classify_vocal_break_event`: permit `<= 2` climax-word breaks (`60–180 ms`, `<= 12 st`, `4–10 dB` transient `CPPS` dip, recovery `<= 200 ms`) as `EXPRESSIVE_CRACK` or gentler `40–140 ms` `SUBTLE_CATCH`; reject unaccented, prolonged (`> 250 ms`), or octave-plus jumps as `CODEC_GLITCH`.
- **`PAT-027` — Cry/Sob Warm Spectral Tilt & Pressed-Strain Avoidance (`vocology`, `CANDIDATE`)**: Target balanced-to-positive `H1−H2` (`-1` to `+6 dB`) and warm `H1*−H5k*` spectral tilt on tender ballad phrases, avoiding pressed `2.5–3.5 kHz` strain (`H1−H2 <= -5 dB`).
- **`PAT-028` — Agogic Ballad Micro-Timing & Intra-Phrase Elastic Rubato (`prosody`, `PROVEN`)**: Promoted in Wave 23 (v2): constant phrase-start lag alone leaves intra-phrase syllables rigidly quantized. Use pure-stdlib `vocal_composer.apply_intra_phrase_elastic_rubato(notes, anchor_stretch=1.18, function_compress=0.86, min_note_sec=0.18, phrase_onset_lag_sec=0.045)` (or `dogfood-vocals originals compile --elastic-rubato` with `min_note_sec=0.22`) for zero-drift elastic syllable timing with exact barline conservation.
- **`PAT-029` — Same-Identity 3-Tier Emotional Prompt Bank (`prompting`, `CANDIDATE`)**: Condition sections with 3 matched prompts from the same voice identity (*Intimate/Breathy* for V1/V4, *Conversational* for V2, *Vulnerable/Cry-Peak* for V3/Bridge peak), enforcing `<= 1.5 dB` loudness and `<= 3.0 dB` LTAS tilt delta across breath boundaries.
- **`PAT-030` — Acoustic Ballad Vocal Pocket & Shared Chamber Glue (`mixing`, `PROVEN`)**: Seat ballad vocals `+4.0..+5.5 dB` above the acoustic piano/bass bed (eliminating detached `+10.8 dB` separation) inside a dark shared early-reflection chamber send (`0.8–1.2 s`, LPF `<= 4.5 kHz`).
- **`PAT-031` — Sustained-Only Multi-Tier Prompt Gate (`prompting`, `PROVEN`)**: Reject fast-patter reference prompts before multi-tier SVS conditioning (`mean_word_dur_sec >= 0.75 s`, `words_per_sec <= 1.35`) via `vocal_critic.audit_prompt_tier_sustained` so sustained ballad vowels inherit relaxed legato timbre.
- **`PAT-032` — Pre-Contour Per-Phrase RMS Leveling (`dynamics`, `PROVEN`)**: Normalize each phrase's active voiced RMS to a uniform anchor (`target_rms_db`) *before* applying section-level `contour_db` adjustments via lazy-exported `vocal_critic.level_phrases_rms_before_contour`, eliminating multi-tier loudness cliffs.
- **`PAT-033` — Sparse Non-Repetitive Ballad Piano & Intimate V4 Pullback (`accompaniment`, `PROVEN`)**: Keep ballad piano accompaniment sparse and evolving without stamping identical 2-bar fills; pull back texture and velocity in V4 via `dogfood-vocals preview --arrangement-arc homecoming_ballad`.
- **`PAT-034` — Audible Warm Breath Floor & Lush Shared Studio Chamber (`mixing`, `FALSIFIED`)**: Falsified 19-for-19 in Wave 24 Director (`crit_eee287e4cc8a`) and Blind Gemini 4 Carbon (`crit_9a12a2178ed8`, `5.4/10`) audits — `-34 dBFS` synthetic 1/f noise breaths stood out as exposed swoosh artifacts (`0:11.5..2:31.2`).
- **`PAT-035` — Zero Audible Synthetic Noise Breaths (`breaths`, `PROVEN`)**: Keep clean dry gaps or use real human corpus inhalations; hard-clamp any fallback synthetic breath to `<= -48 dBFS` (`PAT035_SAFE_SYNTHETIC_CEILING_DB`) and audit gaps via `audit_synthetic_breath_swooshes`.
- **`PAT-036` — Sparse Acoustic Duo Pocket, Dynamic De-Glare & Wooden Chamber (`mixing`, `PROVEN`)**: Validated by Official Director PASS (`crit_f8f3cc29bb77`) on *Porch Light Still On* v4.1 (`apply_wooden_chamber_deglare`).
- **`PAT-037` — Piano Chord-Roll Spread, Cross-Bar Sustain & `0.0%` WER Gate (`accompaniment`, `CANDIDATE`)**: Candidate `15–35 ms` piano chord-roll spread, cross-bar pedal sustain, and strict `0.0%` Whisper WER gate.
- **`PAT-038` — Triplet Swing & Syncopated Bounce Ratio (`1.54x–1.87x`) (`timing`, `PROVEN`)**: Measured across `REF-007`/`REF-008` archival swing/scat studies under `110–3000 Hz` vocal-core bandlimiting (`scat-scan`).
- **`PAT-039` — Generative SVS Bebop/Scat Vocables vs Human Staccato Pocket Metrics (`dynamics`, `FALSIFIED`)**: While `scat-scan` accurately profiles human scat pocket/crest, current score-conditioned flow-matching SVS renders bebop/scat vocables as flat literal sung text (`crit_339be27283f2`, `crit_4ee778db1564`); keep generative scat on hold.
- **`PAT-040` — Microtonal Blue-Note Onset Curl & Expressive Jazz Tail Fall-Off (`melody`, `PROVEN`)**: Phase-continuous downward phrase-tail fall-offs (`apply_jazz_tail_falloff`).
- **`PAT-041` — Groove-Preserving Pocket Catch-Breaths (`0.14–0.21 s`) (`breaths`, `PROVEN`)**: Short rhythmic inter-phrase pocket catch-breaths paired with `PAT-035` dry-gap hygiene.
- **`PAT-042` — Mid-Phrase `<SP>` Catch-Breath Synthetic Swoosh Gate (`breaths`, `PROVEN`)**: Cosine-duck internal `>= 110 ms` FCPE-unvoiced `<SP>` runs by `-32 dB` (keeping `45 ms`/`55 ms` consonant margins) and enforce `C1`-continuous `g(0)=g(1)=1.0` per-syllable envelopes.
- **`PAT-043` — L1-Calibrated Short-Decay Velvet-Noise Club IR vs L2 Plate Boom (`mixing`, `PROVEN`)**: Normalize dense stochastic Velvet-Noise room IRs by L1 absolute sum (`sum(|h|)=1`) at `0.50–0.60 s` RT60 rather than L2 energy.
- **`PAT-044` — Mandatory Arrangement Breathing Space vs Wall-to-Wall Comping (`accompaniment`, `PROVEN`)**: Preserve open acoustic breathing windows (`PAT-015`/`PAT-033`) rather than running continuous 4-to-the-bar comping and gap fills wall-to-wall.
- **`PAT-045` — SFZ Key-Release Sample Gate (`>= 1.35 s`) (`accompaniment`, `PROVEN`)**: Gate SFZ `rel*.wav` key-return samples strictly to long sustained holds (`>= 1.35 s`) so short multi-voice rhythmic chords never emit mechanical key-off clicks.
- **`PAT-046` — Placid Crooner Prompt Monotony Ceiling on High-Emote Blues & Jazz (`prompting`, `PROVEN`)**: Reserve placid sustained crooner reference spans for intimate lyric ballads; high-emote blues/jazz requires contrasted multi-emote conditioning.

## 4. The Empirical Flywheel

Every production cycle closes a three-stage feedback loop:

1. **Original Song** — Export a songwriting brief (`patterns brief`) that pulls `PROVEN` levers forward and explicitly warns against `FALSIFIED` traps (such as Whisper-only WER checks or synthetic self-bootstrap prompting).
2. **Honest Critique** — Run white-box acoustics (`glitch-scan`, `sheet-diff`, `expression-scan`) alongside blind human or multimodal ear audits, then persist linked findings with `patterns record-critique`.
3. **Reference Shape Atlas** — Extract cross-version candidate rules (`patterns extract-shape`), review the Markdown comparison report, import them into `patterns.db` (`patterns import-candidates`), and promote verified winners to `PROVEN` in `catalog/patterns.json` so future originals start from verified craft baselines rather than guesswork.
