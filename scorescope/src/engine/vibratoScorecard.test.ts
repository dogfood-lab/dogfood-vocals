import test from 'node:test';
import assert from 'node:assert/strict';
import { analyzeStemAudio } from './dsp';

test('Sprint 12 Vibrato Mastery cleanly separates CONTROLLED_BLOOM, STRAIGHT_FLAT, and TOO_WIDE_WOBBLE', () => {
  const sampleRate = 44100;
  const durSec = 2.0;
  const n = Math.floor(sampleRate * durSec);
  const f0Base = 349.23; // F4 (MIDI 65)
  const makeHoldAudio = (rateHz: number, extentCents: number, delayedBloom: boolean) => {
    const out = new Float32Array(n);
    let phase = 0;
    for (let i = 0; i < n; i++) {
      const t = i / sampleRate;
      const u = t / durSec;
      const bloom = delayedBloom ? Math.max(0, Math.min(1, (u - 0.25) / 0.25)) : 1.0;
      const cents = extentCents * bloom * Math.sin(2 * Math.PI * rateHz * t);
      const instHz = f0Base * Math.pow(2, cents / 1200);
      phase += (2 * Math.PI * instHz) / sampleRate;
      out[i] = 0.45 * (Math.sin(phase) + 0.45 * Math.sin(2 * phase) + 0.2 * Math.sin(3 * phase));
    }
    return out;
  };

  const baseScore = {
    title: 'Vibrato Test',
    key: 'F',
    bpm: 60,
    time_signature: '4/4',
    beatsPerBar: 4,
    beatUnit: 4,
    chords: [],
    phrases: [],
    syllables: [
      {
        id: 's1',
        pid: 1,
        index: 0,
        word: 'ah',
        syl_text: 'ah',
        bar: 1,
        beat: 1,
        duration_beats: 2,
        start_sec: 0,
        duration_sec: durSec,
        pitch: 65,
        stress: 1,
        phi_start: 0,
        phi_end: 2,
      },
    ],
    totalBeats: 2,
    totalDurationSec: durSec,
    startBar: 1,
    endBar: 1,
  };

  const bloomRes = analyzeStemAudio('vib_bloom', makeHoldAudio(5.5, 28, true), sampleRate, baseScore);
  assert.equal(bloomRes.summary.vibratoVerdict, 'CONTROLLED_BLOOM', JSON.stringify(bloomRes.summary));
  assert.ok(bloomRes.summary.vibratoMedianRateHz! >= 4.8 && bloomRes.summary.vibratoMedianRateHz! <= 6.2);
  assert.ok(bloomRes.summary.vibratoMedianExtentCents! >= 16 && bloomRes.summary.vibratoMedianExtentCents! <= 38);
  assert.ok(bloomRes.summary.vibratoDelayedOnsetRatio! > 1.5);

  const flatRes = analyzeStemAudio('vib_flat', makeHoldAudio(5.5, 0, false), sampleRate, baseScore);
  assert.equal(flatRes.summary.vibratoVerdict, 'STRAIGHT_FLAT', JSON.stringify(flatRes.summary));
  assert.ok(flatRes.summary.vibratoMedianExtentCents! < 8);

  const wobbleRes = analyzeStemAudio('vib_wobble', makeHoldAudio(5.5, 70, false), sampleRate, baseScore);
  assert.equal(wobbleRes.summary.vibratoVerdict, 'TOO_WIDE_WOBBLE', JSON.stringify(wobbleRes.summary));
  assert.ok(wobbleRes.summary.vibratoMedianExtentCents! > 48);
});

test('Sprint 14 Studio Readiness Scorecard classifies STUDIO_READY, NEEDS_POLISH, and hard-capped FAIL', () => {
  const sampleRate = 44100;
  const durSec = 2.0;
  const n = Math.floor(sampleRate * durSec);
  const f0Base = 349.23; // F4 (MIDI 65)
  const makeHoldAudio = (rateHz: number, extentCents: number, delayedBloom: boolean) => {
    const out = new Float32Array(n);
    let phase = 0;
    let seed = 1337;
    for (let i = 0; i < n; i++) {
      const t = i / sampleRate;
      const u = t / durSec;
      const bloom = delayedBloom ? Math.max(0, Math.min(1, (u - 0.25) / 0.25)) : 1.0;
      const cents = extentCents * bloom * Math.sin(2 * Math.PI * rateHz * t);
      const instHz = f0Base * Math.pow(2, cents / 1200);
      phase += (2 * Math.PI * instHz) / sampleRate;
      // Deterministic natural aspiration noise keeps CPPS in the organic 6-15 dB range
      seed = (seed * 1664525 + 1013904223) >>> 0;
      const noise = (seed / 0xffffffff) * 2 - 1;
      const env = 0.28 + 0.22 * Math.sin(Math.PI * u);
      out[i] = env * (Math.sin(phase) + 0.45 * Math.sin(2 * phase) + 0.2 * Math.sin(3 * phase) + 0.14 * noise);
    }
    return out;
  };

  const baseScore = {
    title: 'Scorecard Test',
    key: 'F',
    bpm: 60,
    time_signature: '4/4',
    beatsPerBar: 4,
    beatUnit: 4,
    chords: [],
    phrases: [],
    syllables: [
      {
        id: 's1',
        pid: 1,
        index: 0,
        word: 'ah',
        syl_text: 'ah',
        bar: 1,
        beat: 1,
        duration_beats: 2,
        start_sec: 0,
        duration_sec: durSec,
        pitch: 65,
        stress: 1,
        phi_start: 0,
        phi_end: 2,
      },
    ],
    totalBeats: 2,
    totalDurationSec: durSec,
    startBar: 1,
    endBar: 1,
  };

  // (a) Clean controlled-bloom vocal -> STUDIO_READY (>= 75)
  const cleanBloom = makeHoldAudio(5.5, 28, true);
  const bloomCard = analyzeStemAudio('sc_bloom', cleanBloom, sampleRate, baseScore).summary.studioScorecard;
  assert.equal(bloomCard.overallVerdict, 'STUDIO_READY', JSON.stringify(bloomCard));
  assert.ok(bloomCard.compositeScore0To100 >= 75, `Expected >= 75, got ${bloomCard.compositeScore0To100}`);
  assert.equal(bloomCard.glitchHealth0To100, 100);
  assert.ok(bloomCard.actionItems.length >= 1);

  // (b) Dead-flat vocal -> NEEDS_POLISH
  const flatAudio = makeHoldAudio(5.5, 0, false);
  const flatCard = analyzeStemAudio('sc_flat', flatAudio, sampleRate, baseScore).summary.studioScorecard;
  assert.equal(flatCard.overallVerdict, 'NEEDS_POLISH', JSON.stringify(flatCard));
  assert.ok(flatCard.compositeScore0To100 >= 50 && flatCard.compositeScore0To100 < 75);

  // (c) Click/glitch-injected vocal -> hard-capped <= 49 with overallVerdict === "FAIL"
  const glitched = new Float32Array(cleanBloom);
  const clickIdx = Math.floor(1.0 * sampleRate);
  glitched[clickIdx] += 0.85;
  const glitchCard = analyzeStemAudio('sc_glitch', glitched, sampleRate, baseScore).summary.studioScorecard;
  assert.equal(glitchCard.overallVerdict, 'FAIL', JSON.stringify(glitchCard));
  assert.ok(glitchCard.compositeScore0To100 <= 49, `Expected hard-capped <= 49, got ${glitchCard.compositeScore0To100}`);
  assert.ok(glitchCard.glitchHealth0To100 < 100);
});
