export type ClefType = 'treble' | 'treble8vb' | 'bass';
export type ZoomPreset = '4bars' | '8bars' | 'full';
export type ConsonanceRole =
  | 'root'
  | 'third'
  | 'fifth'
  | 'extension'
  | 'passing'
  | 'clash'
  | 'unvoiced';
export interface ChordEvent {
  start_sec: number;
  end_sec: number;
  symbol: string;
  name?: string;
  bass_midi: number;
  voicing_midis: number[];
  start_phi?: number;
  end_phi?: number;
}
export interface SyllableNote {
  id: string;
  pid: string | number;
  index: number;
  word: string;
  syl_text: string;
  bar: number;
  beat: number;
  duration_beats: number;
  start_sec: number;
  duration_sec: number;
  pitch: number; // MIDI note number
  stress: number;
  phi_start: number; // Continuous global beat phase
  phi_end: number;
  tieStart?: boolean;
  tieEnd?: boolean;
  hasCodaConsonant?: boolean;
  codaPhoneme?: string;
  hasPreConsonant?: boolean;
  isDiphthong?: boolean;
}
export interface Phrase {
  pid: string | number;
  lyrics: string;
  syllables: SyllableNote[];
}
export interface ScoreData {
  title: string;
  key: string;
  bpm: number;
  time_signature: string;
  beatsPerBar: number;
  beatUnit: number;
  chords: ChordEvent[];
  phrases: Phrase[];
  syllables: SyllableNote[]; // Flattened sorted list
  totalBeats: number;
  totalDurationSec: number;
  startBar: number;
  endBar: number;
}
export interface BijectionAnchor {
  phi: number;
  t: number;
  x: number;
  bar?: number;
  beat?: number;
  label?: string;
}
export interface BijectionMap {
  anchors: BijectionAnchor[];
  leftMarginPx: number;
  rightMarginPx: number;
  totalWidthPx: number;
  pixelsPerBeat: number;
  phiMin: number;
  phiMax: number;
  tMin: number;
  tMax: number;
  phiToX: (phi: number) => number;
  xToPhi: (x: number) => number;
  phiToTime: (phi: number) => number;
  timeToPhi: (t: number) => number;
  timeToX: (t: number) => number;
  xToTime: (x: number) => number;
  bpmAtPhi: (phi: number) => number;
}
export interface FrameAnalysis {
  timeSec: number;
  f0Hz: number; // 0 if unvoiced
  midiFloat: number; // 0 if unvoiced
  clarity: number; // 0..1 MPM peak clarity
  isVoiced: boolean;
  centError: number; // Relative to active target syllable (clamped/NaN if no note)
  vibratoExtentCents: number; // Instantaneous ±A_vib(t) in cents (4.2-8.2 Hz)
  rmsDb: number;
  vowelBandRmsDb: number; // 250-2200 Hz
  lowBandDb: number; // 50-1000 Hz
  highBandDb: number; // 1000-5000 Hz
  spectralTiltAlpha: number; // highBandDb - lowBandDb (1-5kHz vs 50-1000Hz)
  h1MinusH2Db: number; // Voice-source breathiness/closure proxy
  ringDb: number; // Singer's Formant Ring 2.4-3.4 kHz
  glareDb: number; // Metallic Vocoder Glare 3.6-6.0 kHz
  fricativeDb: number; // Fricative energy 4.2-12 kHz
  consonanceRole: ConsonanceRole;
  activeChordSymbol: string;
  activeSyllableId: string | null;
}
export interface BreathEvent {
  id: string;
  startSec: number;
  endSec: number;
  durationMs: number;
  peakDb: number;
  glottalGapMs: number;
  precedingSyllableId: string | null;
  followingSyllableId: string | null;
}
export interface ClashEvent {
  id: string;
  startSec: number;
  endSec: number;
  durationMs: number;
  chordSymbol: string;
  performedMidi: number;
  clashingChordMidi: number;
  intervalSemitones: number; // 1 (m2) or 11 (M7)
  syllableId: string | null;
}
export interface SyllableMetrics {
  syllableId: string;
  bar: number;
  beat: number;
  sylText: string;
  word: string;
  targetMidi: number;
  meanPerformedMidi: number;
  meanCentError: number;
  absCentError: number;
  centAccuracyClass: 'accurate' | 'marginal' | 'out_of_tune';
  jiTargetCents: number | null;
  jiLabel: string | null;
  vibratoExtentCents: number;
  vibratoRateHz: number;
  vibratoBloomRatio: number; // Late extent / early extent
  preConsonantLeadMs: number; // [C_on -> V_on] ms before beat
  pCenterDeltaMs: number; // Δt_vowel vs nominal beat/chord strike
  hasDiphthongOffglide: boolean;
  vowelNucleusFraction: number; // 0..1
  codaCvrDb: number | null; // Coda consonant vs vowel RMS dB
  codaDropped: boolean; // Flagged if < -27.5 dB on coda syllable
  meanVowelRmsDb: number;
  meanSpectralTiltAlpha: number;
  meanH1MinusH2Db: number;
  meanRingDb: number;
  meanGlareDb: number;
  ringMinusGlareDb: number;
  dominantConsonance: ConsonanceRole;
  hasSustainedClash: boolean;
  localBpm: number;
}
export interface BloomBin {
  pctCenter: number; // 2.5, 7.5, ... 97.5
  meanVibratoCents: number;
  sampleCount: number;
}
export interface ScatterPoint {
  vowelRmsDb: number;
  spectralTiltAlpha: number;
  syllableId: string | null;
  timeSec: number;
}
export type GlitchMarkerKind =
  | 'hiccup'
  | 'click'
  | 'chirp'
  | 'cpps_over_periodic'
  | 'cpps_periodicity_drop'
  | 'octave_jump_glitch';
export interface GlitchMarker {
  id: string;
  kind: GlitchMarkerKind;
  timeSec: number;
  magnitude: number;
  label: string;
}
export interface StemSummary {
  meanAbsCentError: number;
  pctWithin25c: number;
  meanVibratoExtentCents: number;
  meanVibratoRateHz: number;
  vibratoBloomIndex: number; // Late (60-90%) minus Early (0-25%) vibrato cents
  rmsTiltPearsonR: number;
  rmsTiltSlope: number;
  rmsTiltIntercept: number;
  meanRingDb: number;
  meanGlareDb: number;
  meanRingMinusGlareDb: number;
  meanH1MinusH2Db: number;
  meanPCenterDeltaMs: number;
  droppedCodaCount: number;
  codaTotalCount: number;
  breathCount: number;
  sustainedClashCount: number;
  hiccupCount: number;
  clickCount: number;
  cpps_median_db: number | null;
  cpps_p95_db: number | null;
  cppsOverPeriodicCount: number;
  cppsPeriodicityDropCount: number;
  octaveJumpCount: number;
  glareToWarmthDb: number | null;
  phraseDynamicRangeDb: number | null;
  vibratoMedianRateHz: number | null;
  vibratoMedianExtentCents: number | null;
  vibratoDelayedOnsetRatio: number | null;
  vibratoVerdict: 'CONTROLLED_BLOOM' | 'TOO_WIDE_WOBBLE' | 'STRAIGHT_FLAT' | 'IRREGULAR';
  studioScorecard: StudioScorecard;
}
export type StudioReadinessVerdict = 'STUDIO_READY' | 'NEEDS_POLISH' | 'FAIL';
export interface StudioScorecard {
  glitchHealth0To100: number;
  vibratoScore0To100: number;
  expressionScore0To100: number;
  compositeScore0To100: number;
  overallVerdict: StudioReadinessVerdict;
  actionItems: string[];
}
export interface StemAnalysis {
  stemId: string;
  sampleRate: number;
  hopSec: number;
  durationSec: number;
  frames: FrameAnalysis[];
  syllableMetrics: SyllableMetrics[];
  breaths: BreathEvent[];
  clashes: ClashEvent[];
  glitches: GlitchMarker[];
  bloomArch: BloomBin[];
  rmsTiltScatter: ScatterPoint[];
  summary: StemSummary;
}
export interface StemTrack {
  id: string;
  name: string;
  color: string;
  visible: boolean;
  muted: boolean;
  solo: boolean;
  gain: number;
  samples: Float32Array;
  sampleRate: number;
  analysis: StemAnalysis;
}
export interface LensVisibility {
  lens1Vernier: boolean;
  lens2Prosody: boolean;
  lens3Spectral: boolean;
  lens4Consonance: boolean;
  lens5Portraits: boolean;
  showJustIntonation: boolean;
  showStaffF0Overlay: boolean;
  showVibratoRibbon: boolean;
}
export interface MetrologyReceipt {
  instrument: string;
  exportedAtIso: string;
  score: {
    title: string;
    key: string;
    bpm: number;
    time_signature: string;
    syllableCount: number;
    chordCount: number;
    durationSec: number;
  };
  bijectionAnchors: BijectionAnchor[];
  stems: Array<{
    id: string;
    name: string;
    sampleRate: number;
    summary: StemSummary;
    breaths: BreathEvent[];
    clashes: ClashEvent[];
    syllableMetrics: SyllableMetrics[];
  }>;
}
