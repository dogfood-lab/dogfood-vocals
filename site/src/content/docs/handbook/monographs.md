---
title: Research Monographs & Laws I–VIII
description: Summary of Monographs I and II and the Eight Falsifiable Laws for open-source flow-matching Singing Voice Synthesis.
sidebar:
  order: 5
---

`dogfood-vocals` bundles two peer-reproducible engineering monographs in `papers/` capturing empirical benchmarks across `700+` notes, `5` open-source vocal architectures, and `12` clean-room human a cappella recordings.

## Monograph I — Sub-Semitone Reference-Prompt Pitch Attractors (2026-12-16)

**File:** `papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md`

When diffusion or flow-matching SVS models condition timbre on a **spoken** reference prompt (such as `Qwen3-TTS-VoiceDesign` or `VoxCPM2` zero-shot character voices), the acoustic decoder exhibits a systematic sub-semitone attractor toward the reference prompt's spoken fundamental frequency (`-48.4 cents` median tuning bias across `S01–S04`).

- **Diagnostic breakthrough:** 3-staff `Intended vs. Performed` sheet-music diffing exposed consistent half-semitone quantization errors that raw spectrogram plots obscured.
- **Calibration fix:** Applying a pre-characterized zero-phase-vocoder polyphase Kaiser-sinc pitch calibration raised sheet-music pitch match from **`55.6% → 85.9%`** (reaching **`91.9%`** on *Danny Boy*) and reduced median tuning bias from **`-48.4c → -2.1c`** with zero phase-vocoder metallicism.

---

## Monograph II — White-Box Flow-Matching SVS Forensics & Human Biomechanics (2026-12-17)

**File:** `papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md`

Even after solving macro tuning, multi-engine shootouts (*Amazing Grace*, 4 complete verses) revealed stochastic mid-vowel hiccups, sample clicks, post-cadence phantom choral re-swells, and flat intra-note dynamics. White-box inspection of the PyTorch ODE solver, latent conditioning norms, and post-DSP filter chains isolated every root cause and produced a **`0`-glitch single-stage `SemBridge 44.1 kHz White-Box v4.1` (`Apache-2.0`) master** (`95.5/100` `glitch-scan`, `14 → 0` FAILs, `98.2%` pitch match, `10.3c` MAE, `0.0%` WER, `8.5/10` Naturalness · `9.5/10` Intonation blind).

### The Eight Falsifiable Laws (`Laws I–VIII`)

You can query these programmatically at any time via `npx @dogfood-lab/dogfood-vocals laws --json` or `listLaws()`:

1. **`LAW-I` — Sub-Semitone Attractor Calibration:** Measure and compensate speech-prompt $F_0$ attractors via `M01–M03` + `sheet-diff` before grading phrasing or timbre.
2. **`LAW-II` — `float32` Midpoint `RK2` + Tikhonov `CFG-Zero*` Integration:** Never integrate flow-matching vocal ODEs in `bfloat16` first-order Euler; cast velocity accumulation to `float32` midpoint `RK2` with Tikhonov-regularized `CFG-Zero*` projection to eliminate quantization steps.
3. **`LAW-III` — Norm-Preserving Spherical Pitch-Manifold Injection:** Normalize latent norm $\|\mathbf{z}\|$ on the hypersphere after adding $F_0$ conditioning vectors so high climax pitches (`F4–Ab4`) do not push decoder activations into mid-vowel V-notch dropouts.
4. **`LAW-IV` — Post-Cadence `1.20x` Patch Cap & Decay-Valley Truncation:** Cap autoregressive patch counts to `1.20×` expected score span and truncate at the first post-cadence RMS decay valley (`< -42 dBFS`) to eradicate late phantom choral re-swells (`"come"`, `"sun"`).
5. **`LAW-V` — Zero-Phase `sosfiltfilt` Envelope-Coupled Spectral Tilt:** When coupling dynamic RMS envelopes to parallel low/high spectral-tilt shelves, replace causal `sosfilt` with forward-backward zero-phase `sosfiltfilt` so crossover phase rotation never carves artificial comb notches.
6. **`LAW-VI` — Phrase-3-Only `-43.5 dB` Unvoiced Breath Gating:** Insert subtle breath intakes (`<= -43.5 dBFS`, `0.0%` voiced periodicity, soft `tanh` ceiling) strictly before major Phrase-3 climaxes—never hard-clipped (`np.clip`) breath loops before every line.
7. **`LAW-VII` — Empirical P-Center Agogic & Stanza-Indexed Subglottal Arc:** Drive phrase-level subglottal pressure $P_s(E_{v,p})$, delayed vibrato bloom, and consonant P-center pre-roll from empirical human vocal shape curves rather than rectangular MIDI gate steps.
8. **`LAW-VIII` — `5-ms` White-Box Glitch Gate Before Macro Perceptual Scoring:** Always run `vocal-critic glitch-scan` (`5 ms` hop) prior to `Audiobox MixPQ` or multimodal LLM ear scoring, which average over sub-`50 ms` clicks and V-notch dropouts.

---

## Wave 19 — White-Box v4.3 Blind 3-Arm Prompt Shootout & Laws IX–X (2026-12-18)

A blind AI Studio (`gemini-4-carbon`) evaluation compared three single-stage `SemBridge 44.1 kHz White-Box v4.3` arms across identical *Amazing Grace* scoring to isolate real human reference prompts from synthetic self-bootstrapping:

| Arm | Prompt Source | Nat | Int | Expr | Dict | Key Acoustic & Glitch Receipts |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Arm A (Elena)** | Real human `VocalSet female2` vibrato prompt | **5.6** | **6.6** | **6.1** | 5.3 | `0.0%` WER, `MixPQ=7.829`, `CPPS=12.75 dB`, `phrase_rms_range_db=3.90 dB`, `climax_lift_db=+2.40 dB` |
| **Arm B (Clara)** | Synthetic `v4.1` self-bootstrap prompt | 3.8 | 6.5 | 3.5 | **5.5** | Demonstrates `-1.8` Nat / `-2.6` Expr collapse vs. Arm A |
| **Arm C (Marcus)** | Real human `VocalSet male6` baritone prompt | 4.8 | 6.0 | 5.4 | 4.6 | `0` Glitch FAILs, `86.5/100`, `CPPS=13.11 dB`, `14.4c` MAE, `1.56%` WER (`+1.0` Nat / `+1.9` Expr vs. Arm B) |

### Additional Falsifiable Laws (`Laws IX–X`)

9. **`LAW-IX` — Never Self-Bootstrap SVS on Synthetic Output (Generation-2 Vocoder Collapse):** Conditioning a flow-matching vocal decoder on its own previously synthesized output (`Arm B`) collapses perceived Naturalness (`5.6 → 3.8`, `-1.8`) and Expression (`6.1 → 3.5`, `-2.6`) while leaving pitch intonation superficially intact (`6.5`).
10. **`LAW-X` — Real Human Prompt Dominance & Diction Inheritance:** Real human singing prompts unlock large blind Naturalness and Expression gains over synthetic prompts (`Arm A: +1.8 Nat / +2.6 Expr`; `Arm C: +1.0 Nat / +1.9 Expr`), while prompt diction and consonant sharpness transfer directly into the generated vocal.

### White-Box v4.4 Path

- **Zero-IMD default:** `shape_messa_di_voce_phrase(..., second_harmonic_mix=0.0)` disables quadratic `y * y` waveshaping by default so multi-formant singing avoids intermodulation distortion (IMD) sum/difference buzz in the upper mids (opt-in `second_harmonic_mix > 0.0` remains available).
- **Unvoiced physiological breaths:** `synthesize_natural_breath_intake` and `place_pre_phrase_breaths` inject zero-$F_0$ inhalation noise in available pre-phrase silence gaps without overlapping sung syllables or tripping `orphan_chirp` FAILs.
- **Commercial-safe dry English solo vocal prompts (`CC BY 3.0` / `CC BY 4.0`):** Verified soul, blues, and folk candidates for `v4.4` benchmarking include Michelle Noel (*"Queen of Karma"*), Control K (*"Vonnegut's Blues"*), and SirWillPerkins (*"A memory"*).

### Wave 19 Laws XI–XII & Studio Master Duo

11. **`LAW-XI` — Warm Varied Physiological Breaths:** Insert strictly unvoiced, zero-$F_0$ physiological inhalation intakes (`synthesize_natural_breath_intake` / `place_pre_phrase_breaths`) with warm low-mid spectral shaping and subtle per-phrase acoustic variation inside available pre-phrase silence gaps—never identical looped breath hiss or voiced artifacts that trip Gate 3 `orphan_chirp` FAILs.
12. **`LAW-XII` — "Less Is More" Progressive Vibrato Arc, Reference Tessitura Matching & Zero-Mud Studio Master Duo:** Build vibrato expressiveness progressively across stanzas (restrained straight-tone entry blooming into controlled climax vibrato rather than continuous heavy wobble), match the real human reference prompt's native tessitura to the target melody key, and carve low-mid vocal/bass masking for a zero-mud Studio Master Duo balance.
