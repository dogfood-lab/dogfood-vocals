import { ScoreData } from './types';
import { parseScoreJson } from './parsers';
import { midiToFreq } from './musicTheory';

/**
* Deterministic PRNG (Mulberry32) so synthesized breaths and fricative consonants
* are 100% reproducible across every run and unit test.
*/
function createSeededRng(seed: number): () => number {
let a = seed >>> 0;
return () => {
a = (a + 0x6d2b79f5) | 0;
let t = Math.imul(a ^ (a >>> 15), 1 | a);
t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
}

/**
* Builds the authentic Amazing Grace (Db Major, 3/4, 72 BPM) Calibration Benchmark score
* matching the dogfood-vocals score.json schema, including non-uniform human agogic rubato timing.
*/
export function buildCalibrationBenchmarkScore(): ScoreData {
// Nominal beat = 60 / 72 = 0.8333 s; rubato stretches phrase peaks ("grace", "sweet", "me!")
const rawScoreJson = {
title: 'Amazing Grace (Calibration Benchmark — Db Major)',
key: 'Db',
bpm: 72,
time_signature: '3/4',
chords: [
{ start_sec: 0.0, end_sec: 1.0, symbol: 'Db', bass_midi: 49, voicing_midis: [49, 56, 61, 65] },
{ start_sec: 1.0, end_sec: 3.55, symbol: 'Db', bass_midi: 49, voicing_midis: [49, 56, 61, 65] },
{ start_sec: 3.55, end_sec: 6.25, symbol: 'Db/F', bass_midi: 53, voicing_midis: [53, 56, 61, 65] },
{ start_sec: 6.25, end_sec: 8.85, symbol: 'Gb', bass_midi: 54, voicing_midis: [54, 58, 61, 66] },
{ start_sec: 8.85, end_sec: 11.75, symbol: 'Db', bass_midi: 49, voicing_midis: [49, 56, 61, 65] },
{ start_sec: 11.75, end_sec: 14.30, symbol: 'Db', bass_midi: 49, voicing_midis: [49, 56, 61, 65] },
{ start_sec: 14.30, end_sec: 16.95, symbol: 'Bbm7', bass_midi: 46, voicing_midis: [46, 53, 56, 61] },
{ start_sec: 16.95, end_sec: 20.40, symbol: 'Ab7', bass_midi: 44, voicing_midis: [44, 51, 54, 60, 63] },
],
phrases: [
{
pid: 1,
lyrics: 'Amazing grace, how sweet the sound,',
syllables: [
{
word: 'Amazing', syl_text: 'A-', bar: 1, beat: 3, duration_beats: 1,
start_sec: 0.20, duration_sec: 0.78, pitch: 56, stress: 0,
hasPreConsonant: false, hasCodaConsonant: false, isDiphthong: false,
},
{
word: 'Amazing', syl_text: 'ma-', bar: 2, beat: 1, duration_beats: 2,
start_sec: 1.00, duration_sec: 1.66, pitch: 61, stress: 1,
hasPreConsonant: true, hasCodaConsonant: false, isDiphthong: true,
},
{
word: 'Amazing', syl_text: 'zing', bar: 2, beat: 3, duration_beats: 0.5,
start_sec: 2.68, duration_sec: 0.41, pitch: 65, stress: 0,
hasPreConsonant: true, hasCodaConsonant: false, isDiphthong: false,
},
{
word: 'Amazing', syl_text: '—', bar: 2, beat: 3.5, duration_beats: 0.5,
start_sec: 3.10, duration_sec: 0.43, pitch: 61, stress: 0,
hasPreConsonant: false, hasCodaConsonant: true, codaPhoneme: '/ŋ/', isDiphthong: false,
},
{
word: 'grace', syl_text: 'grace,', bar: 3, beat: 1, duration_beats: 2,
start_sec: 3.55, duration_sec: 1.82, pitch: 65, stress: 1,
hasPreConsonant: true, hasCodaConsonant: true, codaPhoneme: '/s/', isDiphthong: true,
},
{
word: 'how', syl_text: 'how', bar: 3, beat: 3, duration_beats: 1,
start_sec: 5.42, duration_sec: 0.81, pitch: 63, stress: 0,
hasPreConsonant: true, hasCodaConsonant: false, isDiphthong: true,
},
{
word: 'sweet', syl_text: 'sweet', bar: 4, beat: 1, duration_beats: 2,
start_sec: 6.25, duration_sec: 1.72, pitch: 61, stress: 1,
hasPreConsonant: true, hasCodaConsonant: true, codaPhoneme: '/t/', isDiphthong: false,
},
{
word: 'the', syl_text: 'the', bar: 4, beat: 3, duration_beats: 1,
start_sec: 8.02, duration_sec: 0.80, pitch: 58, stress: 0,
hasPreConsonant: true, hasCodaConsonant: false, isDiphthong: false,
},
{
word: 'sound', syl_text: 'sound,', bar: 5, beat: 1, duration_beats: 2,
start_sec: 8.85, duration_sec: 1.62, pitch: 56, stress: 1,
hasPreConsonant: true, hasCodaConsonant: true, codaPhoneme: '/d/', isDiphthong: true,
},
],
},
{
pid: 2,
lyrics: 'That saved a wretch like me!',
syllables: [
{
word: 'That', syl_text: 'That', bar: 5, beat: 3, duration_beats: 1,
start_sec: 10.95, duration_sec: 0.78, pitch: 56, stress: 0,
hasPreConsonant: true, hasCodaConsonant: true, codaPhoneme: '/t/', isDiphthong: false,
},
{
word: 'saved', syl_text: 'saved', bar: 6, beat: 1, duration_beats: 2,
start_sec: 11.75, duration_sec: 1.68, pitch: 61, stress: 1,
hasPreConsonant: true, hasCodaConsonant: true, codaPhoneme: '/d/', isDiphthong: true,
},
{
word: 'a', syl_text: 'a', bar: 6, beat: 3, duration_beats: 0.5,
start_sec: 13.46, duration_sec: 0.40, pitch: 65, stress: 0,
hasPreConsonant: false, hasCodaConsonant: false, isDiphthong: false,
},
{
word: 'a', syl_text: '—', bar: 6, beat: 3.5, duration_beats: 0.5,
start_sec: 13.87, duration_sec: 0.41, pitch: 61, stress: 0,
hasPreConsonant: false, hasCodaConsonant: false, isDiphthong: false,
},
{
word: 'wretch', syl_text: 'wretch', bar: 7, beat: 1, duration_beats: 2,
start_sec: 14.30, duration_sec: 1.76, pitch: 65, stress: 1,
hasPreConsonant: true, hasCodaConsonant: true, codaPhoneme: '/tʃ/', isDiphthong: false,
},
{
word: 'like', syl_text: 'like', bar: 7, beat: 3, duration_beats: 1,
start_sec: 16.12, duration_sec: 0.80, pitch: 63, stress: 0,
hasPreConsonant: true, hasCodaConsonant: true, codaPhoneme: '/k/', isDiphthong: true,
},
{
word: 'me', syl_text: 'me!', bar: 8, beat: 1, duration_beats: 3,
start_sec: 16.95, duration_sec: 2.95, pitch: 68, stress: 1,
hasPreConsonant: true, hasCodaConsonant: false, isDiphthong: false,
},
],
},
],
};

return parseScoreJson(JSON.stringify(rawScoreJson));
}

/**
* Simple two-pole resonant bandpass biquad filter applied to a Float32Array noise buffer
* to create realistic fricatives (/s, t, d, tʃ/) and inspiratory breath noise.
*/
function applyBandpass(
input: Float32Array,
sampleRate: number,
centerHz: number,
q: number
): Float32Array {
const out = new Float32Array(input.length);
const w0 = (2 * Math.PI * centerHz) / sampleRate;
const alpha = Math.sin(w0) / (2 * q);
const cosW0 = Math.cos(w0);

const b0 = alpha;
const b1 = 0;
const b2 = -alpha;
const a0 = 1 + alpha;
const a1 = -2 * cosW0;
const a2 = 1 - alpha;

const nb0 = b0 / a0;
const nb1 = b1 / a0;
const nb2 = b2 / a0;
const na1 = a1 / a0;
const na2 = a2 / a0;

let x1 = 0;
let x2 = 0;
let y1 = 0;
let y2 = 0;

for (let i = 0; i < input.length; i++) {
const x0 = input[i];
const y0 = nb0 * x0 + nb1 * x1 + nb2 * x2 - na1 * y1 - na2 * y2;
out[i] = y0;
x2 = x1;
x1 = x0;
y2 = y1;
y1 = y0;
}
return out;
}

/**
* Synthesizes two deterministic 44.1 kHz vocal test stems + optional accompaniment backing mix
* in pure Float32 PCM (zero fake data: both stems run through the exact same real DSP analyzer).
*
* 1) Coupled Human-Physics Reference:
*    - Expressive onset scoops (-38c -> 0c), Just Intonation attraction (-13.7c on F4 over Db)
*    - Delayed Vibrato Bloom Arch (straight onset 0-25%, blooming to ±27c @ 5.6 Hz by 65%)
*    - Positive RMS <-> Spectral Tilt alpha biomechanical coupling (louder = richer 1-5 kHz, lower H1-H2)
*    - Singer's Formant Ring (2.85 kHz formant peak), low metallic glare
*    - Pre-beat consonant lead-ins (40-65ms), crisp coda fricatives (CVR ~ -16 to -20 dB)
*    - Realistic inter-phrase inspiratory breath (~310 ms) + 48 ms glottal closure gap before "That"
*
* 2) Dead-Flat Top-Hat Synthetic (SVS Baseline):
*    - Robotic top-hat LFO vibrato (±44c @ 6.9 Hz from 0% to 100%, zero bloom arch)
*    - Rigid 12-TET pitch with vocoder glare (4.4 kHz metallic spike), flat/inverted RMS<->Tilt coupling
*    - Dropped final /s, t, d, tʃ/ coda consonants (CVR < -31 dB)
*    - Missing inter-phrase breath
*    - Deliberate +72c sharp drift on Bar 7 "wretch" (F4 -> F#4 clash against Bbm7 F/C tones > 250ms)
*      and +34c sharp drift on high Ab4 "me!" so Lens 1 & Lens 4 demonstrate real metrology flags!
*/
export function synthesizeCalibrationBenchmarkAudio(
score: ScoreData,
sampleRate = 44100
): {
humanSamples: Float32Array;
syntheticSamples: Float32Array;
backingSamples: Float32Array;
sampleRate: number;
} {
const totalSec = Math.max(score.totalDurationSec + 0.4, 20.6);
const totalSamples = Math.ceil(totalSec * sampleRate);

const humanSamples = new Float32Array(totalSamples);
const syntheticSamples = new Float32Array(totalSamples);
const backingSamples = new Float32Array(totalSamples);

const rngHuman = createSeededRng(441001);
const rngSynth = createSeededRng(441002);

// ==========================================================================
// 1. Synthesize Vocal Stems Syllable-by-Syllable with Real Harmonic Physics
// ==========================================================================
for (let sIdx = 0; sIdx < score.syllables.length; sIdx++) {
const syl = score.syllables[sIdx];
const baseFreq = midiToFreq(syl.pitch);

// Dynamic phrasing intensity (higher pitch & stressed beats sung with stronger vocal effort)
const phraseEffort =
0.38 +
(syl.stress ? 0.28 : 0.0) +
Math.max(0, (syl.pitch - 56) / 14) * 0.34; // 0.38 .. 1.00

const startSample = Math.floor(syl.start_sec * sampleRate);
const durSamples = Math.floor(syl.duration_sec * sampleRate);

// ---- A. Coupled Human-Physics Reference ----
{
// Natural human micro-timing: P-center sits ~12-28 ms expressively around beat
const humanOnsetShift = Math.round(((syl.stress ? 0.014 : 0.022) * sampleRate));
const noteStart = Math.max(0, startSample + humanOnsetShift);
const noteLen = Math.max(100, durSamples - Math.round(0.03 * sampleRate));

// Pre-beat unvoiced consonant lead-in [C_on -> V_on] (45-68 ms before vowel onset)
if (syl.hasPreConsonant) {
const preLen = Math.round((0.048 + (sIdx % 3) * 0.01) * sampleRate);
const preStart = Math.max(0, noteStart - preLen);
const rawNoise = new Float32Array(preLen);
for (let i = 0; i < preLen; i++) rawNoise[i] = (rngHuman() * 2 - 1);
const fric = applyBandpass(rawNoise, sampleRate, 6200, 1.8);
for (let i = 0; i < preLen; i++) {
const env = Math.sin((Math.PI * i) / preLen);
const idx = preStart + i;
if (idx < totalSamples) {
humanSamples[idx] += fric[i] * env * 0.14 * phraseEffort;
}
}
}

// Just Intonation attraction: F4 (65) is Major 3rd over Db -> human naturally tunes ~ -12 cents!
let jiOffsetCents = 0;
if (syl.pitch === 65 && (syl.bar === 2 || syl.bar === 3 || syl.bar === 6)) {
jiOffsetCents = -12.5;
} else if (syl.pitch === 68 && syl.bar === 8) {
jiOffsetCents = +2.5; // Pure 5th / climax lift
} else {
jiOffsetCents = ((sIdx % 5) - 2) * 3.5; // Subtle ±7c organic intonation
}

// Continuous phase accumulation for glitch-free vibrato & onset scoop
let phase = 0;
const vibRateHz = 5.4 + (sIdx % 3) * 0.25;
const maxVibCents = syl.duration_sec >= 1.1 ? 28 : syl.duration_sec >= 0.7 ? 16 : 6;

// Vocal tract formant centers (F1, F2, Singer's Formant Ring ~2850 Hz)
const f1 = syl.isDiphthong ? 680 : 540;
const f2 = syl.isDiphthong ? 1280 : 1650;
const fRing = 2850;

const harmonicWeights = new Float32Array(21);
const maxHarmonic = Math.min(18, Math.floor(5800 / baseFreq));
const BLOCK = 64;
let instFreq = baseFreq;
let amp = 0;

for (let i = 0; i < noteLen; i++) {
const idx = noteStart + i;
if (idx >= totalSamples) break;

if ((i & (BLOCK - 1)) === 0) {
const tLocal = i / sampleRate;
const normPos = i / noteLen;

// Smooth human amplitude arch (crescendo-decrescendo swell -> strong RMS variance for RMS<->Tilt r!)
const attack = Math.min(1, tLocal / 0.045);
const release = Math.min(1, (noteLen - i) / (0.065 * sampleRate));
const swell = 0.62 + 0.48 * Math.sin(Math.PI * Math.pow(normPos, 0.85));
const dynEffort = Math.max(0.22, Math.min(1.0, phraseEffort * swell));
amp = attack * release * (0.14 + 0.36 * dynEffort) * 0.42;

// Onset scoop (-36c -> 0c over first 95ms)
const scoopCents = tLocal < 0.095 ? -36 * Math.pow(1 - tLocal / 0.095, 2) : 0;

// Delayed Vibrato Bloom Arch: straight tone 0..24%, smooth bloom to peak at 68%
const bloomEnv =
normPos < 0.22
? 0.04
: Math.min(1, Math.pow((normPos - 0.22) / 0.45, 1.35)) *
(normPos > 0.88 ? Math.max(0.25, 1 - (normPos - 0.88) / 0.14) : 1);
const vibCents = maxVibCents * bloomEnv * Math.sin(2 * Math.PI * vibRateHz * tLocal);
instFreq = baseFreq * Math.pow(2, (jiOffsetCents + scoopCents + vibCents) / 1200);

// Coupled Human-Physics harmonic spectrum:
const tiltSlope = 1.75 - 0.82 * dynEffort;
const f2Shifted = syl.isDiphthong && normPos > 0.65 ? f2 + (normPos - 0.65) * 950 : f2;

for (let h = 1; h <= maxHarmonic; h++) {
const fh = h * instFreq;
let hAmp = Math.pow(h, -tiltSlope);
if (h === 1) hAmp *= 1.15 - 0.30 * dynEffort;
if (h === 2) hAmp *= 0.85 + 0.35 * dynEffort;

const g1 = Math.exp(-Math.pow((fh - f1) / 260, 2));
const g2 = Math.exp(-Math.pow((fh - f2Shifted) / 380, 2)) * 0.85;
const gRing = Math.exp(-Math.pow((fh - fRing) / 360, 2)) * (0.45 + 0.75 * dynEffort);
const glareAtten = fh > 3600 ? 0.24 : 1.0;
harmonicWeights[h] = hAmp * (0.35 + g1 + g2 + gRing) * glareAtten;
}
}

phase += (2 * Math.PI * instFreq) / sampleRate;
// Fast Chebyshev recurrence: sin(h * p) = 2*cos(p)*sin((h-1)*p) - sin((h-2)*p)
const c1 = Math.cos(phase);
const s1 = Math.sin(phase);
const twoC = 2 * c1;
let sPrev2 = 0;
let sPrev1 = s1;
let sampleVal = harmonicWeights[1] * s1;
for (let h = 2; h <= maxHarmonic; h++) {
const sCur = twoC * sPrev1 - sPrev2;
sampleVal += harmonicWeights[h] * sCur;
sPrev2 = sPrev1;
sPrev1 = sCur;
}

humanSamples[idx] += sampleVal * amp;
}

// Audible Coda Consonant Fricative/Plosive Burst (/s, t, d, tʃ, k/) -> CVR ~ -16 to -21 dB (NOT dropped)
if (syl.hasCodaConsonant) {
const codaLen = Math.round(0.075 * sampleRate);
const codaStart = Math.min(totalSamples - codaLen - 1, noteStart + noteLen - Math.round(0.015 * sampleRate));
if (codaStart > 0) {
const rawNoise = new Float32Array(codaLen);
for (let i = 0; i < codaLen; i++) rawNoise[i] = rngHuman() * 2 - 1;
const centerHz = syl.codaPhoneme === '/s/' ? 7200 : syl.codaPhoneme === '/tʃ/' ? 5400 : 5800;
const fric = applyBandpass(rawNoise, sampleRate, centerHz, 1.4);
for (let i = 0; i < codaLen; i++) {
const env = Math.sin((Math.PI * i) / codaLen);
humanSamples[codaStart + i] += fric[i] * env * 0.24;
}
}
}
}

// ---- B. Dead-Flat Top-Hat Synthetic Baseline (SVS Artifacts) ----
{
// Rigid mechanical grid timing (Δt_vowel ≈ 0ms), no pre-beat consonant lead-in
const noteStart = startSample;
const noteLen = Math.max(100, durSamples - Math.round(0.012 * sampleRate));

// Deliberate SVS intonation flaws so Lens 1 & Lens 4 highlight real metrology anomalies:
let synthDetuneCents = 4.0;
if (syl.bar === 7 && syl.beat === 1) synthDetuneCents = 98.0; // SVS semitone quantization error -> Gb4 minor-2nd clash against Bbm7 (F4)!
else if (syl.bar === 8 && syl.beat === 1) synthDetuneCents = 36.0; // Amber marginal
else if (syl.bar === 3 && syl.beat === 1) synthDetuneCents = 28.0; // Amber marginal
else if (syl.bar === 4 && syl.beat === 1) synthDetuneCents = -29.0; // Amber marginal

let phase = 0;
const vibRateHz = 6.9; // Fast mechanical LFO
const topHatVibCents = syl.bar === 7 && syl.beat === 1 ? 34 : syl.duration_sec >= 0.45 ? 43 : 22;
const harmonicWeights = new Float32Array(22);
const maxHarmonic = Math.min(20, Math.floor(6200 / baseFreq));
const BLOCK = 64;
let instFreq = baseFreq;
let amp = 0;

for (let i = 0; i < noteLen; i++) {
const idx = noteStart + i;
if (idx >= totalSamples) break;

if ((i & (BLOCK - 1)) === 0) {
const tLocal = i / sampleRate;
const normPos = i / noteLen;

const attack = Math.min(1, tLocal / 0.012);
const release = Math.min(1, (noteLen - i) / (0.018 * sampleRate));
const flatSwell = 0.84 + 0.16 * Math.sin(Math.PI * normPos);
const dynEffort = 0.45 + 0.35 * phraseEffort * flatSwell;
amp = attack * release * (0.20 + 0.26 * dynEffort) * 0.38;

const vibCents = topHatVibCents * Math.sin(2 * Math.PI * vibRateHz * tLocal);
instFreq = baseFreq * Math.pow(2, (synthDetuneCents + vibCents) / 1200);

const invertedTiltSlope = 1.05 + 0.48 * dynEffort;
for (let h = 1; h <= maxHarmonic; h++) {
const fh = h * instFreq;
let hAmp = Math.pow(h, -invertedTiltSlope);
if (h === 1) hAmp *= 1.45;
if (h === 2) hAmp *= 0.65;

const g1 = Math.exp(-Math.pow((fh - 620) / 300, 2));
const gRing = Math.exp(-Math.pow((fh - 2850) / 320, 2)) * 0.15;
const gGlare = Math.exp(-Math.pow((fh - 4450) / 520, 2)) * (1.55 - 0.45 * dynEffort);
harmonicWeights[h] = hAmp * (0.32 + g1 + gRing + gGlare);
}
}

phase += (2 * Math.PI * instFreq) / sampleRate;
const c1 = Math.cos(phase);
const s1 = Math.sin(phase);
const twoC = 2 * c1;
let sPrev2 = 0;
let sPrev1 = s1;
let sampleVal = harmonicWeights[1] * s1;
for (let h = 2; h <= maxHarmonic; h++) {
const sCur = twoC * sPrev1 - sPrev2;
sampleVal += harmonicWeights[h] * sCur;
sPrev2 = sPrev1;
sPrev1 = sCur;
}

const buzz = (rngSynth() * 2 - 1) * 0.002;
syntheticSamples[idx] += sampleVal * amp + buzz;
}
}
}

// ==========================================================================
// 2. Inter-Phrase Inspiratory Breath (Human Reference ONLY) between "sound," & "That"
//    Gap is [10.47s -> 10.95s] (~480 ms). Breath spans [10.56s -> 10.89s] (330 ms)
//    leaving a ~60 ms pre-attack glottal closure gap before "That" at 10.95s!
// ==========================================================================
{
const breathStartSec = 10.56;
const breathDurSec = 0.33;
const bStart = Math.floor(breathStartSec * sampleRate);
const bLen = Math.floor(breathDurSec * sampleRate);
const raw = new Float32Array(bLen);
for (let i = 0; i < bLen; i++) raw[i] = rngHuman() * 2 - 1;
const filtered = applyBandpass(raw, sampleRate, 2400, 0.9);
for (let i = 0; i < bLen; i++) {
const env = Math.pow(Math.sin((Math.PI * i) / bLen), 0.75);
const idx = bStart + i;
if (idx < totalSamples) {
humanSamples[idx] += filtered[i] * env * 0.11; // ~ -31 dB inspiratory breath
}
}
}

// ==========================================================================
// 3. Warm Accompaniment Backing Mix (Db Major chord pad for optional playback)
// ==========================================================================
for (const ch of score.chords) {
const cStart = Math.floor(ch.start_sec * sampleRate);
const cEnd = Math.min(totalSamples, Math.floor(ch.end_sec * sampleRate));
const cLen = cEnd - cStart;
if (cLen <= 0) continue;

const notes = [ch.bass_midi, ...ch.voicing_midis];
const scale = 0.16 / Math.sqrt(notes.length);
for (const midi of notes) {
const freq = midiToFreq(midi);
const w = (2 * Math.PI * freq) / sampleRate;
const cosW = Math.cos(w);
const sinW = Math.sin(w);
let c1 = 1;
let s1 = 0;
const decayStep = Math.exp(-0.32 / sampleRate);
let decayEnv = 1;
const attackLen = Math.max(1, Math.floor(0.04 * sampleRate));
const releaseLen = Math.max(1, Math.floor(0.08 * sampleRate));

for (let i = 0; i < cLen; i++) {
const atk = i < attackLen ? i / attackLen : 1;
const rel = cLen - i < releaseLen ? (cLen - i) / releaseLen : 1;
const env = atk * rel * decayEnv * scale;
decayEnv *= decayStep;

// sin(2x) = 2*sin(x)*cos(x), sin(3x) = 3*sin(x) - 4*sin^3(x)
const s2 = 2 * s1 * c1;
const s3 = s1 * (3 - 4 * s1 * s1);
backingSamples[cStart + i] += (0.65 * s1 + 0.25 * s2 + 0.10 * s3) * env;

const nextC = c1 * cosW - s1 * sinW;
const nextS = s1 * cosW + c1 * sinW;
c1 = nextC;
s1 = nextS;
}
}
}

return { humanSamples, syntheticSamples, backingSamples, sampleRate };
}
