import React, { useCallback, useLayoutEffect, useMemo, useRef, useSyncExternalStore } from 'react';
import {
BijectionMap,
ClefType,
ConsonanceRole,
LensVisibility,
ScoreData,
StemTrack,
SyllableNote,
} from '../engine/types';
import {
createHoverStore,
HoverStore,
PlaybackTimeStore,
} from '../playbackTimeStore';
import {
accuracyColorHex,
continuousMidiToStaffStep,
getKeySigAccidentalSteps,
JI_REFERENCE_TICKS,
midiToNoteName,
midiToStaffPosition,
parseKeySignature,
} from '../engine/musicTheory';

interface ScoreStageProps {
svgRef: React.RefObject<SVGSVGElement | null>;
score: ScoreData;
bijection: BijectionMap;
stems: StemTrack[];
activeStemId: string;
clef: ClefType;
lenses: LensVisibility;
playbackTimeStore: PlaybackTimeStore;
selectedSyllableId: string | null;
onSelectSyllable: (syl: SyllableNote) => void;
onSeekTime: (sec: number) => void;
}

function computeHoverProbe(
hoverX: number | null,
activeStem: StemTrack | null,
bijection: BijectionMap,
beatsPerBar: number
) {
if (hoverX === null || !activeStem) return null;
const t = bijection.xToTime(hoverX);
const phi = bijection.xToPhi(hoverX);
const bar = Math.floor(phi / beatsPerBar) + 1;
const beat = (phi - (bar - 1) * beatsPerBar) + 1;
const frameIdx = Math.max(
0,
Math.min(activeStem.analysis.frames.length - 1, Math.round(t / activeStem.analysis.hopSec))
);
const frame = activeStem.analysis.frames[frameIdx];
return { t, bar, beat, frame, bpm: bijection.bpmAtPhi(phi) };
}

interface HoverProbeReadoutProps {
hoverStore: HoverStore;
activeStem: StemTrack | null;
bijection: BijectionMap;
beatsPerBar: number;
}

export const HoverProbeReadout: React.FC<HoverProbeReadoutProps> = ({
hoverStore,
activeStem,
bijection,
beatsPerBar,
}) => {
const hoverX = useSyncExternalStore(
hoverStore.subscribe,
hoverStore.getHoverX,
hoverStore.getHoverX
);

const hoverProbe = useMemo(
() => computeHoverProbe(hoverX, activeStem, bijection, beatsPerBar),
[hoverX, activeStem, bijection, beatsPerBar]
);

return (
<div className="flex items-center gap-3 text-slate-300">
{hoverProbe ? (
<>
<span>
Bar {hoverProbe.bar}.{hoverProbe.beat.toFixed(1)}
</span>
<span className="text-text-muted" aria-hidden="true">·</span>
<span className="text-cyan-300">{hoverProbe.t.toFixed(3)}s</span>
<span className="text-text-muted" aria-hidden="true">·</span>
<span>{hoverProbe.bpm.toFixed(1)} BPM</span>
<span className="text-text-muted" aria-hidden="true">·</span>
<span>
F0{' '}
{hoverProbe.frame?.isVoiced
? `${hoverProbe.frame.f0Hz.toFixed(1)} Hz (${
Number.isFinite(hoverProbe.frame.centError)
? `${hoverProbe.frame.centError >= 0 ? '+' : ''}${hoverProbe.frame.centError.toFixed(1)}c`
: '—'
})`
: 'unvoiced'}
</span>
{hoverProbe.frame?.isVoiced && (
<>
<span className="text-text-muted" aria-hidden="true">·</span>
<span>
Ring {hoverProbe.frame.ringDb.toFixed(0)} / Glare {hoverProbe.frame.glareDb.toFixed(0)} dB
</span>
</>
)}
</>
) : (
<span className="text-text-muted">
Hover stage to probe · Use timeline slider or select any notehead to seek &amp; inspect
</span>
)}
</div>
);
};

interface TimelineProbeSliderProps {
hoverStore: HoverStore;
playbackTimeStore: PlaybackTimeStore;
activeStem: StemTrack | null;
bijection: BijectionMap;
beatsPerBar: number;
totalDurationSec: number;
onSeekTime: (sec: number) => void;
}

export const TimelineProbeSlider: React.FC<TimelineProbeSliderProps> = ({
hoverStore,
playbackTimeStore,
activeStem,
bijection,
beatsPerBar,
totalDurationSec,
onSeekTime,
}) => {
const hoverX = useSyncExternalStore(
hoverStore.subscribe,
hoverStore.getHoverX,
hoverStore.getHoverX
);
const currentTimeSec = useSyncExternalStore(
playbackTimeStore.subscribe,
playbackTimeStore.getTime,
playbackTimeStore.getTime
);

const hoverProbe = useMemo(
() => computeHoverProbe(hoverX, activeStem, bijection, beatsPerBar),
[hoverX, activeStem, bijection, beatsPerBar]
);

const probeTimeSec =
hoverX !== null
? Math.max(0, Math.min(totalDurationSec, bijection.xToTime(hoverX)))
: currentTimeSec;

const probeValueText = hoverProbe
? `Bar ${hoverProbe.bar}.${hoverProbe.beat.toFixed(1)}, ${hoverProbe.t.toFixed(2)} seconds, ${
hoverProbe.frame?.isVoiced
? `F0 ${hoverProbe.frame.f0Hz.toFixed(1)} Hz${
Number.isFinite(hoverProbe.frame.centError)
? `, ${hoverProbe.frame.centError >= 0 ? '+' : ''}${hoverProbe.frame.centError.toFixed(1)} cents`
: ''
}`
: 'unvoiced'
}`
: `${probeTimeSec.toFixed(2)} seconds`;

const clampX = (sec: number) =>
Math.max(
bijection.leftMarginPx,
Math.min(bijection.totalWidthPx - bijection.rightMarginPx, bijection.timeToX(sec))
);

const handleTimelineProbeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
const sec = parseFloat(e.target.value);
if (!Number.isFinite(sec)) return;
hoverStore.setHoverX(clampX(sec));
onSeekTime(sec);
};

return (
<div className="flex items-center gap-3 px-4 py-1.5 bg-[#0b1120] border-b border-slate-800/80 text-[11px] font-mono tabular-nums">
<label
htmlFor="timeline-probe-slider"
className="text-slate-400 whitespace-nowrap shrink-0"
>
Timeline Probe &amp; Seek
</label>
<input
id="timeline-probe-slider"
type="range"
min={0}
max={Math.max(0.05, totalDurationSec)}
step={0.05}
value={probeTimeSec}
onChange={handleTimelineProbeChange}
onFocus={() => {
if (hoverStore.getHoverX() === null) {
hoverStore.setHoverX(clampX(playbackTimeStore.getTime()));
}
}}
onBlur={() => hoverStore.setHoverX(null)}
aria-label="Timeline probe and playback seek"
aria-valuetext={probeValueText}
className="flex-1 h-1.5 accent-cyan-400 cursor-pointer"
/>
<span className="text-cyan-300 whitespace-nowrap shrink-0">
{probeTimeSec.toFixed(2)}s / {totalDurationSec.toFixed(2)}s
</span>
</div>
);
};

const STAFF_HEIGHT = 186;
const LENS1_HEIGHT = 154;
const LENS2_HEIGHT = 166;
const LENS3_HEIGHT = 178;
const LENS4_HEIGHT = 92;

const CONSONANCE_COLORS: Record<ConsonanceRole, string> = {
root: '#10b981',
third: '#22d3ee',
fifth: '#38bdf8',
extension: '#a78bfa',
passing: '#f59e0b',
clash: '#ef4444',
unvoiced: 'transparent',
};

const CONSONANCE_SHORT: Record<ConsonanceRole, string> = {
root: 'R',
third: '3',
fifth: '5',
extension: 'EXT',
passing: 'PASS',
clash: 'CLASH',
unvoiced: '',
};

/**
* Helper to turn a list of (x, y) points (with optional NaN gaps) into an SVG path string.
*/
function buildPolylinePath(points: Array<{ x: number; y: number } | null>): string {
let d = '';
let penDown = false;
for (let i = 0; i < points.length; i++) {
const p = points[i];
if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.y)) {
penDown = false;
continue;
}
if (!penDown) {
d += `M${p.x.toFixed(1)},${p.y.toFixed(1)}`;
penDown = true;
} else {
d += `L${p.x.toFixed(1)},${p.y.toFixed(1)}`;
}
}
return d;
}

/**
* Builds a filled polygon ribbon path from upper and lower envelopes (breaking cleanly across unvoiced gaps).
*/
function buildRibbonPath(
segments: Array<{ x: number; yTop: number; yBot: number } | null>
): string {
let d = '';
let run: Array<{ x: number; yTop: number; yBot: number }> = [];

const flush = () => {
if (run.length < 2) {
run = [];
return;
}
d += `M${run[0].x.toFixed(1)},${run[0].yTop.toFixed(1)}`;
for (let i = 1; i < run.length; i++) {
d += `L${run[i].x.toFixed(1)},${run[i].yTop.toFixed(1)}`;
}
for (let i = run.length - 1; i >= 0; i--) {
d += `L${run[i].x.toFixed(1)},${run[i].yBot.toFixed(1)}`;
}
d += 'Z';
run = [];
};

for (const s of segments) {
if (!s || !Number.isFinite(s.yTop) || !Number.isFinite(s.yBot)) {
flush();
} else {
run.push(s);
}
}
flush();
return d;
}

export const ScoreStage: React.FC<ScoreStageProps> = ({
svgRef,
score,
bijection,
stems,
activeStemId,
clef,
lenses,
playbackTimeStore,
selectedSyllableId,
onSelectSyllable,
onSeekTime,
}) => {
const hoverStoreRef = useRef<HoverStore | null>(null);
if (!hoverStoreRef.current) {
hoverStoreRef.current = createHoverStore(null);
}
const hoverStore = hoverStoreRef.current;
const hoverLineRef = useRef<SVGLineElement | null>(null);
const playheadGroupRef = useRef<SVGGElement | null>(null);
const playheadLineRef = useRef<SVGLineElement | null>(null);
const playheadTriangleRef = useRef<SVGPolygonElement | null>(null);

const keyInfo = useMemo(() => parseKeySignature(score.key), [score.key]);
const visibleStems = useMemo(() => stems.filter((s) => s.visible), [stems]);
const activeStem = useMemo(
() => stems.find((s) => s.id === activeStemId) ?? stems[0] ?? null,
[stems, activeStemId]
);

// Compute exact vertical offsets for each active band in the single unified SVG coordinate system
const layout = useMemo(() => {
let y = 0;
const staffY = y;
y += STAFF_HEIGHT;

const lens1Y = lenses.lens1Vernier ? y : -1;
if (lenses.lens1Vernier) y += LENS1_HEIGHT;

const lens2Y = lenses.lens2Prosody ? y : -1;
if (lenses.lens2Prosody) y += LENS2_HEIGHT;

const lens3Y = lenses.lens3Spectral ? y : -1;
if (lenses.lens3Spectral) y += LENS3_HEIGHT;

const lens4Y = lenses.lens4Consonance ? y : -1;
if (lenses.lens4Consonance) y += LENS4_HEIGHT;

return { staffY, lens1Y, lens2Y, lens3Y, lens4Y, totalHeight: y + 12 };
}, [lenses]);

// Staff geometry: bottom line (step 0) at staffY + 114, top line (step 8) at staffY + 70 (5.5px per diatonic step)
const stepPx = 5.5;
const bottomLineY = layout.staffY + 114;
const stepToY = (step: number) => bottomLineY - step * stepPx;

// Barlines derived from score measures
const barlines = useMemo(() => {
const arr: Array<{ bar: number; phi: number; x: number }> = [];
for (let bar = score.startBar; bar <= score.endBar + 1; bar++) {
const phi = (bar - 1) * score.beatsPerBar;
if (phi >= bijection.phiMin - 0.1 && phi <= bijection.phiMax + 0.1) {
arr.push({ bar, phi, x: bijection.phiToX(phi) });
}
}
return arr;
}, [score, bijection]);

// Metric lookup for active stem (drives notehead cent accuracy color & Lens 2/4 details)
const activeMetricMap = useMemo(() => {
const map = new Map<string, StemTrack['analysis']['syllableMetrics'][number]>();
if (activeStem) {
for (const m of activeStem.analysis.syllableMetrics) {
map.set(m.syllableId, m);
}
}
return map;
}, [activeStem]);

// Group beamed eighth-note pairs (consecutive duration_beats <= 0.5 within same bar)
const beamGroups = useMemo(() => {
const groups: Array<SyllableNote[]> = [];
let current: SyllableNote[] = [];
for (let i = 0; i < score.syllables.length; i++) {
const syl = score.syllables[i];
if (syl.pitch <= 0) {
if (current.length >= 2) groups.push(current);
current = [];
continue;
}
if (syl.duration_beats <= 0.55) {
const prev = current[current.length - 1];
if (
prev &&
prev.bar === syl.bar &&
Math.abs(syl.phi_start - prev.phi_end) < 0.05 &&
Math.floor(prev.beat) === Math.floor(syl.beat)
) {
current.push(syl);
} else {
if (current.length >= 2) groups.push(current);
current = [syl];
}
} else {
if (current.length >= 2) groups.push(current);
current = [];
}
}
if (current.length >= 2) groups.push(current);
return groups;
}, [score.syllables]);

const beamedIds = useMemo(() => {
const set = new Set<string>();
for (const g of beamGroups) for (const s of g) set.add(s.id);
return set;
}, [beamGroups]);

// Precompute SVG paths for visible stems across Staff, Lens 1, and Lens 3 (decimated by 2 frames = 10ms SVG smoothness)
const stemPaths = useMemo(() => {
const l1CenterY = layout.lens1Y + 78;
const l1PxPerCent = 0.56; // ±100c -> ±56px

// Lens 3A: RMS (-50..0 dB), Tilt alpha (-30..+10 dB), H1-H2 (-10..+25 dB)
const l3ATop = layout.lens3Y + 22;
const l3ABot = layout.lens3Y + 90;
const mapRange = (val: number, min: number, max: number, yTop: number, yBot: number) => {
const clamped = Math.max(min, Math.min(max, val));
const frac = (clamped - min) / (max - min);
return yBot - frac * (yBot - yTop);
};

// Lens 3B: Split Ring (2.4-3.4 kHz) vs Metallic Glare (3.6-6.0 kHz) in [-75..-10 dB]
const l3BTop = layout.lens3Y + 106;
const l3BBot = layout.lens3Y + 168;

return visibleStems.map((stem) => {
const frames = stem.analysis.frames;
const staffPts: Array<{ x: number; y: number } | null> = [];
const centPts: Array<{ x: number; y: number } | null> = [];
const vibRibbonSegs: Array<{ x: number; yTop: number; yBot: number } | null> = [];

const rmsPts: Array<{ x: number; y: number } | null> = [];
const tiltPts: Array<{ x: number; y: number } | null> = [];
const h1h2Pts: Array<{ x: number; y: number } | null> = [];
const ringPts: Array<{ x: number; y: number } | null> = [];
const glarePts: Array<{ x: number; y: number } | null> = [];

const step = 2; // 10ms visual resolution (~2000 SVG vertices max -> ultra crisp & zero lag)
for (let i = 0; i < frames.length; i += step) {
const f = frames[i];
const x = bijection.timeToX(f.timeSec);
if (x < bijection.leftMarginPx - 4 || x > bijection.totalWidthPx - bijection.rightMarginPx + 4) {
continue;
}

if (f.isVoiced && f.midiFloat > 24 && f.midiFloat < 108) {
const contStep = continuousMidiToStaffStep(f.midiFloat, keyInfo, clef);
const sy = stepToY(contStep);
staffPts.push({ x, y: Math.max(layout.staffY + 26, Math.min(layout.staffY + 152, sy)) });
} else {
staffPts.push(null);
}

if (f.isVoiced && Number.isFinite(f.centError)) {
const clampedCent = Math.max(-100, Math.min(100, f.centError));
const cy = l1CenterY - clampedCent * l1PxPerCent;
centPts.push({ x, y: cy });

const vib = Math.min(75, f.vibratoExtentCents);
vibRibbonSegs.push({
x,
yTop: Math.max(layout.lens1Y + 18, cy - vib * l1PxPerCent),
yBot: Math.min(layout.lens1Y + LENS1_HEIGHT - 14, cy + vib * l1PxPerCent),
});
} else {
centPts.push(null);
vibRibbonSegs.push(null);
}

// Lens 3 traces for primary active stem (plus faint comparison for other visible stems)
if (f.rmsDb > -62) {
rmsPts.push({ x, y: mapRange(f.vowelBandRmsDb, -55, -5, l3ATop, l3ABot) });
if (f.isVoiced) {
tiltPts.push({ x, y: mapRange(f.spectralTiltAlpha, -28, 8, l3ATop, l3ABot) });
h1h2Pts.push({ x, y: mapRange(f.h1MinusH2Db, -10, 22, l3ATop, l3ABot) });
ringPts.push({ x, y: mapRange(f.ringDb, -70, -12, l3BTop, l3BBot) });
glarePts.push({ x, y: mapRange(f.glareDb, -70, -12, l3BTop, l3BBot) });
} else {
tiltPts.push(null);
h1h2Pts.push(null);
ringPts.push(null);
glarePts.push(null);
}
} else {
rmsPts.push(null);
tiltPts.push(null);
h1h2Pts.push(null);
ringPts.push(null);
glarePts.push(null);
}
}

return {
stem,
staffPath: buildPolylinePath(staffPts),
centPath: buildPolylinePath(centPts),
vibRibbonPath: buildRibbonPath(vibRibbonSegs),
rmsPath: buildPolylinePath(rmsPts),
tiltPath: buildPolylinePath(tiltPts),
h1h2Path: buildPolylinePath(h1h2Pts),
ringPath: buildPolylinePath(ringPts),
glarePath: buildPolylinePath(glarePts),
};
});
}, [visibleStems, bijection, keyInfo, clef, layout]);

// Agogic Rubato Instantaneous Tempo Curve BPM_inst(phi) for Lens 2 lower lane
const rubatoCurve = useMemo(() => {
if (layout.lens2Y < 0) return { path: '', nominalY: 0, minBpm: 50, maxBpm: 95 };
const topY = layout.lens2Y + 106;
const botY = layout.lens2Y + LENS2_HEIGHT - 12;
const minBpm = Math.max(35, score.bpm - 22);
const maxBpm = score.bpm + 22;
const mapBpm = (bpm: number) => {
const clamped = Math.max(minBpm, Math.min(maxBpm, bpm));
return botY - ((clamped - minBpm) / (maxBpm - minBpm)) * (botY - topY);
};

const pts: Array<{ x: number; y: number }> = [];
const steps = 140;
for (let i = 0; i <= steps; i++) {
const phi = bijection.phiMin + (i / steps) * (bijection.phiMax - bijection.phiMin);
pts.push({ x: bijection.phiToX(phi), y: mapBpm(bijection.bpmAtPhi(phi)) });
}
return { path: buildPolylinePath(pts), nominalY: mapBpm(score.bpm), minBpm, maxBpm };
}, [bijection, score.bpm, layout.lens2Y]);

// Consonance horizontal runs for Lens 4 (active stem)
const consonanceRuns = useMemo(() => {
if (!activeStem || layout.lens4Y < 0) return [];
const frames = activeStem.analysis.frames;
const runs: Array<{ x0: number; x1: number; role: ConsonanceRole }> = [];
let curRole: ConsonanceRole = 'unvoiced';
let startT = 0;

for (let i = 0; i < frames.length; i++) {
const f = frames[i];
if (f.consonanceRole !== curRole) {
if (curRole !== 'unvoiced') {
runs.push({
x0: bijection.timeToX(startT),
x1: bijection.timeToX(f.timeSec),
role: curRole,
});
}
curRole = f.consonanceRole;
startT = f.timeSec;
}
}
if (curRole !== 'unvoiced' && frames.length > 0) {
runs.push({
x0: bijection.timeToX(startT),
x1: bijection.timeToX(frames[frames.length - 1].timeSec),
role: curRole,
});
}
return runs.filter((r) => r.x1 - r.x0 >= 1.2);
}, [activeStem, bijection, layout.lens4Y]);

const syncPlayhead = useCallback(() => {
const group = playheadGroupRef.current;
const line = playheadLineRef.current;
const triangle = playheadTriangleRef.current;
if (!group || !line || !triangle) return;
const x = bijection.timeToX(playbackTimeStore.getTime());
const isVisible = x >= bijection.leftMarginPx - 4 && x <= bijection.totalWidthPx;
if (!isVisible) {
group.setAttribute('display', 'none');
return;
}
group.removeAttribute('display');
const xStr = String(x);
line.setAttribute('x1', xStr);
line.setAttribute('x2', xStr);
line.setAttribute('y2', String(layout.totalHeight));
triangle.setAttribute('points', `${x - 5},0 ${x + 5},0 ${x},8`);
}, [bijection, layout.totalHeight, playbackTimeStore]);

useLayoutEffect(() => {
syncPlayhead();
return playbackTimeStore.subscribe(syncPlayhead);
}, [syncPlayhead, playbackTimeStore, score]);

const syncHoverLine = useCallback(
(x: number | null) => {
const line = hoverLineRef.current;
if (!line) return;
if (x === null) {
line.setAttribute('display', 'none');
return;
}
line.removeAttribute('display');
const xStr = String(x);
line.setAttribute('x1', xStr);
line.setAttribute('x2', xStr);
line.setAttribute('y2', String(layout.totalHeight));
},
[layout.totalHeight]
);

useLayoutEffect(() => {
const syncFromStore = () => {
const currentHoverX = hoverStore.getHoverX();
if (
currentHoverX !== null &&
(currentHoverX < bijection.leftMarginPx ||
currentHoverX > bijection.totalWidthPx - bijection.rightMarginPx)
) {
hoverStore.setHoverX(null);
syncHoverLine(null);
} else {
syncHoverLine(currentHoverX);
}
};
syncFromStore();
return hoverStore.subscribe(syncFromStore);
}, [bijection, layout.totalHeight, hoverStore, syncHoverLine]);

const initialPlayheadX = bijection.timeToX(playbackTimeStore.getTime());
const isInitialPlayheadVisible =
initialPlayheadX >= bijection.leftMarginPx - 4 && initialPlayheadX <= bijection.totalWidthPx;
const initialHoverX = hoverStore.getHoverX();
const keySigSteps = getKeySigAccidentalSteps(keyInfo, clef);

const handleSvgMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
const rect = e.currentTarget.getBoundingClientRect();
const x = e.clientX - rect.left;
const nextHoverX =
x >= bijection.leftMarginPx && x <= bijection.totalWidthPx - bijection.rightMarginPx
? x
: null;
hoverStore.setHoverX(nextHoverX);
syncHoverLine(nextHoverX);
};

const handleSvgMouseLeave = () => {
hoverStore.setHoverX(null);
syncHoverLine(null);
};

const handleSvgClick = (e: React.MouseEvent<SVGSVGElement>) => {
// Only seek on canvas click when not directly clicking a notehead button
if ((e.target as Element).closest('[data-notehead="true"]')) return;
const rect = e.currentTarget.getBoundingClientRect();
const x = e.clientX - rect.left;
if (x >= bijection.leftMarginPx && x <= bijection.totalWidthPx - bijection.rightMarginPx) {
onSeekTime(Math.max(0, bijection.xToTime(x)));
}
};

return (
<div id="stage-section" className="scroll-mt-14 bg-[#0b1120] border-b border-slate-800">
{/* Compact Precision Crosshair Probe Bar (Zero-layout-shift fixed height) */}
<div className="flex flex-wrap items-center justify-between gap-4 px-4 min-h-9 py-1.5 bg-[#0f172a]/70 border-b border-slate-800 text-[11px] font-mono tabular-nums">
<div className="flex items-center gap-3 text-slate-400">
<span className="text-slate-300 font-semibold">Bijection x = J(φ) ↔ t(φ)</span>
<span aria-hidden="true">·</span>
<span>
Accuracy: <span className="text-emerald-400">≤25c</span> /{' '}
<span className="text-amber-400">25–50c</span> /{' '}
<span className="text-rose-400">&gt;50c</span>
</span>
</div>

<HoverProbeReadout
hoverStore={hoverStore}
activeStem={activeStem}
bijection={bijection}
beatsPerBar={score.beatsPerBar}
/>
</div>

{/* Keyboard-Accessible Timeline Probe & Seek Control */}
<TimelineProbeSlider
hoverStore={hoverStore}
playbackTimeStore={playbackTimeStore}
activeStem={activeStem}
bijection={bijection}
beatsPerBar={score.beatsPerBar}
totalDurationSec={score.totalDurationSec}
onSeekTime={onSeekTime}
/>

{/* Horizontally Scrollable Unified Multi-Lens SVG Container */}
<div className="overflow-x-auto overflow-y-hidden" data-testid="score-stage-scroll">
<svg
ref={svgRef}
width={bijection.totalWidthPx}
height={layout.totalHeight}
viewBox={`0 0 ${bijection.totalWidthPx} ${layout.totalHeight}`}
className="block select-none cursor-crosshair"
onMouseMove={handleSvgMouseMove}
onMouseLeave={handleSvgMouseLeave}
onClick={handleSvgClick}
role="group"
aria-label={`Synchronized multi-lens musical score and vocal physics display for ${score.title}`}
>
{/* Master Dark Laboratory Canvas Background */}
<rect
x={0}
y={0}
width={bijection.totalWidthPx}
height={layout.totalHeight}
fill="#0b1120"
/>

{/* Left Margin Rail Panel (Consistent across all stacked lenses) */}
<rect
x={0}
y={0}
width={bijection.leftMarginPx - 4}
height={layout.totalHeight}
fill="#0f172a"
/>
<line
x1={bijection.leftMarginPx - 4}
y1={0}
x2={bijection.leftMarginPx - 4}
y2={layout.totalHeight}
stroke="#1e293b"
strokeWidth={1}
/>

{/* Global Synchronized Measure Barlines extending vertically across ALL lenses */}
{barlines.map((b) => (
<line
key={`global-bar-${b.bar}`}
x1={b.x}
y1={layout.staffY + 34}
x2={b.x}
y2={layout.totalHeight - 8}
stroke="#1e293b"
strokeWidth={1}
strokeDasharray="2 3"
/>
))}

{/* ================================================================
BAND 0: PUBLICATION-GRADE SVG MUSICAL STAFF + F0(t) OVERLAY
================================================================ */}
<g data-testid="band-staff">
{/* Band label in left margin */}
<text
x={10}
y={layout.staffY + 18}
fill="var(--color-svg-axis, #94a3b8)"
fontSize={10}
fontWeight={600}
className="mono"
>
SCORE STAFF
</text>

{/* 5 Crisp Horizontal Staff Lines */}
{[0, 2, 4, 6, 8].map((step) => (
<line
key={`staff-line-${step}`}
x1={10}
y1={stepToY(step)}
x2={bijection.totalWidthPx - 16}
y2={stepToY(step)}
stroke="#475569"
strokeWidth={1}
/>
))}

{/* Engraved Clef Vector Glyph */}
{clef === 'bass' ? (
<g transform={`translate(18, ${stepToY(6) - 2})`} fill="none" stroke="#e2e8f0" strokeWidth={2.2}>
<circle cx={4} cy={4} r={3} fill="#e2e8f0" stroke="none" />
<path d="M4,4 C14,-6 24,2 21,14 C19,23 10,30 2,34" strokeLinecap="round" />
<circle cx={27} cy={0} r={1.8} fill="#e2e8f0" stroke="none" />
<circle cx={27} cy={11} r={1.8} fill="#e2e8f0" stroke="none" />
</g>
) : (
<g transform={`translate(16, ${stepToY(8) - 18})`}>
{/* Publication-style stylized Treble G-Clef */}
<path
d="M15,58 C10,58 7,54 8,49 C9,45 14,43 18,45 C22,47 24,52 21,57 C17,63 7,61 5,52 C3,42 11,33 17,24 C21,18 22,9 18,4 C15,1 12,4 12,11 L15,67 C15,73 11,76 7,74 C5,72 6,69 9,69"
fill="none"
stroke="#e2e8f0"
strokeWidth={2}
strokeLinecap="round"
strokeLinejoin="round"
/>
{clef === 'treble8vb' && (
<text x={11} y={84} fill="#38bdf8" fontSize={10} fontWeight={700} className="mono">
8
</text>
)}
</g>
)}

{/* Key Signature Accidentals (e.g., Db Major = 5 flats: Bb, Eb, Ab, Db, Gb) */}
{keySigSteps.map((step, idx) => {
const ax = 44 + idx * 8.5;
const ay = stepToY(step);
return (
<text
key={`keysig-${idx}`}
x={ax}
y={ay + 4.5}
fill="#cbd5e1"
fontSize={15}
fontWeight={500}
>
{keyInfo.useFlats ? '♭' : '♯'}
</text>
);
})}

{/* Time Signature Numerals */}
<g transform={`translate(${Math.max(82, 48 + keySigSteps.length * 8.5)}, 0)`}>
<text x={0} y={stepToY(5) + 4} fill="#e2e8f0" fontSize={17} fontWeight={700} className="mono">
{score.beatsPerBar}
</text>
<text x={0} y={stepToY(1) + 4} fill="#e2e8f0" fontSize={17} fontWeight={700} className="mono">
{score.beatUnit}
</text>
</g>

{/* Measure Barlines & Measure Numbers */}
{barlines.map((b) => (
<g key={`staff-bar-${b.bar}`}>
<line
x1={b.x}
y1={stepToY(8)}
x2={b.x}
y2={stepToY(0)}
stroke="#64748b"
strokeWidth={1.2}
/>
{b.bar <= score.endBar && (
<text
x={b.x + 4}
y={layout.staffY + 28}
fill="var(--color-svg-axis, #94a3b8)"
fontSize={10}
className="mono"
>
m.{b.bar}
</text>
)}
</g>
))}

{/* Chord Symbols above the Staff */}
{score.chords.map((ch, idx) => {
const cx = Math.max(bijection.leftMarginPx + 4, bijection.timeToX(ch.start_sec));
return (
<text
key={`chord-${idx}`}
x={cx}
y={layout.staffY + 46}
fill="#38bdf8"
fontSize={13}
fontWeight={700}
className="mono"
>
{ch.symbol}
</text>
);
})}

{/* Continuous Performed F0(t) Trajectory Overlaid Directly on Staff Pitch Space */}
{lenses.showStaffF0Overlay &&
stemPaths.map(({ stem, staffPath }) => (
<path
key={`staff-f0-${stem.id}`}
d={staffPath}
fill="none"
stroke={stem.color}
strokeWidth={stem.id === activeStem?.id ? 2.2 : 1.5}
strokeOpacity={stem.id === activeStem?.id ? 0.9 : 0.6}
strokeLinecap="round"
strokeLinejoin="round"
pointerEvents="none"
/>
))}

{/* Beams for Consecutive Eighth Notes */}
{beamGroups.map((group, gIdx) => {
const first = group[0];
const last = group[group.length - 1];
const avgStep =
group.reduce(
(acc, s) => acc + midiToStaffPosition(s.pitch, keyInfo, clef).staffStep,
0
) / group.length;
const stemUp = avgStep < 4;
const x1 = bijection.phiToX(first.phi_start) + (stemUp ? 5.2 : -5.2);
const x2 = bijection.phiToX(last.phi_start) + (stemUp ? 5.2 : -5.2);
const y1 = stepToY(midiToStaffPosition(first.pitch, keyInfo, clef).staffStep) + (stemUp ? -30 : 30);
const y2 = stepToY(midiToStaffPosition(last.pitch, keyInfo, clef).staffStep) + (stemUp ? -30 : 30);

return (
<g key={`beam-${gIdx}`}>
<line
x1={x1}
y1={y1}
x2={x2}
y2={y2}
stroke="#cbd5e1"
strokeWidth={3.6}
strokeLinecap="butt"
/>
</g>
);
})}

{/* Ties between consecutive tied syllables */}
{score.syllables.map((syl, idx) => {
if (syl.pitch <= 0 || !syl.tieStart || idx + 1 >= score.syllables.length) return null;
const next = score.syllables[idx + 1];
if (next.pitch <= 0) return null;
const x1 = bijection.phiToX(syl.phi_start) + 6;
const x2 = bijection.phiToX(next.phi_start) - 6;
const y = stepToY(midiToStaffPosition(syl.pitch, keyInfo, clef).staffStep) + 6;
const midX = (x1 + x2) * 0.5;
return (
<path
key={`tie-${syl.id}`}
d={`M${x1},${y} Q${midX},${y + 10} ${x2},${y}`}
fill="none"
stroke="#94a3b8"
strokeWidth={1.6}
/>
);
})}

{/* Noteheads, Ledger Lines, Stems, Sustain Ribbons & Syllable Lyrics */}
{score.syllables.map((syl) => {
if (syl.pitch <= 0) return null;
const x = bijection.phiToX(syl.phi_start);
const xEnd = bijection.phiToX(syl.phi_end);
const { staffStep, accidental } = midiToStaffPosition(syl.pitch, keyInfo, clef);
const y = stepToY(staffStep);

const metric = activeMetricMap.get(syl.id);
const color = metric ? accuracyColorHex(metric.absCentError) : '#94a3b8';
const isSelected = selectedSyllableId === syl.id;
const isHollow = syl.duration_beats >= 1.95;
const isDotted =
Math.abs(syl.duration_beats - 1.5) < 0.05 ||
Math.abs(syl.duration_beats - 3.0) < 0.05;
const isEighth = syl.duration_beats <= 0.55;
const stemUp = staffStep < 4;
const stemX = x + (stemUp ? 5.2 : -5.2);
const stemY2 = y + (stemUp ? -30 : 30);

// Ledger lines needed below bottom line (step <= -2) or above top line (step >= 10)
const ledgerSteps: number[] = [];
if (staffStep <= -2) {
for (let s = -2; s >= staffStep; s -= 2) ledgerSteps.push(s);
}
if (staffStep >= 10) {
for (let s = 10; s <= staffStep; s += 2) ledgerSteps.push(s);
}

const noteLabel = `Select Bar ${syl.bar} Beat ${syl.beat} "${syl.syl_text}" ${midiToNoteName(
syl.pitch,
keyInfo.useFlats
)}`;

return (
<g
key={syl.id}
data-notehead="true"
role="button"
tabIndex={0}
aria-label={noteLabel}
aria-pressed={isSelected}
onClick={(e) => {
e.stopPropagation();
onSelectSyllable(syl);
}}
onKeyDown={(e) => {
if (e.key === 'Enter' || e.key === ' ') {
e.preventDefault();
onSelectSyllable(syl);
}
}}
className="cursor-pointer notehead-btn"
>
{/* Generous transparent hit target spanning notehead, stem, sustain bar, and lyric column */}
<rect
x={x - 13}
y={Math.min(y, stemY2) - 8}
width={Math.max(26, xEnd - x + 8)}
height={Math.max(36, layout.staffY + 174 - (Math.min(y, stemY2) - 8))}
fill="transparent"
/>

{/* Keyboard focus ring (visible on :focus-visible) */}
<g className="notehead-focus-ring" aria-hidden="true">
<circle cx={x} cy={y} r={14.5} fill="none" stroke="#0b1120" strokeWidth={4.2} />
<circle cx={x} cy={y} r={14.5} fill="none" stroke="#38bdf8" strokeWidth={2.2} />
</g>

{/* Subtle sustain region bar behind notehead strictly color-coded by cent accuracy */}
<rect
x={x}
y={y - 3.5}
width={Math.max(8, xEnd - x - 4)}
height={7}
rx={2}
fill={color}
fillOpacity={isSelected ? 0.28 : 0.14}
/>

{/* Selected focus halo */}
{isSelected && (
<circle
cx={x}
cy={y}
r={11.5}
fill="none"
stroke="#22d3ee"
strokeWidth={1.6}
strokeDasharray="3 2"
/>
)}

{/* Ledger Lines */}
{ledgerSteps.map((ls) => (
<line
key={`ledger-${syl.id}-${ls}`}
x1={x - 10}
y1={stepToY(ls)}
x2={x + 10}
y2={stepToY(ls)}
stroke="#94a3b8"
strokeWidth={1.2}
/>
))}

{/* Courtesy / Out-of-Key Accidental */}
{accidental && (
<text x={x - 15} y={y + 4.5} fill="#e2e8f0" fontSize={14}>
{accidental === 'flat' ? '♭' : accidental === 'sharp' ? '♯' : '♮'}
</text>
)}

{/* Stem (skip for whole notes >= 4 beats) */}
{syl.duration_beats < 3.9 && (
<line
x1={stemX}
y1={y}
x2={stemX}
y2={stemY2}
stroke={isSelected ? '#22d3ee' : '#cbd5e1'}
strokeWidth={1.4}
/>
)}

{/* Unbeamed Eighth Flag */}
{isEighth && !beamedIds.has(syl.id) && (
<path
d={
stemUp
? `M${stemX},${stemY2} C${stemX + 8},${stemY2 + 4} ${stemX + 8},${stemY2 + 12} ${stemX + 3},${stemY2 + 16}`
: `M${stemX},${stemY2} C${stemX + 8},${stemY2 - 4} ${stemX + 8},${stemY2 - 12} ${stemX + 3},${stemY2 - 16}`
}
fill="none"
stroke="#cbd5e1"
strokeWidth={1.6}
/>
)}

{/* Notehead Oval */}
<ellipse
cx={x}
cy={y}
rx={5.8}
ry={4.1}
transform={`rotate(-18 ${x} ${y})`}
fill={isHollow ? '#0b1120' : color}
stroke={color}
strokeWidth={isHollow ? 2.2 : 1.2}
/>

{/* Augmentation Dot */}
{isDotted && <circle cx={x + 10} cy={y - (staffStep % 2 === 0 ? 2 : 0)} r={1.8} fill={color} />}

{/* Syllable Lyric Beneath Staff (gracefully minimize melisma continuation "—") */}
<text
x={x}
y={layout.staffY + 168}
textAnchor="middle"
fill={syl.syl_text === '—' ? 'var(--color-svg-axis, #94a3b8)' : isSelected ? '#22d3ee' : '#e2e8f0'}
fontSize={syl.syl_text === '—' ? 10 : 12}
fontWeight={isSelected ? 700 : 500}
>
{syl.syl_text === '—' ? '‿' : syl.syl_text}
</text>
</g>
);
})}

{/* Divider below Staff Band */}
<line
x1={0}
y1={layout.staffY + STAFF_HEIGHT}
x2={bijection.totalWidthPx}
y2={layout.staffY + STAFF_HEIGHT}
stroke="#1e293b"
strokeWidth={1}
/>
</g>

{/* ================================================================
LENS 1: VERNIER CENT STRIP (±100c) + JI HARMONIC TICKS + VIBRATO RIBBON
================================================================ */}
{lenses.lens1Vernier && layout.lens1Y >= 0 && (
<g data-testid="band-lens1">
<rect
x={bijection.leftMarginPx - 3}
y={layout.lens1Y}
width={bijection.totalWidthPx - bijection.leftMarginPx + 3}
height={LENS1_HEIGHT}
fill="#0d1526"
fillOpacity={0.55}
/>

{/* Left Axis Labels */}
<text x={10} y={layout.lens1Y + 16} fill="#cbd5e1" fontSize={10} fontWeight={600} className="mono">
LENS 1 · VERNIER
</text>
<text x={10} y={layout.lens1Y + 29} fill="var(--color-svg-axis, #94a3b8)" fontSize={9} className="mono">
±100c · 4.2–8.2Hz
</text>

{/* ±25c Emerald Accuracy Corridor */}
<rect
x={bijection.leftMarginPx - 3}
y={layout.lens1Y + 78 - 25 * 0.56}
width={bijection.totalWidthPx - bijection.leftMarginPx}
height={50 * 0.56}
fill="#10b981"
fillOpacity={0.07}
/>

{/* Horizontal Vernier Gridlines (+100, +50, +25, 0, -25, -50, -100) */}
{[100, 50, 25, 0, -25, -50, -100].map((c) => {
const gy = layout.lens1Y + 78 - c * 0.56;
return (
<g key={`vgrid-${c}`}>
<line
x1={bijection.leftMarginPx - 4}
y1={gy}
x2={bijection.totalWidthPx - 16}
y2={gy}
stroke={c === 0 ? '#475569' : Math.abs(c) === 50 ? '#334155' : '#1e293b'}
strokeWidth={c === 0 ? 1.2 : 1}
strokeDasharray={c === 0 ? '4 3' : undefined}
/>
<text
x={bijection.leftMarginPx - 10}
y={gy + 3}
textAnchor="end"
fill={c === 0 ? '#cbd5e1' : 'var(--color-svg-axis, #94a3b8)'}
fontSize={9}
className="mono"
>
{c > 0 ? `+${c}c` : `${c}c`}
</text>
</g>
);
})}

{/* Toggleable Just Intonation Harmonic Reference Ticks */}
{lenses.showJustIntonation && (
<g>
{JI_REFERENCE_TICKS.map((tick) => {
const ty = layout.lens1Y + 78 - tick.cents * 0.56;
return (
<g key={`ji-line-${tick.shortLabel}`}>
<line
x1={bijection.leftMarginPx}
y1={ty}
x2={bijection.totalWidthPx - 16}
y2={ty}
stroke="#38bdf8"
strokeOpacity={0.28}
strokeWidth={1}
strokeDasharray="2 6"
/>
<text
x={bijection.totalWidthPx - 18}
y={ty - 2}
textAnchor="end"
fill="#38bdf8"
fillOpacity={0.85}
fontSize={8.5}
className="mono"
>
{tick.shortLabel}
</text>
</g>
);
})}

{/* Per-syllable active JI target diamonds aligned exactly to notehead X */}
{score.syllables.map((syl) => {
const metric = activeMetricMap.get(syl.id);
if (!metric || metric.jiTargetCents === null || metric.jiTargetCents === 0) return null;
const sx = bijection.phiToX(syl.phi_start);
const sy = layout.lens1Y + 78 - metric.jiTargetCents * 0.56;
const showLabel = syl.duration_beats >= 1.5;
const jiText = `JI ${metric.jiTargetCents > 0 ? `+${metric.jiTargetCents}` : metric.jiTargetCents}c`;
return (
<g key={`ji-dia-${syl.id}`}>
<polygon
points={`${sx},${sy - 4.5} ${sx + 4.5},${sy} ${sx},${sy + 4.5} ${sx - 4.5},${sy}`}
fill="#0b1120"
stroke="#38bdf8"
strokeWidth={1.5}
/>
{showLabel && (
<g>
<rect
x={sx + 6}
y={sy - 6.5}
width={50}
height={12}
rx={2}
fill="#0b1120"
fillOpacity={0.88}
stroke="#1e293b"
strokeWidth={0.7}
/>
<text
x={sx + 9}
y={sy + 2.5}
fill="#7dd3fc"
fontSize={8}
fontWeight={600}
className="mono"
>
{jiText}
</text>
</g>
)}
</g>
);
})}
</g>
)}

{/* Vibrato Extent Ribbons (±A_vib(t)) & Performed F0(t) Cent Curves */}
{stemPaths.map(({ stem, centPath, vibRibbonPath }) => (
<g key={`l1-stem-${stem.id}`}>
{lenses.showVibratoRibbon && vibRibbonPath && (
<path
d={vibRibbonPath}
fill={stem.color}
fillOpacity={stem.id === activeStem?.id ? 0.2 : 0.1}
pointerEvents="none"
/>
)}
<path
d={centPath}
fill="none"
stroke={stem.color}
strokeWidth={stem.id === activeStem?.id ? 2 : 1.5}
strokeOpacity={stem.id === activeStem?.id ? 0.95 : 0.7}
pointerEvents="none"
/>
</g>
))}

<line
x1={0}
y1={layout.lens1Y + LENS1_HEIGHT}
x2={bijection.totalWidthPx}
y2={layout.lens1Y + LENS1_HEIGHT}
stroke="#1e293b"
strokeWidth={1}
/>
</g>
)}

{/* ================================================================
LENS 2: P-CENTER PHONETIC & AGOGIC PROSODY RULER
================================================================ */}
{lenses.lens2Prosody && layout.lens2Y >= 0 && (
<g data-testid="band-lens2">
<text x={10} y={layout.lens2Y + 16} fill="#cbd5e1" fontSize={10} fontWeight={600} className="mono">
LENS 2 · PROSODY
</text>
<text x={10} y={layout.lens2Y + 29} fill="var(--color-svg-axis, #94a3b8)" fontSize={9} className="mono">
P-Center · CVR
</text>
<text x={10} y={layout.lens2Y + 42} fill="var(--color-svg-axis, #94a3b8)" fontSize={9} className="mono">
Breaths & Gaps
</text>
<text x={10} y={layout.lens2Y + 114} fill="var(--color-svg-axis, #94a3b8)" fontSize={9.5} fontWeight={600} className="mono">
BPM_inst(φ)
</text>
<text x={10} y={layout.lens2Y + 127} fill="var(--color-svg-axis, #94a3b8)" fontSize={8.5} className="mono">
Nom {score.bpm} BPM
</text>

{/* White-Box Glitch & Hiccup Markers (V-Notch Hiccups & Δ²y Clicks) */}
{activeStem?.analysis.glitches.map((gl) => {
const gx = bijection.timeToX(gl.timeSec);
return (
<g key={gl.id}>
<line
x1={gx}
y1={layout.lens2Y + 4}
x2={gx}
y2={layout.lens2Y + LENS2_HEIGHT - 4}
stroke="#fb7185"
strokeWidth={1.5}
strokeDasharray="2 2"
/>
<rect
x={gx - 28}
y={layout.lens2Y + 78}
width={56}
height={14}
rx={2}
fill="#881337"
stroke="#fb7185"
strokeWidth={0.9}
/>
<text
x={gx}
y={layout.lens2Y + 88}
textAnchor="middle"
fill="#ffe4e6"
fontSize={7.3}
fontWeight={700}
className="mono"
>
{gl.label}
</text>
</g>
);
})}

{/* Inspiratory Breath Boxes + Pre-Attack Glottal Closure Gap (placed cleanly below Coda row) */}
{activeStem?.analysis.breaths.map((br) => {
const bx0 = bijection.timeToX(br.startSec);
const bx1 = bijection.timeToX(br.endSec);
const gapEndX = bijection.timeToX(br.endSec + br.glottalGapMs / 1000);
const bw = Math.max(32, bx1 - bx0);
return (
<g key={br.id}>
<rect
x={bx0}
y={layout.lens2Y + 34}
width={bw}
height={44}
rx={3}
fill="#0ea5e9"
fillOpacity={0.16}
stroke="#38bdf8"
strokeWidth={1}
strokeDasharray="3 2"
/>
<text
x={bx0 + bw * 0.5}
y={layout.lens2Y + 46}
textAnchor="middle"
fill="#7dd3fc"
fontSize={7.8}
fontWeight={700}
className="mono"
>
BREATH
</text>
<text
x={bx0 + bw * 0.5}
y={layout.lens2Y + 57}
textAnchor="middle"
fill="#bae6fd"
fontSize={7.8}
className="mono"
>
{br.durationMs}ms
</text>
<text
x={bx0 + bw * 0.5}
y={layout.lens2Y + 68}
textAnchor="middle"
fill="var(--color-svg-axis, #94a3b8)"
fontSize={7.5}
className="mono"
>
{br.peakDb.toFixed(0)}dB
</text>
{/* Pre-Attack Glottal Closure Gap marker */}
{br.glottalGapMs >= 10 && (
<g>
<line
x1={bx0 + bw}
y1={layout.lens2Y + 74}
x2={Math.max(bx0 + bw + 6, gapEndX)}
y2={layout.lens2Y + 74}
stroke="#f59e0b"
strokeWidth={2}
/>
<text
x={bx0 + bw * 0.5}
y={layout.lens2Y + 89}
textAnchor="middle"
fill="#fbbf24"
fontSize={7.8}
className="mono"
>
Gap {br.glottalGapMs}ms
</text>
</g>
)}
</g>
);
})}

{/* Per-Syllable P-Center, Pre-Beat Consonant Lead-In, Vowel Nucleus/Diphthong & Coda CVR */}
{score.syllables.map((syl, sIdx) => {
const metric = activeMetricMap.get(syl.id);
if (!metric) return null;

const xBeat = bijection.phiToX(syl.phi_start);
const xEnd = bijection.phiToX(syl.phi_end);
const spanPx = xEnd - xBeat;
const prevSyl = sIdx > 0 ? score.syllables[sIdx - 1] : null;
const prevDistPx = prevSyl ? xBeat - bijection.phiToX(prevSyl.phi_start) : 999;

const pCenterX = bijection.timeToX(syl.start_sec + metric.pCenterDeltaMs / 1000);
const preStartX =
metric.preConsonantLeadMs > 0
? bijection.timeToX(
syl.start_sec + metric.pCenterDeltaMs / 1000 - metric.preConsonantLeadMs / 1000
)
: pCenterX;

const totalBarW = Math.max(8, xEnd - pCenterX - 3);
const nucleusW = totalBarW * metric.vowelNucleusFraction;
const glideW = Math.max(0, totalBarW - nucleusW);

return (
<g key={`prosody-${syl.id}`}>
{/* Pre-Beat Unvoiced Consonant Lead-In Bracket [C_on -> V_on] */}
{metric.preConsonantLeadMs >= 10 && (
<g>
<rect
x={Math.min(preStartX, pCenterX - 4)}
y={layout.lens2Y + 42}
width={Math.max(4, pCenterX - preStartX)}
height={14}
fill="#64748b"
fillOpacity={0.35}
stroke="#94a3b8"
strokeWidth={0.8}
/>
{prevDistPx > 34 && (
<text
x={Math.min(preStartX, pCenterX - 4)}
y={layout.lens2Y + 37}
fill="var(--color-svg-axis, #94a3b8)"
fontSize={7.8}
className="mono"
>
-{metric.preConsonantLeadMs}ms
</text>
)}
</g>
)}

{/* Sustained Vowel Nucleus Bar */}
<rect
x={pCenterX}
y={layout.lens2Y + 40}
width={nucleusW}
height={18}
rx={2}
fill="#0891b2"
fillOpacity={0.32}
stroke="#22d3ee"
strokeWidth={0.9}
/>

{/* Diphthong Off-Glide Tail */}
{metric.hasDiphthongOffglide && glideW > 4 && (
<rect
x={pCenterX + nucleusW}
y={layout.lens2Y + 40}
width={glideW}
height={18}
rx={2}
fill="#d97706"
fillOpacity={0.28}
stroke="#f59e0b"
strokeWidth={0.9}
strokeDasharray="2 2"
/>
)}

{/* Exact Vowel P-Center Onset Tick (Δt_vowel vs chord/beat strike) */}
<line
x1={pCenterX}
y1={layout.lens2Y + 29}
x2={pCenterX}
y2={layout.lens2Y + 66}
stroke="#22d3ee"
strokeWidth={1.6}
/>
<polygon
points={`${pCenterX},${layout.lens2Y + 27} ${pCenterX - 3},${layout.lens2Y + 22} ${pCenterX + 3},${layout.lens2Y + 22}`}
fill="#22d3ee"
/>
{/* Suppress colliding Δt text on narrow sub-beat melisma notes (< 32px spacing) */}
{prevDistPx >= 32 && (
<text
x={xBeat + 2}
y={layout.lens2Y + 78}
fill="#cbd5e1"
fontSize={8}
className="mono"
>
Δ{metric.pCenterDeltaMs >= 0 ? `+${metric.pCenterDeltaMs}` : metric.pCenterDeltaMs}ms
</text>
)}

{/* Coda Consonant Energy Readout (Dedicated Top Sub-Row y+6 so zero overlap with breaths) */}
{metric.codaCvrDb !== null && spanPx >= 20 && (
<g>
<rect
x={Math.max(xBeat, xEnd - 54)}
y={layout.lens2Y + 6}
width={52}
height={15}
rx={2}
fill={metric.codaDropped ? '#450a0a' : '#064e3b'}
stroke={metric.codaDropped ? '#ef4444' : '#10b981'}
strokeWidth={0.9}
/>
<text
x={Math.max(xBeat, xEnd - 54) + 26}
y={layout.lens2Y + 16.5}
textAnchor="middle"
fill={metric.codaDropped ? '#fca5a5' : '#6ee7b7'}
fontSize={7.8}
fontWeight={600}
className="mono"
>
{metric.codaDropped ? 'DROP' : syl.codaPhoneme ?? 'C'} {metric.codaCvrDb.toFixed(0)}
</text>
</g>
)}
</g>
);
})}

{/* Lower Sub-Lane: Instantaneous Agogic Rubato Tempo Curve BPM_inst(phi) */}
<line
x1={bijection.leftMarginPx - 4}
y1={layout.lens2Y + 96}
x2={bijection.totalWidthPx - 16}
y2={layout.lens2Y + 96}
stroke="#1e293b"
strokeWidth={1}
/>
<line
x1={bijection.leftMarginPx - 4}
y1={rubatoCurve.nominalY}
x2={bijection.totalWidthPx - 16}
y2={rubatoCurve.nominalY}
stroke="#475569"
strokeWidth={1}
strokeDasharray="4 4"
/>
<text
x={bijection.leftMarginPx - 10}
y={rubatoCurve.nominalY + 3}
textAnchor="end"
fill="var(--color-svg-axis, #94a3b8)"
fontSize={8.5}
className="mono"
>
{score.bpm}
</text>
<path
d={rubatoCurve.path}
fill="none"
stroke="#a78bfa"
strokeWidth={1.8}
pointerEvents="none"
/>

<line
x1={0}
y1={layout.lens2Y + LENS2_HEIGHT}
x2={bijection.totalWidthPx}
y2={layout.lens2Y + LENS2_HEIGHT}
stroke="#1e293b"
strokeWidth={1}
/>
</g>
)}

{/* ================================================================
LENS 3: VOICE-SOURCE & SPECTRAL RESONANCE MICROSCOPE (2048-pt Hann FFT)
================================================================ */}
{lenses.lens3Spectral && layout.lens3Y >= 0 && (
<g data-testid="band-lens3">
<rect
x={bijection.leftMarginPx - 3}
y={layout.lens3Y}
width={bijection.totalWidthPx - bijection.leftMarginPx + 3}
height={LENS3_HEIGHT}
fill="#0d1526"
fillOpacity={0.55}
/>

{/* Left Legends for Track 3A & Track 3B */}
<text x={10} y={layout.lens3Y + 16} fill="#cbd5e1" fontSize={10} fontWeight={600} className="mono">
LENS 3 · SPECTRAL
</text>
<text x={10} y={layout.lens3Y + 33} fill="#22d3ee" fontSize={9} className="mono">
― Vowel RMS dB
</text>
<text x={10} y={layout.lens3Y + 47} fill="#f59e0b" fontSize={9} className="mono">
― Tilt α (1–5k)
</text>
<text x={10} y={layout.lens3Y + 61} fill="#a78bfa" fontSize={9} className="mono">
― H1–H2 Proxy
</text>

<line
x1={10}
y1={layout.lens3Y + 97}
x2={bijection.totalWidthPx - 16}
y2={layout.lens3Y + 97}
stroke="#1e293b"
strokeWidth={1}
/>

<text x={10} y={layout.lens3Y + 114} fill="#cbd5e1" fontSize={9.5} fontWeight={600} className="mono">
RING vs GLARE
</text>
<text x={10} y={layout.lens3Y + 129} fill="#10b981" fontSize={9} className="mono">
― Ring 2.4–3.4k
</text>
<text x={10} y={layout.lens3Y + 143} fill="#ef4444" fontSize={9} className="mono">
― Glare 3.6–6.0k
</text>

{/* Render Real FFT Traces for Primary Active Stem (full opacity) + other visible stems (subtle dashed) */}
{stemPaths.map(({ stem, rmsPath, tiltPath, h1h2Path, ringPath, glarePath }) => {
const isPrimary = stem.id === activeStem?.id;
return (
<g key={`l3-stem-${stem.id}`} opacity={isPrimary ? 1 : 0.35}>
<path
d={rmsPath}
fill="none"
stroke="#22d3ee"
strokeWidth={isPrimary ? 1.8 : 1}
strokeDasharray={isPrimary ? undefined : '3 3'}
/>
<path
d={tiltPath}
fill="none"
stroke="#f59e0b"
strokeWidth={isPrimary ? 1.6 : 1}
strokeDasharray={isPrimary ? undefined : '3 3'}
/>
<path
d={h1h2Path}
fill="none"
stroke="#a78bfa"
strokeWidth={isPrimary ? 1.3 : 0.9}
strokeDasharray={isPrimary ? undefined : '2 3'}
/>

{/* Split Singer's Formant Ring vs Metallic Vocoder Glare */}
<path
d={ringPath}
fill="none"
stroke="#10b981"
strokeWidth={isPrimary ? 2.0 : 1.1}
strokeDasharray={isPrimary ? undefined : '3 3'}
/>
<path
d={glarePath}
fill="none"
stroke="#ef4444"
strokeWidth={isPrimary ? 2.0 : 1.1}
strokeDasharray={isPrimary ? undefined : '3 3'}
/>
</g>
);
})}

<line
x1={0}
y1={layout.lens3Y + LENS3_HEIGHT}
x2={bijection.totalWidthPx}
y2={layout.lens3Y + LENS3_HEIGHT}
stroke="#1e293b"
strokeWidth={1}
/>
</g>
)}

{/* ================================================================
LENS 4: RUBATO-AWARE VERTICAL HARMONIC CONSONANCE STRIP
================================================================ */}
{lenses.lens4Consonance && layout.lens4Y >= 0 && (
<g data-testid="band-lens4">
<text x={10} y={layout.lens4Y + 16} fill="#cbd5e1" fontSize={10} fontWeight={600} className="mono">
LENS 4 · HARMONY
</text>
<text x={10} y={layout.lens4Y + 30} fill="var(--color-svg-axis, #94a3b8)" fontSize={8.5} className="mono">
R · 3 · 5 · EXT
</text>
<text x={10} y={layout.lens4Y + 42} fill="#f59e0b" fontSize={8.5} className="mono">
PASS · <tspan fill="#ef4444">CLASH &gt;180ms</tspan>
</text>

{/* Chord Span Regions */}
{score.chords.map((ch, idx) => {
const cx0 = bijection.timeToX(ch.start_sec);
const cx1 = bijection.timeToX(ch.end_sec);
return (
<g key={`l4-chord-${idx}`}>
<line
x1={cx0}
y1={layout.lens4Y + 4}
x2={cx0}
y2={layout.lens4Y + LENS4_HEIGHT - 4}
stroke="#334155"
strokeWidth={1}
/>
<text
x={cx0 + 5}
y={layout.lens4Y + 18}
fill="#7dd3fc"
fontSize={10}
fontWeight={600}
className="mono"
>
{ch.symbol}
</text>
<rect
x={cx0}
y={layout.lens4Y + 26}
width={Math.max(2, cx1 - cx0)}
height={26}
fill="#0f172a"
fillOpacity={0.5}
/>
</g>
);
})}

{/* Instantaneous Consonance Role Blocks */}
{consonanceRuns.map((run, idx) => {
const w = run.x1 - run.x0;
return (
<g key={`crun-${idx}`}>
<rect
x={run.x0}
y={layout.lens4Y + 28}
width={w}
height={22}
rx={2}
fill={CONSONANCE_COLORS[run.role]}
fillOpacity={run.role === 'clash' ? 0.85 : 0.45}
stroke={CONSONANCE_COLORS[run.role]}
strokeWidth={0.8}
/>
{w >= 18 && (
<text
x={run.x0 + w * 0.5}
y={layout.lens4Y + 42}
textAnchor="middle"
fill="#f8fafc"
fontSize={8.5}
fontWeight={700}
className="mono"
>
{CONSONANCE_SHORT[run.role]}
</text>
)}
</g>
);
})}

{/* Sustained Clash Flags (> 180 ms minor-2nd / major-7th) across ALL visible stems */}
{visibleStems.map((stem) =>
stem.analysis.clashes.map((cl) => {
const x0 = bijection.timeToX(cl.startSec);
const x1 = bijection.timeToX(cl.endSec);
const isPrimary = stem.id === activeStem?.id;
const label = `▲ ${cl.intervalSemitones === 11 ? 'M7' : 'm2'} CLASH ${cl.durationMs}ms (${stem.name.split(' ')[0]})`;
const boxW = Math.max(label.length * 5.8 + 14, x1 - x0);
const clampedX = Math.min(x0, bijection.totalWidthPx - boxW - 12);
return (
<g key={`${stem.id}-${cl.id}`}>
<rect
x={clampedX}
y={layout.lens4Y + 56}
width={boxW}
height={22}
rx={3}
fill="#450a0a"
stroke="#ef4444"
strokeWidth={isPrimary ? 1.4 : 1}
/>
<text
x={clampedX + 7}
y={layout.lens4Y + 70}
fill="#fecaca"
fontSize={9}
fontWeight={600}
className="mono"
>
{label}
</text>
</g>
);
})
)}
</g>
)}

{/* ================================================================
SYNCHRONIZED HOVER HAIRLINE & LIVE SAMPLE-ACCURATE PLAYHEAD
================================================================ */}
<line
ref={hoverLineRef}
x1={initialHoverX ?? 0}
y1={0}
x2={initialHoverX ?? 0}
y2={layout.totalHeight}
stroke="#38bdf8"
strokeWidth={1}
strokeDasharray="3 3"
pointerEvents="none"
display={initialHoverX === null ? 'none' : undefined}
/>

<g
ref={playheadGroupRef}
pointerEvents="none"
display={isInitialPlayheadVisible ? undefined : 'none'}
>
<line
ref={playheadLineRef}
x1={initialPlayheadX}
y1={0}
x2={initialPlayheadX}
y2={layout.totalHeight}
stroke="#f8fafc"
strokeWidth={1.6}
/>
<polygon
ref={playheadTriangleRef}
points={`${initialPlayheadX - 5},0 ${initialPlayheadX + 5},0 ${initialPlayheadX},8`}
fill="#22d3ee"
/>
</g>
</svg>
</div>
</div>
);
};
