---
title: Welcome to dogfood-vocals
description: Open-source vocal craft drills, public-domain song benchmarks, 3-staff sheet-music diffing, 5-ms SVS glitch forensics, and the 5-lens ScoreScope instrument.
sidebar:
  order: 0
---

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` on npm and `dogfood-vocals` on PyPI) is an open-source benchmark and electroacoustic forensics laboratory for singing voice synthesis (SVS) and vocal conversion (SVC).

## Why Separate Vocal Craft from Songwriting?

When an AI-generated vocal performance sounds unnatural, out of tune, or harsh, evaluating it inside a dense original arrangement makes root-cause attribution nearly impossible. Is the flaw caused by:

1. **Symbolic score defects** — placing a two-note melisma on a weak auxiliary verb (`"was"`), writing outside the singer's functional *passaggio*, or holding a single word token longer than the SVS duration predictor's stability ceiling (`> 2.35 s`)?
2. **Reference-prompt pitch attractors** — a speech-conditioned diffusion decoder pulling sustained sung notes `-30` to `-55 cents` flat toward the spoken fundamental frequency of its reference prompt?
3. **Sub-50 ms flow-matching ODE & boundary glitches** — mid-vowel energy V-notches, `bfloat16` Euler step discontinuities, LPC-12 waveform clicks, or post-cadence phantom re-swells that macro perceptual metrics (`Audiobox MixPQ`) and ~32 ms/token audio LLMs completely average over?
4. **Dead-flat metronomic phrasing** — missing the agogic rubato, Phrase-3 subglottal climax swell, delayed vibrato bloom, and zero-phase `RMS ↔ Spectral Tilt` coupling of real human singers?

`dogfood-vocals` isolates each layer with deterministic, inspectable tools before a vocal model ever touches a production mix.

## Four Integrated Surfaces

| Surface | Package / Path | Role |
| :--- | :--- | :--- |
| **Bel Canto Mechanics Drills (`M01–M07`)** | `dogfood_vocals.drills` / `catalog/catalog.json` | Single-lever isolation drills for vowel purity, stepwise tuning, semitone leap cliffs, rhythmic duration floors, G2P diction, and register sweet spots. |
| **Worldwide Public-Domain Standards (`S01–S04`)** | `dogfood_vocals.standards` / `catalog/catalog.json` | Full-length multi-verse lead sheets (*Amazing Grace*, *The House of the Rising Sun*, *Danny Boy*, *Swing Low, Sweet Chariot*) in verified baritone and alto keys. |
| **Closed-Loop `vocal-critic` v4** | `vocal_critic` CLI & Python API | Pre-GPU `preflight` (incl. `PAT-024`), 3-staff `sheet-diff`, `shape-atlas`, 5-gate `glitch-scan`, `cry-scan` (`PAT-027`), `pocket-scan` (`PAT-030`), and `scorecard --backing`. |
| **Pattern DB & Original Compiler** | `vocal_critic.pattern_db` / `dogfood_vocals.originals` | Zero-NumPy SQLite FTS5 knowledge base (`PAT-001`–`PAT-030`), reference studies (`REF-001`–`REF-006`), and `originals compile` with Motif diatonic scale-lock. |
| **`ScoreScope` 5-Lens Scientific Instrument** | [`/dogfood-vocals/scorescope/`](/dogfood-vocals/scorescope/) (`scorescope/`) | Browser-native React 19 + WebAudio diagnostic microscope with `< 1e-6 px` rubato time-to-staff bijection. |

## Where to Go Next

- **[Getting Started](/dogfood-vocals/handbook/getting-started/)** — Install the Node CLI/SDK and Python DSP suite, render your first `$0` piano guide and MusicXML score, and run a closed-loop vocal audit.
- **[Drills & Public-Domain Standards](/dogfood-vocals/handbook/drills-and-standards/)** — Explore every drill (`M01–M07`), standard (`S01–S04`), and verified singer sweet-spot anchor (`solomon` and `celeste`).
- **[Vocal-Critic & 5-ms Glitch Forensics](/dogfood-vocals/handbook/vocal-critic-and-glitch-scan/)** — Understand preflight rules, 3-staff sheet-music diffing, `cry-scan` (`PAT-027`), `pocket-scan` (`PAT-030`), Empirical Shape Atlas gates, and the five `5 ms` glitch detectors.
- **[Pattern Database & Reference Studies](/dogfood-vocals/handbook/pattern-database/)** — Query the 30 bundled empirical patterns (`PAT-001`–`PAT-030`), critique ledger, reference studies, and `originals compile` workflow.
- **[ScoreScope 5-Lens Instrument](/dogfood-vocals/handbook/scorescope/)** — Learn how the rubato bijection and five electroacoustic lenses expose vocal physics visually.
- **[Research Monographs & Laws I–VIII](/dogfood-vocals/handbook/monographs/)** — Read the empirical findings and eight falsifiable production laws for flow-matching SVS.
- **[CLI & SDK Reference](/dogfood-vocals/handbook/reference/)** — Complete flags, exit codes, structured error shapes, and TypeScript/Python exports.
- **[Security & Threat Model](/dogfood-vocals/handbook/security/)** — Offline zero-telemetry guarantees, path boundaries, and Sigstore provenance verification.
