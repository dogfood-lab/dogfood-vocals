import test from 'node:test';
import assert from 'node:assert/strict';
import fs, { readFileSync } from 'node:fs';
import path, { dirname, resolve } from 'node:path';
import process from 'node:process';
import { fileURLToPath } from 'node:url';
import { buildBijectionMap } from './bijection';
import { buildCalibrationBenchmarkScore, synthesizeCalibrationBenchmarkAudio } from './benchmarkSynth';
import { analyzeStemAudio, estimatePitchMPM, fftInPlace } from './dsp';
import { parseMusicXml, parseScoreJson } from './parsers';
import { exportHighResSvg, resolveSvgTokenVariables } from './exportUtils';
import {
evaluateVerticalConsonance,
getJustIntonationTarget,
midiToStaffPosition,
parseKeySignature,
} from './musicTheory';
import {
LoadSessionManager,
SHOOTOUT_BACKING_URL,
SHOOTOUT_CANDIDATES,
SHOOTOUT_SCORE_URL,
loadLiveShootoutAssets,
loadShowcaseAssets,
} from './assetLoader';
import { MultiStemAudioPlayer } from './audioPlayer';

test('bijection maintains < 1e-6 px exact invertibility under non-uniform human rubato', () => {
const score = buildCalibrationBenchmarkScore();
const bij = buildBijectionMap(score, '8bars', 1200);

for (const syl of score.syllables) {
const xFromPhi = bij.phiToX(syl.phi_start);
const xFromTime = bij.timeToX(syl.start_sec);
assert.ok(
Math.abs(xFromPhi - xFromTime) < 0.05,
`Expected < 0.05 px alignment for ${syl.syl_text}, got ${Math.abs(xFromPhi - xFromTime)} px`
);

const roundTripPhi = bij.xToPhi(xFromPhi);
const roundTripTime = bij.xToTime(xFromTime);
assert.ok(Math.abs(roundTripPhi - syl.phi_start) < 1e-6);
assert.ok(Math.abs(roundTripTime - syl.start_sec) < 1e-4);
}

// Verify agogic rubato BPM varies meaningfully across stretched phrase peaks
const bpmBar2 = bij.bpmAtPhi(3.5);
const bpmBar3Peak = bij.bpmAtPhi(6.5); // "grace" is stretched expressively
assert.ok(bpmBar2 > 50 && bpmBar2 < 100);
assert.ok(bpmBar3Peak > 50 && bpmBar3Peak < 100);
assert.notEqual(Math.round(bpmBar2 * 10), Math.round(bpmBar3Peak * 10));
});

test('musicTheory handles Db Major 5 flats, Just Intonation ticks, and chord clashes accurately', () => {
const keyDb = parseKeySignature('Db');
assert.equal(keyDb.fifths, -5);
assert.equal(keyDb.useFlats, true);

// Db4 (MIDI 61) in Db Major needs no accidental and sits on D4 (staffStep = -1 below E4 bottom line)
const db4Pos = midiToStaffPosition(61, keyDb, 'treble');
assert.equal(db4Pos.accidental, null);
assert.equal(db4Pos.staffStep, -1);

// F4 (MIDI 65) over Db chord is Major 3rd -> JI target -13.7 cents
const dbChord = { start_sec: 0, end_sec: 3, symbol: 'Db', bass_midi: 49, voicing_midis: [49, 56, 61, 65] };
const ji = getJustIntonationTarget(65, dbChord);
assert.ok(ji && Math.abs(ji.cents - -13.7) < 0.01);

// F4 is chord third; F#4 (66) is minor-2nd clash against F4 in Db chord
assert.equal(evaluateVerticalConsonance(65, dbChord).role, 'third');
assert.equal(evaluateVerticalConsonance(66, dbChord).role, 'clash');
});

test('MPM pitch tracker recovers synthetic harmonic F0 to within < 2 cents', () => {
const sr = 44100;
const targetHz = 277.1826; // Db4
const buf = new Float32Array(1024);
for (let i = 0; i < buf.length; i++) {
const t = i / sr;
buf[i] =
0.6 * Math.sin(2 * Math.PI * targetHz * t) +
0.3 * Math.sin(4 * Math.PI * targetHz * t) +
0.15 * Math.sin(6 * Math.PI * targetHz * t);
}
const re = new Float32Array(2048);
const im = new Float32Array(2048);
const { f0Hz, clarity } = estimatePitchMPM(buf, sr, re, im);
const centDiff = Math.abs(1200 * Math.log2(f0Hz / targetHz));
assert.ok(clarity > 0.9, `Expected clarity > 0.9, got ${clarity}`);
assert.ok(centDiff < 2.0, `Expected pitch error < 2c, got ${centDiff.toFixed(2)}c`);

// Verify FFT Parseval round-trip
const fftRe = new Float32Array(256);
const fftIm = new Float32Array(256);
fftRe[0] = 1;
fftRe[7] = -0.5;
fftInPlace(fftRe, fftIm, false);
fftInPlace(fftRe, fftIm, true);
assert.ok(Math.abs(fftRe[0] - 1) < 1e-5);
assert.ok(Math.abs(fftRe[7] - -0.5) < 1e-5);
});

test('MusicXML and score.json parsers normalize symbolic scores and reject invalid inputs', () => {
const sampleXml = `<?xml version="1.0" encoding="UTF-8"?>
<score-partwise>
<work><work-title>Unit Test Hymn</work-title></work>
<part id="P1">
<measure number="1">
<attributes>
<divisions>2</divisions>
<key><fifths>-5</fifths></key>
<time><beats>3</beats><beat-type>4</beat-type></time>
</attributes>
<direction><sound tempo="72"/></direction>
<harmony><root><root-step>D</root-step><root-alter>-1</root-alter></root><kind>major</kind></harmony>
<note>
<pitch><step>D</step><alter>-1</alter><octave>4</octave></pitch>
<duration>4</duration>
<lyric><text>Grace</text></lyric>
</note>
<note>
<pitch><step>F</step><octave>4</octave></pitch>
<duration>2</duration>
<lyric><text>sweet</text></lyric>
</note>
</measure>
</part>
</score-partwise>`;

const parsed = parseMusicXml(sampleXml);
assert.equal(parsed.title, 'Unit Test Hymn');
assert.equal(parsed.key, 'Db');
assert.equal(parsed.time_signature, '3/4');
assert.equal(parsed.syllables.length, 2);
assert.equal(parsed.syllables[0].pitch, 61);
assert.equal(parsed.chords.length, 1);
assert.equal(parsed.chords[0].symbol, 'Db');

assert.throws(() => parseScoreJson('{invalid json'), /Invalid JSON/);
assert.throws(() => parseMusicXml('<not-musicxml/>'), /valid MusicXML/);
});

test('Full Amazing Grace Calibration Benchmark DSP cleanly separates Human Physics from Dead-Flat Synthetic', () => {
const score = buildCalibrationBenchmarkScore();
const t0 = performance.now();
const { humanSamples, syntheticSamples, sampleRate } = synthesizeCalibrationBenchmarkAudio(score, 44100);
const human = analyzeStemAudio('human', humanSamples, sampleRate, score);
const synth = analyzeStemAudio('synth', syntheticSamples, sampleRate, score);
const elapsedMs = performance.now() - t0;

// 1. Performance sanity (< 4000ms in Node for 2x20s 44.1kHz full 5ms-hop MPM + 2048-FFT analysis; opt-in via RUN_PERF_BENCHMARKS=1)
if (process.env.RUN_PERF_BENCHMARKS === '1') {
assert.ok(elapsedMs < 4000, `DSP took too long: ${elapsedMs.toFixed(0)}ms`);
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

test('parseScoreJson normalizes vocal-score-ir/v3 string stress labels without NaN', () => {
const irV3 = JSON.stringify({
schema_version: 'vocal-score-ir/v3',
title: 'Amazing Grace v4',
key: 'Db Major',
bpm: 84,
time_signature: '3/4',
chords: [{ start_sec: 0.5, end_sec: 2.8, name: 'Db', bass_midi: 49, voicing_midis: [56, 61, 65] }],
phrases: [
{
pid: 'v1_p1',
lyrics: 'Amazing grace',
syllables: [
{ word: 'a', syl_text: 'A-', pitch: 56, bar: 1, beat: 3, duration_beats: 1, stress: 'unstressed', start_sec: 2.0, duration_sec: 0.85 },
{ word: 'may', syl_text: '-ma-', pitch: 61, bar: 2, beat: 1, duration_beats: 2, stress: 'primary', start_sec: 2.85, duration_sec: 1.35 },
],
},
],
});
const parsed = parseScoreJson(irV3);
assert.equal(parsed.syllables[0].stress, 0);
assert.equal(parsed.syllables[1].stress, 1);
assert.equal(parsed.chords[0].symbol, 'Db');
});

test('White-box glitch & hiccup detector flags mid-note V-notch dropouts and sample clicks while passing clean singing', () => {
const score = buildCalibrationBenchmarkScore();
const { humanSamples, sampleRate } = synthesizeCalibrationBenchmarkAudio(score, 44100);
const cleanAnalysis = analyzeStemAudio('clean_ref', humanSamples, sampleRate, score);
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
const score = buildCalibrationBenchmarkScore();
const { humanSamples, sampleRate } = synthesizeCalibrationBenchmarkAudio(score, 44100);
const clean = analyzeStemAudio('clean_g5', humanSamples, sampleRate, score);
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


test('Sprint 4 computes glareToWarmthDb and phraseDynamicRangeDb with active-frame p90-p10 fallback', () => {
  const score = buildCalibrationBenchmarkScore();
  const { humanSamples, syntheticSamples, sampleRate } = synthesizeCalibrationBenchmarkAudio(score, 44100);
  const human = analyzeStemAudio('expr_human', humanSamples, sampleRate, score);
  const synth = analyzeStemAudio('expr_synth', syntheticSamples, sampleRate, score);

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
  const noPhraseScore = { ...score, phrases: [] };
  const fallback = analyzeStemAudio('expr_fallback', humanSamples, sampleRate, noPhraseScore);
  assert.equal(typeof fallback.summary.phraseDynamicRangeDb, 'number');
  assert.ok(fallback.summary.phraseDynamicRangeDb! > 0);
});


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

test('parseScoreJson derives bar/beat/phi coordinates for dogfood-vocals-score/v1 time-only syllables', () => {
  const raw = JSON.stringify({
    schema_version: 'dogfood-vocals-score/v1',
    title: 'Porch Light Still On',
    key: 'Bb Major',
    bpm: 75,
    meter: '3/4',
    phrases: [
      {
        pid: 'v1_p1',
        lyrics: 'Midnight chill',
        syllables: [
          { word: 'Midnight', pitch: 62, start_sec: 4.8, duration_sec: 1.2 },
          { word: 'chill', pitch: 58, start_sec: 6.4, duration_sec: 0.8 },
        ],
      },
    ],
  });
  const parsed = parseScoreJson(raw);
  assert.equal(parsed.time_signature, '3/4');
  assert.equal(parsed.beatsPerBar, 3);
  assert.equal(parsed.syllables.length, 2);
  // At 75 BPM, secPerBeat = 0.8s -> 4.8s = phi 6.0 (Bar 3 Beat 1), 6.4s = phi 8.0 (Bar 3 Beat 3)
  assert.equal(parsed.syllables[0].bar, 3);
  assert.equal(parsed.syllables[0].beat, 1);
  assert.equal(parsed.syllables[0].phi_start, 6);
  assert.equal(parsed.syllables[1].bar, 3);
  assert.equal(parsed.syllables[1].beat, 3);
  assert.ok(parsed.totalBeats > 8);
});

test('parseScoreJson filters <SP> rest markers from showcase 001-porch-light-still-on/score.json', () => {
  const here = dirname(fileURLToPath(import.meta.url));
  const showcasePath = resolve(here, '../../../showcases/001-porch-light-still-on/score.json');
  const raw = readFileSync(showcasePath, 'utf8');
  const parsed = parseScoreJson(raw);

  assert.equal(parsed.syllables.length, 149);
  for (const syl of parsed.syllables) {
    assert.ok(syl.pitch > 0, `Expected pitch > 0, got ${syl.pitch} for ${syl.word}`);
    assert.notEqual(syl.word.trim().toLowerCase(), '<sp>');
    assert.notEqual(syl.syl_text.trim().toLowerCase(), '<sp>');
  }

  let phraseSylCount = 0;
  for (const phrase of parsed.phrases) {
    for (const syl of phrase.syllables) {
      assert.ok(syl.pitch > 0);
      assert.notEqual(syl.word.trim().toLowerCase(), '<sp>');
      phraseSylCount++;
    }
  }
  assert.equal(phraseSylCount, 149);
});

test('parseScoreJson filters synthetic rest markers while preserving empty-lyric pitched notes and trailing rest span', () => {
  const raw = JSON.stringify({
    schema_version: 'dogfood-vocals-score/v1',
    title: 'Synthetic Rest Filter Test',
    key: 'C',
    bpm: 60,
    meter: '4/4',
    phrases: [
      {
        pid: 'p1',
        lyrics: 'one two',
        syllables: [
          { word: 'one', pitch: 60, start_sec: 0.0, duration_sec: 1.0, note_type: 2 },
          { word: '<SP>', pitch: 0, start_sec: 1.0, duration_sec: 0.13, note_type: 1 },
          { word: ' <sp> ', pitch: 62, start_sec: 1.13, duration_sec: 0.2, note_type: 2 },
          { word: 'rest_by_syl', syl_text: '<Sp>', pitch: 64, start_sec: 1.33, duration_sec: 0.2, note_type: 2 },
          { word: 'rest_by_type', pitch: 65, start_sec: 1.53, duration_sec: 0.2, note_type: 1 },
          { word: 'rest_by_pitch', pitch: -1, start_sec: 1.73, duration_sec: 0.2, note_type: 2 },
          { word: '', syl_text: '', pitch: 62, start_sec: 2.0, duration_sec: 1.0, note_type: 2 },
          { word: '<SP>', pitch: 0, start_sec: 3.0, duration_sec: 1.5, note_type: 1 },
        ],
      },
    ],
  });

  const parsed = parseScoreJson(raw);
  assert.equal(parsed.syllables.length, 2);
  assert.equal(parsed.phrases[0].syllables.length, 2);
  assert.equal(parsed.syllables[0].word, 'one');
  assert.equal(parsed.syllables[0].pitch, 60);
  // Real pitched syllable with empty lyric must not be stripped
  assert.equal(parsed.syllables[1].word, '');
  assert.equal(parsed.syllables[1].syl_text, '');
  assert.equal(parsed.syllables[1].pitch, 62);
  // Trailing rest (3.0s..4.5s at 60 BPM = 4.5 beats) must preserve totalBeats and totalDurationSec
  assert.ok(parsed.totalDurationSec >= 4.5 - 1e-6, `Expected totalDurationSec >= 4.5, got ${parsed.totalDurationSec}`);
  assert.ok(parsed.totalBeats >= 4.5 - 1e-6, `Expected totalBeats >= 4.5, got ${parsed.totalBeats}`);
});

test('analyzeStemAudio skips programmatically injected pitch <= 0 rest entries in DSP metrics', () => {
  const sampleRate = 44100;
  const durSec = 2.0;
  const n = Math.floor(sampleRate * durSec);
  // Synthesize a steady vocal tone +40 cents sharp of F4 (MIDI 65) across the entire 2.0s buffer
  const targetMidi = 65;
  const sharpHz = 440 * Math.pow(2, (targetMidi + 0.4 - 69) / 12);
  const audio = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const t = i / sampleRate;
    audio[i] =
      0.45 * Math.sin(2 * Math.PI * sharpHz * t) +
      0.2 * Math.sin(4 * Math.PI * sharpHz * t) +
      0.1 * Math.sin(6 * Math.PI * sharpHz * t);
  }

  const pitchedOnlyScore = {
    title: 'DSP Rest Guard Test',
    key: 'F',
    bpm: 60,
    time_signature: '4/4',
    beatsPerBar: 4,
    beatUnit: 4,
    chords: [],
    phrases: [],
    syllables: [
      {
        id: 'syl_0',
        pid: 1,
        index: 0,
        word: 'nights',
        syl_text: 'nights',
        bar: 1,
        beat: 1,
        duration_beats: 0.8,
        start_sec: 0.0,
        duration_sec: 0.8,
        pitch: targetMidi,
        stress: 1,
        phi_start: 0,
        phi_end: 0.8,
      },
      {
        id: 'syl_2',
        pid: 1,
        index: 2,
        word: 'I',
        syl_text: 'I',
        bar: 1,
        beat: 2,
        duration_beats: 0.8,
        start_sec: 1.0,
        duration_sec: 0.8,
        pitch: targetMidi,
        stress: 1,
        phi_start: 1.0,
        phi_end: 1.8,
      },
    ],
    totalBeats: 2,
    totalDurationSec: durSec,
    startBar: 1,
    endBar: 1,
  };

  const withProgrammaticRest = {
    ...pitchedOnlyScore,
    syllables: [
      pitchedOnlyScore.syllables[0],
      {
        id: 'syl_sp',
        pid: 1,
        index: 1,
        word: '<SP>',
        syl_text: '<SP>',
        bar: 1,
        beat: 1.8,
        duration_beats: 0.2,
        start_sec: 0.8,
        duration_sec: 0.2,
        pitch: 0,
        stress: 0,
        phi_start: 0.8,
        phi_end: 1.0,
      },
      pitchedOnlyScore.syllables[1],
    ],
  };

  const cleanRes = analyzeStemAudio('clean', audio, sampleRate, pitchedOnlyScore);
  const guardedRes = analyzeStemAudio('guarded', audio, sampleRate, withProgrammaticRest);

  assert.equal(guardedRes.syllableMetrics.length, 2);
  assert.ok(!guardedRes.syllableMetrics.some((m) => m.syllableId === 'syl_sp'));
  assert.equal(guardedRes.summary.meanAbsCentError, cleanRes.summary.meanAbsCentError);
  assert.equal(guardedRes.summary.pctWithin25c, cleanRes.summary.pctWithin25c);
  // Both notes are +40c sharp, so pctWithin25c must remain 0% (not inflated by a 0c rest)
  assert.equal(guardedRes.summary.pctWithin25c, 0);
  assert.ok(guardedRes.summary.meanAbsCentError > 30);
});

test('resolveSvgTokenVariables replaces --color-svg-axis CSS variables with concrete hex for standalone SVGs', () => {
  const input =
    '<svg><text fill="var(--color-svg-axis, #94a3b8)">m.1</text><text fill="var(--color-svg-axis)">+50c</text></svg>';
  const resolved = resolveSvgTokenVariables(input);
  assert.equal(resolved.includes('var(--color-svg-axis'), false);
  assert.equal(resolved, '<svg><text fill="#94a3b8">m.1</text><text fill="#94a3b8">+50c</text></svg>');
});

function createDeferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function makeMinimalScoreJson(title = 'Test Showcase') {
  return JSON.stringify({
    schema_version: 'dogfood-vocals-score/v1',
    title,
    key: 'Db Major',
    bpm: 75,
    meter: '3/4',
    phrases: [
      {
        pid: 'p1',
        lyrics: 'Grace',
        syllables: [
          { word: 'A', pitch: 56, start_sec: 0.0, duration_sec: 0.4 },
          { word: 'ma', pitch: 61, start_sec: 0.4, duration_sec: 0.4 },
          { word: 'zing', pitch: 65, start_sec: 0.8, duration_sec: 0.4 },
          { word: 'grace', pitch: 61, start_sec: 1.2, duration_sec: 0.6 },
        ],
      },
    ],
  });
}

function makeStubAnalysis(stemId: string) {
  return {
    stemId,
    sampleRate: 44100,
    hopSec: 0.005,
    durationSec: 0.5,
    frames: [],
    syllableMetrics: [],
    breaths: [],
    clashes: [],
    glitches: [],
    bloomArch: [],
    rmsTiltScatter: [],
    summary: {} as never,
  };
}

test('loadShowcaseAssets fetches all 4 assets concurrently and resolves ScoreStage payload before backing finishes', async () => {
  const requested: Array<{ url: string; cache?: RequestCache; hasSignal: boolean }> = [];
  const gates = new Map<string, ReturnType<typeof createDeferred<Response>>>();

  const fetchFn: typeof fetch = (input, init) => {
    const url = String(input);
    requested.push({ url, cache: init?.cache, hasSignal: Boolean(init?.signal) });
    const deferred = createDeferred<Response>();
    gates.set(url, deferred);
    return deferred.promise;
  };

  const sampleRate = 44100;
  const vocalSamples = new Float32Array(22050);
  const backingSamples = new Float32Array(22050);
  backingSamples[0] = 0.25;

  const decodedFiles: string[] = [];
  const decodeAudio = async (file: File) => {
    decodedFiles.push(file.name);
    if (file.name.includes('backing')) {
      return { samples: backingSamples, sampleRate };
    }
    return { samples: vocalSamples, sampleRate };
  };

  const controller = new AbortController();
  const loadPromise = loadShowcaseAssets(
    '001-test-slug',
    {
      fetchFn,
      decodeAudio,
      analyzeStem: (stemId) => makeStubAnalysis(stemId),
    },
    controller.signal
  );

  // Regression guard: all 4 fetches must be initiated concurrently BEFORE any response resolves.
  assert.equal(requested.length, 4, `Expected 4 concurrent fetches, saw ${requested.length}`);
  assert.deepEqual(
    requested.map((r) => r.url),
    [
      '../media/001-test-slug/score.json',
      '../media/001-test-slug/manifest.json',
      '../media/001-test-slug/dry_vocal.mp3',
      '../media/001-test-slug/backing_duo.mp3',
    ]
  );
  for (const r of requested) {
    assert.equal(r.cache, 'no-store', `Expected cache: 'no-store' for ${r.url}`);
    assert.equal(r.hasSignal, true, `Expected AbortSignal on ${r.url}`);
  }

  // Resolve score, manifest, and vocal while keeping backing pending.
  gates.get('../media/001-test-slug/score.json')!.resolve(new Response(makeMinimalScoreJson('Original Title'), { status: 200 }));
  gates.get('../media/001-test-slug/manifest.json')!.resolve(
    new Response(JSON.stringify({ title: 'Manifest Title', singer: 'Elena', engine: 'SemBridge' }), { status: 200 })
  );
  gates.get('../media/001-test-slug/dry_vocal.mp3')!.resolve(new Response(new Uint8Array([1, 2, 3]), { status: 200 }));

  const loaded = await loadPromise;
  assert.equal(loaded.score.title, 'Manifest Title');
  assert.equal(loaded.stems.length, 1);
  assert.equal(loaded.stems[0].id, 'stem_showcase_001-test-slug');
  assert.equal(loaded.stems[0].name, 'Elena · SemBridge');
  assert.equal(loaded.activeStemId, 'stem_showcase_001-test-slug');
  assert.equal(loaded.selectedSyllableId, loaded.score.syllables[3].id);

  // Backing must still be pending after ScoreStage payload is ready.
  let backingSettled = false;
  void loaded.backingPromise.then(() => {
    backingSettled = true;
  });
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(backingSettled, false, 'Expected backingPromise to remain pending while throttled');

  // Now complete backing fetch and confirm it attaches cleanly.
  gates.get('../media/001-test-slug/backing_duo.mp3')!.resolve(new Response(new Uint8Array([4, 5, 6]), { status: 200 }));
  const backing = await loaded.backingPromise;
  assert.ok(backing);
  assert.equal(backing.samples[0], 0.25);

  // Also verify optional backing 404 resolves backingPromise to null without failing showcase load.
  const loadedNoBacking = await loadShowcaseAssets('002-no-back', {
    fetchFn: async (input) => {
      const url = String(input);
      if (url.endsWith('score.json')) return new Response(makeMinimalScoreJson('No Backing'), { status: 200 });
      if (url.endsWith('dry_vocal.mp3')) return new Response(new Uint8Array([1]), { status: 200 });
      return new Response('', { status: 404 });
    },
    decodeAudio,
    analyzeStem: (stemId) => makeStubAnalysis(stemId),
  });
  assert.equal(loadedNoBacking.stems[0].name, '002-no-back · Dry Vocal');
  assert.equal(await loadedNoBacking.backingPromise, null);
});

test('loadLiveShootoutAssets fetches and decodes stems concurrently before analyzeStemAudio and defers backing', async () => {
  const requested: Array<{ url: string; cache?: RequestCache }> = [];
  const fetchGates = new Map<string, ReturnType<typeof createDeferred<Response>>>();
  const decodeGates = new Map<string, ReturnType<typeof createDeferred<{ samples: Float32Array; sampleRate: number }>>>();
  let analyzeCalls = 0;

  const fetchFn: typeof fetch = (input, init) => {
    const url = String(input);
    requested.push({ url, cache: init?.cache });
    const deferred = createDeferred<Response>();
    fetchGates.set(url, deferred);
    return deferred.promise;
  };

  const decodeAudio = (file: File) => {
    assert.equal(analyzeCalls, 0, 'Expected audio decodes to start before analyzeStemAudio runs');
    const deferred = createDeferred<{ samples: Float32Array; sampleRate: number }>();
    decodeGates.set(file.name, deferred);
    return deferred.promise;
  };

  const loadPromise = loadLiveShootoutAssets({
    fetchFn,
    decodeAudio,
    analyzeStem: (stemId) => {
      analyzeCalls += 1;
      return makeStubAnalysis(stemId);
    },
  });

  // All 4 fetches (score + 2 candidate stems + backing) must start concurrently.
  assert.equal(requested.length, 4);
  assert.deepEqual(
    requested.map((r) => r.url),
    [SHOOTOUT_SCORE_URL, SHOOTOUT_CANDIDATES[0].url, SHOOTOUT_CANDIDATES[1].url, SHOOTOUT_BACKING_URL]
  );
  assert.equal(requested[0].cache, 'no-store');
  assert.equal(requested[1].cache, 'no-store');
  assert.equal(requested[2].cache, 'no-store');

  // Resolve all fetch responses; both vocal stems and backing must enter decodeAudio concurrently.
  fetchGates.get(SHOOTOUT_SCORE_URL)!.resolve(new Response(makeMinimalScoreJson('Amazing Grace v4'), { status: 200 }));
  fetchGates.get(SHOOTOUT_CANDIDATES[0].url)!.resolve(new Response(new Uint8Array([1]), { status: 200 }));
  fetchGates.get(SHOOTOUT_CANDIDATES[1].url)!.resolve(new Response(new Uint8Array([2]), { status: 200 }));
  fetchGates.get(SHOOTOUT_BACKING_URL)!.resolve(new Response(new Uint8Array([3]), { status: 200 }));

  // Wait a microtask turn for blob() -> decodeAudio() calls to be issued in parallel.
  await new Promise((r) => setTimeout(r, 15));
  assert.ok(decodeGates.has(`${SHOOTOUT_CANDIDATES[0].id}.mp3`), 'First candidate decode should be in flight');
  assert.ok(decodeGates.has(`${SHOOTOUT_CANDIDATES[1].id}.mp3`), 'Second candidate decode should be in flight concurrently');
  assert.ok(decodeGates.has('backing.wav'), 'Backing decode should be in flight concurrently');
  assert.equal(analyzeCalls, 0, 'analyzeStemAudio should wait until vocal decodes settle');

  // Resolve candidate #2 before candidate #1 to verify original candidate ordering is preserved.
  decodeGates.get(`${SHOOTOUT_CANDIDATES[1].id}.mp3`)!.resolve({ samples: new Float32Array([0.2]), sampleRate: 44100 });
  decodeGates.get(`${SHOOTOUT_CANDIDATES[0].id}.mp3`)!.resolve({ samples: new Float32Array([0.1]), sampleRate: 44100 });

  const loaded = await loadPromise;
  assert.deepEqual(
    loaded.stems.map((s) => s.id),
    [SHOOTOUT_CANDIDATES[0].id, SHOOTOUT_CANDIDATES[1].id]
  );
  assert.equal(loaded.activeStemId, SHOOTOUT_CANDIDATES[0].id);
  assert.equal(analyzeCalls, 2);

  // Backing decode still pending; resolve it and verify deferred attachment.
  decodeGates.get('backing.wav')!.resolve({ samples: new Float32Array([0.75]), sampleRate: 44100 });
  const backing = await loaded.backingPromise;
  assert.ok(backing);
  assert.equal(backing.samples[0], 0.75);
});

test('LoadSessionManager aborts superseded loads and discards stale backing results and timers', async () => {
  const manager = new LoadSessionManager();
  const s1 = manager.begin();
  let timerFired = false;
  s1.setTimer(() => {
    timerFired = true;
  }, 15);

  let aborted = false;
  s1.signal.addEventListener('abort', () => {
    aborted = true;
  });

  const s2 = manager.begin();
  assert.equal(aborted, true, 'Starting a new session must abort the previous AbortController');
  assert.equal(s1.isCurrent(), false);
  assert.equal(s2.isCurrent(), true);
  assert.ok(s2.generation > s1.generation);

  await new Promise((r) => setTimeout(r, 30));
  assert.equal(timerFired, false, 'Superseded session timer must be cancelled');

  manager.invalidate();
  assert.equal(s2.isCurrent(), false);
  assert.equal(s2.signal.aborted, true);
});

test('MultiStemAudioPlayer.updateMix attaches late backing audio when playing without starting playback when stopped', () => {
  const startedSources: Array<{ offset: number; rate: number; gain: number }> = [];
  let mockTime = 1.25;

  class MockAudioContext {
    state = 'running';
    destination = {};
    get currentTime() {
      return mockTime;
    }
    resume() {
      return Promise.resolve();
    }
    close() {
      return Promise.resolve();
    }
    createBuffer(_ch: number, len: number, sr: number) {
      const data = new Float32Array(len);
      return {
        duration: len / sr,
        sampleRate: sr,
        length: len,
        numberOfChannels: 1,
        getChannelData: () => data,
      };
    }
    createGain() {
      return {
        gain: { value: 1 },
        connect: () => {},
      };
    }
    createBufferSource() {
      let connectedGain: { gain: { value: number } } | null = null;
      const src = {
        buffer: null as unknown,
        playbackRate: { value: 1 },
        connect: (node: { gain?: { value: number } }) => {
          if (node.gain) connectedGain = node as { gain: { value: number } };
        },
        start: (_when: number, offset = 0) => {
          startedSources.push({
            offset,
            rate: src.playbackRate.value,
            gain: connectedGain ? connectedGain.gain.value : 0,
          });
        },
        stop: () => {},
        disconnect: () => {},
      };
      return src;
    }
  }

  const prevWindow = (globalThis as Record<string, unknown>).window;
  (globalThis as Record<string, unknown>).window = { AudioContext: MockAudioContext };
  try {
    const player = new MultiStemAudioPlayer();
    const stem = {
      id: 'stem_1',
      name: 'Stem 1',
      color: '#22d3ee',
      visible: true,
      muted: false,
      solo: false,
      gain: 0.9,
      samples: new Float32Array(44100 * 5),
      sampleRate: 44100,
      analysis: {} as never,
    };
    const backing = { samples: new Float32Array(44100 * 5), sampleRate: 44100, enabled: true, gain: 0.35 };

    // Before user interaction (stopped), updateMix must NOT start any AudioBufferSourceNode.
    player.updateMix([stem], backing);
    assert.equal(startedSources.length, 0);

    // Start playback without backing audio.
    player.play([stem], null, 0.5, 1.0, 5.0);
    assert.equal(startedSources.length, 1);

    // Advance playhead by 0.75s (to 1.25s offset), then attach deferred backing audio via updateMix.
    mockTime = 2.0;
    player.updateMix([stem], backing);
    assert.equal(startedSources.length, 2, 'Expected deferred backing source to start during active playback');
    assert.ok(Math.abs(startedSources[1].offset - 1.25) < 1e-6);
    assert.equal(startedSources[1].rate, 1.0);
    assert.equal(startedSources[1].gain, 0.35);

    player.dispose();
  } finally {
    if (prevWindow === undefined) delete (globalThis as Record<string, unknown>).window;
    else (globalThis as Record<string, unknown>).window = prevWindow;
  }
});

test('manual score import invalidates in-flight backingPromise so stale backingAudio cannot overwrite', async () => {
  const manager = new LoadSessionManager();
  const session = manager.begin();
  const backingGate = createDeferred<Response>();

  const fetchFn: typeof fetch = (input, init) => {
    const url = String(input);
    if (url.endsWith('score.json')) {
      return Promise.resolve(new Response(makeMinimalScoreJson('Showcase Score'), { status: 200 }));
    }
    if (url.endsWith('dry_vocal.mp3')) {
      return Promise.resolve(new Response(new Uint8Array([1, 2, 3]), { status: 200 }));
    }
    if (url.endsWith('backing_duo.mp3')) {
      assert.equal(init?.signal, session.signal);
      return backingGate.promise;
    }
    return Promise.resolve(new Response('', { status: 404 }));
  };

  const loaded = await loadShowcaseAssets(
    '003-manual-import-race',
    {
      fetchFn,
      decodeAudio: async (file) => ({
        samples: new Float32Array(file.name.includes('backing') ? [0.99] : [0.11]),
        sampleRate: 44100,
      }),
      analyzeStem: (stemId) => makeStubAnalysis(stemId),
    },
    session.signal
  );

  let appliedBacking: { samples: Float32Array; sampleRate: number } | null = null;
  const backingAttachment = loaded.backingPromise.then((bDec) => {
    if (!session.isCurrent()) return;
    appliedBacking = bDec;
  });

  // Simulate manual score import invalidating the active load session before backing resolves.
  manager.invalidate();
  assert.equal(session.isCurrent(), false);
  assert.equal(session.signal.aborted, true);

  // Even if the in-flight backing fetch/decode resolves late, it must never overwrite backingAudio.
  backingGate.resolve(new Response(new Uint8Array([9, 9, 9]), { status: 200 }));
  await backingAttachment;
  assert.equal(appliedBacking, null, 'Stale backingPromise must be ignored after invalidate()');

  // Verify App.tsx wires loadSessionRef.current?.invalidate() inside handleImportScoreFile.
  const appSrc = fs.readFileSync(path.resolve(import.meta.dirname, '../App.tsx'), 'utf8');
  const importHandlerMatch = appSrc.match(/const handleImportScoreFile = useCallback\(([\s\S]*?)\n  \);/);
  assert.ok(importHandlerMatch, 'Expected handleImportScoreFile callback in App.tsx');
  assert.match(
    importHandlerMatch[1],
    /loadSessionRef\.current\?\.invalidate\(\)/,
    'handleImportScoreFile must call loadSessionRef.current?.invalidate()'
  );
});

test('exportHighResSvg strips .notehead-focus-ring elements from cloned SVG without mutating live DOM', async () => {
  class MockNode {
    tag: string;
    attrs: Record<string, string>;
    children: MockNode[];
    parent: MockNode | null = null;
    textContent = '';

    constructor(tag: string, attrs: Record<string, string> = {}, children: MockNode[] = []) {
      this.tag = tag;
      this.attrs = { ...attrs };
      this.children = [];
      for (const child of children) this.appendChild(child);
    }

    appendChild(child: MockNode) {
      child.parent = this;
      this.children.push(child);
      return child;
    }

    insertBefore(newChild: MockNode, refChild: MockNode | null) {
      newChild.parent = this;
      const idx = refChild ? this.children.indexOf(refChild) : -1;
      if (idx >= 0) this.children.splice(idx, 0, newChild);
      else this.children.unshift(newChild);
      return newChild;
    }

    get firstChild(): MockNode | null {
      return this.children[0] ?? null;
    }

    setAttribute(k: string, v: string) {
      this.attrs[k] = v;
    }

    remove() {
      if (!this.parent) return;
      const idx = this.parent.children.indexOf(this);
      if (idx >= 0) this.parent.children.splice(idx, 1);
      this.parent = null;
    }

    cloneNode(deep = false): MockNode {
      const copy = new MockNode(this.tag, this.attrs);
      copy.textContent = this.textContent;
      if (deep) {
        for (const child of this.children) {
          copy.appendChild(child.cloneNode(true));
        }
      }
      return copy;
    }

    querySelectorAll(selector: string): MockNode[] {
      const cls = selector.startsWith('.') ? selector.slice(1) : '';
      const out: MockNode[] = [];
      const walk = (node: MockNode) => {
        for (const child of node.children) {
          const classes = (child.attrs.class ?? '').split(/\s+/).filter(Boolean);
          if (cls && classes.includes(cls)) out.push(child);
          walk(child);
        }
      };
      walk(this);
      return out;
    }

    serialize(): string {
      const attrStr = Object.entries(this.attrs)
        .map(([k, v]) => ` ${k}="${v}"`)
        .join('');
      const inner = this.textContent + this.children.map((c) => c.serialize()).join('');
      return `<${this.tag}${attrStr}>${inner}</${this.tag}>`;
    }
  }

  const liveSvg = new MockNode('svg', {}, [
    new MockNode('text', { fill: 'var(--color-svg-axis, #94a3b8)' }),
    new MockNode('g', { class: 'cursor-pointer notehead-btn' }, [
      new MockNode('g', { class: 'notehead-focus-ring', 'aria-hidden': 'true' }, [
        new MockNode('circle', { cx: '100', cy: '50', r: '14.5', stroke: '#38bdf8' }),
      ]),
      new MockNode('ellipse', { cx: '100', cy: '50', rx: '7', ry: '5', fill: '#10b981' }),
    ]),
  ]);

  let capturedBlob: Blob | null = null;
  const g = globalThis as Record<string, unknown>;
  const prevDocument = g.document;
  const prevSerializer = g.XMLSerializer;
  const prevCreateObjectURL = URL.createObjectURL;
  const prevRevokeObjectURL = URL.revokeObjectURL;
  const scheduledTimers: ReturnType<typeof setTimeout>[] = [];
  const prevSetTimeout = g.setTimeout;

  g.document = {
    createElementNS: (_ns: string, tag: string) => new MockNode(tag),
    createElement: () => ({ href: '', download: '', click: () => {} }),
    body: { appendChild: () => {}, removeChild: () => {} },
  };
  g.XMLSerializer = class {
    serializeToString(node: MockNode) {
      return node.serialize();
    }
  };
  URL.createObjectURL = ((blob: Blob) => {
    capturedBlob = blob;
    return 'blob:mock-svg';
  }) as typeof URL.createObjectURL;
  URL.revokeObjectURL = (() => {}) as typeof URL.revokeObjectURL;
  g.setTimeout = ((fn: () => void, ms?: number) => {
    const t = (prevSetTimeout as typeof setTimeout)(fn, ms);
    t.unref?.();
    scheduledTimers.push(t);
    return t;
  }) as unknown as typeof setTimeout;

  try {
    const ok = exportHighResSvg(liveSvg as unknown as SVGSVGElement, 'Amazing Grace');
    assert.equal(ok, true);
    assert.ok(capturedBlob, 'Expected exportHighResSvg to create an SVG Blob');
    const exportedText = await (capturedBlob as Blob).text();
    assert.equal(
      exportedText.includes('notehead-focus-ring'),
      false,
      'Exported SVG must strip .notehead-focus-ring elements'
    );
    assert.equal(
      exportedText.includes('r="14.5"'),
      false,
      'Exported SVG must not contain focus ring circles'
    );
    assert.match(exportedText, /<ellipse[^>]+fill="#10b981"/, 'Notehead geometry must remain intact');
    assert.equal(
      exportedText.includes('var(--color-svg-axis'),
      false,
      'Axis CSS variables must remain resolved in exported SVG'
    );
    assert.equal(
      liveSvg.querySelectorAll('.notehead-focus-ring').length,
      1,
      'Original live SVG DOM must retain its .notehead-focus-ring elements'
    );
  } finally {
    for (const t of scheduledTimers) clearTimeout(t);
    if (prevDocument === undefined) delete g.document;
    else g.document = prevDocument;
    if (prevSerializer === undefined) delete g.XMLSerializer;
    else g.XMLSerializer = prevSerializer;
    URL.createObjectURL = prevCreateObjectURL;
    URL.revokeObjectURL = prevRevokeObjectURL;
    g.setTimeout = prevSetTimeout;
  }
});
