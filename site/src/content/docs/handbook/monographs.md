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
