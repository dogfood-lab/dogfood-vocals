<p align="center">
  <a href="README.md">English</a> | <a href="README.ja.md">日本語</a> | <a href="README.zh.md">中文</a> | <a href="README.es.md">Español</a> | <a href="README.fr.md">Français</a> | <a href="README.hi.md">हिन्दी</a> | <a href="README.it.md">Italiano</a> | <a href="README.pt-BR.md">Português (BR)</a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/mcp-tool-shop-org/brand/main/logos/dogfood-vocals/readme.png" alt="dogfood-vocals — Sing true. Measure first." width="400" />
</p>

<p align="center">
  <a href="https://github.com/dogfood-lab/dogfood-vocals/actions/workflows/ci.yml"><img src="https://github.com/dogfood-lab/dogfood-vocals/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://pypi.org/project/dogfood-vocals/"><img src="https://img.shields.io/pypi/v/dogfood-vocals" alt="PyPI" /></a>
  <a href="https://github.com/dogfood-lab/dogfood-vocals/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT" /></a>
  <a href="https://dogfood-lab.github.io/dogfood-vocals/"><img src="https://img.shields.io/badge/Landing_Page-live-blue" alt="Landing Page" /></a>
  <a href="https://dogfood-lab.github.io/dogfood-vocals/handbook/"><img src="https://img.shields.io/badge/Handbook-Starlight-emerald" alt="Handbook" /></a>
  <a href="https://dogfood-lab.github.io/dogfood-vocals/scorescope/"><img src="https://img.shields.io/badge/ScoreScope-5--Lens_Instrument-violet" alt="ScoreScope" /></a>
</p>

Genre-agnostic, 100% open-source **Vocal Craft, Mechanics Drill & Standard Song Benchmark Lab**.

`dogfood-vocals` separates **singing voice synthesis (SVS) evaluation** from genre-specific songwriting so every vocal model (`SemBridge`, `SoulX-Singer`, `DiffSinger`, `ACE-Step`, `Qwen3-TTS`, `VoxCPM2`, or any custom engine) can be calibrated and audited objectively before entering production mixes.

---

## Core Surfaces

### 1. Bel Canto Vocal Mechanics & Lyric Drills (`M01–M07`)

Seven single-lever calibration drills inspired by classical vocal pedagogy (Vaccai 1832, Concone 1848) that isolate pitch stability, interval cliffs, vowel purity, rhythmic agility, and diction without harmonic confounders:

| Code | ID | Isolated Lever |
| :--- | :--- | :--- |
| `M01` | `M01_vowel_sustain` | Pure Italian 5-vowel sustain (`Ah / Eh / Ee / Oh / Oo`), spectral flatness, onset scoop, and vibrato bloom |
| `M02` | `M02_five_note_scales` | Stepwise scale intonation and Major (`+400c`) vs. Minor (`+300c`) modal tuning lock |
| `M03` | `M03_interval_leap_ladder` | Controlled leap staircase (`2nd → Octave`) mapping exact semitone leap cliffs into `lever_matrix.json` |
| `M04` | `M04_duration_agility` | Short-note swallowing floor (`< 0.38 s`) vs. multi-second hold warble ceiling |
| `M05` | `M05_diction_clarity` | Consonant-vowel G2P articulation, plosive VOT timing, and phoneme error rate without hard pitch leaps |
| `M06` | `M06_register_sweep` | Low chest → *passaggio* → head-mix sweep locating each singer's empirical MIDI sweet spot |
| `M07` | `M07_vaccai_cantabile` | 8-bar cantabile vocalise integrating anacrusis, passing tones, single climax, and Perfect Cadence |

### 2. Worldwide Public-Domain Vocal Standards (`S01–S04`)

Four universally recognized pre-1900 / life+70-expired melodies and lyrics authored fresh in symbolic `VocalScoreIR` (MIT-licensed, zero third-party MIDI rips), transposed directly into verified singer sweet spots (`solomon` baritone `D3–F4` MIDI `50–65`; `celeste` warm alto `F3–Ab4` MIDI `53–68`):

| Code | ID | Meter | Endurance & Expressivity Stress Test |
| :--- | :--- | :--- | :--- |
| `S01` | `S01_amazing_grace` | `3/4` Major | Full 4-verse hymn endurance, Major pentatonic pitch truth, paired 8-bar breath pacing |
| `S02` | `S02_house_of_the_rising_sun` | `6/8` Minor | Compound-meter swing pocket and 4-verse minor narrative dynamics |
| `S03` | `S03_danny_boy` | `4/4` Major | Long legato phrasing across a wide 15-semitone emotional arch and delayed climax |
| `S04` | `S04_swing_low_sweet_chariot` | `4/4` Spiritual | 5-section gospel/soul call-and-response syncopation and refrain endurance |

### 3. Closed-Loop `vocal-critic` v4 & Sub-50 ms Glitch Forensics

- **`vocal-critic preflight`** — Pre-GPU symbolic singability, prosodic stress, register sweet-spot, and chord-melody clash verification.
- **`vocal-critic sheet-diff`** — Transcribes dry vocal audio (`Basic Pitch` ONNX + `torchfcpe` / YIN) and engraves 3-staff `Intended vs. Performed` MusicXML 4.0 + Verovio SVG/PNG diagnostic sheets.
- **`vocal-critic shape-atlas`** — Extracts 10-variable P-center Vocal Shape Profiles (`Gate A` & `Gate B`) benchmarked against a 12-recording Clean-Room Empirical Human A Cappella Atlas.
- **`vocal-critic glitch-scan`** — Five `5 ms`-hop white-box acoustic gates (outer-wing plosive-VOT-aware mid-vowel V-notch detector, homoscedastic punctured-quantile LPC-12 click detector, pre-onset orphan-chirp detector, sub-30 ms voicing-flicker gate, and Gate 5 CPPS periodicity & octave-jump glitch forensics) that catch sub-50 ms flow-matching SVS/SVC defects missed by macro `Audiobox MixPQ` and ~32 ms/token multimodal audio LLMs.
- **`vocal-critic expression-scan`** — Audits phrase dynamic range, *messa di voce* swell, glare-to-warmth balance, and CPPS periodicity on a dry vocal WAV (also available as `dogfood-vocals expression-scan`).
- **`vocal-critic vibrato-scan`** — Audits vibrato rate, extent, delayed bloom ratio, and wobble/flat defects on sustained vocal holds `>= 0.70 s` (also available as `dogfood-vocals vibrato-scan`).
- **`vocal-critic cry-scan` / `pocket-scan` / `scat-scan`** — Frame-wise cry/sob spectral warmth auditor (`PAT-027`), vocal-to-accompaniment midrange pocket & low-end weight check (`PAT-030`), and `110–3000 Hz` archival-bandlimited swing/a cappella groove & inflection profiler (`PAT-038`–`PAT-041`).
- **`vocal-critic scorecard`** — Unified 3-engine **Studio Readiness Scorecard** combining Gate 1–5 Glitch Health (`45%`, hard-capping `<= 49` / `FAIL` on any glitch), Vibrato Mastery (`30%`), and Expression (`25%`) plus `PAT-027` cry warmth, `PAT-030` `--backing` mix pocket, `PAT-035` breath-swoosh guard, and `PAT-038` `--scat-groove` into `STUDIO_READY`, `NEEDS_POLISH`, or `FAIL` (supports `--score`, `--backing`, `--scat-groove`, `--json`, `--markdown`, `--out-json`; also available as `dogfood-vocals scorecard`).
- **`vocal-critic audit`** — Unified 5-pillar vocal craft report with optional local `Apache-2.0` Ear/Eye cross-checks.

### 4. `ScoreScope` (`scorescope/`) — 5-Lens Client-Side Scientific Instrument

Live browser instrument (<https://dogfood-lab.github.io/dogfood-vocals/scorescope/>) built on an exact `< 1e-6 px` rubato time-to-staff bijection (`5 ms` MPM pitch + `2048-pt` Hann FFT) across five synchronized lenses:
1. **Cent-Deviation Ribbon & Just Intonation Ticks**
2. **Sub-Syllabic Vowel / Coda / Glitch Anatomy**
3. **Harmonic Consonance Radar**
4. **Multi-Stem Overlay**
5. **Vibrato Bloom & `RMS ↔ Spectral Tilt` Phase Portraits**

### 5. Pattern Knowledge Database, Reference Studies & Original Song Compiler

- **`catalog/patterns.json` & `vocal_critic.pattern_db`** — Zero-dependency SQLite FTS5 store shipping **46 empirical vocal patterns** (`PAT-001`–`PAT-046`: `35 PROVEN`, `7 FALSIFIED`, `4 CANDIDATE`) plus a critique ledger for exporting genre-scoped songwriting briefs.
- **`dogfood-vocals studies list|show|analyze`** — Pure-Node catalog access to 8 commercial-safe public-domain reference studies (`REF-001`–`REF-008`) plus end-to-end multi-WAV contour extraction into candidate patterns.
- **`dogfood-vocals originals compile`** — Declarative zero-NumPy original song score compiler (`dogfood_vocals.originals`) with tessitura matching, G2P sanitization, `130 ms` codec-frame micro-rests, and embedded pure-stdlib `harmony_preflight` gating (`PAT-020`).

---

## Installation & Quick Start

### Node.js CLI & ESM SDK (`Node >= 22`)

```bash
# Inspect drills, public-domain standards, singer sweet spots, and the 8 White-Box SVS Laws
npx @dogfood-lab/dogfood-vocals list
npx @dogfood-lab/dogfood-vocals laws
npx @dogfood-lab/dogfood-vocals show S01 --json

# Query empirical patterns, reference studies, and compile original song specs
npx @dogfood-lab/dogfood-vocals patterns list --json
npx @dogfood-lab/dogfood-vocals patterns brief --genre ballad
npx @dogfood-lab/dogfood-vocals studies list
npx @dogfood-lab/dogfood-vocals studies analyze --study-id REF-003 --manifest manifest.json --out-dir out/ref003
npx @dogfood-lab/dogfood-vocals originals compile spec.json --out-score out/score.json
```

```js
import {
  listDrills,
  listStandards,
  getSinger,
  listLaws,
  listPatterns,
  listReferenceStudies,
} from "@dogfood-lab/dogfood-vocals";

console.log(getSinger("celeste")); // { id: 'celeste', voice_type: 'warm_alto', range_label: 'F3-Ab4', ... }
console.log(listDrills().length, listStandards().length, listLaws().length); // 7, 4, 8
console.log(listPatterns({ status: "PROVEN" }).length, listReferenceStudies().length); // 35, 8
```

### Python DSP, Sheet-Diff & Glitch-Scan Suite (`Python >= 3.11`)

```bash
pip install "dogfood-vocals[audio,sheet]"

# Optional ML extras:
# - [ml]: CUDA torchfcpe F0 extraction (falls back to pure-NumPy YIN when omitted)
# - [critic]: local Qwen2.5-Omni Ear & LAION-CLAP artifact guard (includes [ml])
pip install "dogfood-vocals[audio,sheet,ml]"
pip install "dogfood-vocals[audio,sheet,critic]"

# List all 11 drills and public-domain standards
dogfood-vocals list

# Preflight + engrave MusicXML/SVG + render $0 acoustic piano/guide preview WAV
dogfood-vocals preview S01_amazing_grace --singer solomon --out-dir out/s01

# Audit a dry vocal stem with 3-staff Intended-vs-Performed sheet-music diff
vocal-critic sheet-diff --vocal dry.wav --score out/s01/S01_amazing_grace_solomon/score.json --out-dir out/audit

# Run 5-gate 5-ms white-box acoustic glitch & hiccup forensics (exit 0 PASS, exit 1 FAIL)
vocal-critic glitch-scan --vocal dry.wav --score out/s01/S01_amazing_grace_solomon/score.json

# Audit vocal expressiveness (phrase dynamic range, swell, glare-to-warmth, CPPS)
vocal-critic expression-scan dry.wav --score out/s01/S01_amazing_grace_solomon/score.json

# Audit vibrato mastery (rate, extent, delayed bloom, wobble/flat verdict)
vocal-critic vibrato-scan dry.wav --score out/s01/S01_amazing_grace_solomon/score.json

# Unified 3-engine Studio Readiness Scorecard (glitch + vibrato + expression)
vocal-critic scorecard dry.wav --score out/s01/S01_amazing_grace_solomon/score.json --markdown
dogfood-vocals scorecard dry.wav --score out/s01/S01_amazing_grace_solomon/score.json --json
```

---

## Research Monographs & Laws I–VIII

- **[Monograph II — From Stochastic Glitches to Human Biomechanics: White-Box Forensics, Spherical-Manifold ODE Hygiene, and Diagnostic Instrumentation for Open-Source Singing Voice Synthesis](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** *(December 17, 2026)* — Five-engine open-source shootout, 12-recording Clean-Room Empirical Vocal Shape Atlas, `float32` midpoint `RK2` + Tikhonov `CFG-Zero*` + norm-preserving spherical pitch injection + zero-phase `sosfiltfilt` dynamic tilt + `1.20x` decay-valley truncation, and 8 falsifiable SVS production laws (`14 → 0` glitch FAILs, `98.2%` pitch match, `10.3c` MAE, `0.0%` WER, `8.5/10` Naturalness · `9.5/10` Intonation blind).
- **[Monograph I — Sub-Semitone Reference-Prompt Pitch Attractors in Speech-Conditioned Diffusion Singing Voice Synthesis](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** *(December 16, 2026)* — Empirical 700-note benchmark across `M01–M03` and `S01–S04` establishing 3-staff sheet-music diffing and zero-phase-vocoder polyphase Kaiser-sinc attractor calibration (`55.6% → 85.9%` sheet pitch match, `-48.4c → -2.1c` median tuning error).

---

## Security & Threat Model

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` and `dogfood-vocals`) and `ScoreScope` execute **100% locally and offline** with **no telemetry by default** (`0` analytics, `0` background network egress):

- **Data touched:** Reads packaged JSON catalog metadata (`catalog/catalog.json`), user-specified input audio/score files (`--vocal`, `--backing`, `--mix`, `--score`), and writes rendered scores, MusicXML/SVG/PNG sheets, WAV previews, and JSON reports exclusively into explicit `--out-dir` or `--out-json` paths. `ScoreScope` decodes audio and MusicXML strictly inside client-side browser memory.
- **Data NOT touched:** Never reads credentials, tokens, SSH keys, browser cookies, or filesystem paths outside the package root and explicit CLI flags.
- **Permissions & subprocess safety:** Requires only local file read/write permissions for user-passed paths. Node-to-Python CLI delegation uses `child_process.spawnSync` with `shell: false` argument arrays to prevent shell injection. See [SECURITY.md](SECURITY.md) for vulnerability reporting and Sigstore provenance verification.

---

## Testing & Verification

```bash
# Node CLI & catalog parity tests
npm run verify

# ScoreScope 5-lens TypeScript engine tests & production Vite build
cd scorescope && npm run verify

# Python 41-test suite covering M01-M07, S01-S04, 3-staff MusicXML, and 5-gate glitch forensics
pytest -v
```

---

## License

MIT — see [LICENSE](LICENSE). All included benchmark songs use verified worldwide public-domain melodies and pre-copyright texts authored fresh in MIT-licensed `VocalScoreIR`.

---

<p align="center">
  Built by <a href="https://mcp-tool-shop.github.io/">MCP Tool Shop</a>
</p>
