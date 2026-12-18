# Changelog

All notable changes to `dogfood-vocals` (`@dogfood-lab/dogfood-vocals` / `dogfood-vocals`) are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Multi-Frame Baritone YIN Octave-Continuity Guard (`vocal_critic.glitch_forensics`):** Extended `_despike_yin_octave_flips` with a ~250 ms (`25`-frame) local voiced-median pass (active strictly during `use_fcpe=False` YIN extraction) that unwraps short `<= 6`-frame `~0.5x`/`~2.0x` octave flips (`1200 ± 180 cents`) when no simultaneous `>= 3.0 dB` RMS or CPPS drop occurs, preserving real non-octave jumps and transient-coupled glitches.
- **Wave 19 Laws XI & XII Handbook Codification (`site/src/content/docs/handbook/monographs.md`):** Added **Law XI (Warm Varied Physiological Breaths)** and **Law XII ("Less Is More" Progressive Vibrato Arc, Reference Tessitura Matching & Zero-Mud Studio Master Duo)** without mutating `catalog/catalog.json`.
- **Wave 19 Gate 5 `CPPS` Periodicity & `octave_jump_glitch` Forensics (`vocal_critic.glitch_forensics`):** Added cepstral peak prominence smoothed (CPPS) periodicity metrics (`cpps_median_db`, `cpps_p95_db`, `cpps_over_periodic`, `cpps_periodicity_drop`) and `octave_jump_glitch` detection to the white-box `5 ms` acoustic glitch gate.
- **`vocal_critic.expression` Module:** Added *messa di voce* dynamic shaping, duration-preserving GTSinger whole-word slur ornaments with scale-lock and diphthong safety, and `audit_vocal_expressiveness`.
- **Unvoiced Physiological Breath Synthesis & Pre-Phrase Placement (`vocal_critic.expression`):** Added `synthesize_natural_breath_intake` and `place_pre_phrase_breaths` for strictly unvoiced, zero-F0 Gate 3-safe inhalation intakes placed ahead of phrase onsets without mutating input audio or overlapping sung syllables.
- **`expression-scan` CLI Command (Python & Node):** Added `vocal-critic expression-scan` and `dogfood-vocals expression-scan` for auditing phrase dynamic range, swell, glare-to-warmth balance, and CPPS on dry vocal stems.
- **`ScoreScope` Clarity & Expressiveness Readout:** Wired `glareToWarmthDb`, `phraseDynamicRangeDb`, and Gate 5 glitch & CPPS metrics into `PhasePortraitsPanel`.
- **`ScoreScope` Vibrato Mastery Readout (`scorescope/`):** Added `vibratoMedianRateHz`, `vibratoMedianExtentCents`, `vibratoDelayedOnsetRatio`, and `vibratoVerdict` (`CONTROLLED_BLOOM`, `TOO_WIDE_WOBBLE`, `STRAIGHT_FLAT`, `IRREGULAR`) computed across sustained holds `>= 0.70 s`, displayed as a color-coded **Vibrato Mastery** card in `PhasePortraitsPanel`.
- **`ScoreScope` Unified Studio Readiness Scorecard (`scorescope/`):** Added `studioScorecard` (`glitchHealth0To100`, `vibratoScore0To100`, `expressionScore0To100`, `compositeScore0To100`, `overallVerdict`, `actionItems`) using the transparent `45% / 30% / 25%` weighting formula with hard-cap `<= 49` / `FAIL` on any Gate 1–5 glitch FAIL, rendered at the top of `PhasePortraitsPanel` with Unit Test #11.
- **`scorecard` CLI Documentation Sync:** Documented the unified 3-engine `vocal-critic scorecard <wav> [--score ...] [--json | --markdown] [--out-json ...]` and `dogfood-vocals scorecard <wav> ...` commands across `README.md`, `handbook/vocal-critic-and-glitch-scan.md`, `handbook/scorescope.md`, and `site-config.ts`.
- **`vibrato-scan` Documentation Sync:** Documented `vocal_critic.vibrato` and the `vibrato-scan` CLI (Python & Node) across the handbook (`vocal-critic-and-glitch-scan.md`, `scorescope.md`), `README.md`, and `site-config.ts`.
- **Verified Open-Source License Manifest:** Added a full-chain `Apache-2.0`/`MIT` open-source license manifest table to the handbook docs.

### Fixed
- **`S02`/`S03` Score Lyric Parity & `S02` Contour:** Fixed `S02`/`S03` score lyric-parity discrepancies with a regression guard and refined the `S02` 6/8 legato and descending `p2` contour.
- **`S04_swing_low_sweet_chariot` Legato Gaps & `S01`–`S04` Regression Guard:** Fixed the 10 intra-phrase legato gaps by extending `"me"` → `"home"` from `1.0` to `2.0` beats across `s1_p2–s5_p2` and `s1_p4–s5_p4`, paired with an all-standards `S01`–`S04` regression guard.

## [0.2.0] - 2026-12-17

### Added
- **Dual npm + PyPI Package Surface (`@dogfood-lab/dogfood-vocals` & `dogfood-vocals`):** Added Node `>=22.0.0` CLI (`bin/dogfood-vocals.mjs`) and typed ESM SDK (`src/index.mjs`, `src/index.d.ts`) backed by parity-verified `catalog/catalog.json` (`list`, `drills`, `standards`, `singers`, `laws`, `papers`, `scorescope`, `show`, plus zero-shell Python DSP bridges for `preview`, `preflight`, `glitch-scan`, `sheet-diff`, and `audit`).
- **Structured Error Envelope & Shipcheck Gates (`A–E`):** Added `VocalsCliError` (`code`, `message`, `hint`, `retryable`, `cause?`, exit codes `0`/`1`/`2`), `SECURITY.md` with GitHub Private Vulnerability Reporting, `SHIP_GATE.md`, `SCORECARD.md`, `.github/dependabot.yml`, `@dogfood-lab/atlas@1.29.0` module map, and dual OIDC Trusted Publishing (`.github/workflows/release.yml` for npm + PyPI with Sigstore SLSA provenance and atomic GitHub Immutable Releases).
- **Landing Page, 7-Page Starlight Handbook & Hosted `ScoreScope`:** Added `@mcptoolshop/site-theme@2.3.0` Astro landing page, 7-page Pagefind-searchable Starlight handbook (`https://dogfood-lab.github.io/dogfood-vocals/handbook/`), live browser-mounted 5-lens `ScoreScope` instrument (`https://dogfood-lab.github.io/dogfood-vocals/scorescope/`), and 7-language localized `README.{ja,zh,es,fr,hi,it,pt-BR}.md` documentation.

### Changed
- **Offline Zero-Bloat `ScoreScope` Dependencies (`scorescope/package.json`):** Pruned unused template server packages so `ScoreScope` ships as a pure client-side React 19 + TypeScript + WebAudio scientific instrument with `npm test` and `npm run verify` scripts wired directly into CI.

## [0.1.0] - 2026-12-17

### Added
- **Bel Canto Vocal Mechanics Drills (`M01–M07`) & Worldwide Public-Domain Standards (`S01–S04`):** Authored fresh symbolic `VocalScoreIR` lead sheets for seven single-lever vocal drills and four full-length public-domain song benchmarks (*Amazing Grace*, *The House of the Rising Sun*, *Danny Boy*, *Swing Low, Sweet Chariot*) transposed into verified baritone (`solomon`, `D3–F4`) and warm alto (`celeste`, `F3–Ab4`) sweet spots, with standalone `$0` acoustic piano/guide WAV rendering (`dogfood-vocals preview`).
- **Closed-Loop `vocal-critic` v4 (`preflight`, `audit`, `sheet-diff`, `shape-atlas`, `glitch-scan`):** Implemented pre-GPU melodic/prosodic preflight, 5-pillar acoustic & visual-flow scoring, 3-staff `Intended vs. Performed` MusicXML 4.0 + Verovio SVG/PNG sheet-music diffing, 12-recording Clean-Room Empirical Vocal Shape Atlas (`Gate A` & `Gate B`), and 4-gate `5 ms` white-box glitch forensics (outer-wing plosive-VOT-aware mid-vowel V-notch detector, homoscedastic punctured-quantile LPC-12 click detector, pre-onset orphan-chirp detector, and voicing-flicker gate).
- **`ScoreScope` 5-Lens Scientific Instrument & Monographs I–II (`scorescope/`, `papers/`):** Built `< 1e-6 px` rubato time-to-staff bijection across Cent-Deviation Ribbon, Sub-Syllabic Vowel/Coda/Glitch Anatomy, Harmonic Consonance Radar, Multi-Stem Overlay, and Phase Portraits, accompanied by Monographs I & II (#1).
