import { ClefType, ConsonanceRole, ChordEvent } from './types';
export const NOTE_NAMES_FLAT = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'];
export const NOTE_NAMES_SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
export interface KeySignatureInfo {
  key: string;
  fifths: number; // negative = flats, positive = sharps
  useFlats: boolean;
  accidentals: Array<{ letter: string; stepIndex: number; alter: -1 | 1 }>;
  alterMap: Record<number, number>; // diatonic step (0=C..6=B) -> -1 | 0 | 1
}
// Order of flats: B E A D G C F (diatonic indices: 6, 2, 5, 1, 4, 0, 3)
const FLAT_ORDER = [
  { letter: 'B', stepIndex: 6 },
  { letter: 'E', stepIndex: 2 },
  { letter: 'A', stepIndex: 5 },
  { letter: 'D', stepIndex: 1 },
  { letter: 'G', stepIndex: 4 },
  { letter: 'C', stepIndex: 0 },
  { letter: 'F', stepIndex: 3 },
];
// Order of sharps: F C G D A E B (diatonic indices: 3, 0, 4, 1, 5, 2, 6)
const SHARP_ORDER = [
  { letter: 'F', stepIndex: 3 },
  { letter: 'C', stepIndex: 0 },
  { letter: 'G', stepIndex: 4 },
  { letter: 'D', stepIndex: 1 },
  { letter: 'A', stepIndex: 5 },
  { letter: 'E', stepIndex: 2 },
  { letter: 'B', stepIndex: 6 },
];
const KEY_TO_FIFTHS: Record<string, number> = {
  C: 0, Am: 0,
  G: 1, Em: 1,
  D: 2, Bm: 2,
  A: 3, 'F#m': 3,
  E: 4, 'C#m': 4,
  B: 5, 'G#m': 5,
  'F#': 6, 'D#m': 6,
  'C#': 7, 'A#m': 7,
  F: -1, Dm: -1,
  Bb: -2, Gm: -2,
  Eb: -3, Cm: -3,
  Ab: -4, Fm: -4,
  Db: -5, Bbm: -5,
  Gb: -6, Ebm: -6,
  Cb: -7, Abm: -7,
};
export function parseKeySignature(keyStr: string): KeySignatureInfo {
  const cleaned = keyStr
    .replace(/\s*major/i, '')
    .replace(/\s*minor/i, 'm')
    .replace('♭', 'b')
    .replace('♯', '#')
    .trim();
  const fifths = KEY_TO_FIFTHS[cleaned] ?? 0;
  const useFlats = fifths < 0;
  const alterMap: Record<number, number> = { 0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0 };
  const accidentals: Array<{ letter: string; stepIndex: number; alter: -1 | 1 }> = [];
  if (fifths < 0) {
    for (let i = 0; i < Math.abs(fifths); i++) {
      const item = FLAT_ORDER[i];
      alterMap[item.stepIndex] = -1;
      accidentals.push({ ...item, alter: -1 });
    }
  } else if (fifths > 0) {
    for (let i = 0; i < fifths; i++) {
      const item = SHARP_ORDER[i];
      alterMap[item.stepIndex] = 1;
      accidentals.push({ ...item, alter: 1 });
    }
  }
  return { key: cleaned || 'C', fifths, useFlats, accidentals, alterMap };
}
export function midiToFreq(midi: number): number {
  return 440 * Math.pow(2, (midi - 69) / 12);
}
export function freqToMidi(freq: number): number {
  if (freq <= 0) return 0;
  return 69 + 12 * Math.log2(freq / 440);
}
export function midiToNoteName(midi: number, useFlats = true): string {
  const rounded = Math.round(midi);
  const pc = ((rounded % 12) + 12) % 12;
  const oct = Math.floor(rounded / 12) - 1;
  const names = useFlats ? NOTE_NAMES_FLAT : NOTE_NAMES_SHARP;
  return `${names[pc]}${oct}`;
}
// Pitch class -> diatonic step (C=0, D=1, E=2, F=3, G=4, A=5, B=6) + accidental (-1, 0, 1)
const PC_TO_DIATONIC_FLAT: Array<[number, number]> = [
  [0, 0],  // C
  [1, -1], // Db
  [1, 0],  // D
  [2, -1], // Eb
  [2, 0],  // E
  [3, 0],  // F
  [4, -1], // Gb
  [4, 0],  // G
  [5, -1], // Ab
  [5, 0],  // A
  [6, -1], // Bb
  [6, 0],  // B
];
const PC_TO_DIATONIC_SHARP: Array<[number, number]> = [
  [0, 0], // C
  [0, 1], // C#
  [1, 0], // D
  [1, 1], // D#
  [2, 0], // E
  [3, 0], // F
  [3, 1], // F#
  [4, 0], // G
  [4, 1], // G#
  [5, 0], // A
  [5, 1], // A#
  [6, 0], // B
];
/**
 * Computes the diatonic staff step relative to C4 (Middle C = 0).
 * For example: C4=0, D4=1, E4=2, F4=3, G4=4, A4=5, B4=6, C5=7.
 * Also returns whether a displayed accidental ('flat' | 'sharp' | 'natural' | null) is required given the key signature.
 */
export function midiToStaffPosition(
  midi: number,
  keyInfo: KeySignatureInfo,
  clef: ClefType
): { staffStep: number; accidental: 'flat' | 'sharp' | 'natural' | null } {
  // Shift display pitch by +12 for treble8vb (sounding octave below written)
  const displayMidi = clef === 'treble8vb' ? midi + 12 : midi;
  const rounded = Math.round(displayMidi);
  const pc = ((rounded % 12) + 12) % 12;
  const octave = Math.floor(rounded / 12) - 1;
  const [stepInOctave, alter] = keyInfo.useFlats
    ? PC_TO_DIATONIC_FLAT[pc]
    : PC_TO_DIATONIC_SHARP[pc];
  const keyAlter = keyInfo.alterMap[stepInOctave] ?? 0;
  let accidental: 'flat' | 'sharp' | 'natural' | null = null;
  if (alter !== keyAlter) {
    if (alter === -1) accidental = 'flat';
    else if (alter === 1) accidental = 'sharp';
    else accidental = 'natural';
  }
  // Absolute diatonic index where C4 = 28 (4*7 + 0)
  const absDiatonic = octave * 7 + stepInOctave;
  // Reference bottom line of the 5-line staff:
  // Treble (and Treble 8vb written): bottom line is E4 = 4*7 + 2 = 30
  // Bass: bottom line is G2 = 2*7 + 4 = 18
  const bottomLineDiatonic = clef === 'bass' ? 18 : 30;
  const staffStep = absDiatonic - bottomLineDiatonic;
  return { staffStep, accidental };
}
/**
 * Continuous fractional staff step for plotting F0(t) trajectories smoothly directly over staff pitch space.
 * Maps fractional MIDI linearly between neighboring diatonic pitches so the trace passes right through notehead centers.
 */
export function continuousMidiToStaffStep(
  midiFloat: number,
  keyInfo: KeySignatureInfo,
  clef: ClefType
): number {
  const floorMidi = Math.floor(midiFloat);
  const frac = midiFloat - floorMidi;
  const s0 = midiToStaffPosition(floorMidi, keyInfo, clef).staffStep;
  const s1 = midiToStaffPosition(floorMidi + 1, keyInfo, clef).staffStep;
  // When consecutive semitones share a diatonic step (e.g. D and Db), interpolate subtly by 0.5 step
  if (s0 === s1) {
    return s0 + frac * 0.5;
  }
  return s0 + frac * (s1 - s0);
}
/**
 * Key signature flat/sharp staffStep positions (0 = bottom line, 8 = top line)
 */
export function getKeySigAccidentalSteps(keyInfo: KeySignatureInfo, clef: ClefType): number[] {
  // Treble flats (B4, E5, A4, D5, G4, C5, F4) -> staffSteps relative to E4=0: [4, 7, 3, 6, 2, 5, 1]
  // Bass flats (B2, E3, A2, D3, G2, C3, F2) -> staffSteps relative to G2=0: [2, 5, 1, 4, 0, 3, -1]
  const trebleFlats = [4, 7, 3, 6, 2, 5, 1];
  const bassFlats = [2, 5, 1, 4, 0, 3, -1];
  // Treble sharps (F5, C5, G5, D5, A4, E5, B4) -> [8, 5, 9, 6, 3, 7, 4]
  const trebleSharps = [8, 5, 9, 6, 3, 7, 4];
  // Bass sharps (F3, C3, G3, D3, A2, E3, B2) -> [6, 3, 7, 4, 1, 5, 2]
  const bassSharps = [6, 3, 7, 4, 1, 5, 2];
  const count = Math.abs(keyInfo.fifths);
  if (keyInfo.fifths < 0) {
    return (clef === 'bass' ? bassFlats : trebleFlats).slice(0, count);
  }
  return (clef === 'bass' ? bassSharps : trebleSharps).slice(0, count);
}
export interface JustIntonationTick {
  label: string;
  shortLabel: string;
  cents: number;
  semitoneFromRoot: number;
  ratio: string;
}
/**
 * Exact Just Intonation harmonic ticks relative to active chord root.
 * Matches the instrument metrology specification:
 * - Pure Major 3rd: -13.7c (5/4)
 * - Pure Perfect 5th: +2.0c (3/2)
 * - Minor 3rd reference: -15.6c (harmonic/inverted JI reference)
 * - Harmonic 7th: -31.2c (7/4)
 */
export const JI_REFERENCE_TICKS: JustIntonationTick[] = [
  { label: 'Pure 5th (3:2)', shortLabel: 'P5 +2.0c', cents: 2.0, semitoneFromRoot: 7, ratio: '3:2' },
  { label: 'Pure Maj 3rd (5:4)', shortLabel: 'M3 -13.7c', cents: -13.7, semitoneFromRoot: 4, ratio: '5:4' },
  { label: 'Min 3rd Ref', shortLabel: 'm3 -15.6c', cents: -15.6, semitoneFromRoot: 3, ratio: '6:5' },
  { label: 'Harmonic 7th (7:4)', shortLabel: 'H7 -31.2c', cents: -31.2, semitoneFromRoot: 10, ratio: '7:4' },
];
export function getJustIntonationTarget(
  noteMidi: number,
  chord: ChordEvent | null
): { cents: number; label: string } | null {
  if (!chord) return null;
  const rootPc = parseChordRootPc(chord.symbol, chord.bass_midi);
  const notePc = ((Math.round(noteMidi) % 12) + 12) % 12;
  const interval = ((notePc - rootPc) % 12 + 12) % 12;
  if (interval === 0) return { cents: 0, label: 'Root 0.0c' };
  const tick = JI_REFERENCE_TICKS.find((t) => t.semitoneFromRoot === interval);
  if (tick) return { cents: tick.cents, label: tick.shortLabel };
  if (interval === 5) return { cents: -2.0, label: 'P4 -2.0c' };
  return null;
}
const ROOT_LETTER_TO_PC: Record<string, number> = {
  C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11,
};
export function parseChordRootPc(symbol: string, fallbackBassMidi: number): number {
  const m = symbol.trim().match(/^([A-G])([#b♯♭])?/);
  if (!m) return ((fallbackBassMidi % 12) + 12) % 12;
  let pc = ROOT_LETTER_TO_PC[m[1]] ?? 0;
  if (m[2] === '#' || m[2] === '♯') pc = (pc + 1) % 12;
  if (m[2] === 'b' || m[2] === '♭') pc = (pc + 11) % 12;
  return pc;
}
export function getChordPitchClasses(chord: ChordEvent): number[] {
  const pcs = new Set<number>();
  if (typeof chord.bass_midi === 'number' && chord.bass_midi > 0) {
    pcs.add(((Math.round(chord.bass_midi) % 12) + 12) % 12);
  }
  if (Array.isArray(chord.voicing_midis)) {
    for (const m of chord.voicing_midis) {
      pcs.add(((Math.round(m) % 12) + 12) % 12);
    }
  }
  if (pcs.size === 0) {
    const rootPc = parseChordRootPc(chord.symbol, 60);
    const isMinor = /^[A-G][#b]?m(?!aj)/i.test(chord.symbol);
    pcs.add(rootPc);
    pcs.add((rootPc + (isMinor ? 3 : 4)) % 12);
    pcs.add((rootPc + 7) % 12);
    if (/7/.test(chord.symbol)) {
      pcs.add((rootPc + (/maj7/i.test(chord.symbol) ? 11 : 10)) % 12);
    }
  }
  return Array.from(pcs);
}
/**
 * Classifies performed instantaneous F0 (as fractional MIDI) against an active accompaniment chord.
 * Distinguishes Root, 3rd, 5th, Extension, Passing tone, and Minor-2nd/Major-7th Clash.
 */
export function evaluateVerticalConsonance(
  performedMidi: number,
  chord: ChordEvent | null
): { role: ConsonanceRole; clashingPc: number | null; intervalSemitones: number } {
  if (!chord || performedMidi <= 0) {
    return { role: 'unvoiced', clashingPc: null, intervalSemitones: 0 };
  }
  const rootPc = parseChordRootPc(chord.symbol, chord.bass_midi);
  const chordPcs = getChordPitchClasses(chord);
  // Measure continuous semitone distance to nearest chord pitch class
  const notePcFloat = ((performedMidi % 12) + 12) % 12;
  let minChordDist = 12;
  let nearestChordPc = rootPc;
  for (const pc of chordPcs) {
    let d = Math.abs(notePcFloat - pc);
    if (d > 6) d = 12 - d;
    if (d < minChordDist) {
      minChordDist = d;
      nearestChordPc = pc;
    }
  }
  // Within ±45 cents of an active chord tone -> consonant chord member
  if (minChordDist <= 0.45) {
    const rel = ((nearestChordPc - rootPc) % 12 + 12) % 12;
    if (rel === 0) return { role: 'root', clashingPc: null, intervalSemitones: 0 };
    if (rel === 3 || rel === 4) return { role: 'third', clashingPc: null, intervalSemitones: rel };
    if (rel === 7) return { role: 'fifth', clashingPc: null, intervalSemitones: 7 };
    return { role: 'extension', clashingPc: null, intervalSemitones: rel };
  }
  // Check for minor-2nd (1 semitone) or major-7th (11 semitones) clash against any chord tone
  // i.e., distance between 0.55 and 1.45 semitones from any chord pitch class
  for (const pc of chordPcs) {
    let rawDiff = ((notePcFloat - pc) % 12 + 12) % 12;
    if (rawDiff >= 0.55 && rawDiff <= 1.45) {
      return { role: 'clash', clashingPc: pc, intervalSemitones: 1 };
    }
    if (rawDiff >= 10.55 && rawDiff <= 11.45) {
      return { role: 'clash', clashingPc: pc, intervalSemitones: 11 };
    }
  }
  // Otherwise non-clashing diatonic passing/neighbor tone (e.g., major 2nd / 6th / 4th)
  return { role: 'passing', clashingPc: null, intervalSemitones: 2 };
}
export function classifyCentAccuracy(absCents: number): 'accurate' | 'marginal' | 'out_of_tune' {
  if (absCents <= 25) return 'accurate';
  if (absCents <= 50) return 'marginal';
  return 'out_of_tune';
}
export function accuracyColorHex(absCents: number): string {
  if (absCents <= 25) return '#10b981'; // emerald
  if (absCents <= 50) return '#f59e0b'; // amber
  return '#ef4444'; // crimson
}
