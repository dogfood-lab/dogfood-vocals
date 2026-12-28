import { buildCalibrationBenchmarkScore, synthesizeCalibrationBenchmarkAudio } from './benchmarkSynth';
import { analyzeStemAudio } from './dsp';
import type { StemAnalysis } from './types';

export type CalibrationScore = ReturnType<typeof buildCalibrationBenchmarkScore>;

export interface CalibrationHumanFixture {
  score: CalibrationScore;
  humanSamples: Float32Array;
  syntheticSamples: Float32Array;
  sampleRate: number;
  humanAnalysis: StemAnalysis;
  humanElapsedMs: number;
}

export interface CalibrationFullFixture extends CalibrationHumanFixture {
  synthAnalysis: StemAnalysis;
  benchmarkElapsedMs: number;
}

let cachedHumanFixture: CalibrationHumanFixture | null = null;
let cachedFullFixture: CalibrationFullFixture | null = null;

/**
 * Lazily synthesizes the 44.1 kHz calibration benchmark audio and analyzes the
 * clean human baseline once per test worker.
 */
export function getCalibrationHumanFixture(): CalibrationHumanFixture {
  if (!cachedHumanFixture) {
    const score = buildCalibrationBenchmarkScore();
    const t0 = performance.now();
    const { humanSamples, syntheticSamples, sampleRate } = synthesizeCalibrationBenchmarkAudio(score, 44100);
    const humanAnalysis = analyzeStemAudio('human', humanSamples, sampleRate, score);
    const humanElapsedMs = performance.now() - t0;
    cachedHumanFixture = {
      score,
      humanSamples,
      syntheticSamples,
      sampleRate,
      humanAnalysis,
      humanElapsedMs,
    };
  }
  return cachedHumanFixture;
}

/**
 * Extends the per-worker calibration fixture with the analyzed synthetic baseline
 * so benchmark and expression tests share both clean stem analyses without rerunning DSP.
 */
export function getCalibrationFixture(): CalibrationFullFixture {
  if (!cachedFullFixture) {
    const base = getCalibrationHumanFixture();
    const t0 = performance.now();
    const synthAnalysis = analyzeStemAudio('synth', base.syntheticSamples, base.sampleRate, base.score);
    const synthElapsedMs = performance.now() - t0;
    cachedFullFixture = {
      ...base,
      synthAnalysis,
      benchmarkElapsedMs: base.humanElapsedMs + synthElapsedMs,
    };
  }
  return cachedFullFixture;
}
