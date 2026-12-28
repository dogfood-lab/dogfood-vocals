import {
BloomBin,
BreathEvent,
ClashEvent,
ConsonanceRole,
FrameAnalysis,
GlitchMarker,
ScatterPoint,
ScoreData,
StemAnalysis,
StemSummary,
StudioScorecard,
SyllableMetrics,
} from './types';
import {
classifyCentAccuracy,
evaluateVerticalConsonance,
freqToMidi,
getJustIntonationTarget,
} from './musicTheory';

// ============================================================================
// Fast Radix-2 Iterative FFT (Float32Array, zero external dependencies)
// ============================================================================

interface FftPlan {
n: number;
bitRev: Uint32Array;
cosTable: Float32Array;
sinTable: Float32Array;
}

const fftPlanCache = new Map<number, FftPlan>();

function getFftPlan(n: number): FftPlan {
const existing = fftPlanCache.get(n);
if (existing) return existing;

const bits = Math.round(Math.log2(n));
const bitRev = new Uint32Array(n);
for (let i = 0; i < n; i++) {
let x = i;
let r = 0;
for (let b = 0; b < bits; b++) {
r = (r << 1) | (x & 1);
x >>= 1;
}
bitRev[i] = r;
}

const half = n >> 1;
const cosTable = new Float32Array(half);
const sinTable = new Float32Array(half);
for (let i = 0; i < half; i++) {
const angle = (-2 * Math.PI * i) / n;
cosTable[i] = Math.cos(angle);
sinTable[i] = Math.sin(angle);
}

const plan: FftPlan = { n, bitRev, cosTable, sinTable };
fftPlanCache.set(n, plan);
return plan;
}

export function fftInPlace(re: Float32Array, im: Float32Array, inverse = false): void {
const n = re.length;
const plan = getFftPlan(n);
const { bitRev, cosTable, sinTable } = plan;

for (let i = 0; i < n; i++) {
const j = bitRev[i];
if (j > i) {
const tr = re[i];
re[i] = re[j];
re[j] = tr;
const ti = im[i];
im[i] = im[j];
im[j] = ti;
}
}

const invSign = inverse ? -1 : 1;

for (let size = 2; size <= n; size <<= 1) {
const halfSize = size >> 1;
const tableStep = n / size;
for (let i = 0; i < n; i += size) {
let k = 0;
for (let j = i; j < i + halfSize; j++) {
const wr = cosTable[k];
const wi = invSign * sinTable[k];
const j2 = j + halfSize;
const tr = re[j2] * wr - im[j2] * wi;
const ti = re[j2] * wi + im[j2] * wr;
re[j2] = re[j] - tr;
im[j2] = im[j] - ti;
re[j] += tr;
im[j] += ti;
k += tableStep;
}
}
}

if (inverse) {
const invN = 1 / n;
for (let i = 0; i < n; i++) {
re[i] *= invN;
im[i] *= invN;
}
}
}

// ============================================================================
// McLeod Pitch Method (MPM) via FFT-Accelerated NSDF
// ============================================================================

const MPM_DECIM = 2; // 2x decimation for vocal F0 (Nyquist 11.025 kHz >> 1.1 kHz ceiling)
const MPM_WINDOW = 512; // 23.2 ms @ 22.05 kHz
const MPM_FFT_SIZE = 1024; // Zero-padded linear autocorrelation
const SPEC_FFT_SIZE = 2048; // 2048-pt Hann FFT per requirement

function createHannWindow(size: number): Float32Array {
const win = new Float32Array(size);
for (let i = 0; i < size; i++) {
win[i] = 0.5 * (1 - Math.cos((2 * Math.PI * i) / (size - 1)));
}
return win;
}

const HANN_2048 = createHannWindow(SPEC_FFT_SIZE);

/**
* Computes fundamental frequency (Hz) and clarity [0..1] using the McLeod Pitch Method (MPM)
* with exact FFT-based Normalized Square Difference Function (NSDF) + parabolic peak interpolation.
*/
export function estimatePitchMPM(
frame: Float32Array,
sampleRate: number,
reBuf: Float32Array,
imBuf: Float32Array,
minHz = 80,
maxHz = 1100,
nsdfScratch?: Float32Array
): { f0Hz: number; clarity: number } {
const W = frame.length;
const fftN = reBuf.length;
// Remove DC offset and compute total energy
let mean = 0;
for (let i = 0; i < W; i++) mean += frame[i];
mean /= W;

reBuf.fill(0);
imBuf.fill(0);
let totalSq = 0;
for (let i = 0; i < W; i++) {
const v = frame[i] - mean;
reBuf[i] = v;
totalSq += v * v;
}

if (totalSq < 1e-7) {
return { f0Hz: 0, clarity: 0 };
}

// Forward FFT -> Power Spectrum -> Inverse FFT = exact linear autocorrelation r(tau)
fftInPlace(reBuf, imBuf, false);
for (let i = 0; i < fftN; i++) {
reBuf[i] = reBuf[i] * reBuf[i] + imBuf[i] * imBuf[i];
imBuf[i] = 0;
}
fftInPlace(reBuf, imBuf, true);

const minTau = Math.max(2, Math.floor(sampleRate / maxHz));
const maxTau = Math.min(W - 4, Math.ceil(sampleRate / minHz));

// Build NSDF(tau) = 2 * r(tau) / m(tau) where m(tau) = sum_{j=0}^{W-1-tau} (x[j]^2 + x[j+tau]^2)
const nsdf = nsdfScratch && nsdfScratch.length >= maxTau + 2
? nsdfScratch
: new Float32Array(maxTau + 2);
let m = 2 * totalSq;
for (let tau = 1; tau <= maxTau + 1; tau++) {
const xDropHead = frame[tau - 1] - mean;
const xDropTail = frame[W - tau] - mean;
m -= xDropHead * xDropHead + xDropTail * xDropTail;
nsdf[tau] = m > 1e-10 ? (2 * reBuf[tau]) / m : 0;
}

// Find key maxima (MPM peak-picking after first positive-going zero crossing)
let passedZero = false;
let curMaxTau = -1;
let curMaxVal = -Infinity;
const peakTaus: number[] = [];
const peakVals: number[] = [];
let globalMax = 0;

for (let tau = 2; tau <= maxTau; tau++) {
const v = nsdf[tau];
if (!passedZero) {
if (v <= 0) passedZero = true;
continue;
}
if (v > 0) {
if (v > curMaxVal) {
curMaxVal = v;
curMaxTau = tau;
}
} else if (curMaxTau >= minTau) {
peakTaus.push(curMaxTau);
peakVals.push(curMaxVal);
if (curMaxVal > globalMax) globalMax = curMaxVal;
curMaxTau = -1;
curMaxVal = -Infinity;
}
}
if (curMaxTau >= minTau && curMaxVal > 0) {
peakTaus.push(curMaxTau);
peakVals.push(curMaxVal);
if (curMaxVal > globalMax) globalMax = curMaxVal;
}

if (peakTaus.length === 0) {
return { f0Hz: 0, clarity: 0 };
}

// Select the first key maximum exceeding k * globalMax (MPM standard k = 0.88)
const threshold = 0.88 * globalMax;
let chosenTau = peakTaus[0];
let chosenVal = peakVals[0];
for (let i = 0; i < peakTaus.length; i++) {
if (peakVals[i] >= threshold) {
chosenTau = peakTaus[i];
chosenVal = peakVals[i];
break;
}
}

// Parabolic interpolation around chosenTau for sub-sample pitch precision (< 0.5 cent accuracy)
const t = chosenTau;
let refinedTau = t;
if (t > 1 && t < maxTau) {
const y0 = nsdf[t - 1];
const y1 = nsdf[t];
const y2 = nsdf[t + 1];
const denom = 2 * (y0 - 2 * y1 + y2);
if (Math.abs(denom) > 1e-10) {
const delta = (y0 - y2) / denom;
if (Math.abs(delta) < 1) {
refinedTau = t + delta;
}
}
}

const f0Hz = refinedTau > 0 ? sampleRate / refinedTau : 0;
const clarity = Math.max(0, Math.min(1, chosenVal));
return { f0Hz, clarity };
}

// ============================================================================
// Spectral Band Integration & Harmonic Voice-Source Extraction
// ============================================================================

function powerToDb(power: number): number {
return 10 * Math.log10(Math.max(power, 1e-12));
}

function bandEnergyDb(
magSq: Float32Array,
binHz: number,
fLow: number,
fHigh: number,
normFactor: number
): number {
const b0 = Math.max(1, Math.floor(fLow / binHz));
const b1 = Math.min(magSq.length - 1, Math.ceil(fHigh / binHz));
let sum = 0;
for (let b = b0; b <= b1; b++) {
sum += magSq[b];
}
return powerToDb(sum * normFactor);
}

function bandPowerSum(
magSq: Float32Array,
binHz: number,
fLow: number,
fHigh: number
): number {
const b0 = Math.max(1, Math.floor(fLow / binHz));
const b1 = Math.min(magSq.length - 1, Math.ceil(fHigh / binHz));
let sum = 0;
for (let b = b0; b <= b1; b++) {
sum += magSq[b];
}
return sum;
}

function extractHarmonicPeakDb(
magSq: Float32Array,
binHz: number,
targetHz: number,
normFactor: number
): number {
if (targetHz <= 0) return -90;
const centerBin = targetHz / binHz;
const radius = Math.max(2, Math.ceil((targetHz * 0.035) / binHz));
const b0 = Math.max(1, Math.floor(centerBin - radius));
const b1 = Math.min(magSq.length - 1, Math.ceil(centerBin + radius));
let peak = 0;
for (let b = b0; b <= b1; b++) {
if (magSq[b] > peak) peak = magSq[b];
}
return powerToDb(peak * normFactor);
}

// ============================================================================
// Pearson Correlation Helper
// ============================================================================

export function computePearsonLinear(xs: number[], ys: number[]): {
r: number;
slope: number;
intercept: number;
} {
const n = Math.min(xs.length, ys.length);
if (n < 3) return { r: 0, slope: 0, intercept: 0 };

let sx = 0;
let sy = 0;
for (let i = 0; i < n; i++) {
sx += xs[i];
sy += ys[i];
}
const mx = sx / n;
const my = sy / n;

let sxx = 0;
let syy = 0;
let sxy = 0;
for (let i = 0; i < n; i++) {
const dx = xs[i] - mx;
const dy = ys[i] - my;
sxx += dx * dx;
syy += dy * dy;
sxy += dx * dy;
}

const denom = Math.sqrt(sxx * syy);
const r = denom > 1e-10 ? Math.max(-1, Math.min(1, sxy / denom)) : 0;
const slope = sxx > 1e-10 ? sxy / sxx : 0;
const intercept = my - slope * mx;
return { r, slope, intercept };
}

// ============================================================================
// Pass 8 Helper: Vibrato Mastery (matching vocal_critic.vibrato thresholds)
// ============================================================================

function computeMedian(vals: number[]): number | null {
  if (vals.length === 0) return null;
  const sorted = [...vals].sort((a, b) => a - b);
  const mid = sorted.length >> 1;
  return sorted.length % 2 === 1 ? sorted[mid] : 0.5 * (sorted[mid - 1] + sorted[mid]);
}

function sliceRms(arr: Float32Array, a: number, b: number): number {
  const i0 = Math.max(0, a);
  const i1 = Math.min(arr.length, b);
  if (i1 <= i0) return 0;
  let sq = 0;
  for (let i = i0; i < i1; i++) sq += arr[i] * arr[i];
  return Math.sqrt(sq / (i1 - i0));
}

function computeVibratoMastery(
  frames: FrameAnalysis[],
  syllables: ScoreData['syllables'],
  hopSec: number
): {
  vibratoMedianRateHz: number | null;
  vibratoMedianExtentCents: number | null;
  vibratoDelayedOnsetRatio: number | null;
  vibratoVerdict: StemSummary['vibratoVerdict'];
} {
  const minHoldSec = 0.7;
  const minFrames = Math.ceil(minHoldSec / hopSec);
  const holdSpans: Array<{ startIdx: number; endIdx: number }> = [];

  for (const syl of syllables) {
    if (syl.pitch <= 0) continue;
    if (syl.duration_sec < minHoldSec) continue;
    const i0 = Math.max(0, Math.floor(syl.start_sec / hopSec));
    const i1 = Math.min(frames.length, Math.ceil((syl.start_sec + syl.duration_sec) / hopSec));
    if (i1 - i0 >= minFrames) {
      holdSpans.push({ startIdx: i0, endIdx: i1 });
    }
  }

  // Fallback for unscored stems: contiguous voiced spans >= 0.70 s
  if (holdSpans.length === 0) {
    let sIdx = -1;
    for (let i = 0; i < frames.length; i++) {
      const ok = frames[i].isVoiced && frames[i].f0Hz > 0;
      if (ok && sIdx === -1) {
        sIdx = i;
      } else if (!ok && sIdx !== -1) {
        if (i - sIdx >= minFrames) holdSpans.push({ startIdx: sIdx, endIdx: i });
        sIdx = -1;
      }
    }
    if (sIdx !== -1 && frames.length - sIdx >= minFrames) {
      holdSpans.push({ startIdx: sIdx, endIdx: frames.length });
    }
  }

  const holdRates: number[] = [];
  const holdExtents: number[] = [];
  const holdBloomRatios: number[] = [];

  const hpHalf = 24; // ~4.0 Hz high-pass at 200 Hz frame rate
  const lpHalf = 4;  // ~8.0 Hz low-pass at 200 Hz frame rate

  for (const { startIdx, endIdx } of holdSpans) {
    const f0s: number[] = [];
    for (let i = startIdx; i < endIdx; i++) {
      if (frames[i].isVoiced && frames[i].f0Hz > 0) {
        f0s.push(frames[i].f0Hz);
      }
    }
    if (f0s.length < minFrames * 0.6) continue;
    const medF0 = computeMedian(f0s);
    if (!medF0 || medF0 <= 0) continue;

    const len = f0s.length;
    const cents = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const c = 1200 * Math.log2(f0s[i] / medF0);
      cents[i] = Math.abs(c) > 220 ? 0 : c;
    }

    // Zero-phase high-pass (~4.0 Hz)
    const hp = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const lo = Math.max(0, i - hpHalf);
      const hi = Math.min(len - 1, i + hpHalf);
      let sum = 0;
      for (let k = lo; k <= hi; k++) sum += cents[k];
      hp[i] = cents[i] - sum / (hi - lo + 1);
    }

    // Two-pass zero-phase low-pass (~7.5 Hz) to reject noise zero-crossings
    const lp1 = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const lo = Math.max(0, i - lpHalf);
      const hi = Math.min(len - 1, i + lpHalf);
      let sum = 0;
      for (let k = lo; k <= hi; k++) sum += hp[k];
      lp1[i] = sum / (hi - lo + 1);
    }
    const bp = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const lo = Math.max(0, i - lpHalf);
      const hi = Math.min(len - 1, i + lpHalf);
      let sum = 0;
      for (let k = lo; k <= hi; k++) sum += lp1[k];
      bp[i] = sum / (hi - lo + 1);
    }

    const attackStart = Math.floor(len * 0.05);
    const attackEnd = Math.max(attackStart + 1, Math.floor(len * 0.30));
    const bloomStart = Math.floor(len * 0.40);
    const bloomEnd = Math.max(bloomStart + 1, Math.floor(len * 0.85));

    const attackRms = sliceRms(bp, attackStart, attackEnd);
    const bloomRms = sliceRms(bp, bloomStart, bloomEnd);
    const extentCents = Math.SQRT2 * bloomRms;
    holdExtents.push(extentCents);

    if (attackRms > 0.25) {
      holdBloomRatios.push(bloomRms / attackRms);
    }

    if (extentCents >= 5.0) {
      const zcIndices: number[] = [];
      for (let i = Math.max(1, bloomStart); i < bloomEnd; i++) {
        const v0 = bp[i - 1];
        const v1 = bp[i];
        if ((v0 <= 0 && v1 > 0) || (v0 >= 0 && v1 < 0)) {
          zcIndices.push(i);
        }
      }
      if (zcIndices.length >= 2) {
        const spanSec = (zcIndices[zcIndices.length - 1] - zcIndices[0]) * hopSec;
        if (spanSec > 0.1) {
          const rateHz = (zcIndices.length - 1) / (2 * spanSec);
          if (rateHz >= 2.0 && rateHz <= 12.0) {
            holdRates.push(rateHz);
          }
        }
      }
    }
  }

  const medRateRaw = computeMedian(holdRates);
  const medExtentRaw = computeMedian(holdExtents);
  const medBloomRaw = computeMedian(holdBloomRatios);

  const vibratoMedianRateHz = medRateRaw !== null ? Math.round(medRateRaw * 100) / 100 : null;
  const vibratoMedianExtentCents = medExtentRaw !== null ? Math.round(medExtentRaw * 10) / 10 : null;
  const vibratoDelayedOnsetRatio = medBloomRaw !== null ? Math.round(medBloomRaw * 100) / 100 : null;

  let vibratoVerdict: StemSummary['vibratoVerdict'] = 'IRREGULAR';
  if (medExtentRaw !== null) {
    if (medExtentRaw < 8) {
      vibratoVerdict = 'STRAIGHT_FLAT';
    } else if (medExtentRaw > 48) {
      vibratoVerdict = 'TOO_WIDE_WOBBLE';
    } else if (
      medRateRaw !== null &&
      medRateRaw >= 4.8 &&
      medRateRaw <= 6.2 &&
      medExtentRaw >= 16 &&
      medExtentRaw <= 38
    ) {
      vibratoVerdict = 'CONTROLLED_BLOOM';
    } else {
      vibratoVerdict = 'IRREGULAR';
    }
  }

  return {
    vibratoMedianRateHz,
    vibratoMedianExtentCents,
    vibratoDelayedOnsetRatio,
    vibratoVerdict,
  };
}


// ============================================================================
// Pass 9 Helper: Unified Studio Readiness Scorecard (Sprint 13 parity formula)
// ============================================================================

export function computeStudioScorecard(params: {
  hiccupCount: number;
  clickCount: number;
  cppsOverPeriodicCount: number;
  cppsPeriodicityDropCount: number;
  octaveJumpCount: number;
  vibratoMedianRateHz: number | null;
  vibratoMedianExtentCents: number | null;
  vibratoDelayedOnsetRatio: number | null;
  vibratoVerdict: StemSummary['vibratoVerdict'];
  glareToWarmthDb: number | null;
  phraseDynamicRangeDb: number | null;
  cppsMedianDb: number | null;
}): StudioScorecard {
  // 1. Glitch Health (45% weight; any Gate 1-5 FAIL hard-caps composite <= 49 & FAIL)
  const totalGlitches =
    params.hiccupCount +
    params.clickCount +
    params.cppsOverPeriodicCount +
    params.cppsPeriodicityDropCount +
    params.octaveJumpCount;
  const glitchHealth0To100 = Math.max(0, Math.min(100, 100 - totalGlitches * 25));

  // 2. Vibrato Mastery (30% weight, matching vocal_critic.vibrato._score_vibrato)
  const rLo = 4.8;
  const rHi = 6.2;
  let ratePts = 0;
  if (params.vibratoMedianRateHz !== null) {
    if (params.vibratoMedianRateHz >= rLo && params.vibratoMedianRateHz <= rHi) {
      ratePts = 35;
    } else {
      const dist =
        params.vibratoMedianRateHz < rLo
          ? rLo - params.vibratoMedianRateHz
          : params.vibratoMedianRateHz - rHi;
      ratePts = Math.max(0, 35 * (1 - dist / 2.0));
    }
  }
  const extLo = 18.0;
  const extHi = 35.0;
  let extPts = 0;
  if (params.vibratoMedianExtentCents !== null) {
    const ext = params.vibratoMedianExtentCents;
    if (ext >= extLo && ext <= extHi) {
      extPts = 40;
    } else if (ext < extLo) {
      extPts = ext <= 8.0 ? 0 : 40 * ((ext - 8.0) / (extLo - 8.0));
    } else {
      extPts = Math.max(0, 40 * (1 - (ext - extHi) / 33.0));
    }
  }
  let onsetPts = 0;
  if (params.vibratoDelayedOnsetRatio !== null) {
    onsetPts =
      params.vibratoDelayedOnsetRatio >= 1.15
        ? 25
        : Math.max(0, 25 * (params.vibratoDelayedOnsetRatio / 1.15));
  }
  let vibRaw = ratePts + extPts + onsetPts;
  if (params.vibratoVerdict === 'STRAIGHT_FLAT') vibRaw -= 35;
  else if (params.vibratoVerdict === 'TOO_WIDE_WOBBLE') vibRaw -= 30;
  const vibratoScore0To100 = Math.round(Math.max(0, Math.min(100, vibRaw)));

  // 3. Expression Score (25% weight: glareToWarmthDb + phraseDynamicRangeDb + cppsMedianDb)
  let glarePts = 20;
  if (params.glareToWarmthDb !== null) {
    if (params.glareToWarmthDb <= -6.0) glarePts = 40;
    else if (params.glareToWarmthDb >= 6.0) glarePts = 0;
    else glarePts = 40 * ((6.0 - params.glareToWarmthDb) / 12.0);
  }
  let dynPts = 15;
  if (params.phraseDynamicRangeDb !== null) {
    if (params.phraseDynamicRangeDb >= 3.0) dynPts = 35;
    else if (params.phraseDynamicRangeDb <= 0) dynPts = 0;
    else dynPts = 35 * (params.phraseDynamicRangeDb / 3.0);
  }
  let cppsPts = 12;
  if (params.cppsMedianDb !== null) {
    const c = params.cppsMedianDb;
    if (c >= 6.0 && c <= 15.0) cppsPts = 25;
    else if (c < 6.0) cppsPts = c <= 2.0 ? 0 : 25 * ((c - 2.0) / 4.0);
    else cppsPts = c >= 20.0 ? 0 : 25 * ((20.0 - c) / 5.0);
  }
  const expressionScore0To100 = Math.round(Math.max(0, Math.min(100, glarePts + dynPts + cppsPts)));

  const rawComposite = Math.round(
    0.45 * glitchHealth0To100 + 0.30 * vibratoScore0To100 + 0.25 * expressionScore0To100
  );
  const compositeScore0To100 =
    totalGlitches > 0 ? Math.min(49, rawComposite) : Math.max(0, Math.min(100, rawComposite));

  let overallVerdict: StudioScorecard['overallVerdict'];
  if (totalGlitches > 0 || compositeScore0To100 < 50) {
    overallVerdict = 'FAIL';
  } else if (compositeScore0To100 >= 75 && params.vibratoVerdict === 'CONTROLLED_BLOOM') {
    overallVerdict = 'STUDIO_READY';
  } else {
    overallVerdict = 'NEEDS_POLISH';
  }

  const actionItems: string[] = [];
  if (totalGlitches > 0) {
    actionItems.push(
      `Fix ${totalGlitches} Gate 1–5 glitch event${totalGlitches === 1 ? '' : 's'} (Law II/III float32 RK2 + spherical pitch injection) before mastering.`
    );
  }
  if (params.vibratoVerdict === 'STRAIGHT_FLAT') {
    actionItems.push('Add delayed 4.8–6.2 Hz vibrato bloom (±16–38c) on sustained holds ≥ 0.70 s.');
  } else if (params.vibratoVerdict === 'TOO_WIDE_WOBBLE') {
    actionItems.push('Tame vibrato extent below ±48c and keep rate within 4.8–6.2 Hz.');
  } else if (params.vibratoVerdict === 'IRREGULAR') {
    actionItems.push('Stabilize vibrato rate (4.8–6.2 Hz) and extent (±16–38c) across sustained holds.');
  }
  if (params.glareToWarmthDb !== null && params.glareToWarmthDb > -6.0) {
    actionItems.push('Attenuate 2.5–5.5 kHz upper-mid glare (Law V zero-phase sosfiltfilt tilt).');
  }
  if (params.phraseDynamicRangeDb !== null && params.phraseDynamicRangeDb < 2.0) {
    actionItems.push('Widen phrase dynamic arch with messa di voce swells (≥ 2.0 dB range).');
  }
  if (params.cppsMedianDb !== null && params.cppsMedianDb > 16.5) {
    actionItems.push('Break robotic over-periodicity (CPPS > 16.5 dB) with subtle human micro-perturbation.');
  } else if (params.cppsMedianDb !== null && params.cppsMedianDb < 3.5) {
    actionItems.push('Increase harmonic periodicity (CPPS < 3.5 dB) on sustained voiced nuclei.');
  }
  if (actionItems.length === 0) {
    actionItems.push('All three studio pillars pass — ready for final mix.');
  }

  return {
    glitchHealth0To100,
    vibratoScore0To100,
    expressionScore0To100,
    compositeScore0To100,
    overallVerdict,
    actionItems,
  };
}

// ============================================================================
// Complete Client-Side Stem DSP Pipeline (5 ms hop, 2048-pt Hann FFT, MPM)
// ============================================================================

export function analyzeStemAudio(
stemId: string,
samples: Float32Array,
sampleRate: number,
score: ScoreData
): StemAnalysis {
const hopSec = 0.005; // Exact 5 ms hop
const hopSamples = Math.max(1, Math.round(sampleRate * hopSec));
const durationSec = samples.length / sampleRate;
const numFrames = Math.max(1, Math.floor((samples.length - SPEC_FFT_SIZE) / hopSamples) + 1);

const mpmRe = new Float32Array(MPM_FFT_SIZE);
const mpmIm = new Float32Array(MPM_FFT_SIZE);
const mpmSlice = new Float32Array(MPM_WINDOW);
const nsdfScratch = new Float32Array(MPM_WINDOW + 4);
const useDecim = sampleRate >= 32000 ? MPM_DECIM : 1;
const mpmSampleRate = sampleRate / useDecim;

const specRe = new Float32Array(SPEC_FFT_SIZE);
const specIm = new Float32Array(SPEC_FFT_SIZE);
const magSq = new Float32Array(SPEC_FFT_SIZE >> 1);

const binHz = sampleRate / SPEC_FFT_SIZE;
// Parseval normalization for Hann window
const hannPowerSum = SPEC_FFT_SIZE * 0.375;
const normFactor = 2 / (SPEC_FFT_SIZE * hannPowerSum);

const frames: FrameAnalysis[] = new Array(numFrames);
let exprWarmthPowerSum = 0;
let exprGlarePowerSum = 0;
let exprVoicedCount = 0;

// Fast chord/syllable lookup cursors
const syllables = score.syllables;
const chords = score.chords;

for (let fi = 0; fi < numFrames; fi++) {
const startSample = fi * hopSamples;
const centerSample = startSample + (SPEC_FFT_SIZE >> 1);
const timeSec = centerSample / sampleRate;

// RMS over 2048-sample frame
let sqSum = 0;
for (let i = 0; i < SPEC_FFT_SIZE; i++) {
const s = samples[startSample + i] ?? 0;
sqSum += s * s;
specRe[i] = s * HANN_2048[i];
specIm[i] = 0;
}
const rms = Math.sqrt(sqSum / SPEC_FFT_SIZE);
const rmsDb = 20 * Math.log10(Math.max(rms, 1e-6));

// 2048-pt Hann FFT
fftInPlace(specRe, specIm, false);
const halfSpec = SPEC_FFT_SIZE >> 1;
for (let b = 0; b < halfSpec; b++) {
magSq[b] = specRe[b] * specRe[b] + specIm[b] * specIm[b];
}

const lowBandDb = bandEnergyDb(magSq, binHz, 50, 1000, normFactor);
const vowelBandRmsDb = bandEnergyDb(magSq, binHz, 250, 2200, normFactor);
const highBandDb = bandEnergyDb(magSq, binHz, 1000, 5000, normFactor);
const spectralTiltAlpha = highBandDb - lowBandDb;
const ringDb = bandEnergyDb(magSq, binHz, 2400, 3400, normFactor);
const glareDb = bandEnergyDb(magSq, binHz, 3600, 6000, normFactor);
const fricativeDb = bandEnergyDb(magSq, binHz, 4200, 12000, normFactor);

// MPM Pitch Tracking on centered 1024-sample span (2x averaged to 512 samples @ 22.05kHz)
let f0Hz = 0;
let clarity = 0;
if (rmsDb > -52) {
const mpmSpan = MPM_WINDOW * useDecim;
const mpmOffset = startSample + ((SPEC_FFT_SIZE - mpmSpan) >> 1);
if (useDecim === 2) {
for (let i = 0; i < MPM_WINDOW; i++) {
const idx = mpmOffset + (i << 1);
mpmSlice[i] = 0.5 * ((samples[idx] ?? 0) + (samples[idx + 1] ?? 0));
}
} else {
for (let i = 0; i < MPM_WINDOW; i++) {
mpmSlice[i] = samples[mpmOffset + i] ?? 0;
}
}
const pitch = estimatePitchMPM(mpmSlice, mpmSampleRate, mpmRe, mpmIm, 80, 1100, nsdfScratch);
f0Hz = pitch.f0Hz;
clarity = pitch.clarity;
}

const isVoiced = rmsDb > -48 && clarity >= 0.62 && f0Hz >= 80 && f0Hz <= 1100;
const midiFloat = isVoiced ? freqToMidi(f0Hz) : 0;

// H1 - H2 voice-source proxy
let h1MinusH2Db = 0;
if (isVoiced) {
const h1Db = extractHarmonicPeakDb(magSq, binHz, f0Hz, normFactor);
const h2Db = extractHarmonicPeakDb(magSq, binHz, 2 * f0Hz, normFactor);
h1MinusH2Db = h1Db - h2Db;
exprWarmthPowerSum += bandPowerSum(magSq, binHz, 200, 800);
exprGlarePowerSum += bandPowerSum(magSq, binHz, 2500, 5500);
exprVoicedCount++;
}

// Active syllable & chord lookup
let activeSyl = null;
for (let s = 0; s < syllables.length; s++) {
const syl = syllables[s];
if (syl.pitch <= 0) continue;
if (timeSec >= syl.start_sec - 0.03 && timeSec <= syl.start_sec + syl.duration_sec + 0.02) {
activeSyl = syl;
break;
}
}

let activeChord = null;
for (let c = 0; c < chords.length; c++) {
const ch = chords[c];
if (timeSec >= ch.start_sec && timeSec < ch.end_sec) {
activeChord = ch;
break;
}
}

let centError = NaN;
if (isVoiced && activeSyl && activeSyl.pitch > 0) {
centError = (midiFloat - activeSyl.pitch) * 100;
// Guard against octave jump artifacts (> 500 cents)
if (Math.abs(centError) > 500) {
centError = NaN;
}
}

const consonance = isVoiced
? evaluateVerticalConsonance(midiFloat, activeChord)
: { role: 'unvoiced' as ConsonanceRole, clashingPc: null, intervalSemitones: 0 };

frames[fi] = {
timeSec,
f0Hz: isVoiced ? f0Hz : 0,
midiFloat,
clarity,
isVoiced,
centError,
vibratoExtentCents: 0, // Populated in demodulation pass below
rmsDb,
vowelBandRmsDb,
lowBandDb,
highBandDb,
spectralTiltAlpha,
h1MinusH2Db,
ringDb,
glareDb,
fricativeDb,
consonanceRole: consonance.role,
activeChordSymbol: activeChord?.symbol ?? '',
activeSyllableId: activeSyl?.id ?? null,
};
}

// ==========================================================================
// Pass 2: Demodulate 4.2 - 8.2 Hz Vibrato Extent (±A_vib(t) in cents)
// ==========================================================================
const bandpassedCents = new Float32Array(numFrames);

// Locate contiguous voiced spans with valid centError
let spanStart = -1;
const processVoicedSpan = (a: number, b: number) => {
const len = b - a;
if (len < 12) return; // < 60ms too short for vibrato
const raw = new Float32Array(len);
for (let i = 0; i < len; i++) {
raw[i] = frames[a + i].centError;
}

// Zero-phase high-pass (~4.0 Hz cutoff) via 240 ms moving average subtraction (48 frames @ 200 Hz)
const hpHalf = 24;
const hp = new Float32Array(len);
for (let i = 0; i < len; i++) {
const lo = Math.max(0, i - hpHalf);
const hi = Math.min(len - 1, i + hpHalf);
let sum = 0;
for (let k = lo; k <= hi; k++) sum += raw[k];
hp[i] = raw[i] - sum / (hi - lo + 1);
}

// Zero-phase low-pass (~8.5 Hz cutoff) via 40 ms moving average (8 frames @ 200 Hz)
const lpHalf = 4;
const bp = new Float32Array(len);
for (let i = 0; i < len; i++) {
const lo = Math.max(0, i - lpHalf);
const hi = Math.min(len - 1, i + lpHalf);
let sum = 0;
for (let k = lo; k <= hi; k++) sum += hp[k];
bp[i] = sum / (hi - lo + 1);
bandpassedCents[a + i] = bp[i];
}

// Sliding RMS amplitude envelope over 210 ms window (±21 frames) -> peak amplitude = sqrt(2) * RMS
const envHalf = 21;
for (let i = 0; i < len; i++) {
const lo = Math.max(0, i - envHalf);
const hi = Math.min(len - 1, i + envHalf);
let sq = 0;
for (let k = lo; k <= hi; k++) sq += bp[k] * bp[k];
const rmsVib = Math.sqrt(sq / (hi - lo + 1));
frames[a + i].vibratoExtentCents = Math.min(120, Math.SQRT2 * rmsVib);
}
};

for (let i = 0; i < numFrames; i++) {
const valid = frames[i].isVoiced && Number.isFinite(frames[i].centError);
if (valid && spanStart === -1) {
spanStart = i;
} else if (!valid && spanStart !== -1) {
processVoicedSpan(spanStart, i);
spanStart = -1;
}
}
if (spanStart !== -1) {
processVoicedSpan(spanStart, numFrames);
}

// ==========================================================================
// Pass 3: Sustained Vertical Harmonic Clash Detection (> 180 ms)
// ==========================================================================
const clashes: ClashEvent[] = [];
let clashStartIdx = -1;
const finalizeClash = (a: number, b: number) => {
const durMs = (b - a) * hopSec * 1000;
if (durMs >= 180) {
const midFrame = frames[(a + b) >> 1];
let activeChord = null;
for (const ch of chords) {
if (midFrame.timeSec >= ch.start_sec && midFrame.timeSec < ch.end_sec) {
activeChord = ch;
break;
}
}
const ev = evaluateVerticalConsonance(midFrame.midiFloat, activeChord);
clashes.push({
id: `clash_${clashes.length}`,
startSec: frames[a].timeSec,
endSec: frames[b - 1].timeSec,
durationMs: Math.round(durMs),
chordSymbol: midFrame.activeChordSymbol || activeChord?.symbol || 'Chord',
performedMidi: midFrame.midiFloat,
clashingChordMidi: ev.clashingPc ?? 0,
intervalSemitones: ev.intervalSemitones || 1,
syllableId: midFrame.activeSyllableId,
});
}
};

for (let i = 0; i < numFrames; i++) {
if (frames[i].consonanceRole === 'clash') {
if (clashStartIdx === -1) clashStartIdx = i;
} else if (clashStartIdx !== -1) {
finalizeClash(clashStartIdx, i);
clashStartIdx = -1;
}
}
if (clashStartIdx !== -1) finalizeClash(clashStartIdx, numFrames);

// ==========================================================================
// Pass 4: Inspiratory Breath Detection + Pre-Attack Glottal Closure Gap
// ==========================================================================
const breaths: BreathEvent[] = [];
const pitchedSyllables = syllables.filter((s) => s.pitch > 0);
for (let s = 0; s < pitchedSyllables.length - 1; s++) {
const prev = pitchedSyllables[s];
const next = pitchedSyllables[s + 1];
const gapStart = prev.start_sec + prev.duration_sec;
const gapEnd = next.start_sec;
if (gapEnd - gapStart < 0.22) continue;

// Scan gap for unvoiced broadband inspiratory noise (rmsDb in [-47, -18], clarity < 0.55)
const i0 = Math.max(0, Math.floor((gapStart + 0.03) / hopSec));
const i1 = Math.min(numFrames - 1, Math.ceil((gapEnd - 0.01) / hopSec));

let bStart = -1;
let bEnd = -1;
let peakDb = -90;
for (let i = i0; i <= i1; i++) {
const f = frames[i];
const isBreathFrame = !f.isVoiced && f.rmsDb > -47 && f.rmsDb < -18 && f.highBandDb > -56;
if (isBreathFrame) {
if (bStart === -1) bStart = i;
bEnd = i;
if (f.rmsDb > peakDb) peakDb = f.rmsDb;
}
}

if (bStart !== -1 && bEnd - bStart >= 18) {
// >= 90 ms breath
const startSec = frames[bStart].timeSec;
const endSec = frames[bEnd].timeSec;
// Measure pre-attack glottal closure gap between breath end and next vocal onset
let nextVoicedSec = next.start_sec;
const nextScanEnd = Math.min(numFrames - 1, Math.ceil((next.start_sec + 0.1) / hopSec));
for (let i = bEnd + 1; i <= nextScanEnd; i++) {
if (frames[i].isVoiced) {
nextVoicedSec = frames[i].timeSec;
break;
}
}
const glottalGapMs = Math.max(0, Math.round((nextVoicedSec - endSec) * 1000));
breaths.push({
id: `breath_${breaths.length}`,
startSec,
endSec,
durationMs: Math.round((endSec - startSec) * 1000),
peakDb: Math.round(peakDb * 10) / 10,
glottalGapMs,
precedingSyllableId: prev.id,
followingSyllableId: next.id,
});
}
}

// ==========================================================================
// Pass 5: Per-Syllable Metrology, P-Center Onset, Coda CVR & Vibrato Bloom Arch
// ==========================================================================
const bloomSums = new Float64Array(20);
const bloomCounts = new Uint32Array(20);
const syllableMetrics: SyllableMetrics[] = [];

for (const syl of syllables) {
if (syl.pitch <= 0) continue;
const startIdx = Math.max(0, Math.floor(syl.start_sec / hopSec));
const endIdx = Math.min(numFrames - 1, Math.ceil((syl.start_sec + syl.duration_sec) / hopSec));

// Collect voiced interior frames
const voicedIndices: number[] = [];
for (let i = startIdx; i <= endIdx; i++) {
if (frames[i].isVoiced && Number.isFinite(frames[i].centError)) {
voicedIndices.push(i);
}
}

// Core sustain frames (skip initial 12% onset scoop and final 10% release for steady cent reading)
const coreStart = Math.floor(voicedIndices.length * 0.12);
const coreEnd = Math.max(coreStart + 1, Math.floor(voicedIndices.length * 0.90));
const coreIndices = voicedIndices.length >= 6 ? voicedIndices.slice(coreStart, coreEnd) : voicedIndices;

let sumMidi = 0;
let sumCent = 0;
let sumVib = 0;
let sumVowelRms = 0;
let sumTilt = 0;
let sumH1H2 = 0;
let sumRing = 0;
let sumGlare = 0;
const roleCounts: Record<ConsonanceRole, number> = {
root: 0, third: 0, fifth: 0, extension: 0, passing: 0, clash: 0, unvoiced: 0,
};

for (const idx of coreIndices) {
const f = frames[idx];
sumMidi += f.midiFloat;
sumCent += f.centError;
sumVib += f.vibratoExtentCents;
sumVowelRms += f.vowelBandRmsDb;
sumTilt += f.spectralTiltAlpha;
sumH1H2 += f.h1MinusH2Db;
sumRing += f.ringDb;
sumGlare += f.glareDb;
roleCounts[f.consonanceRole]++;
}

const nCore = Math.max(1, coreIndices.length);
const meanPerformedMidi = coreIndices.length > 0 ? sumMidi / nCore : syl.pitch;
const meanCentError = coreIndices.length > 0 ? sumCent / nCore : 0;
const absCentError = Math.abs(meanCentError);
const vibratoExtentCents = coreIndices.length > 0 ? sumVib / nCore : 0;

// Vibrato rate via zero-crossings of bandpassed centError over voiced note span
let zeroCrossings = 0;
for (let k = 1; k < voicedIndices.length; k++) {
const v0 = bandpassedCents[voicedIndices[k - 1]];
const v1 = bandpassedCents[voicedIndices[k]];
if ((v0 <= 0 && v1 > 0) || (v0 >= 0 && v1 < 0)) {
zeroCrossings++;
}
}
const voicedDurSec = Math.max(0.05, voicedIndices.length * hopSec);
const rawVibRate = vibratoExtentCents >= 5 ? zeroCrossings / (2 * voicedDurSec) : 0;
const vibratoRateHz = rawVibRate > 0 ? Math.max(4.2, Math.min(8.2, rawVibRate)) : 0;

// Vibrato Bloom Arch binning (0-100% elapsed note duration)
let earlyVibSum = 0;
let earlyVibCnt = 0;
let lateVibSum = 0;
let lateVibCnt = 0;
if (syl.duration_sec >= 0.45 && voicedIndices.length >= 20) {
for (const idx of voicedIndices) {
const frac = (frames[idx].timeSec - syl.start_sec) / Math.max(0.05, syl.duration_sec);
if (frac >= 0 && frac <= 1) {
const bin = Math.min(19, Math.floor(frac * 20));
bloomSums[bin] += frames[idx].vibratoExtentCents;
bloomCounts[bin]++;
if (frac < 0.25) {
earlyVibSum += frames[idx].vibratoExtentCents;
earlyVibCnt++;
} else if (frac >= 0.55 && frac <= 0.90) {
lateVibSum += frames[idx].vibratoExtentCents;
lateVibCnt++;
}
}
}
}
const earlyVib = earlyVibCnt > 0 ? earlyVibSum / earlyVibCnt : vibratoExtentCents;
const lateVib = lateVibCnt > 0 ? lateVibSum / lateVibCnt : vibratoExtentCents;
const vibratoBloomRatio = earlyVib > 1.5 ? lateVib / earlyVib : lateVib > 5 ? 2.5 : 1.0;

// Vowel P-Center onset detection via peak d(RMS_vowel)/dt near nominal start_sec
const pScan0 = Math.max(1, Math.floor((syl.start_sec - 0.085) / hopSec));
const pScan1 = Math.min(numFrames - 2, Math.ceil((syl.start_sec + 0.14) / hopSec));
let maxDeriv = -Infinity;
let pCenterIdx = startIdx;
for (let i = pScan0; i <= pScan1; i++) {
// 15ms smoothed derivative d(vowelBandRmsDb)/dt
const prevRms = (frames[Math.max(0, i - 2)].vowelBandRmsDb + frames[i - 1].vowelBandRmsDb) * 0.5;
const nextRms = (frames[i + 1].vowelBandRmsDb + frames[Math.min(numFrames - 1, i + 2)].vowelBandRmsDb) * 0.5;
const deriv = nextRms - prevRms;
if (deriv > maxDeriv && frames[i + 1].vowelBandRmsDb > -45) {
maxDeriv = deriv;
pCenterIdx = i;
}
}
const pCenterDeltaMs = Math.round((frames[pCenterIdx].timeSec - syl.start_sec) * 1000);

// Pre-beat unvoiced consonant lead-in [C_on -> V_on] (ms before vowel onset)
let preConsonantLeadMs = 0;
if (syl.hasPreConsonant) {
const cScan0 = Math.max(0, pCenterIdx - Math.round(0.14 / hopSec));
let cOnIdx = -1;
for (let i = cScan0; i < pCenterIdx; i++) {
if (!frames[i].isVoiced && frames[i].fricativeDb > -56) {
if (cOnIdx === -1) cOnIdx = i;
}
}
if (cOnIdx !== -1) {
preConsonantLeadMs = Math.round((frames[pCenterIdx].timeSec - frames[cOnIdx].timeSec) * 1000);
}
}

// Sustained vowel nucleus vs diphthong off-glide (detect spectral tilt shift in final 30%)
let hasDiphthongOffglide = Boolean(syl.isDiphthong);
let vowelNucleusFraction = 0.85;
if (voicedIndices.length >= 12) {
const split = Math.floor(voicedIndices.length * 0.7);
let earlyTilt = 0;
let lateTilt = 0;
for (let k = 0; k < split; k++) earlyTilt += frames[voicedIndices[k]].spectralTiltAlpha;
for (let k = split; k < voicedIndices.length; k++) lateTilt += frames[voicedIndices[k]].spectralTiltAlpha;
earlyTilt /= Math.max(1, split);
lateTilt /= Math.max(1, voicedIndices.length - split);
if (Math.abs(lateTilt - earlyTilt) > 2.2) {
hasDiphthongOffglide = true;
vowelNucleusFraction = 0.68;
} else {
vowelNucleusFraction = hasDiphthongOffglide ? 0.72 : 0.88;
}
}

// Coda Consonant Energy (CVR dB) flagging dropped final /s, z, t, d, v/ codas < -27.5 dB
// Measure strictly unvoiced/release-tail high-frequency fricative energy (4.2-12 kHz)
// vs preceding vowel-band RMS so metallic voiced glare doesn't masquerade as a coda obstruent.
const meanVowelRmsDb = coreIndices.length > 0 ? sumVowelRms / nCore : -40;
let codaCvrDb: number | null = null;
let codaDropped = false;
if (syl.hasCodaConsonant) {
const coda0 = Math.max(0, Math.floor((syl.start_sec + syl.duration_sec - 0.055) / hopSec));
const coda1 = Math.min(numFrames - 1, Math.ceil((syl.start_sec + syl.duration_sec + 0.085) / hopSec));
let peakUnvoicedFricDb = -90;
for (let i = coda0; i <= coda1; i++) {
const f = frames[i];
// True coda fricative/plosive burst occurs with reduced periodicity (clarity < 0.65)
if (!f.isVoiced && f.fricativeDb > peakUnvoicedFricDb) {
peakUnvoicedFricDb = f.fricativeDb;
}
}
codaCvrDb = Math.round((peakUnvoicedFricDb - meanVowelRmsDb) * 10) / 10;
codaDropped = codaCvrDb < -27.5;
}

// Dominant harmonic consonance role
let dominantConsonance: ConsonanceRole = 'unvoiced';
let bestRoleCount = 0;
(Object.keys(roleCounts) as ConsonanceRole[]).forEach((role) => {
if (role !== 'unvoiced' && roleCounts[role] > bestRoleCount) {
bestRoleCount = roleCounts[role];
dominantConsonance = role;
}
});

// Active chord at syllable midpoint for JI target
const midTime = syl.start_sec + syl.duration_sec * 0.5;
const activeChord =
chords.find((c) => midTime >= c.start_sec && midTime < c.end_sec) ?? null;
const ji = getJustIntonationTarget(syl.pitch, activeChord);

const hasSustainedClash = clashes.some((cl) => cl.syllableId === syl.id);
const meanRingDb = coreIndices.length > 0 ? sumRing / nCore : -60;
const meanGlareDb = coreIndices.length > 0 ? sumGlare / nCore : -60;
const localBpm = Math.round((60 * syl.duration_beats) / Math.max(0.05, syl.duration_sec) * 10) / 10;

syllableMetrics.push({
syllableId: syl.id,
bar: syl.bar,
beat: syl.beat,
sylText: syl.syl_text,
word: syl.word,
targetMidi: syl.pitch,
meanPerformedMidi,
meanCentError: Math.round(meanCentError * 10) / 10,
absCentError: Math.round(absCentError * 10) / 10,
centAccuracyClass: classifyCentAccuracy(absCentError),
jiTargetCents: ji ? ji.cents : null,
jiLabel: ji ? ji.label : null,
vibratoExtentCents: Math.round(vibratoExtentCents * 10) / 10,
vibratoRateHz: Math.round(vibratoRateHz * 10) / 10,
vibratoBloomRatio: Math.round(vibratoBloomRatio * 100) / 100,
preConsonantLeadMs,
pCenterDeltaMs,
hasDiphthongOffglide,
vowelNucleusFraction,
codaCvrDb,
codaDropped,
meanVowelRmsDb: Math.round(meanVowelRmsDb * 10) / 10,
meanSpectralTiltAlpha: Math.round((sumTilt / nCore) * 10) / 10,
meanH1MinusH2Db: Math.round((sumH1H2 / nCore) * 10) / 10,
meanRingDb: Math.round(meanRingDb * 10) / 10,
meanGlareDb: Math.round(meanGlareDb * 10) / 10,
ringMinusGlareDb: Math.round((meanRingDb - meanGlareDb) * 10) / 10,
dominantConsonance,
hasSustainedClash,
localBpm,
});
}

// ==========================================================================
// Pass 6: Cross-Variable Portraits & Summary Statistics
// ==========================================================================
const bloomArch: BloomBin[] = [];
for (let b = 0; b < 20; b++) {
bloomArch.push({
pctCenter: b * 5 + 2.5,
meanVibratoCents: bloomCounts[b] > 0 ? Math.round((bloomSums[b] / bloomCounts[b]) * 10) / 10 : 0,
sampleCount: bloomCounts[b],
});
}

// Downsample voiced frames for RMS vs Spectral Tilt alpha scatter (~220 points max for crisp rendering)
const allVoicedScatter: ScatterPoint[] = [];
const xs: number[] = [];
const ys: number[] = [];
for (let i = 0; i < numFrames; i++) {
const f = frames[i];
if (f.isVoiced && f.vowelBandRmsDb > -46 && Number.isFinite(f.spectralTiltAlpha)) {
xs.push(f.vowelBandRmsDb);
ys.push(f.spectralTiltAlpha);
if (i % 4 === 0) {
allVoicedScatter.push({
vowelRmsDb: Math.round(f.vowelBandRmsDb * 10) / 10,
spectralTiltAlpha: Math.round(f.spectralTiltAlpha * 10) / 10,
syllableId: f.activeSyllableId,
timeSec: f.timeSec,
});
}
}
}

const { r: rmsTiltPearsonR, slope: rmsTiltSlope, intercept: rmsTiltIntercept } =
computePearsonLinear(xs, ys);

const nSyl = Math.max(1, syllableMetrics.length);
const meanAbsCentError =
syllableMetrics.reduce((acc, m) => acc + m.absCentError, 0) / nSyl;
const pctWithin25c =
(syllableMetrics.filter((m) => m.absCentError <= 25).length / nSyl) * 100;
const meanVibratoExtentCents =
syllableMetrics.reduce((acc, m) => acc + m.vibratoExtentCents, 0) / nSyl;
const vibRateItems = syllableMetrics.filter((m) => m.vibratoRateHz > 0);
const meanVibratoRateHz =
vibRateItems.length > 0
? vibRateItems.reduce((acc, m) => acc + m.vibratoRateHz, 0) / vibRateItems.length
: 0;

const earlyBins = bloomArch.slice(0, 5).filter((b) => b.sampleCount > 0);
const lateBins = bloomArch.slice(12, 18).filter((b) => b.sampleCount > 0);
const earlyMean =
earlyBins.length > 0
? earlyBins.reduce((a, b) => a + b.meanVibratoCents, 0) / earlyBins.length
: 0;
const lateMean =
lateBins.length > 0
? lateBins.reduce((a, b) => a + b.meanVibratoCents, 0) / lateBins.length
: 0;

const codaMetrics = syllableMetrics.filter((m) => m.codaCvrDb !== null);
const droppedCodaCount = codaMetrics.filter((m) => m.codaDropped).length;

// ==========================================================================
// Pass 6: White-Box Glitch & Hiccup Forensics (V-Notch Hiccups + Δ²y Clicks)
// ==========================================================================
const glitches: GlitchMarker[] = [];
const boundarySecs: number[] = [];
for (const syl of score.syllables) {
if (syl.pitch <= 0) continue;
boundarySecs.push(syl.start_sec, syl.start_sec + syl.duration_sec);
}
let lastHiccupSec = -1;
for (let fi = 6; fi < frames.length - 6; fi++) {
const f = frames[fi];
if (!f.activeSyllableId) continue;
if (f.timeSec - lastHiccupSec < 0.09) continue;
let nearBoundary = false;
for (let bi = 0; bi < boundarySecs.length; bi++) {
if (Math.abs(f.timeSec - boundarySecs[bi]) <= 0.05) {
nearBoundary = true;
break;
}
}
if (nearBoundary) continue;
let bestDip = 0;
for (let k = 3; k <= 6; k++) {
// Require sustained vocal energy on both outer wings so a 10-15ms plosive burst + 20ms VOT after stop silence isn't misread as a mid-vowel hiccup
const preWing = frames[Math.max(0, fi - k - 5)].vowelBandRmsDb;
const postWing = frames[Math.min(frames.length - 1, fi + k + 5)].vowelBandRmsDb;
if (preWing <= -38 || postWing <= -38) continue;
const surr = Math.min(frames[fi - k].vowelBandRmsDb, frames[fi + k].vowelBandRmsDb);
const dip = surr - f.vowelBandRmsDb;
if (surr > -36 && dip > bestDip) bestDip = dip;
}
if (bestDip >= 9.0) {
glitches.push({
id: `hic_${glitches.length}`,
kind: 'hiccup',
timeSec: Math.round(f.timeSec * 1000) / 1000,
magnitude: Math.round(bestDip * 10) / 10,
label: `HICCUP -${bestDip.toFixed(1)}dB`,
});
lastHiccupSec = f.timeSec;
}
}

let lastClickSec = -1;
const winRadius = Math.min(441, Math.floor(sampleRate * 0.01));
for (let si = winRadius + 4; si < samples.length - winRadius - 4; si++) {
const d2 = Math.abs(samples[si + 1] - 2 * samples[si] + samples[si - 1]);
if (d2 <= 0.36) continue;
const tSec = si / sampleRate;
if (tSec - lastClickSec < 0.055) continue;
let maxNeigh = 1e-4;
for (let j = si - winRadius; j <= si + winRadius; j += 2) {
if (Math.abs(j - si) <= 8) continue;
const nd2 = Math.abs(samples[j + 1] - 2 * samples[j] + samples[j - 1]);
if (nd2 > maxNeigh) maxNeigh = nd2;
}
const ratio = d2 / maxNeigh;
if (ratio >= 1.85) {
glitches.push({
id: `clk_${glitches.length}`,
kind: 'click',
timeSec: Math.round(tSec * 1000) / 1000,
magnitude: Math.round(ratio * 10) / 10,
label: `CLICK ${ratio.toFixed(1)}x`,
});
lastClickSec = tSec;
}
}
// ==========================================================================
// Pass 7: Wave 19 Gate 5 — CPPS Periodicity & Transient Octave-Jump Detection
// ==========================================================================
const activeCppsVals: number[] = [];
const cppsHopFrames = 2; // 10 ms hop from 5 ms base frames
const cppsWinLen = 2048;
const cppsRe = new Float32Array(cppsWinLen);
const cppsIm = new Float32Array(cppsWinLen);
const cppsLogSpec = new Float32Array(cppsWinLen);
const cppsCepIm = new Float32Array(cppsWinLen);
const qMin = Math.max(1, Math.floor(sampleRate / 1000));
const qMax = Math.min((cppsWinLen >> 1) - 1, Math.floor(sampleRate / 60));
const qLen = Math.max(1, qMax - qMin + 1);
const qMean = (qMin + qMax) * 0.5;
let qVar = 0;
for (let q = qMin; q <= qMax; q++) {
  const dq = q - qMean;
  qVar += dq * dq;
}
qVar = Math.max(qVar, 1e-12);

let highCppsStart = -1;
let highCppsCount = 0;
let highCppsPeak = -Infinity;
let lowCppsStart = -1;
let lowCppsCount = 0;
let lowCppsMin = Infinity;

const flushHighCpps = () => {
  if (highCppsCount >= 12) {
    glitches.push({
      id: `cpps_hi_${glitches.length}`,
      kind: 'cpps_over_periodic',
      timeSec: Math.round(highCppsStart * 1000) / 1000,
      magnitude: Math.round(highCppsPeak * 10) / 10,
      label: `CPPS ${highCppsPeak.toFixed(1)}dB`,
    });
  }
  highCppsStart = -1;
  highCppsCount = 0;
  highCppsPeak = -Infinity;
};

const flushLowCpps = () => {
  if (lowCppsCount >= 10) {
    glitches.push({
      id: `cpps_lo_${glitches.length}`,
      kind: 'cpps_periodicity_drop',
      timeSec: Math.round(lowCppsStart * 1000) / 1000,
      magnitude: Math.round(lowCppsMin * 10) / 10,
      label: `CPPS ${lowCppsMin.toFixed(1)}dB`,
    });
  }
  lowCppsStart = -1;
  lowCppsCount = 0;
  lowCppsMin = Infinity;
};

for (let fi = 0; fi < frames.length; fi += cppsHopFrames) {
  const f = frames[fi];
  let nearEdge = false;
  for (let bi = 0; bi < boundarySecs.length; bi++) {
    if (Math.abs(f.timeSec - boundarySecs[bi]) <= 0.045) {
      nearEdge = true;
      break;
    }
  }
  const inSyl = score.syllables.length === 0 || f.activeSyllableId !== null;
  if (!inSyl || nearEdge || f.rmsDb <= -34) {
    flushHighCpps();
    flushLowCpps();
    continue;
  }

  const startSample = fi * hopSamples;
  for (let i = 0; i < cppsWinLen; i++) {
    cppsRe[i] = (samples[startSample + i] ?? 0) * HANN_2048[i];
    cppsIm[i] = 0;
  }
  fftInPlace(cppsRe, cppsIm, false);
  for (let i = 0; i < cppsWinLen; i++) {
    const p = cppsRe[i] * cppsRe[i] + cppsIm[i] * cppsIm[i];
    cppsLogSpec[i] = Math.log(p + 1e-12);
    cppsCepIm[i] = 0;
  }
  fftInPlace(cppsLogSpec, cppsCepIm, false);

  let cepMean = 0;
  for (let q = qMin; q <= qMax; q++) {
    const cp = cppsLogSpec[q] * cppsLogSpec[q] + cppsCepIm[q] * cppsCepIm[q];
    const cdb = 10 * Math.log10(cp + 1e-12);
    cppsCepIm[q] = cdb; // reuse buffer for smoothed quefrency profile
    cepMean += cdb;
  }
  cepMean /= qLen;

  let cov = 0;
  for (let q = qMin; q <= qMax; q++) {
    cov += (q - qMean) * (cppsCepIm[q] - cepMean);
  }
  const slope = cov / qVar;
  let cppsVal = -Infinity;
  for (let q = qMin; q <= qMax; q++) {
    const baseline = cepMean + slope * (q - qMean);
    const diff = cppsCepIm[q] - baseline;
    if (diff > cppsVal) cppsVal = diff;
  }

  if (Number.isFinite(cppsVal)) {
    activeCppsVals.push(cppsVal);
    if (cppsVal > 16.5) {
      if (highCppsStart < 0) highCppsStart = f.timeSec;
      highCppsCount++;
      if (cppsVal > highCppsPeak) highCppsPeak = cppsVal;
    } else {
      flushHighCpps();
    }
    if (cppsVal < 3.5) {
      if (lowCppsStart < 0) lowCppsStart = f.timeSec;
      lowCppsCount++;
      if (cppsVal < lowCppsMin) lowCppsMin = cppsVal;
    } else {
      flushLowCpps();
    }
  }
}
flushHighCpps();
flushLowCpps();

let cppsMedianDb: number | null = null;
let cppsP95Db: number | null = null;
if (activeCppsVals.length > 0) {
  activeCppsVals.sort((a, b) => a - b);
  const mid = activeCppsVals.length >> 1;
  const med = activeCppsVals.length % 2 === 1
    ? activeCppsVals[mid]
    : 0.5 * (activeCppsVals[mid - 1] + activeCppsVals[mid]);
  const p95Idx = Math.min(activeCppsVals.length - 1, Math.floor(0.95 * (activeCppsVals.length - 1)));
  cppsMedianDb = Math.round(med * 100) / 100;
  cppsP95Db = Math.round(activeCppsVals[p95Idx] * 100) / 100;
}

// Gate 5B: Transient 10-50 ms octave-jump / sub-harmonic halving glitches returning within 60 ms
let lastOctaveJumpSec = -1;
const octStep = 2; // 10 ms stride
for (let fi = octStep; fi < frames.length - octStep * 2; fi += octStep) {
  const prevF = frames[fi - octStep];
  const curF = frames[fi];
  if (curF.timeSec - lastOctaveJumpSec < 0.08) continue;
  if (prevF.f0Hz <= 75 || curF.f0Hz <= 75 || curF.rmsDb <= -34) continue;
  if (score.syllables.length > 0 && !curF.activeSyllableId) continue;
  let nearEdge = false;
  for (let bi = 0; bi < boundarySecs.length; bi++) {
    if (Math.abs(curF.timeSec - boundarySecs[bi]) <= 0.045) {
      nearEdge = true;
      break;
    }
  }
  if (nearEdge) continue;

  const dc0 = 1200 * Math.log2(curF.f0Hz / prevF.f0Hz);
  if (Math.abs(dc0) < 1050 || Math.abs(dc0) > 1350) continue;

  let j = fi;
  let steps = 0;
  let peakDc = dc0;
  while (j < frames.length && steps < 5 && frames[j].f0Hz > 75) {
    const dcJ = 1200 * Math.log2(frames[j].f0Hz / prevF.f0Hz);
    if (Math.abs(dcJ) >= 1050 && Math.abs(dcJ) <= 1350 && dcJ * dc0 > 0) {
      if (Math.abs(dcJ) > Math.abs(peakDc)) peakDc = dcJ;
      j += octStep;
      steps++;
    } else {
      break;
    }
  }
  if (steps >= 1 && steps <= 5 && j < frames.length && frames[j].f0Hz > 75) {
    const retDc = Math.abs(1200 * Math.log2(frames[j].f0Hz / prevF.f0Hz));
    if (retDc <= 150) {
      glitches.push({
        id: `oct_${glitches.length}`,
        kind: 'octave_jump_glitch',
        timeSec: Math.round(curF.timeSec * 1000) / 1000,
        magnitude: Math.round(Math.abs(peakDc) * 10) / 10,
        label: `OCT ${peakDc > 0 ? '+' : ''}${Math.round(peakDc)}c`,
      });
      lastOctaveJumpSec = curF.timeSec;
    }
  }
}

glitches.sort((a, b) => a.timeSec - b.timeSec);
const hiccupCount = glitches.filter((g) => g.kind === 'hiccup').length;
const clickCount = glitches.filter((g) => g.kind === 'click').length;
const cppsOverPeriodicCount = glitches.filter((g) => g.kind === 'cpps_over_periodic').length;
const cppsPeriodicityDropCount = glitches.filter((g) => g.kind === 'cpps_periodicity_drop').length;
const octaveJumpCount = glitches.filter((g) => g.kind === 'octave_jump_glitch').length;

const glareToWarmthDb: number | null =
  exprVoicedCount > 0
    ? Math.round(10 * Math.log10((exprGlarePowerSum + 1e-18) / (exprWarmthPowerSum + 1e-18)) * 100) / 100
    : null;

const phraseRmsDbs: number[] = [];
if (score.phrases && score.phrases.length >= 2) {
  for (const p of score.phrases) {
    if (!p.syllables || p.syllables.length === 0) continue;
    let pStart = Infinity;
    let pEnd = -Infinity;
    for (const s of p.syllables) {
      if (s.start_sec < pStart) pStart = s.start_sec;
      const se = s.start_sec + s.duration_sec;
      if (se > pEnd) pEnd = se;
    }
    if (!Number.isFinite(pStart) || pEnd <= pStart) continue;
    const i0 = Math.max(0, Math.floor(pStart / hopSec));
    const i1 = Math.min(frames.length - 1, Math.ceil(pEnd / hopSec));
    let sqAcc = 0;
    let cnt = 0;
    for (let fi = i0; fi <= i1; fi++) {
      const lin = Math.pow(10, frames[fi].rmsDb / 10);
      sqAcc += lin;
      cnt++;
    }
    if (cnt > 0) {
      phraseRmsDbs.push(10 * Math.log10(sqAcc / cnt + 1e-18));
    }
  }
}

let phraseDynamicRangeDb: number | null = null;
if (phraseRmsDbs.length >= 2) {
  let minP = Infinity;
  let maxP = -Infinity;
  for (const v of phraseRmsDbs) {
    if (v < minP) minP = v;
    if (v > maxP) maxP = v;
  }
  phraseDynamicRangeDb = Math.round((maxP - minP) * 100) / 100;
} else {
  const activeRms: number[] = [];
  for (let fi = 0; fi < frames.length; fi++) {
    if (frames[fi].rmsDb > -52) activeRms.push(frames[fi].rmsDb);
  }
  if (activeRms.length >= 2) {
    activeRms.sort((a, b) => a - b);
    const p10 = activeRms[Math.floor(0.10 * (activeRms.length - 1))];
    const p90 = activeRms[Math.floor(0.90 * (activeRms.length - 1))];
    phraseDynamicRangeDb = Math.round((p90 - p10) * 100) / 100;
  }
}

const vibratoMastery = computeVibratoMastery(frames, score.syllables, hopSec);
const summary: StemSummary = {
meanAbsCentError: Math.round(meanAbsCentError * 10) / 10,
pctWithin25c: Math.round(pctWithin25c * 10) / 10,
meanVibratoExtentCents: Math.round(meanVibratoExtentCents * 10) / 10,
meanVibratoRateHz: Math.round(meanVibratoRateHz * 10) / 10,
vibratoBloomIndex: Math.round((lateMean - earlyMean) * 10) / 10,
rmsTiltPearsonR: Math.round(rmsTiltPearsonR * 1000) / 1000,
rmsTiltSlope: Math.round(rmsTiltSlope * 1000) / 1000,
rmsTiltIntercept: Math.round(rmsTiltIntercept * 100) / 100,
meanRingDb: Math.round((syllableMetrics.reduce((a, m) => a + m.meanRingDb, 0) / nSyl) * 10) / 10,
meanGlareDb: Math.round((syllableMetrics.reduce((a, m) => a + m.meanGlareDb, 0) / nSyl) * 10) / 10,
meanRingMinusGlareDb:
Math.round((syllableMetrics.reduce((a, m) => a + m.ringMinusGlareDb, 0) / nSyl) * 10) / 10,
meanH1MinusH2Db:
Math.round((syllableMetrics.reduce((a, m) => a + m.meanH1MinusH2Db, 0) / nSyl) * 10) / 10,
meanPCenterDeltaMs:
Math.round((syllableMetrics.reduce((a, m) => a + m.pCenterDeltaMs, 0) / nSyl) * 10) / 10,
droppedCodaCount,
codaTotalCount: codaMetrics.length,
breathCount: breaths.length,
sustainedClashCount: clashes.length,
hiccupCount,
clickCount,
cpps_median_db: cppsMedianDb,
cpps_p95_db: cppsP95Db,
cppsOverPeriodicCount,
cppsPeriodicityDropCount,
octaveJumpCount,
glareToWarmthDb,
phraseDynamicRangeDb,
...vibratoMastery,
studioScorecard: computeStudioScorecard({
  hiccupCount,
  clickCount,
  cppsOverPeriodicCount,
  cppsPeriodicityDropCount,
  octaveJumpCount,
  vibratoMedianRateHz: vibratoMastery.vibratoMedianRateHz,
  vibratoMedianExtentCents: vibratoMastery.vibratoMedianExtentCents,
  vibratoDelayedOnsetRatio: vibratoMastery.vibratoDelayedOnsetRatio,
  vibratoVerdict: vibratoMastery.vibratoVerdict,
  glareToWarmthDb,
  phraseDynamicRangeDb,
  cppsMedianDb,
}),
};

return {
stemId,
sampleRate,
hopSec,
durationSec,
frames,
syllableMetrics,
breaths,
clashes,
glitches,
bloomArch,
rmsTiltScatter: allVoicedScatter,
summary,
};
}
