---
title: ScoreScope 5-Lens Instrument
description: Mathematical design and interactive workflow of the client-side 5-lens ScoreScope electroacoustic and sheet-music instrument.
sidebar:
  order: 4
---

[**ScoreScope**](/dogfood-vocals/scorescope/) (`scorescope/`) is a zero-server, client-side React 19 + TypeScript + WebAudio scientific microscope that unifies engraved musical notation with continuous sub-frame vocal physics.

## The Rubato Time-to-Staff Bijection (`< 1e-6 px` Invertibility)

Traditional DAWs plot audio against linear wall-clock seconds $t$, while sheet-music engravers space notes nonlinearly by symbolic musical beat $\phi$. When a real singer applies expressive agogic rubato—stretching a climax downbeat (`"lost"`, `"grace"`) and accelerating gently through pickup syllables—linear audio overlays drift off the engraved staff within two measures.

`scorescope/src/engine/bijection.ts` constructs a strictly monotonic piecewise-Hermite bijection between wall-clock audio time $t$, musical beat $\phi(t)$, and staff horizontal pixel coordinate $x(\phi)$:

$$
t \;\longleftrightarrow\; \phi(t) \;\longleftrightarrow\; x(\phi), \qquad \left| x^{-1}(x(\phi)) - \phi \right| < 10^{-6}\text{ beats}
$$

Clicking, scrubbing, or hovering anywhere on the musical staff lands on the exact sub-millisecond audio frame—even under heavy human rubato—while displaying instantaneous local tempo $\text{BPM}(\phi) = 60 \, d\phi / dt$.

## The Five Synchronized Electroacoustic Lenses

### Lens 1 — Cent-Deviation Ribbon & Just Intonation Reference Ticks
- Tracks fundamental frequency $F_0(t)$ on a `5 ms` hop via the McLeod Pitch Method (`MPM`, parabolic peak interpolation, `< 2 cents` synthetic harmonic recovery error).
- Renders continuous pitch as a glowing ribbon directly over the intended staff pitches, shaded green within `±20 cents`, amber across `20–45 cents`, and coral beyond `±45 cents`.
- Draws `12-TET` gridlines alongside pure **Just Intonation** harmonic ticks (`+3.9c` Perfect 5th `3:2`, `-13.7c` Major 3rd `5:4`, `-15.6c` Major 6th `5:3`) so natural harmonic locking on sustained triads is distinguished from flat pitch drift.

### Lens 2 — Sub-Syllabic Vowel / Coda / Glitch Anatomy
- Segments every sung note into onset consonant pre-roll (P-center), primary open vowel nucleus, diphthong off-glide / coda consonant, and inter-phrase breath window.
- Overlays live **5-gate white-box glitch markers** (`v_notch_hiccup` with outer-wing plosive-VOT discrimination, `sample_click`, `pre_onset_chirp`, and `voicing_flicker`, plus Wave 19 Gate 5 `cpps_over_periodic`, `cpps_periodicity_drop`, and `octave_jump_glitch`) directly onto the culpable syllable so micro-dropouts are visible at a glance.

### Lens 3 — Harmonic Consonance Radar
- Computes real-time harmonic alignment between the singer's instantaneous $F_0$ partials (`2048-pt` Hann FFT) and the active chord voicing (`I`, `IV`, `V7`, `vi`), highlighting non-chord passing tensions versus unresolved semitone clashes.

### Lens 4 — Multi-Stem Overlay (Human Reference vs. Synthetic Candidate)
- Superimposes two synchronized vocal stems—such as a Clean-Room Human A Cappella reference (or calibrated `SemBridge v4.1` master) against an uncalibrated candidate render—directly on the same staff to compare scoop shapes, release tapers, and vibrato envelopes side by side.

### Lens 5 — Vibrato Bloom & `RMS ↔ Spectral Tilt` Phase Portraits
- Plots `(RMS dBFS, Spectral Tilt dB/oct)` trajectories across each phrase alongside bandpass-isolated (`4.5–7.5 Hz`) vibrato extent (in cents) versus note progression `%`.
- Natural human singing traces a positively sloped hysteretic loop ($r > +0.35$: louder subglottal drive brightens glottal closure tilt); dead synthetic renders collapse onto a horizontal line or negative phase-comb notch.
- Displays **Clarity + Expressiveness** side by side in the summary strip: `Gate 1–5 Glitches` and `CPPS (med / p95)` alongside **`Glare / Warmth`** (`2.5–5.5 kHz` vs. `200–800 Hz` power ratio in dB across voiced frames), **`Phrase Dyn Range`** (dynamic range across score phrases, falling back to active-frame `p90–p10` RMS spread when no phrases are present), and **`Vibrato Mastery`** (`rate Hz · ±extent c · verdict` across sustained holds `>= 0.70 s`, color-coded for `CONTROLLED_BLOOM`, `STRAIGHT_FLAT`, `TOO_WIDE_WOBBLE`, and `IRREGULAR` using the same thresholds as `vocal_critic.vibrato`). For standalone CLI auditing, run `vocal-critic expression-scan <wav> [--score <score.json>] [--json]` or `vocal-critic vibrato-scan <wav> [--score <score.json>] [--json]` (also available via `dogfood-vocals`).
- Displays a compact **Studio Readiness Scorecard** at the top of Lens 5 combining **Glitch Health (`45%`)**, **Vibrato Mastery (`30%`)**, and **Expression (`25%`)** into a `0–100` composite score (`STUDIO_READY` / `NEEDS_POLISH` / `FAIL`) with Wave 19 action guidance and hard-cap `<= 49` / `FAIL` on any Gate 1–5 glitch FAIL event. For the matching unified CLI report, run `vocal-critic scorecard <wav> [--score <score.json>] [--json | --markdown] [--out-json <path>]` (or `dogfood-vocals scorecard`).

## Running & Extending ScoreScope Locally

```bash
cd scorescope
npm install

# Run TypeScript typecheck + 11 deterministic DSP/bijection unit tests + production build
npm run verify

# Launch local Vite dev workspace at http://127.0.0.1:3000
npm run dev
```
