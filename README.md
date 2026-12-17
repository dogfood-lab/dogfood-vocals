<p align="center">
  <img src="https://raw.githubusercontent.com/dogfood-lab/dogfood-vocals/main/assets/logo.png" alt="dogfood-vocals — Sing true. Measure first." width="380" />
</p>

<p align="center">
  <a href="https://github.com/dogfood-lab/dogfood-vocals/actions/workflows/ci.yml"><img src="https://github.com/dogfood-lab/dogfood-vocals/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT" />
  <img src="https://img.shields.io/badge/songs-Worldwide%20Public%20Domain-blue.svg" alt="Worldwide Public Domain" />
</p>

# dogfood-vocals

Genre-agnostic, 100% open-source **Vocal Craft, Mechanics Drill & Standard Song Benchmark Lab**.

Separates **vocal synthesis evaluation** from genre-specific songwriting so every singing model (`SemBridge`, `SoulX-Singer`, `Qwen3-TTS`, `VoxCPM2`, or any future open-source SVS engine) can be measured objectively against:

1. **Standardized Vocal Mechanics & Lyric Drills (`M01–M07`)** — isolated single-lever calibration inspired by Bel Canto pedagogy (Vaccai 1832, Concone 1848) and vocal performance syllabi:
   - `M01`: Pure Vowel Sustain & Vibrato Bloom (`Ah / Eh / Ee / Oh / Oo`)
   - `M02`: 5-Note Major & Minor Stepwise Scales (`Do–Re–Mi–Fa–Sol–Fa–Mi–Re–Do`)
   - `M03`: Controlled Interval Leap Ladder (`2nd → Octave`) — maps any model's exact interval cliff
   - `M04`: Duration & Agility Staircase (`Whole → Half → Quarter → Eighth`)
   - `M05`: Consonant-Vowel Diction & Lyric Clarity Drill
   - `M06`: Register Sweet-Spot Sweep (low → *passaggio* → high)
   - `M07`: Vaccai-Style Cantabile Vocalise (8-bar phrasing, passing notes, single climax, cadence)

2. **Famous Worldwide Public-Domain Vocal Standards (`S01–S04`)** — universally known pre-1900 / life+70-expired melodies and lyrics authored fresh in `VocalScoreIR` (MIT-clean, zero unknown-license MIDI rips), transposed directly into verified singer sweet spots (`solomon` baritone `D3–F4` MIDI `50–65`, `celeste` warm alto `F3–Ab4` MIDI `53–68`):
   - `S01`: *Amazing Grace* (John Newton 1779 / "New Britain" 1835 — `3/4` Major pentatonic)
   - `S02`: *The House of the Rising Sun* (traditional pre-1925 folk lyrics & melody — `6/8` Minor)
   - `S03`: *Danny Boy (Londonderry Air)* (trad. Irish / Frederic Weatherly 1913, d. 1929 — `4/4` Major ballad)
   - `S04`: *Swing Low, Sweet Chariot* (Wallace Willis c. 1865 / Fisk Jubilee Singers 1871 — `4/4` Soul spiritual)

3. **Closed-Loop `vocal-critic` v4 + 3-Staff Sheet-Music Diff + 4-Gate White-Box Glitch Forensics**:
   - Pre-GPU melodic, prosodic & textbook composition preflight (`vocal-critic preflight`)
   - Zero-bias-subtraction pitch truth, anti-EKG flow tells, and 5-pillar scoring (`vocal-critic audit`)
   - 3-staff MusicXML 4.0 + Verovio SVG/PNG + Spotify Basic Pitch ONNX + `torchfcpe` + `lever_matrix.json` (`vocal-critic sheet-diff`)
   - 12-recording Clean-Room Empirical Human Vocal Shape Atlas (`Gate A`: agogic rubato, Phrase-3 dynamic swell, zero-phase `RMS ↔ Spectral Tilt` coupling, delayed vibrato bloom, and subtle non-looping breath physics)
   - **4-Gate White-Box Glitch & Hiccup Forensics (`vocal-critic glitch-scan`)**: outer-wing plosive-VOT-aware mid-vowel V-notch detector, homoscedastic punctured-quantile LPC-12 / $|\Delta^2 y|$ click detector, pre-onset voiced orphan-chirp detector, and voicing-flicker / $F_0$-acceleration gate

4. **`ScoreScope` (`scorescope/`) — 5-Lens Client-Side Electroacoustic & Sheet-Music Scientific Instrument**:
   - Exact `< 1e-6 px` rubato time-to-staff bijection (`5 ms` MPM pitch + `2048-pt` Hann FFT) across 5 toggleable lenses: Cent-Deviation Ribbon & Just Intonation ticks, Sub-Syllabic Vowel/Coda/Glitch Anatomy, Harmonic Consonance Radar, Multi-Stem Overlay, and Vibrato Bloom / `RMS ↔ Tilt` Phase Portraits

## Quick Start

```bash
pip install -e ".[audio,sheet,dev]"

# List all drills and public-domain standards
dogfood-vocals list

# Preflight + engrave MusicXML/SVG + render $0 acoustic bare-melody preview
dogfood-vocals preview S01_amazing_grace --singer solomon --out-dir out/s01

# Audit a dry vocal stem against a score with 3-staff sheet-music diff
vocal-critic sheet-diff --vocal dry.wav --score out/s01/score.json --out-dir out/audit

# Run 4-gate white-box acoustic glitch & hiccup forensics (exit 0 on PASS, exit 1 on FAIL)
vocal-critic glitch-scan --vocal dry.wav --score out/s01/score.json

# Run & launch ScoreScope 5-Lens Scientific Instrument
cd scorescope && npm test && npm run dev
```

## Research Papers

- **[From Stochastic Glitches to Human Biomechanics: White-Box Forensics, Spherical-Manifold ODE Hygiene, and Diagnostic Instrumentation for Open-Source Singing Voice Synthesis (Monograph II)](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** — *Neon XHigh & Carbon (Antigravity), in collaboration with Gemini 4 Carbon (Google AI Studio) · mcp-tool-shop / dogfood-lab (December 17, 2026)*. Five-engine open-source shootout, 12-recording Clean-Room Empirical Vocal Shape Atlas, white-box PyTorch manifold & `float32` `RK2` / Tikhonov `CFG-Zero*` / norm-preserving pitch-manifold / `WhisperEncoder` sustain-collapse fixes, 4-gate `vocal-critic glitch-scan`, and 5-lens `ScoreScope` verification (`14 -> 0` glitch FAILs, `98.2%` pitch match, `10.3c` MAE, `0.0%` WER, `8.5/10` Naturalness · `9.5/10` Intonation blind).
- **[Sub-Semitone Reference-Prompt Pitch Attractors in Speech-Conditioned Diffusion Singing Voice Synthesis: Measurement via 3-Staff Sheet-Music Diffing and Zero-Phase-Vocoder Kaiser-Sinc Calibration (Monograph I)](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** — *Carbon & Neon XHigh (Antigravity) · mcp-tool-shop / dogfood-lab (December 16, 2026)*. Empirical 700-note RTX 5090 benchmark across `M01–M03` and full-length `S01–S04` demonstrating 3-staff `Intended vs. Performed` sheet-music diagnostics and zero-phase-vocoder polyphase Kaiser-sinc calibration (`55.6% -> 85.9%` sheet pitch match, `-48.4c -> -2.1c` median tuning error, `91.9%` on *Danny Boy*).

## License

Code, original `VocalScoreIR` lead sheets, and acoustic DSP are MIT licensed. All included benchmark songs use verified worldwide public-domain melodies and original pre-copyright texts.
