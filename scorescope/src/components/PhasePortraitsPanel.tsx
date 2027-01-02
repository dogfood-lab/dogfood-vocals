import React, { useMemo, useState } from 'react';
import { ArrowUpDown } from 'lucide-react';
import { ScoreData, StemTrack, SyllableNote } from '../engine/types';
import { midiToNoteName, parseKeySignature } from '../engine/musicTheory';

interface PhasePortraitsPanelProps {
score: ScoreData;
stems: StemTrack[];
activeStemId: string;
selectedSyllableId: string | null;
onSelectSyllable: (syl: SyllableNote) => void;
}

type SortKey =
| 'bar'
| 'sylText'
| 'targetMidi'
| 'meanCentError'
| 'vibratoExtentCents'
| 'pCenterDeltaMs'
| 'codaCvrDb'
| 'meanSpectralTiltAlpha'
| 'ringMinusGlareDb';

export const PhasePortraitsPanel: React.FC<PhasePortraitsPanelProps> = ({
score,
stems,
activeStemId,
selectedSyllableId,
onSelectSyllable,
}) => {
const [sortKey, setSortKey] = useState<SortKey>('bar');
const [sortAsc, setSortAsc] = useState<boolean>(true);

const visibleStems = useMemo(() => stems.filter((s) => s.visible), [stems]);
const activeStem = useMemo(
() => stems.find((s) => s.id === activeStemId) ?? stems[0] ?? null,
[stems, activeStemId]
);
const keyInfo = useMemo(() => parseKeySignature(score.key), [score.key]);

// Portrait 1 bounds: Vowel RMS (-48 to -4 dB) vs Spectral Tilt alpha (-28 to +6 dB)
const scatterBounds = useMemo(() => {
let minX = -44;
let maxX = -6;
let minY = -26;
let maxY = 4;
for (const s of visibleStems) {
for (const p of s.analysis.rmsTiltScatter) {
if (p.vowelRmsDb < minX) minX = Math.floor(p.vowelRmsDb - 2);
if (p.vowelRmsDb > maxX) maxX = Math.ceil(p.vowelRmsDb + 2);
if (p.spectralTiltAlpha < minY) minY = Math.floor(p.spectralTiltAlpha - 2);
if (p.spectralTiltAlpha > maxY) maxY = Math.ceil(p.spectralTiltAlpha + 2);
}
}
return { minX, maxX, minY, maxY };
}, [visibleStems]);

// Portrait 2 max vibrato extent
const maxBloomCents = useMemo(() => {
let m = 55;
for (const s of visibleStems) {
for (const b of s.analysis.bloomArch) {
if (b.meanVibratoCents + 8 > m) m = Math.ceil((b.meanVibratoCents + 8) / 10) * 10;
}
}
return m;
}, [visibleStems]);

// Sortable Note-by-Note Metrology Table rows
const sortedRows = useMemo(() => {
if (!activeStem) return [];
const sylMap = new Map<string, SyllableNote>();
for (const s of score.syllables) sylMap.set(s.id, s);

const rows = activeStem.analysis.syllableMetrics.map((m) => ({
metric: m,
syllable: sylMap.get(m.syllableId)!,
}));

rows.sort((a, b) => {
const ma = a.metric;
const mb = b.metric;
let cmp = 0;
if (sortKey === 'bar') {
cmp = ma.bar !== mb.bar ? ma.bar - mb.bar : ma.beat - mb.beat;
} else if (sortKey === 'sylText') {
cmp = ma.sylText.localeCompare(mb.sylText);
} else if (sortKey === 'codaCvrDb') {
const va = ma.codaCvrDb ?? -999;
const vb = mb.codaCvrDb ?? -999;
cmp = va - vb;
} else if (sortKey === 'meanCentError') {
cmp = Math.abs(ma.meanCentError) - Math.abs(mb.meanCentError);
} else {
cmp = (ma[sortKey] as number) - (mb[sortKey] as number);
}
return sortAsc ? cmp : -cmp;
});
return rows;
}, [activeStem, score.syllables, sortKey, sortAsc]);

const handleSort = (key: SortKey) => {
if (sortKey === key) setSortAsc(!sortAsc);
else {
setSortKey(key);
setSortAsc(key === 'bar' || key === 'sylText');
}
};

// SVG plot dimensions for Phase Portraits
const pw = 520;
const ph = 240;
const padL = 52;
const padR = 20;
const padT = 18;
const padB = 38;
const innerW = pw - padL - padR;
const innerH = ph - padT - padB;

const sx = (v: number) =>
padL + ((v - scatterBounds.minX) / Math.max(1, scatterBounds.maxX - scatterBounds.minX)) * innerW;
const sy = (v: number) =>
padT + innerH - ((v - scatterBounds.minY) / Math.max(1, scatterBounds.maxY - scatterBounds.minY)) * innerH;

const bx = (pct: number) => padL + (pct / 100) * innerW;
const by = (cents: number) => padT + innerH - (Math.min(maxBloomCents, cents) / maxBloomCents) * innerH;

return (
<section id="portraits-section" className="scroll-mt-14 p-5 space-y-6 bg-[#0b1120]">
{/* Section Header + Multi-Engine KPI Comparison Strip */}
<div className="flex flex-col md:flex-row md:items-baseline justify-between gap-2 border-b border-slate-800 pb-3">
<div>
<h2 className="text-base font-semibold text-slate-100">
Lens 5 · Multi-Engine Differential & Biomechanical Phase Portraits
</h2>
<p className="text-xs text-slate-400 mt-0.5">
Cross-variable vocal physics coupling and full note-by-note acoustic metrology across loaded stems.
</p>
</div>
<div className="flex flex-wrap items-center gap-4 text-xs font-mono tabular-nums">
{visibleStems.map((s) => (
<span key={s.id} className="inline-flex items-center gap-1.5 text-slate-300">
<span className="w-3 h-1 rounded-xs" style={{ backgroundColor: s.color }} aria-hidden="true" />
<span>{s.name}</span>
</span>
))}
</div>
</div>

{/* Unified Studio Readiness Scorecard (active stem) */}
{activeStem && (() => {
  const sc = activeStem.analysis.summary.studioScorecard;
  const verdictBadge =
    sc.overallVerdict === 'STUDIO_READY'
      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
      : sc.overallVerdict === 'FAIL'
      ? 'bg-rose-500/15 text-rose-300 border-rose-500/40'
      : 'bg-amber-500/15 text-amber-300 border-amber-500/40';
  const scoreColor =
    sc.overallVerdict === 'STUDIO_READY'
      ? 'text-emerald-400'
      : sc.overallVerdict === 'FAIL'
      ? 'text-rose-400'
      : 'text-amber-400';
  return (
    <div className="p-4 bg-[#0f172a] border border-slate-700/80 rounded flex flex-col lg:flex-row lg:items-center justify-between gap-4">
      <div className="flex items-center gap-4 min-w-0">
        <div className="shrink-0 text-center px-3 py-1.5 bg-[#0b1120] border border-slate-800 rounded">
          <div className={`text-2xl font-mono font-bold tabular-nums leading-none ${scoreColor}`}>
            {sc.compositeScore0To100}
          </div>
          <div className="text-[10px] font-mono text-text-muted uppercase tracking-wide mt-1">
            / 100
          </div>
        </div>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-100">
              Studio Readiness Scorecard
            </h3>
            <span className={`text-[11px] font-mono font-semibold px-2 py-0.5 rounded border ${verdictBadge}`}>
              {sc.overallVerdict}
            </span>
            <span className="text-[11px] font-mono text-slate-400 truncate">
              {activeStem.name}
            </span>
          </div>
          <p className="text-xs text-slate-300 mt-1 break-words">
            {sc.actionItems[0]}
          </p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3 sm:gap-4 text-xs font-mono tabular-nums shrink-0">
        <div className="text-right">
          <div className="text-[10px] text-text-muted uppercase">Glitch (45%)</div>
          <div className={sc.glitchHealth0To100 === 100 ? 'text-emerald-400 font-semibold' : 'text-rose-400 font-semibold'}>
            {sc.glitchHealth0To100}
          </div>
        </div>
        <div className="text-text-muted" aria-hidden="true">·</div>
        <div className="text-right">
          <div className="text-[10px] text-text-muted uppercase">Vibrato (30%)</div>
          <div className={sc.vibratoScore0To100 >= 75 ? 'text-emerald-400 font-semibold' : sc.vibratoScore0To100 >= 45 ? 'text-amber-400 font-semibold' : 'text-rose-400 font-semibold'}>
            {sc.vibratoScore0To100}
          </div>
        </div>
        <div className="text-text-muted" aria-hidden="true">·</div>
        <div className="text-right">
          <div className="text-[10px] text-text-muted uppercase">Expression (25%)</div>
          <div className={sc.expressionScore0To100 >= 70 ? 'text-emerald-400 font-semibold' : sc.expressionScore0To100 >= 45 ? 'text-amber-400 font-semibold' : 'text-rose-400 font-semibold'}>
            {sc.expressionScore0To100}
          </div>
        </div>
      </div>
    </div>
  );
})()}

{/* Multi-Stem Comparison Summary Strip */}
<div
className={`grid gap-3 ${
stems.length <= 2
? 'grid-cols-1 md:grid-cols-2'
: 'grid-cols-1 md:grid-cols-2 xl:grid-cols-4'
}`}
>
{stems.map((s) => {
const sum = s.analysis.summary;
return (
<div
key={`summary-${s.id}`}
className="p-4 bg-[#0f172a] border border-slate-800 rounded"
>
<div className="flex items-center justify-between gap-2 mb-3">
<div className="flex items-center gap-2 min-w-0">
<span className="w-3 h-1 rounded-xs shrink-0" style={{ backgroundColor: s.color }} aria-hidden="true" />
<h3 className="text-xs font-semibold text-slate-100 truncate">{s.name}</h3>
</div>
<span className="text-[11px] font-mono text-slate-400 tabular-nums shrink-0">
{(s.sampleRate / 1000).toFixed(1)} kHz
</span>
</div>
<dl className="grid grid-cols-2 sm:grid-cols-3 gap-x-3 gap-y-2.5 text-xs font-mono tabular-nums">
<div>
<dt className="text-[11px] text-text-muted">MAE / ≤25c</dt>
<dd className="text-slate-100 font-semibold mt-0.5 whitespace-nowrap">
{sum.meanAbsCentError.toFixed(1)}c · {sum.pctWithin25c.toFixed(0)}%
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">RMS↔Tilt r</dt>
<dd
className={`font-semibold mt-0.5 whitespace-nowrap ${
sum.rmsTiltPearsonR >= 0.3 ? 'text-emerald-400' : 'text-amber-400'
}`}
>
r = {sum.rmsTiltPearsonR.toFixed(2)}
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">Ring–Glare</dt>
<dd
className={`font-semibold mt-0.5 whitespace-nowrap ${
sum.meanRingMinusGlareDb >= 0 ? 'text-emerald-400' : 'text-rose-400'
}`}
>
{sum.meanRingMinusGlareDb >= 0 ? '+' : ''}
{sum.meanRingMinusGlareDb.toFixed(1)} dB
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">Vib Bloom</dt>
<dd className="text-slate-200 mt-0.5 whitespace-nowrap">
{sum.vibratoBloomIndex >= 0 ? '+' : ''}
{sum.vibratoBloomIndex.toFixed(1)}c
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">Codas Drop</dt>
<dd className={`mt-0.5 whitespace-nowrap ${sum.droppedCodaCount > 0 ? 'text-rose-400 font-semibold' : 'text-emerald-400'}`}>
{sum.droppedCodaCount}/{sum.codaTotalCount}
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">Breaths / Clash</dt>
<dd className="text-slate-200 mt-0.5 whitespace-nowrap">
{sum.breathCount}B /{' '}
<span className={sum.sustainedClashCount > 0 ? 'text-rose-400 font-semibold' : 'text-emerald-400'}>
{sum.sustainedClashCount}C
</span>
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">Gate 1–5 Glitches</dt>
<dd className="mt-0.5 whitespace-nowrap">
<span className={sum.hiccupCount + sum.clickCount + sum.octaveJumpCount > 0 ? 'text-rose-400 font-semibold' : 'text-emerald-400 font-semibold'}>
{sum.hiccupCount}H · {sum.clickCount}K · {sum.octaveJumpCount}O
</span>
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">CPPS (med / p95)</dt>
<dd className="text-slate-200 mt-0.5 whitespace-nowrap">
{sum.cpps_median_db !== null ? `${sum.cpps_median_db.toFixed(1)}` : '—'} /{' '}
{sum.cpps_p95_db !== null ? `${sum.cpps_p95_db.toFixed(1)} dB` : '—'}
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">Glare / Warmth</dt>
<dd
className={`mt-0.5 whitespace-nowrap font-semibold ${
sum.glareToWarmthDb === null
? 'text-slate-400'
: sum.glareToWarmthDb <= -6
? 'text-emerald-400'
: sum.glareToWarmthDb <= -2
? 'text-amber-400'
: 'text-rose-400'
}`}
>
{sum.glareToWarmthDb !== null
? `${sum.glareToWarmthDb >= 0 ? '+' : ''}${sum.glareToWarmthDb.toFixed(1)} dB`
: '—'}
</dd>
</div>
<div>
<dt className="text-[11px] text-text-muted">Phrase Dyn Range</dt>
<dd
className={`mt-0.5 whitespace-nowrap font-semibold ${
sum.phraseDynamicRangeDb === null
? 'text-slate-400'
: sum.phraseDynamicRangeDb >= 2.0
? 'text-emerald-400'
: sum.phraseDynamicRangeDb >= 0.8
? 'text-amber-400'
: 'text-rose-400'
}`}
>
{sum.phraseDynamicRangeDb !== null
? `${sum.phraseDynamicRangeDb.toFixed(1)} dB`
: '—'}
</dd>
</div>
<div className="col-span-2">
<dt className="text-[11px] text-text-muted">Vibrato Mastery</dt>
<dd
className={`mt-0.5 whitespace-nowrap font-semibold ${
sum.vibratoVerdict === 'CONTROLLED_BLOOM'
? 'text-emerald-400'
: sum.vibratoVerdict === 'TOO_WIDE_WOBBLE'
? 'text-rose-400'
: sum.vibratoVerdict === 'STRAIGHT_FLAT'
? 'text-amber-400'
: 'text-slate-300'
}`}
>
{sum.vibratoMedianRateHz !== null ? `${sum.vibratoMedianRateHz.toFixed(2)} Hz` : '—'} · ±
{sum.vibratoMedianExtentCents !== null ? `${sum.vibratoMedianExtentCents.toFixed(1)}c` : '—'} ·{' '}
{sum.vibratoVerdict}
</dd>
</div>
</dl>
</div>
);
})}
</div>

{/* Two Cross-Variable Phase Portraits Side-by-Side */}
<div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
{/* Portrait A: Vowel RMS (dB) vs Spectral Tilt alpha (dB) Scatter + Pearson r */}
<div className="p-4 bg-[#0f172a] border border-slate-800 rounded">
<div className="flex flex-wrap items-baseline justify-between gap-2 mb-3">
<div>
<h3 className="text-sm font-semibold text-slate-100">
Vowel RMS vs. Spectral Tilt α (1–5 kHz / 50–1000 Hz)
</h3>
<p className="text-[11px] text-slate-400">
Human vocal effort exhibits positive RMS↔Tilt coupling; synthetic vocoders often flatten or invert.
</p>
</div>
<div className="flex items-center gap-3 text-xs font-mono tabular-nums">
{visibleStems.map((s) => (
<span key={`r-${s.id}`} style={{ color: s.color }} className="font-semibold">
r={s.analysis.summary.rmsTiltPearsonR.toFixed(2)}
</span>
))}
</div>
</div>

<svg viewBox={`0 0 ${pw} ${ph}`} className="w-full h-auto block" role="img" aria-label="Vowel RMS versus Spectral Tilt alpha scatter plot">
<rect x={padL} y={padT} width={innerW} height={innerH} fill="#0b1120" stroke="#1e293b" />

{/* Horizontal Gridlines */}
{[0, 0.25, 0.5, 0.75, 1].map((f) => {
const val = scatterBounds.minY + f * (scatterBounds.maxY - scatterBounds.minY);
const gy = sy(val);
return (
<g key={`sy-${f}`}>
<line x1={padL} y1={gy} x2={padL + innerW} y2={gy} stroke="#1e293b" strokeDasharray="2 3" />
<text x={padL - 8} y={gy + 3} textAnchor="end" fill="var(--color-svg-axis, #94a3b8)" fontSize={9.5} className="mono">
{val.toFixed(0)}
</text>
</g>
);
})}

{/* Vertical Gridlines */}
{[0, 0.25, 0.5, 0.75, 1].map((f) => {
const val = scatterBounds.minX + f * (scatterBounds.maxX - scatterBounds.minX);
const gx = sx(val);
return (
<g key={`sx-${f}`}>
<line x1={gx} y1={padT} x2={gx} y2={padT + innerH} stroke="#1e293b" strokeDasharray="2 3" />
<text x={gx} y={padT + innerH + 14} textAnchor="middle" fill="var(--color-svg-axis, #94a3b8)" fontSize={9.5} className="mono">
{val.toFixed(0)} dB
</text>
</g>
);
})}

{/* Axis Titles */}
<text x={padL + innerW * 0.5} y={ph - 5} textAnchor="middle" fill="var(--color-svg-axis, #94a3b8)" fontSize={10}>
Vowel-Band RMS (250–2200 Hz, dB FS)
</text>
<text
x={14}
y={padT + innerH * 0.5}
textAnchor="middle"
fill="var(--color-svg-axis, #94a3b8)"
fontSize={10}
transform={`rotate(-90 14 ${padT + innerH * 0.5})`}
>
Spectral Tilt α (dB)
</text>

{/* Scatter Points & Linear Regression Line per Visible Stem */}
{visibleStems.map((s) => {
const pts = s.analysis.rmsTiltScatter;
const { rmsTiltSlope, rmsTiltIntercept } = s.analysis.summary;
const x0 = scatterBounds.minX + 2;
const x1 = scatterBounds.maxX - 2;
const y0 = Math.max(scatterBounds.minY, Math.min(scatterBounds.maxY, rmsTiltSlope * x0 + rmsTiltIntercept));
const y1 = Math.max(scatterBounds.minY, Math.min(scatterBounds.maxY, rmsTiltSlope * x1 + rmsTiltIntercept));

return (
<g key={`scatter-${s.id}`}>
{pts.map((p, idx) => (
<circle
key={idx}
cx={sx(p.vowelRmsDb)}
cy={sy(p.spectralTiltAlpha)}
r={2.5}
fill={s.color}
fillOpacity={0.55}
/>
))}
<line
x1={sx(x0)}
y1={sy(y0)}
x2={sx(x1)}
y2={sy(y1)}
stroke={s.color}
strokeWidth={2}
/>
</g>
);
})}
</svg>
</div>

{/* Portrait B: Note Elapsed 0-100% vs Vibrato Bloom Arch (±cents) */}
<div className="p-4 bg-[#0f172a] border border-slate-800 rounded">
<div className="flex flex-wrap items-baseline justify-between gap-2 mb-3">
<div>
<h3 className="text-sm font-semibold text-slate-100">
Note Elapsed (0–100%) vs. Vibrato Bloom Arch
</h3>
<p className="text-[11px] text-slate-400">
Natural vocal onset begins straight and blooms mid-note; synthetic LFOs lock immediately to a flat top-hat.
</p>
</div>
<div className="flex items-center gap-3 text-xs font-mono tabular-nums">
{visibleStems.map((s) => (
<span key={`bl-${s.id}`} style={{ color: s.color }} className="font-semibold">
{s.analysis.summary.vibratoBloomIndex >= 0 ? '+' : ''}
{s.analysis.summary.vibratoBloomIndex.toFixed(1)}c
</span>
))}
</div>
</div>

<svg viewBox={`0 0 ${pw} ${ph}`} className="w-full h-auto block" role="img" aria-label="Note elapsed percentage versus vibrato bloom arch">
<rect x={padL} y={padT} width={innerW} height={innerH} fill="#0b1120" stroke="#1e293b" />

{/* Onset straight-tone zone highlight (0-25%) */}
<rect x={padL} y={padT} width={innerW * 0.25} height={innerH} fill="#10b981" fillOpacity={0.05} />
<text x={padL + 6} y={padT + 13} fill="#6ee7b7" fillOpacity={0.7} fontSize={8.5} className="mono">
ONSET 0–25%
</text>

{/* Horizontal Gridlines */}
{[0, 0.25, 0.5, 0.75, 1].map((f) => {
const val = f * maxBloomCents;
const gy = by(val);
return (
<g key={`by-${f}`}>
<line x1={padL} y1={gy} x2={padL + innerW} y2={gy} stroke="#1e293b" strokeDasharray="2 3" />
<text x={padL - 8} y={gy + 3} textAnchor="end" fill="var(--color-svg-axis, #94a3b8)" fontSize={9.5} className="mono">
±{val.toFixed(0)}c
</text>
</g>
);
})}

{/* Vertical Gridlines */}
{[0, 25, 50, 75, 100].map((pct) => {
const gx = bx(pct);
return (
<g key={`bx-${pct}`}>
<line x1={gx} y1={padT} x2={gx} y2={padT + innerH} stroke="#1e293b" strokeDasharray="2 3" />
<text x={gx} y={padT + innerH + 14} textAnchor="middle" fill="var(--color-svg-axis, #94a3b8)" fontSize={9.5} className="mono">
{pct}%
</text>
</g>
);
})}

<text x={padL + innerW * 0.5} y={ph - 5} textAnchor="middle" fill="var(--color-svg-axis, #94a3b8)" fontSize={10}>
Normalized Note Elapsed Duration (Sustained Notes ≥ 450 ms)
</text>
<text
x={14}
y={padT + innerH * 0.5}
textAnchor="middle"
fill="var(--color-svg-axis, #94a3b8)"
fontSize={10}
transform={`rotate(-90 14 ${padT + innerH * 0.5})`}
>
Vibrato Extent ±A_vib (c)
</text>

{/* Bloom Curves */}
{visibleStems.map((s) => {
const validBins = s.analysis.bloomArch.filter((b) => b.sampleCount > 0);
if (validBins.length < 2) return null;
const d = validBins
.map((b, i) => `${i === 0 ? 'M' : 'L'}${bx(b.pctCenter).toFixed(1)},${by(b.meanVibratoCents).toFixed(1)}`)
.join('');
return (
<g key={`bloom-${s.id}`}>
<path d={d} fill="none" stroke={s.color} strokeWidth={2.2} strokeLinejoin="round" />
{validBins.map((b, i) => (
<circle key={i} cx={bx(b.pctCenter)} cy={by(b.meanVibratoCents)} r={2.8} fill={s.color} />
))}
</g>
);
})}
</svg>
</div>
</div>

{/* Sortable Note-by-Note Metrology Table */}
<div id="metrology-table-section" className="scroll-mt-14 bg-[#0f172a] border border-slate-800 rounded overflow-hidden">
<div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-slate-800">
<div>
<h3 className="text-sm font-semibold text-slate-100">
Note-by-Note Metrology Table
</h3>
<p className="text-[11px] text-slate-400">
Showing primary inspection stem <span className="font-mono text-slate-200">{activeStem?.name}</span> · Click any column to sort or any row to seek & inspect on the staff.
</p>
</div>
<span className="text-xs font-mono text-slate-400 tabular-nums">
{sortedRows.length} syllables analyzed
</span>
</div>

<div className="overflow-x-auto">
<table className="w-full text-left border-collapse text-xs">
<thead>
<tr className="bg-[#0b1120] border-b border-slate-800 text-[11px] text-slate-400">
{(
[
{ key: 'bar', label: 'Bar.Beat' },
{ key: 'sylText', label: 'Syllable' },
{ key: 'targetMidi', label: 'Target' },
{ key: 'meanCentError', label: 'Cent Err' },
{ key: 'vibratoExtentCents', label: 'Vib ±c / Hz' },
{ key: 'pCenterDeltaMs', label: 'P-Ctr Δt' },
{ key: 'codaCvrDb', label: 'Coda CVR' },
{ key: 'meanSpectralTiltAlpha', label: 'Tilt α / H1–H2' },
{ key: 'ringMinusGlareDb', label: 'Ring–Glare' },
] as Array<{ key: SortKey; label: string }>
).map((col) => (
<th
key={col.key}
scope="col"
aria-sort={sortKey === col.key ? (sortAsc ? 'ascending' : 'descending') : 'none'}
className="px-3 py-2.5 font-medium whitespace-nowrap"
>
<button
type="button"
onClick={() => handleSort(col.key)}
className={`inline-flex items-center gap-1 hover:text-slate-100 transition-colors cursor-pointer ${
sortKey === col.key ? 'text-cyan-300 font-semibold' : ''
}`}
>
<span>{col.label}</span>
<ArrowUpDown className="w-3 h-3 opacity-60" aria-hidden="true" />
</button>
</th>
))}
<th scope="col" className="px-3 py-2.5 font-medium whitespace-nowrap">Harmonic Role</th>
</tr>
</thead>
<tbody className="divide-y divide-slate-800/70 font-mono tabular-nums">
{sortedRows.map(({ metric, syllable }) => {
const isSelected = selectedSyllableId === syllable.id;
const noteName = midiToNoteName(metric.targetMidi, keyInfo.useFlats);
return (
<tr
key={metric.syllableId}
onClick={() => onSelectSyllable(syllable)}
className={`cursor-pointer transition-colors ${
isSelected
? 'bg-cyan-500/12 text-slate-100'
: 'hover:bg-slate-800/50 text-slate-300'
}`}
>
<td className="px-3 py-2 whitespace-nowrap text-slate-400">
{metric.bar}.{metric.beat}
</td>
<td className="px-3 py-2 font-sans font-medium text-slate-100 whitespace-nowrap">
<button
type="button"
onClick={(e) => {
e.stopPropagation();
onSelectSyllable(syllable);
}}
aria-pressed={isSelected}
aria-label={`Select syllable "${metric.sylText}" at Bar ${metric.bar} Beat ${metric.beat}, target ${noteName}`}
className="text-left font-sans font-medium text-slate-100 hover:text-cyan-300 rounded-xs cursor-pointer"
>
{metric.sylText}
</button>
</td>
<td className="px-3 py-2 whitespace-nowrap text-slate-300">
{noteName}
</td>
<td
className={`px-3 py-2 whitespace-nowrap font-semibold ${
metric.absCentError <= 25
? 'text-emerald-400'
: metric.absCentError <= 50
? 'text-amber-400'
: 'text-rose-400'
}`}
>
{metric.meanCentError >= 0 ? '+' : ''}
{metric.meanCentError.toFixed(1)}c
</td>
<td className="px-3 py-2 whitespace-nowrap">
±{metric.vibratoExtentCents.toFixed(1)}c
<span className="text-text-muted ml-1">
{metric.vibratoRateHz > 0 ? `${metric.vibratoRateHz.toFixed(1)}Hz` : '—'}
</span>
</td>
<td className="px-3 py-2 whitespace-nowrap">
{metric.pCenterDeltaMs >= 0 ? '+' : ''}
{metric.pCenterDeltaMs} ms
</td>
<td
className={`px-3 py-2 whitespace-nowrap ${
metric.codaCvrDb === null
? 'text-text-muted'
: metric.codaDropped
? 'text-rose-400 font-semibold'
: 'text-emerald-400'
}`}
>
{metric.codaCvrDb === null
? '—'
: `${metric.codaCvrDb.toFixed(1)} dB${metric.codaDropped ? ' DROP' : ''}`}
</td>
<td className="px-3 py-2 whitespace-nowrap">
{metric.meanSpectralTiltAlpha.toFixed(1)}
<span className="text-text-muted ml-1.5">
({metric.meanH1MinusH2Db >= 0 ? '+' : ''}
{metric.meanH1MinusH2Db.toFixed(1)})
</span>
</td>
<td
className={`px-3 py-2 whitespace-nowrap font-semibold ${
metric.ringMinusGlareDb >= 0 ? 'text-emerald-400' : 'text-rose-400'
}`}
>
{metric.ringMinusGlareDb >= 0 ? '+' : ''}
{metric.ringMinusGlareDb.toFixed(1)} dB
</td>
<td
className={`px-3 py-2 whitespace-nowrap uppercase ${
metric.hasSustainedClash
? 'text-rose-400 font-semibold'
: metric.dominantConsonance === 'passing'
? 'text-amber-300'
: 'text-emerald-400'
}`}
>
{metric.hasSustainedClash ? 'CLASH' : metric.dominantConsonance}
</td>
</tr>
);
})}
</tbody>
</table>
</div>
</div>
</section>
);
};
