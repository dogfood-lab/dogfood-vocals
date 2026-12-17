# Changelog

All notable changes to `dogfood-vocals` (`@dogfood-lab/dogfood-vocals` / `dogfood-vocals`) are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
