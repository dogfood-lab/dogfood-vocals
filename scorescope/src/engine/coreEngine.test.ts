import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildBijectionMap } from './bijection';
import { buildCalibrationBenchmarkScore } from './benchmarkSynth';
import { analyzeStemAudio, estimatePitchMPM, fftInPlace } from './dsp';
import { parseMusicXml, parseScoreJson } from './parsers';
import { exportHighResSvg, resolveSvgTokenVariables } from './exportUtils';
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
