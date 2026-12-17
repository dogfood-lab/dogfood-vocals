import { BijectionAnchor, BijectionMap, ScoreData, ZoomPreset } from './types';

/**
* Builds an exact piecewise-linear bijection:
*   phi (musical beat phase) <-> t(phi) (rubato-warped physical seconds) <-> x = J(phi) (horizontal SVG pixels)
*
* Guarantees strictly monotonic knots so that:
* - Every notehead center x = J(phi_note) aligns to < 0.5 px with t(phi_note) across all 5 stacked lenses.
* - Non-uniform human agogic rubato warps t(phi) while keeping engraved score spacing readable and exact.
*/
export function buildBijectionMap(
score: ScoreData,
zoom: ZoomPreset,
viewportWidthPx = 1080
): BijectionMap {
const leftMarginPx = 112; // Room for Clef + Key Signature (up to 7 flats) + Time Signature
const rightMarginPx = 64;

// Determine musical beat phase span
const syllables = score.syllables;
const firstBar = score.startBar;
const phiMin = syllables.length > 0
? Math.min(syllables[0].phi_start - 0.5, (firstBar - 1) * score.beatsPerBar)
: 0;
const phiMax = syllables.length > 0
? Math.max(syllables[syllables.length - 1].phi_end + 0.75, score.totalBeats)
: Math.max(score.totalBeats, 12);
const phiSpan = Math.max(1, phiMax - phiMin);

// Horizontal scale based on zoom preset
const usableViewport = Math.max(760, viewportWidthPx - leftMarginPx - rightMarginPx);
let pixelsPerBeat: number;
if (zoom === '4bars') {
pixelsPerBeat = usableViewport / (4 * score.beatsPerBar);
} else if (zoom === '8bars') {
pixelsPerBeat = usableViewport / (8 * score.beatsPerBar);
} else {
pixelsPerBeat = Math.max(54, usableViewport / phiSpan);
}
pixelsPerBeat = Math.max(44, Math.min(180, pixelsPerBeat));

// Build sorted anchor knots (phi, t) from syllable boundaries so human rubato is tracked exactly
const rawKnots: Array<{ phi: number; t: number; label?: string }> = [];
const nominalSecPerBeat = 60 / Math.max(20, score.bpm);

if (syllables.length > 0) {
const first = syllables[0];
const leadPhi = first.phi_start - phiMin;
const t0 = Math.max(0, first.start_sec - leadPhi * nominalSecPerBeat);
rawKnots.push({ phi: phiMin, t: t0, label: 'start' });

for (let i = 0; i < syllables.length; i++) {
const syl = syllables[i];
rawKnots.push({
phi: syl.phi_start,
t: syl.start_sec,
label: `${syl.bar}.${syl.beat}:${syl.syl_text}`,
});
const next = syllables[i + 1];
// Add explicit syllable-end knot only when followed by a genuine rest gap or at the final syllable
if (!next || next.phi_start - syl.phi_end > 0.02) {
rawKnots.push({
phi: syl.phi_end,
t: syl.start_sec + syl.duration_sec,
});
}
}

const last = syllables[syllables.length - 1];
const lastEndT = last.start_sec + last.duration_sec;
const tailPhi = Math.max(0.25, phiMax - last.phi_end);
rawKnots.push({
phi: phiMax,
t: Math.max(score.totalDurationSec, lastEndT + tailPhi * nominalSecPerBeat),
label: 'end',
});
} else {
rawKnots.push({ phi: phiMin, t: 0, label: 'start' });
rawKnots.push({ phi: phiMax, t: phiSpan * nominalSecPerBeat, label: 'end' });
}

// Sort by phi and enforce strict monotonicity in both phi and t
rawKnots.sort((a, b) => a.phi - b.phi || a.t - b.t);

const anchors: BijectionAnchor[] = [];
const EPS_PHI = 1e-4;
const EPS_T = 1e-4;

for (const knot of rawKnots) {
const x = leftMarginPx + (knot.phi - phiMin) * pixelsPerBeat;
if (anchors.length === 0) {
anchors.push({ phi: knot.phi, t: Math.max(0, knot.t), x, label: knot.label });
continue;
}
const prev = anchors[anchors.length - 1];
if (knot.phi - prev.phi < EPS_PHI) {
// Authoritative labeled onset replaces unlabeled boundary at identical phi
if (knot.label) {
prev.t = Math.max(prev.t, knot.t);
prev.label = knot.label;
}
continue;
}
const monotonicT = Math.max(prev.t + EPS_T, knot.t);
anchors.push({
phi: knot.phi,
t: monotonicT,
x,
label: knot.label,
});
}

const totalWidthPx = Math.ceil(leftMarginPx + phiSpan * pixelsPerBeat + rightMarginPx);
const tMin = anchors[0].t;
const tMax = anchors[anchors.length - 1].t;

const phiToX = (phi: number): number => {
return leftMarginPx + (phi - phiMin) * pixelsPerBeat;
};

const xToPhi = (x: number): number => {
return phiMin + (x - leftMarginPx) / pixelsPerBeat;
};

const phiToTime = (phi: number): number => {
if (phi <= anchors[0].phi) {
if (anchors.length < 2) return anchors[0].t;
const slope = (anchors[1].t - anchors[0].t) / (anchors[1].phi - anchors[0].phi);
return anchors[0].t + (phi - anchors[0].phi) * slope;
}
const last = anchors[anchors.length - 1];
if (phi >= last.phi) {
const prev = anchors[anchors.length - 2] ?? last;
const slope = prev !== last ? (last.t - prev.t) / (last.phi - prev.phi) : nominalSecPerBeat;
return last.t + (phi - last.phi) * slope;
}

// Binary search for segment
let lo = 0;
let hi = anchors.length - 1;
while (lo + 1 < hi) {
const mid = (lo + hi) >> 1;
if (anchors[mid].phi <= phi) lo = mid;
else hi = mid;
}
const a = anchors[lo];
const b = anchors[hi];
const frac = (phi - a.phi) / (b.phi - a.phi);
return a.t + frac * (b.t - a.t);
};

const timeToPhi = (t: number): number => {
if (t <= anchors[0].t) {
if (anchors.length < 2) return anchors[0].phi;
const slope = (anchors[1].phi - anchors[0].phi) / (anchors[1].t - anchors[0].t);
return anchors[0].phi + (t - anchors[0].t) * slope;
}
const last = anchors[anchors.length - 1];
if (t >= last.t) {
const prev = anchors[anchors.length - 2] ?? last;
const slope = prev !== last ? (last.phi - prev.phi) / (last.t - prev.t) : 1 / nominalSecPerBeat;
return last.phi + (t - last.t) * slope;
}

let lo = 0;
let hi = anchors.length - 1;
while (lo + 1 < hi) {
const mid = (lo + hi) >> 1;
if (anchors[mid].t <= t) lo = mid;
else hi = mid;
}
const a = anchors[lo];
const b = anchors[hi];
const frac = (t - a.t) / (b.t - a.t);
return a.phi + frac * (b.phi - a.phi);
};

const timeToX = (t: number): number => phiToX(timeToPhi(t));
const xToTime = (x: number): number => phiToTime(xToPhi(x));

const bpmAtPhi = (phi: number): number => {
const h = 0.25; // quarter-beat centered difference for smooth instantaneous tempo
const t0 = phiToTime(Math.max(phiMin, phi - h));
const t1 = phiToTime(Math.min(phiMax, phi + h));
const dPhi = Math.min(phiMax, phi + h) - Math.max(phiMin, phi - h);
const dt = t1 - t0;
if (dt <= 1e-5 || dPhi <= 1e-5) return score.bpm;
const rawBpm = 60 * (dPhi / dt);
return Math.max(30, Math.min(220, rawBpm));
};

return {
anchors,
leftMarginPx,
rightMarginPx,
totalWidthPx,
pixelsPerBeat,
phiMin,
phiMax,
tMin,
tMax,
phiToX,
xToPhi,
phiToTime,
timeToPhi,
timeToX,
xToTime,
bpmAtPhi,
};
}
