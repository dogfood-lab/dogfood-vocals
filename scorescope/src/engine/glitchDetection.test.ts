import test from 'node:test';
import assert from 'node:assert/strict';
import { getCalibrationHumanFixture } from './calibrationFixture';
import { analyzeStemAudio } from './dsp';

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
