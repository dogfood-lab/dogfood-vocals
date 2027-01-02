import test from 'node:test';
import assert from 'node:assert/strict';
import { getCalibrationHumanFixture } from './calibrationFixture';
import { analyzeStemAudio, fftInPlace } from './dsp';

test('White-box glitch & hiccup detector flags mid-note V-notch dropouts and sample clicks while passing clean singing', () => {
  const { score, humanSamples, sampleRate, humanAnalysis: cleanAnalysis } = getCalibrationHumanFixture();
  assert.equal(cleanAnalysis.summary.hiccupCount, 0);
  assert.equal(cleanAnalysis.summary.clickCount, 0);

  const corrupted = new Float32Array(humanSamples);
  // Inject a 30ms mid-note -20 dB V-notch hiccup inside syllable 'grace' (~3.90s) + a sharp click at ~4.15s
  const h0 = Math.floor(3.885 * sampleRate);
  const h1 = Math.floor(3.920 * sampleRate);
  for (let i = h0; i < h1 && i < corrupted.length; i++) {
    const u = (i - h0) / Math.max(1, h1 - h0);
    corrupted[i] *= 1 - 0.92 * Math.sin(Math.PI * u);
  }
  const clickIdx = Math.min(corrupted.length - 500, Math.floor(4.15 * sampleRate));
  corrupted[clickIdx] += 0.65;

  const glitchAnalysis = analyzeStemAudio('corrupted_ref', corrupted, sampleRate, score);
  assert.ok(glitchAnalysis.summary.hiccupCount >= 1, `Expected >=1 hiccup, got ${glitchAnalysis.summary.hiccupCount}`);
  assert.ok(glitchAnalysis.summary.clickCount >= 1, `Expected >=1 click, got ${glitchAnalysis.summary.clickCount}`);
});

test('Wave 19 Gate 5 computes CPPS summary fields and detects transient octave-jump glitches', () => {
  const { score, humanSamples, sampleRate, humanAnalysis: clean } = getCalibrationHumanFixture();
  assert.equal(typeof clean.summary.cpps_median_db, 'number');
  assert.equal(typeof clean.summary.cpps_p95_db, 'number');
  assert.ok(clean.summary.cpps_p95_db! >= clean.summary.cpps_median_db!);
  assert.equal(clean.summary.octaveJumpCount, 0);

  // Inject a 25ms octave-up (+1200c) pure tone inside the sustained 'grace' vowel (~3.90s)
  const octCorrupted = new Float32Array(humanSamples);
  const o0 = Math.floor(3.88 * sampleRate);
  const o1 = Math.floor(3.915 * sampleRate);
  const graceHz = 346.5 * 2; // F5 (+1 octave above sustained F4 'grace,')
  for (let i = o0; i < o1 && i < octCorrupted.length; i++) {
    const t = i / sampleRate;
    octCorrupted[i] = 0.55 * Math.sin(2 * Math.PI * graceHz * t);
  }
  const octRes = analyzeStemAudio('oct_glitch', octCorrupted, sampleRate, score);
  assert.ok(
    octRes.summary.octaveJumpCount >= 1 || octRes.glitches.some((g) => g.kind === 'octave_jump_glitch'),
    `Expected >=1 octave_jump_glitch event, got ${octRes.summary.octaveJumpCount}`
  );
});

test('Wave 19 Pass 1 reused-FFT CPPS matches independent 2048-pt forward-FFT reference', () => {
  const sampleRate = 44100;
  const durSec = 1.2;
  const n = Math.floor(sampleRate * durSec);
  const samples = new Float32Array(n);
  // Harmonic vocal tone (A3 220 Hz) across 0.1s..1.1s
  for (let i = 0; i < n; i++) {
    const t = i / sampleRate;
    if (t >= 0.1 && t <= 1.1) {
      samples[i] =
        0.5 * Math.sin(2 * Math.PI * 220 * t) +
        0.25 * Math.sin(4 * Math.PI * 220 * t) +
        0.12 * Math.sin(6 * Math.PI * 220 * t);
    }
  }
  const score = {
    title: 'CPPS Parity Fixture',
    key: 'A',
    bpm: 60,
    time_signature: '4/4',
    beatsPerBar: 4,
    beatUnit: 4,
    chords: [],
    phrases: [],
    syllables: [
      {
        id: 'syl_cpps_0',
        pid: 1,
        index: 0,
        word: 'ah',
        syl_text: 'ah',
        bar: 1,
        beat: 1,
        duration_beats: 1.0,
        start_sec: 0.1,
        duration_sec: 1.0,
        pitch: 57,
        stress: 1,
        phi_start: 0.1,
        phi_end: 1.1,
      },
    ],
    totalBeats: 1.2,
    totalDurationSec: durSec,
    startBar: 1,
    endBar: 1,
  };

  const actual = analyzeStemAudio('cpps_parity', samples, sampleRate, score);

  // Independent reference Pass 7 recomputing 2048-pt Hann forward FFT per even frame
  const winLen = 2048;
  const hopSamples = Math.max(1, Math.round(sampleRate * 0.005));
  const hann = new Float32Array(winLen);
  for (let i = 0; i < winLen; i++) {
    hann[i] = 0.5 * (1 - Math.cos((2 * Math.PI * i) / (winLen - 1)));
  }
  const re = new Float32Array(winLen);
  const im = new Float32Array(winLen);
  const logSpec = new Float32Array(winLen);
  const cepIm = new Float32Array(winLen);
  const qMin = Math.max(1, Math.floor(sampleRate / 1000));
  const qMax = Math.min((winLen >> 1) - 1, Math.floor(sampleRate / 60));
  const qLen = Math.max(1, qMax - qMin + 1);
  const qMean = (qMin + qMax) * 0.5;
  let qVar = 0;
  for (let q = qMin; q <= qMax; q++) {
    const dq = q - qMean;
    qVar += dq * dq;
  }
  qVar = Math.max(qVar, 1e-12);

  const boundarySecs = [0.1, 1.1];
  const refVals: number[] = [];
  for (let fi = 0; fi < actual.frames.length; fi += 2) {
    const f = actual.frames[fi];
    const nearEdge = boundarySecs.some((b) => Math.abs(f.timeSec - b) <= 0.045);
    if (f.activeSyllableId === null || nearEdge || f.rmsDb <= -34) continue;
    const startSample = fi * hopSamples;
    for (let i = 0; i < winLen; i++) {
      re[i] = (samples[startSample + i] ?? 0) * hann[i];
      im[i] = 0;
    }
    fftInPlace(re, im, false);
    for (let i = 0; i < winLen; i++) {
      const p = re[i] * re[i] + im[i] * im[i];
      logSpec[i] = Math.log(p + 1e-12);
      cepIm[i] = 0;
    }
    fftInPlace(logSpec, cepIm, false);
    let cepMean = 0;
    for (let q = qMin; q <= qMax; q++) {
      const cp = logSpec[q] * logSpec[q] + cepIm[q] * cepIm[q];
      const cdb = 10 * Math.log10(cp + 1e-12);
      cepIm[q] = cdb;
      cepMean += cdb;
    }
    cepMean /= qLen;
    let cov = 0;
    for (let q = qMin; q <= qMax; q++) cov += (q - qMean) * (cepIm[q] - cepMean);
    const slope = cov / qVar;
    let cppsVal = -Infinity;
    for (let q = qMin; q <= qMax; q++) {
      const diff = cepIm[q] - (cepMean + slope * (q - qMean));
      if (diff > cppsVal) cppsVal = diff;
    }
    if (Number.isFinite(cppsVal)) refVals.push(cppsVal);
  }

  assert.ok(refVals.length > 0);
  refVals.sort((a, b) => a - b);
  const mid = refVals.length >> 1;
  const med = refVals.length % 2 === 1 ? refVals[mid] : 0.5 * (refVals[mid - 1] + refVals[mid]);
  const p95Idx = Math.min(refVals.length - 1, Math.floor(0.95 * (refVals.length - 1)));
  const refMedian = Math.round(med * 100) / 100;
  const refP95 = Math.round(refVals[p95Idx] * 100) / 100;

  assert.equal(actual.summary.cpps_median_db, refMedian);
  assert.equal(actual.summary.cpps_p95_db, refP95);
});
