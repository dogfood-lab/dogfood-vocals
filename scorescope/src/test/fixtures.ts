import { buildBijectionMap } from '../engine/bijection';
import { buildCalibrationBenchmarkScore } from '../engine/benchmarkSynth';
import type {
  BijectionMap,
  FrameAnalysis,
  LensVisibility,
  ScoreData,
  StemTrack,
  SyllableMetrics,
} from '../engine/types';

export const DEFAULT_LENSES: LensVisibility = {
  lens1Vernier: true,
  lens2Prosody: true,
  lens3Spectral: true,
  lens4Consonance: true,
  lens5Portraits: true,
  showJustIntonation: true,
  showStaffF0Overlay: true,
  showVibratoRibbon: true,
};

export function createFixtureScoreAndBijection(): {
  score: ScoreData;
  bijection: BijectionMap;
} {
  const score = buildCalibrationBenchmarkScore();
  const bijection = buildBijectionMap(score, '8bars', 1120);
  return { score, bijection };
}

export function createFixtureStem(
  score: ScoreData,
  overrides: {
    id?: string;
    name?: string;
    color?: string;
    visible?: boolean;
    muted?: boolean;
    solo?: boolean;
    gain?: number;
    verdict?: 'STUDIO_READY' | 'NEEDS_POLISH' | 'FAIL';
    meanCentError?: number;
  } = {},
): StemTrack {
  const id = overrides.id ?? 'stem_human';
  const meanErr = overrides.meanCentError ?? -4.5;
  const absErr = Math.abs(meanErr);
  const verdict = overrides.verdict ?? 'STUDIO_READY';

  const hopSec = 0.05;
  const frameCount = Math.max(10, Math.ceil(score.totalDurationSec / hopSec));
  const frames: FrameAnalysis[] = Array.from({ length: frameCount }, (_, i) => {
    const timeSec = i * hopSec;
    const activeSyl =
      score.syllables.find((s) => timeSec >= s.start_sec && timeSec <= s.start_sec + s.duration_sec) ??
      null;
    const isVoiced = activeSyl !== null;
    return {
      timeSec,
      f0Hz: isVoiced ? 277.2 : 0,
      midiFloat: isVoiced ? activeSyl.pitch + meanErr / 100 : 0,
      clarity: isVoiced ? 0.94 : 0.1,
      isVoiced,
      centError: isVoiced ? meanErr : Number.NaN,
      vibratoExtentCents: isVoiced ? 22 : 0,
      rmsDb: isVoiced ? -16 : -54,
      vowelBandRmsDb: isVoiced ? -18 : -56,
      lowBandDb: -14,
      highBandDb: -25,
      spectralTiltAlpha: -11,
      h1MinusH2Db: 3.5,
      ringDb: -26,
      glareDb: -42,
      fricativeDb: -48,
      consonanceRole: isVoiced ? 'root' : 'unvoiced',
      activeChordSymbol: score.chords[0]?.symbol ?? 'Db',
      activeSyllableId: activeSyl?.id ?? null,
    };
  });

  const syllableMetrics: SyllableMetrics[] = score.syllables.map((s, idx) => ({
    syllableId: s.id,
    bar: s.bar,
    beat: s.beat,
    sylText: s.syl_text,
    word: s.word,
    targetMidi: s.pitch,
    meanPerformedMidi: s.pitch + meanErr / 100,
    meanCentError: meanErr + (idx % 2 === 0 ? 0 : 3),
    absCentError: absErr + (idx % 2 === 0 ? 0 : 3),
    centAccuracyClass: absErr <= 25 ? 'accurate' : absErr <= 50 ? 'marginal' : 'out_of_tune',
    jiTargetCents: idx % 2 === 0 ? -13.7 : null,
    jiLabel: idx % 2 === 0 ? 'M3 (-14c)' : null,
    vibratoExtentCents: 24.2,
    vibratoRateHz: 5.5,
    vibratoBloomRatio: 1.65,
    preConsonantLeadMs: 42,
    pCenterDeltaMs: -12,
    hasDiphthongOffglide: idx % 3 === 0,
    vowelNucleusFraction: 0.78,
    codaCvrDb: s.hasCodaConsonant ? -18.5 : null,
    codaDropped: false,
    meanVowelRmsDb: -16.4,
    meanSpectralTiltAlpha: -10.8,
    meanH1MinusH2Db: 3.2,
    meanRingDb: -26.0,
    meanGlareDb: -42.5,
    ringMinusGlareDb: 16.5,
    dominantConsonance: idx === 1 ? 'passing' : 'root',
    hasSustainedClash: idx === 2 && verdict === 'FAIL',
    localBpm: score.bpm,
  }));

  return {
    id,
    name: overrides.name ?? 'Coupled Human-Physics Ref',
    color: overrides.color ?? '#22d3ee',
    visible: overrides.visible ?? true,
    muted: overrides.muted ?? false,
    solo: overrides.solo ?? false,
    gain: overrides.gain ?? 0.9,
    samples: new Float32Array(256),
    sampleRate: 44100,
    analysis: {
      stemId: id,
      sampleRate: 44100,
      hopSec,
      durationSec: score.totalDurationSec,
      frames,
      syllableMetrics,
      breaths: [
        {
          id: `${id}_br_1`,
          startSec: 1.1,
          endSec: 1.35,
          durationMs: 250,
          peakDb: -28,
          glottalGapMs: 65,
          precedingSyllableId: score.syllables[0]?.id ?? null,
          followingSyllableId: score.syllables[1]?.id ?? null,
        },
      ],
      clashes:
        verdict === 'FAIL'
          ? [
              {
                id: `${id}_cl_1`,
                startSec: 2.0,
                endSec: 2.3,
                durationMs: 300,
                chordSymbol: 'Db',
                performedMidi: 66,
                clashingChordMidi: 65,
                intervalSemitones: 1,
                syllableId: score.syllables[2]?.id ?? null,
              },
            ]
          : [],
      glitches: [
        {
          id: `${id}_gl_1`,
          kind: 'hiccup',
          timeSec: 1.8,
          magnitude: 4.2,
          label: 'Transient hiccup',
        },
      ],
      bloomArch: Array.from({ length: 20 }, (_, i) => ({
        pctCenter: i * 5 + 2.5,
        meanVibratoCents: 6 + i * 1.5,
        sampleCount: 4,
      })),
      rmsTiltScatter: [
        { vowelRmsDb: -24, spectralTiltAlpha: -16, syllableId: score.syllables[0]?.id ?? null, timeSec: 0.5 },
        { vowelRmsDb: -14, spectralTiltAlpha: -8, syllableId: score.syllables[1]?.id ?? null, timeSec: 1.5 },
      ],
      summary: {
        meanAbsCentError: absErr,
        pctWithin25c: verdict === 'FAIL' ? 62 : 94,
        meanVibratoExtentCents: 24.2,
        meanVibratoRateHz: 5.5,
        vibratoBloomIndex: 14.5,
        rmsTiltPearsonR: 0.78,
        rmsTiltSlope: 0.75,
        rmsTiltIntercept: 2.1,
        meanRingDb: -26,
        meanGlareDb: -42.5,
        meanRingMinusGlareDb: 16.5,
        meanH1MinusH2Db: 3.2,
        meanPCenterDeltaMs: -12,
        droppedCodaCount: 0,
        codaTotalCount: 4,
        breathCount: 1,
        sustainedClashCount: verdict === 'FAIL' ? 1 : 0,
        hiccupCount: 0,
        clickCount: 0,
        cpps_median_db: 14.2,
        cpps_p95_db: 16.8,
        cppsOverPeriodicCount: 0,
        cppsPeriodicityDropCount: 0,
        octaveJumpCount: 0,
        glareToWarmthDb: -8.5,
        phraseDynamicRangeDb: 6.4,
        vibratoMedianRateHz: 5.5,
        vibratoMedianExtentCents: 24.2,
        vibratoDelayedOnsetRatio: 1.65,
        vibratoVerdict: 'CONTROLLED_BLOOM',
        studioScorecard: {
          glitchHealth0To100: verdict === 'FAIL' ? 52 : 100,
          vibratoScore0To100: 92,
          expressionScore0To100: 88,
          compositeScore0To100: verdict === 'FAIL' ? 54 : 94,
          overallVerdict: verdict,
          actionItems: ['All vocal physics gates within target studio corridor.'],
        },
      },
    },
  };
}
