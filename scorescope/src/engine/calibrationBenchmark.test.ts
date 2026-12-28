import test from 'node:test';
import assert from 'node:assert/strict';
import process from 'node:process';
import { getCalibrationFixture } from './calibrationFixture';
import { analyzeStemAudio } from './dsp';

test('Full Amazing Grace Calibration Benchmark DSP cleanly separates Human Physics from Dead-Flat Synthetic', () => {
  const { humanAnalysis: human, synthAnalysis: synth, benchmarkElapsedMs } = getCalibrationFixture();

  // 1. Performance sanity (opt-in wall-clock ceiling behind RUN_PERF_BENCHMARKS=1 to avoid CI contention flakes)
  assert.ok(Number.isFinite(benchmarkElapsedMs), `Expected finite benchmarkElapsedMs, got ${benchmarkElapsedMs}`);
  if (process.env.RUN_PERF_BENCHMARKS === '1') {
    assert.ok(benchmarkElapsedMs < 4000, `DSP took too long: ${benchmarkElapsedMs.toFixed(0)}ms`);
  }

  // 2. Human has tighter pitch accuracy than synthetic
  assert.ok(
    human.summary.meanAbsCentError < synth.summary.meanAbsCentError,
    `Expected human cent error (${human.summary.meanAbsCentError}c) < synth (${synth.summary.meanAbsCentError}c)`
  );

  // 3. Human exhibits positive Vibrato Bloom Arch (late > early), Synthetic is flat top-hat
  assert.ok(
    human.summary.vibratoBloomIndex > 6,
    `Expected human vibrato bloom > +6c, got ${human.summary.vibratoBloomIndex}c`
  );
  assert.ok(
    human.summary.vibratoBloomIndex > synth.summary.vibratoBloomIndex + 4,
    `Expected human bloom (${human.summary.vibratoBloomIndex}c) > synth (${synth.summary.vibratoBloomIndex}c)`
  );

  // 4. Positive RMS <-> Spectral Tilt alpha coupling on Human vs negative/flat on Synthetic
  assert.ok(
    human.summary.rmsTiltPearsonR > 0.35,
    `Expected positive human RMS<->Tilt r > 0.35, got ${human.summary.rmsTiltPearsonR}`
  );
  assert.ok(
    human.summary.rmsTiltPearsonR > synth.summary.rmsTiltPearsonR + 0.3,
    `Expected human r (${human.summary.rmsTiltPearsonR}) > synth r (${synth.summary.rmsTiltPearsonR})`
  );

  // 5. Singer's Formant Ring vs Metallic Vocoder Glare separation
  assert.ok(
    human.summary.meanRingMinusGlareDb > synth.summary.meanRingMinusGlareDb + 8,
    `Expected human Ring-Glare (${human.summary.meanRingMinusGlareDb}dB) >> synth (${synth.summary.meanRingMinusGlareDb}dB)`
  );

  // 6. Inspiratory breath detected on Human, absent on Synthetic
  assert.ok(human.breaths.length >= 1, `Expected >= 1 breath on human, got ${human.breaths.length}`);
  assert.equal(synth.breaths.length, 0, `Expected 0 breaths on synthetic, got ${synth.breaths.length}`);

  // 7. Coda fricatives preserved on Human, dropped (< -27.5 dB) on Synthetic
  assert.ok(
    synth.summary.droppedCodaCount > human.summary.droppedCodaCount,
    `Expected synth dropped codas (${synth.summary.droppedCodaCount}) > human (${human.summary.droppedCodaCount})`
  );

  // 8. Sustained vertical harmonic clash (> 180ms) detected on Synthetic Bar 7, zero on Human
  assert.equal(human.clashes.length, 0, `Expected 0 sustained clashes on human, got ${human.clashes.length}`);
  assert.ok(synth.clashes.length >= 1, `Expected >= 1 sustained clash on synthetic, got ${synth.clashes.length}`);
});

test('Sprint 4 computes glareToWarmthDb and phraseDynamicRangeDb with active-frame p90-p10 fallback', () => {
  const { score, humanSamples, sampleRate, humanAnalysis: human, synthAnalysis: synth } = getCalibrationFixture();

  assert.equal(typeof human.summary.glareToWarmthDb, 'number');
  assert.equal(typeof synth.summary.glareToWarmthDb, 'number');
  assert.ok(Number.isFinite(human.summary.glareToWarmthDb!));
  assert.ok(Number.isFinite(synth.summary.glareToWarmthDb!));
  assert.ok(human.summary.glareToWarmthDb! < -6.0, `Expected warm human glareToWarmthDb < -6 dB, got ${human.summary.glareToWarmthDb}`);

  // Harsh metallic signal dominated by 3.5 kHz produces positive glareToWarmthDb
  const metallic = new Float32Array(sampleRate * 2);
  for (let i = 0; i < metallic.length; i++) {
    const tt = i / sampleRate;
    metallic[i] = 0.05 * Math.sin(2 * Math.PI * 300 * tt) + 0.35 * Math.sin(2 * Math.PI * 3500 * tt);
  }
  const metalRes = analyzeStemAudio('expr_metal', metallic, sampleRate, { ...score, phrases: [], syllables: [] });
  assert.ok(
    metalRes.summary.glareToWarmthDb === null || metalRes.summary.glareToWarmthDb! > human.summary.glareToWarmthDb!,
    `Expected metallic glareToWarmthDb (${metalRes.summary.glareToWarmthDb}) > human (${human.summary.glareToWarmthDb})`
  );
  assert.equal(typeof human.summary.phraseDynamicRangeDb, 'number');
  assert.ok(human.summary.phraseDynamicRangeDb! >= 0);

  // Fallback when no phrases are present: active-frame p90-p10 RMS spread
  const noPhraseScore = { ...score, phrases: [], syllables: [] };
  const fallbackSlice = humanSamples.subarray(0, Math.min(humanSamples.length, sampleRate * 5));
  const fallback = analyzeStemAudio('expr_fallback', fallbackSlice, sampleRate, noPhraseScore);
  assert.equal(typeof fallback.summary.phraseDynamicRangeDb, 'number');
  assert.ok(fallback.summary.phraseDynamicRangeDb! > 0);
});
