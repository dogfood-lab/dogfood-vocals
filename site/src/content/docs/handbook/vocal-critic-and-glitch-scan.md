---
title: Vocal-Critic & 5-ms Glitch Forensics
description: How preflight, 3-staff sheet-music diffing, the Empirical Human Vocal Shape Atlas, vocal expression shaping, and 5-gate 5-ms white-box glitch-scan work together.
sidebar:
  order: 3
---

`vocal-critic` v4 (`python -m vocal_critic` / `vocal-critic`) provides five deterministic diagnostic stages spanning symbolic score validation through sub-50 ms waveform forensics.

## 1. Pre-GPU Score Preflight (`vocal-critic preflight`)

Running `vocal-critic preflight --score score.json` audits symbolic `VocalScoreIR` JSON **before** launching GPU inference:

- **`REGISTER_OUT_OF_SWEET_SPOT`** — Flags notes outside the singer's verified MIDI core (`50–65` `solomon`, `53–68` `celeste`).
- **`CHORD_MELODY_CLASH` & `VOICING_SEMITONE_CLASH`** — Rejects sustained minor-2nd/major-7th collisions between the vocal melody and backing piano voicings.
- **`FUNCTION_WORD_MELISMA`** — Catches multi-note ornamental slurs accidentally placed on unstressed grammatical function words (`"was"`, `"the"`, `"did"`, `"hath"`).
- **`APOSTROPHE_CONTRACTION_POISON`** — Flags stripped apostrophes (`"wed"` instead of `"we'd"`, which tricks English G2P engines into pronouncing `/wɛd/` instead of `/wiːd/`).
- **`OVERLONG_WORD_TOKEN_SPAN`** — Warns when a single unsplit lyric token exceeds `2.35 s`, preventing SVS duration-predictor stutter (`re-lee-ee-eev`).

## 2. 3-Staff Sheet-Music Diffing (`vocal-critic sheet-diff`)

Audio spectrograms hide half-semitone pitch drift and rhythmic anticipation/drag from human eyes. `vocal-critic sheet-diff` converts an isolated vocal WAV back into engraved notation aligned directly below the intended score:

1. **Dual Pitch & Note Extraction:** Tracks continuous $F_0(t)$ at `5–10 ms` resolution (`torchfcpe` or pure-NumPy YIN with `--no-fcpe`) and segments performed note events (`Spotify Basic Pitch` ONNX or pure-NumPy $F_0$ segmentation with `--no-basic-pitch`).
2. **3-Staff MusicXML 4.0 + Verovio Engraving:** Emits a synchronized 3-part score (`P1`: Intended Vocal Lead, `P2`: Performed Acoustic Transcription annotated with per-note cent deviations, `P3`: Harmonic Backing) rendered to `.musicxml`, `.svg`, and `.png`.
3. **Zero-Bias-Subtraction Truth:** Reports **uncorrected `A4 = 440 Hz` cent MAE**, pitch-match percentage, bleed/split note counts, and appends empirical note telemetry to `lever_matrix.json` when `--ledger` is supplied.

## 3. Empirical Vocal Shape Atlas (`vocal-critic shape-atlas`)

Even when an SVS model hits `98%` of the right MIDI pitches, it sounds robotic if its continuous intra-note trajectories are flat. `vocal-critic shape-atlas` aligns any vocal stem onto a P-center musical grid and evaluates **10 coupled vocal-physics variables** against a 12-recording Clean-Room Public-Domain & CC Human A Cappella Atlas:

- **Gate A (Macro Phrasing & Biomechanics):** Agogic rubato elasticity, Phrase-3 climax dynamic arch (`+3.5` to `+6.5 dB` over Phrase 1), positive zero-phase `RMS ↔ Spectral Tilt` coupling ($r > +0.35$ — brighter harmonic tilt as subglottal intensity rises), delayed vibrato bloom (`4.8–6.8 Hz` emerging into sustained nuclei), and natural phrase-end release tapers.
- **Gate B (Timbral Cleanliness):** Cepstral Peak Prominence Smoothed (`CPPS`), Harmonics-to-Noise Ratio (`HNR`), and `2.5–5.5 kHz` upper-mid glare ratio.

## 4. 5-Gate `5 ms` White-Box Glitch Forensics (`vocal-critic glitch-scan`)

During blind testing of our multi-engine shootout, macro `Audiobox MixPQ` (`8.064` vs. `7.594`) and ~32 ms/token multimodal audio LLM judges failed to penalize sub-50 ms SVC boundary hiccups that human listeners immediately heard.

`vocal-critic glitch-scan` operates on a **`5 ms` hop** across five white-box acoustic gates:

| Gate | Defect Class | Physical Detection Mechanism |
| :--- | :--- | :--- |
| **Gate 1 (`v_notch_hiccup`)** | Mid-syllable energy dropout / token-boundary hiccup | Scans voiced syllable nuclei for sharp local RMS V-notches (`>= 5.5 dB` dip lasting `12–95 ms` between two voiced shoulders) while requiring **sustained outer wings (`median > -38 dBFS` at `25–45 ms` outside shoulders)** so natural word-initial plosive bursts + `20 ms` Voice Onset Time (`"grace"`, `"brought"`) are never false-flagged. |
| **Gate 2 (`sample_click`)** | Waveform discontinuity / vocoder frame pop | Computes second-difference $|\Delta^2 y[n]|$ and **LPC-12 linear-prediction residual spikes** normalized via a homoscedastic punctured local quantile window so natural consonant transients do not mask single-sample phase clicks. |
| **Gate 3 (`pre_onset_chirp`)** | Pre-note orphan pitch chirp / breath bleed | Detects isolated voiced $F_0$ islands (`15–70 ms`) or `> 6 semitone` pitch spikes immediately preceding a scheduled syllable onset or inside a score rest. |
| **Gate 4 (`voicing_flicker`)** | Rapid UV/V chatter & $F_0$ acceleration glitch | Flags sub-`30 ms` voiced/unvoiced state toggles inside a held vowel nucleus and unphysical instantaneous $|d^2 F_0 / dt^2|$ pitch jumps (`> 180 st/s²`). |
| **Gate 5 (`cpps_over_periodic` / `cpps_periodicity_drop` / `octave_jump_glitch`)** | Wave 19 CPPS periodicity & transient octave jumps | Computes frame-synchronous CPPS (`cpps_median_db`, `cpps_p95_db`) on active voiced holds (`> -34 dBFS`, excluding `±45 ms` around syllable edges) to catch robotic over-periodicity (`> 16.5 dB` for `>= 120 ms`) and periodicity drops (`< 3.5 dB` for `>= 100 ms`), plus `10–50 ms` octave-jump / sub-harmonic halving glitches (`1050–1350c`) returning within `150c` of baseline within `60 ms`. |

### Running `glitch-scan` in CI or Offline CPU Environments

```bash
vocal-critic glitch-scan \
  --vocal dry_vocal.wav \
  --score score.json \
  --no-fcpe \
  --out-json out/glitch_report.json
```

- `verdict: "PASS"` (`0` FAIL-severity events) exits with code `0`.
- `verdict: "FAIL"` (`>= 1` FAIL-severity glitch) exits with code `1` and lists exact timestamps (`start_sec`, `peak_sec`, `end_sec`), gate codes, dB/sigma magnitudes, and nearest score lyric syllables.

## 5. Expression Shaping & Auditing (`vocal_critic.expression`)

For white-box phrasing polish without black-box neural re-synthesis, `vocal_critic.expression` provides pure NumPy/SciPy utilities exported directly from `vocal_critic`:

- **`add_expressive_melodic_ornaments(notes, phrase_index=0, *, scale_pitch_classes=None, skip_diphthongs=True)`** — Inserts at most one canonical GTSinger whole-word slur continuation (`note_type=3`) per phrase on an interior strong content syllable (`duration >= 1.05 s`), strictly excluding weak function words and (when `skip_diphthongs=True`) diphthong hazard words (`DIPHTHONG_HAZARD_WORDS`: `"now"`, `"how"`, `"our"`, `"hour"`), skipping notes already followed by `note_type=3`, and locking slur pitches to `scale_pitch_classes` when provided (zero chromatic out-of-scale tones).
- **`shape_messa_di_voce_phrase(...)`** — Applies sustained-vowel *messa di voce* bell arches (`-1.1 dB` onset → `+1.1 dB` peak at `55%` → `-1.5 dB` taper on holds `>= 0.75 s`), a gentle `1.5:1` `220–3800 Hz` spike safety guard, a 4-phrase emotional macro arch with verse lift, chest resonance (`310 Hz`) / upper-mid anti-glare (`3250 Hz`, `Q=1.3`) peaking EQ, zero-DC bandpass-filtered (`160–1800 Hz`) 2nd-order even-harmonic warmth, and `16 ms` / `280 ms` half-cosine edge tapers.
- **`synthesize_natural_breath_intake(duration_sec=0.28, *, sr=44100, target_rms_db=-33.0, breath_intensity=1.0, seed=0)`** — Generates strictly unvoiced, zero-$F_0$ physiological oral/nasal inhalation noise (`1/f` pink noise shaped through `850 / 2300 / 4600 Hz` formant resonators, a 4th-order `290 Hz` high-pass filter, an asymmetric `62%` envelope, and exact zero edges), guaranteeing zero Gate 3 `orphan_chirp` FAILs.
- **`place_pre_phrase_breaths(audio, score, *, sr=44100, target_rms_db=-33.0, min_gap_sec=0.45, lead_offset_sec=0.055, seed=2026)`** — Places varied `0.22–0.31 s` unvoiced intakes ending `55 ms` before phrase onset in gaps `>= 0.45 s` (`+2.0 dB` lift on climax Phrase 3), never mutating the input array or overlapping sung syllables.
- **`audit_vocal_expressiveness(audio, sr=44100, score=None)` / `ExpressivenessReport`** — Reports `phrase_rms_db`, `phrase_rms_range_db`, `climax_lift_db`, `mean_swell_db`, `glare_to_warmth_db`, `cpps_median_db`, and a structured verdict (`"EXPRESSIVE"`, `"MODERATE"`, or `"FLAT_OR_METALLIC"`).
- **`classify_vocal_break_event(*, duration_ms, f0_jump_semitones, cpps_dip_db, recovery_ms, on_climax_syllable)` (`PAT-026`)** — Deterministic bounded emotional-crack classifier distinguishing `EXPRESSIVE_CRACK` (`60–180 ms`, `<= 12 st`, `4–10 dB` CPPS dip, `<= 200 ms` recovery on climax syllables) and `SUBTLE_CATCH` (`40–140 ms`, `<= 4 st`, `2–4 dB` dip) from unaccented or prolonged `CODEC_GLITCH` artifacts.
- **`audit_cry_warmth(audio, sr, *, f0_hz=None)` (`PAT-027`)** — Measures `low_to_high_tilt_db` (`120–500 Hz` vs `2–5 kHz`), `glare_2p5_3p5_ratio_db` (`2.5–3.5 kHz` vs `200–1200 Hz`), and `h1_minus_h2_db` (`±8%` around `f0` and `2*f0`). For multi-note clips (`f0_hz is None` and `len > 0.8s`), tracks pitch frame-wise via `extract_f0_yin_10ms` across active voiced `60 ms` Hann frames (`30 ms` hop, `RMS > 0.15 * peak`) and applies an F1-crossing warmth guard against false `PRESSED_STRAIN` (`WARM_SOB` / `BALANCED` / `PRESSED_STRAIN`).
- **`audit_mix_vocal_pocket(vocal_audio, backing_audio, sr)` (`PAT-030`)** — Measures `vocal_mid_db` and `backing_mid_db` (`200–3000 Hz`), `mid_pocket_delta_db`, and `backing_sub_55_130_db` -> `PASS` (`3.5–7.0 dB`), `TOO_HOT_MASKING` (`> 7.0 dB`), or `BURIED_VOCAL` (`< 3.5 dB`).

### Running `expression-scan`, `cry-scan` & `pocket-scan` CLIs (Python & Node)

```bash
# Python CLI
vocal-critic expression-scan dry_vocal.wav --score score.json --json
vocal-critic cry-scan dry_vocal.wav [--f0 220] --json
vocal-critic pocket-scan --vocal dry_vocal.wav --backing backing.wav --json

# Node cross-runtime bridge
dogfood-vocals expression-scan dry_vocal.wav --score score.json --json
dogfood-vocals cry-scan dry_vocal.wav --json
dogfood-vocals pocket-scan --vocal dry_vocal.wav --backing backing.wav --json
```

- Omit `--json` for a readable human summary.
- `expression-scan` exits `0` for `EXPRESSIVE` / `MODERATE`, `1` for `FLAT_OR_METALLIC`.
- `cry-scan` exits `0` for `WARM_SOB` / `BALANCED`, `1` for `PRESSED_STRAIN`.
- `pocket-scan` exits `0` for `PASS`, `1` for `TOO_HOT_MASKING` / `BURIED_VOCAL`.

## 6. Vibrato Mastery Auditing (`vocal_critic.vibrato`)

`vocal_critic.vibrato` evaluates sustained vocal holds (`>= 0.70 s`) from a `10 ms` $F_0$ contour (provided directly or extracted via `extract_f0_yin_10ms`) using a 3rd-order zero-phase Butterworth bandpass filter (`4.2–7.2 Hz`) on cents deviation around each hold's median pitch (clamping `> 220c` tracker flips):

- **`audit_vocal_vibrato(audio, sr=44100, score=None)` / `VibratoReport`** — Reports `hold_count`, `median_rate_hz`, `median_extent_cents`, `p90_extent_cents`, `delayed_onset_ratio` (`rms(40–85%) / rms(5–30%)`), `excessive_wobble_count` (extent `> 48c` or rate outside `4.4–7.0 Hz`), `dead_flat_count` (extent `< 8c`), `vibrato_score_0_100`, and a structured verdict:
  - **`CONTROLLED_BLOOM`** — `4.8–6.2 Hz` and `16–38c` extent.
  - **`STRAIGHT_FLAT`** — `< 8c` median extent.
  - **`TOO_WIDE_WOBBLE`** — `> 48c` median extent.
  - **`IRREGULAR`** — Outside the controlled bloom window without triggering flat or wide-wobble thresholds.

### Running `vibrato-scan` CLI (Python & Node)

```bash
# Python CLI
vocal-critic vibrato-scan dry_vocal.wav --score score.json --json

# Node cross-runtime bridge
dogfood-vocals vibrato-scan dry_vocal.wav --score score.json --json
```

- Omit `--json` for a readable human summary (verdict, 0–100 score, holds analyzed, median rate, median/p90 extent, delayed bloom ratio, and wobble/flat counts).
- Exits with code `0` for `CONTROLLED_BLOOM`, and code `1` for `TOO_WIDE_WOBBLE`, `STRAIGHT_FLAT`, or `IRREGULAR`.

## 7. Unified Studio Readiness Scorecard (`vocal-critic scorecard`)

Combines all three deterministic white-box audits into a single `0–100` readiness verdict (`STUDIO_READY`, `NEEDS_POLISH`, or `FAIL`) with Wave 19 remediation action items:

| Pillar | Weight | Inputs | Policy |
| :--- | :--- | :--- | :--- |
| **Glitch Health** | `45%` | Gate 1–5 FAIL events (`hiccup`, `click`, `cpps_over_periodic`, `cpps_periodicity_drop`, `octave_jump_glitch`) | Any FAIL event hard-caps `composite <= 49` and forces `FAIL`. |
| **Vibrato Mastery** | `30%` | `vibrato_score_0_100` (`4.8–6.2 Hz`, `±16–38c`, delayed onset bloom) | `CONTROLLED_BLOOM` required for `STUDIO_READY`. |
| **Expression** | `25%` | `glare_to_warmth_db`, `phrase_dynamic_range_db`, `cpps_median_db` | Rewards warm tilt (`<= -6 dB`), expressive dynamics (`>= 3 dB`), and natural CPPS (`6–15 dB`). |

- **`STUDIO_READY`** — `composite >= 75`, `0` Gate 1–5 FAILs, and `CONTROLLED_BLOOM` vibrato.
- **`NEEDS_POLISH`** — `composite >= 50` with `0` glitch FAILs, but missing `STUDIO_READY` criteria.
- **`FAIL`** — `composite < 50` or `>= 1` Gate 1–5 glitch FAIL event.

```bash
# Python CLI (supports --score, --json, --markdown, --out-json)
vocal-critic scorecard dry_vocal.wav --score score.json --markdown
vocal-critic scorecard dry_vocal.wav --score score.json --json --out-json out/scorecard.json

# Node cross-runtime bridge
dogfood-vocals scorecard dry_vocal.wav --score score.json --json
```

### Verified Open-Source Full-Chain License Stack

All upstream synthesis and vocoder dependencies audited directly from their upstream `LICENSE` manifests (`raw.githubusercontent.com`):

| Component | License | Source Manifest |
| :--- | :--- | :--- |
| **`SemBridge`** | `Apache-2.0` | `ASLP-lab/SemBridge` (`Apache-2.0` code & weights) |
| **`SoulX-Singer`** | `Apache-2.0` | `Soul-AILab/SoulX-Singer` (`LICENSE`: Apache License 2.0) |
| **`BigVGAN v2`** | `MIT` | `NVIDIA/BigVGAN` (`LICENSE`: MIT, © 2024 NVIDIA CORPORATION) |
| **`Vocos`** | `MIT` | `gemelo-ai/vocos` (`LICENSE`: MIT, © 2023 Charactr Inc.) |
