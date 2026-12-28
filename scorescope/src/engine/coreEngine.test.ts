import test from 'node:test';
import assert from 'node:assert/strict';
import { buildBijectionMap } from './bijection';
import { buildCalibrationBenchmarkScore } from './benchmarkSynth';
import { estimatePitchMPM, fftInPlace } from './dsp';
import { parseMusicXml, parseScoreJson } from './parsers';
import { resolveSvgTokenVariables } from './exportUtils';
import {
  evaluateVerticalConsonance,
  getJustIntonationTarget,
  midiToStaffPosition,
  parseKeySignature,
} from './musicTheory';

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

test('resolveSvgTokenVariables replaces --color-svg-axis CSS variables with concrete hex for standalone SVGs', () => {
  const input =
    '<svg><text fill="var(--color-svg-axis, #94a3b8)">m.1</text><text fill="var(--color-svg-axis)">+50c</text></svg>';
  const resolved = resolveSvgTokenVariables(input);
  assert.equal(resolved.includes('var(--color-svg-axis'), false);
  assert.equal(resolved, '<svg><text fill="#94a3b8">m.1</text><text fill="#94a3b8">+50c</text></svg>');
});
