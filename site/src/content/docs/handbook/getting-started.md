---
title: Getting Started
description: Install @dogfood-lab/dogfood-vocals (Node >= 22) and dogfood-vocals (Python >= 3.11), render $0 previews, and run closed-loop vocal audits.
sidebar:
  order: 1
---

`dogfood-vocals` ships as a dual-ecosystem toolkit:

- **Node.js (`@dogfood-lab/dogfood-vocals`, Node `>= 22.0.0`)** — Zero-dependency CLI and typed ESM SDK for browsing the benchmark catalog, singer sweet-spot anchors, White-Box SVS Laws `I–VIII`, and research monographs, with direct subprocess bridges to the local Python DSP engine.
- **Python (`dogfood-vocals`, Python `>= 3.11`)** — Symbolic `VocalScoreIR` compiler, `$0` acoustic piano/guide renderer, 3-staff MusicXML 4.0 + Verovio sheet-music differ, Empirical Vocal Shape Atlas profiler, and `5 ms` 5-gate white-box glitch scanner.

## 1. Install the Packages

### Node.js CLI & ESM SDK

```bash
# Run immediately with npx
npx @dogfood-lab/dogfood-vocals list

# Or add to a TypeScript / Node >= 22 project
npm install @dogfood-lab/dogfood-vocals
```

### Python DSP, Audio & Sheet-Music Suite

```bash
# Core symbolic compiler + NumPy/SciPy DSP + 5-ms glitch-scan
pip install dogfood-vocals

# Full audio I/O + 3-staff MusicXML/Verovio SVG/PNG + Basic Pitch ONNX transcription
pip install "dogfood-vocals[audio,sheet]"
```

## 2. Inspect the Benchmark Catalog

```bash
# List all 7 Bel Canto drills (M01-M07) and 4 worldwide PD standards (S01-S04)
npx @dogfood-lab/dogfood-vocals list

# Inspect verified singer sweet spots (solomon baritone D3-F4, celeste alto F3-Ab4)
npx @dogfood-lab/dogfood-vocals singers

# View a specific benchmark entry as deterministic JSON
npx @dogfood-lab/dogfood-vocals show S01_amazing_grace --json
```

## 3. Compile a Score & Render a `$0` Acoustic Guide

Before running any GPU singing model, compile the canonical `VocalScoreIR` score, verify it passes pre-GPU composition preflight, engrave the reference MusicXML/SVG sheet, and synthesize an offline `$0` piano + melody guide WAV:

```bash
dogfood-vocals preview S01_amazing_grace \
  --singer celeste \
  --out-dir out/s01
```

This writes a self-contained directory `out/s01/S01_amazing_grace_celeste/` containing:

- `score.json` — Compiled `vocal-score-ir` payload with bar/beat coordinates, MIDI pitches, lyric syllables, stress weights, and chord voicings.
- `S01_amazing_grace_celeste.musicxml` & `.svg` / `.png` — Engraved reference lead sheet with preflight telemetry in the header.
- `bare_preview.wav` (or `backing.wav` with `--backing-only`) — Clean `44.1 kHz` stereo accompaniment + guide melody (`peak <= -1.4 dBFS`, zero clipping).

## 4. Audit a Dry Vocal Render (`sheet-diff` + `glitch-scan`)

Once your SVS or SVC engine renders an isolated dry vocal stem (`dry_vocal.wav`) against `score.json`, run both the 3-staff sheet-music diff and the `5 ms` white-box glitch gate:

```bash
# 1. Engrave 3-staff Intended vs. Performed MusicXML/SVG and compute cent MAE
vocal-critic sheet-diff \
  --vocal dry_vocal.wav \
  --score out/s01/S01_amazing_grace_celeste/score.json \
  --out-dir out/s01_audit

# 2. Gate sub-50 ms V-notch hiccups, LPC-12 clicks, pre-onset chirps & voicing flicker
vocal-critic glitch-scan \
  --vocal dry_vocal.wav \
  --score out/s01/S01_amazing_grace_celeste/score.json \
  --out-json out/s01_audit/glitches.json
```

Both commands emit structured JSON to `stdout` and return POSIX exit code `0` on `PASS` / `WARN` or `1` on `FAIL`, making them drop-in CI gates for automated vocal synthesis pipelines.

## 5. Inspect Visually in `ScoreScope`

Open the hosted [**5-Lens ScoreScope Scientific Instrument**](/dogfood-vocals/scorescope/) directly in your browser (or run `cd scorescope && npm run dev` locally) to load either the built-in *Amazing Grace* Human Physics vs. Dead-Flat Synthetic benchmark or import your own MusicXML / `score.json` + dry vocal WAV.
