import React from 'react';
import { Eye, EyeOff, Trash2, Volume2, VolumeX, Plus } from 'lucide-react';
import { LensVisibility, ScoreData, StemTrack } from '../engine/types';
import { midiToNoteName, parseKeySignature } from '../engine/musicTheory';

interface ControlSidebarProps {
score: ScoreData;
stems: StemTrack[];
activeStemId: string;
selectedSyllableId: string | null;
lenses: LensVisibility;
backingEnabled: boolean;
backingGain: number;
hasBacking: boolean;
onSelectActiveStem: (id: string) => void;
onToggleStemVisible: (id: string) => void;
onToggleStemSolo: (id: string) => void;
onToggleStemMute: (id: string) => void;
onRemoveStem: (id: string) => void;
onToggleBacking: () => void;
onChangeBackingGain: (gain: number) => void;
onToggleLens: (key: keyof LensVisibility) => void;
onOpenImport: () => void;
}

export const ControlSidebar: React.FC<ControlSidebarProps> = ({
score,
stems,
activeStemId,
selectedSyllableId,
lenses,
backingEnabled,
backingGain,
hasBacking,
onSelectActiveStem,
onToggleStemVisible,
onToggleStemSolo,
onToggleStemMute,
onRemoveStem,
onToggleBacking,
onChangeBackingGain,
onToggleLens,
onOpenImport,
}) => {
const keyInfo = parseKeySignature(score.key);
const activeStem = stems.find((s) => s.id === activeStemId) ?? stems[0] ?? null;
const selectedSyl =
score.syllables.find((s) => s.id === selectedSyllableId) ?? score.syllables[0] ?? null;
const selectedMetric =
activeStem && selectedSyl
? activeStem.analysis.syllableMetrics.find((m) => m.syllableId === selectedSyl.id) ?? null
: null;

return (
<aside
aria-label="Instrument controls and notehead inspector"
className="w-full lg:w-[312px] shrink-0 bg-[#0f172a] border-b lg:border-b-0 lg:border-r border-slate-800 flex flex-col divide-y divide-slate-800 overflow-y-auto"
>
{/* Section 1: Multi-Engine Vocal Stem Deck (up to 4 stems) */}
<section className="p-4">
<div className="flex items-center justify-between mb-3">
<h2 className="text-xs font-semibold tracking-wide text-slate-300">
Vocal Stems ({stems.length}/4)
</h2>
{stems.length < 4 && (
<button
type="button"
onClick={onOpenImport}
className="inline-flex items-center gap-1 text-xs font-medium text-cyan-400 hover:text-cyan-300 transition-colors cursor-pointer"
>
<Plus className="w-3.5 h-3.5" />
Add Stem
</button>
)}
</div>

<div className="space-y-2">
{stems.map((stem) => {
const isPrimary = activeStem?.id === stem.id;
return (
<div
key={stem.id}
className={`p-2.5 rounded border transition-colors ${
isPrimary
? 'bg-[#0b1120] border-cyan-500/50'
: 'bg-[#0b1120]/60 border-slate-800 hover:border-slate-700'
}`}
>
<div className="flex items-center justify-between gap-2 mb-2">
<button
type="button"
onClick={() => onSelectActiveStem(stem.id)}
aria-pressed={isPrimary}
className="flex items-center gap-2 min-w-0 text-left cursor-pointer"
title="Set as primary inspection stem for notehead accuracy and Lens 2/4"
>
<span
className="w-3 h-1 rounded-xs shrink-0"
style={{ backgroundColor: stem.color }}
aria-hidden="true"
/>
<span className="text-xs font-semibold text-slate-100 truncate">
{stem.name}
</span>
</button>

<div className="flex items-center gap-1 shrink-0">
<button
type="button"
onClick={() => onToggleStemVisible(stem.id)}
aria-label={`Toggle ${stem.name} overlay`}
aria-pressed={stem.visible}
className={`p-1 rounded transition-colors cursor-pointer ${
stem.visible ? 'text-slate-200 hover:bg-slate-800' : 'text-ui-icon-muted hover:bg-slate-800'
}`}
>
{stem.visible ? (
<Eye className="w-3.5 h-3.5" aria-hidden="true" />
) : (
<EyeOff className="w-3.5 h-3.5" aria-hidden="true" />
)}
</button>
<button
type="button"
onClick={() => onToggleStemSolo(stem.id)}
aria-label={`Solo ${stem.name}`}
aria-pressed={stem.solo}
className={`w-6 h-6 text-[11px] font-mono font-semibold rounded border transition-colors cursor-pointer ${
stem.solo
? 'bg-amber-500/20 text-amber-300 border-amber-500/50'
: 'bg-slate-900 text-slate-400 border-ui-border hover:text-slate-200'
}`}
>
S
</button>
<button
type="button"
onClick={() => onToggleStemMute(stem.id)}
aria-label={`Mute ${stem.name}`}
aria-pressed={stem.muted}
className={`w-6 h-6 text-[11px] font-mono font-semibold rounded border transition-colors cursor-pointer ${
stem.muted
? 'bg-rose-500/20 text-rose-300 border-rose-500/50'
: 'bg-slate-900 text-slate-400 border-ui-border hover:text-slate-200'
}`}
>
M
</button>
{stems.length > 1 && (
<button
type="button"
onClick={() => onRemoveStem(stem.id)}
aria-label={`Remove ${stem.name}`}
className="p-1 text-ui-icon-muted hover:text-rose-400 transition-colors cursor-pointer"
>
<Trash2 className="w-3.5 h-3.5" />
</button>
)}
</div>
</div>

{/* Unboxed inline summary telemetry */}
<div className="flex items-center justify-between text-[11px] font-mono tabular-nums text-slate-400">
<span>MAE {stem.analysis.summary.meanAbsCentError.toFixed(1)}c</span>
<span aria-hidden="true">·</span>
<span>r={stem.analysis.summary.rmsTiltPearsonR.toFixed(2)}</span>
<span aria-hidden="true">·</span>
<span>Bloom {stem.analysis.summary.vibratoBloomIndex >= 0 ? '+' : ''}{stem.analysis.summary.vibratoBloomIndex.toFixed(1)}c</span>
</div>
</div>
);
})}
</div>

{/* Backing Mix Toggle */}
{hasBacking && (
<div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center justify-between gap-2">
<button
type="button"
onClick={onToggleBacking}
aria-pressed={backingEnabled}
className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-slate-100 cursor-pointer"
>
{backingEnabled ? (
<Volume2 className="w-3.5 h-3.5 text-cyan-400" />
) : (
<VolumeX className="w-3.5 h-3.5 text-ui-icon-muted" />
)}
<span>Backing Chords</span>
</button>
<input
type="range"
min={0}
max={1}
step={0.05}
value={backingGain}
onChange={(e) => onChangeBackingGain(parseFloat(e.target.value))}
aria-label="Backing chords gain"
className="w-24 accent-cyan-400 cursor-pointer"
/>
</div>
)}
</section>

{/* Section 2: Synchronized Lens Stack Matrix */}
<section className="p-4">
<h2 className="text-xs font-semibold tracking-wide text-slate-300 mb-3">
Acoustic Lens Stack
</h2>
<div className="space-y-1.5">
{(
[
{ key: 'lens1Vernier', label: '1. Vernier Cent Strip (±100c)' },
{ key: 'showJustIntonation', label: 'Just Intonation Harmonic Ticks', indent: true },
{ key: 'showStaffF0Overlay', label: 'Staff F0(t) Pitch Overlay', indent: true },
{ key: 'showVibratoRibbon', label: '4.2–8.2 Hz Vibrato Ribbon', indent: true },
{ key: 'lens2Prosody', label: '2. P-Center & Agogic Prosody' },
{ key: 'lens3Spectral', label: '3. Voice-Source & Resonance' },
{ key: 'lens4Consonance', label: '4. Harmonic Consonance Strip' },
{ key: 'lens5Portraits', label: '5. Phase Portraits & Table' },
] as Array<{ key: keyof LensVisibility; label: string; indent?: boolean }>
).map((item) => {
const active = lenses[item.key];
return (
<label
key={item.key}
className={`flex items-center justify-between gap-2 py-1 text-xs cursor-pointer select-none ${
item.indent ? 'pl-4 text-slate-400' : 'text-slate-200 font-medium'
}`}
>
<span className="truncate">{item.label}</span>
<input
type="checkbox"
checked={active}
onChange={() => onToggleLens(item.key)}
className="w-3.5 h-3.5 rounded border-ui-border bg-slate-900 accent-cyan-400 cursor-pointer"
/>
</label>
);
})}
</div>
</section>

{/* Section 3: Selected Notehead Metrology Inspector */}
<section className="p-4 flex-1">
<div className="flex items-center justify-between mb-2">
<h2 className="text-xs font-semibold tracking-wide text-slate-300">
Notehead Inspector
</h2>
{activeStem && (
<span className="text-[11px] font-mono text-slate-400 truncate max-w-[140px]">
{activeStem.name}
</span>
)}
</div>

{selectedSyl && selectedMetric ? (
<div className="space-y-3">
<div className="pb-2 border-b border-slate-800">
<div className="flex items-baseline justify-between gap-2">
<span className="text-base font-semibold text-slate-100">
“{selectedSyl.syl_text}”
</span>
<span className="font-mono text-sm font-semibold text-cyan-300 tabular-nums">
{midiToNoteName(selectedSyl.pitch, keyInfo.useFlats)}
</span>
</div>
<div className="text-[11px] font-mono text-slate-400 tabular-nums mt-0.5">
Bar {selectedSyl.bar} · Beat {selectedSyl.beat} · {selectedSyl.start_sec.toFixed(2)}s ({selectedSyl.duration_sec.toFixed(2)}s)
</div>
</div>

{/* Key Metric Rows */}
<dl className="grid grid-cols-2 gap-x-3 gap-y-2.5 text-xs">
<div>
<dt className="text-[11px] text-slate-400">Cent Deviation</dt>
<dd
className={`font-mono font-semibold tabular-nums mt-0.5 ${
selectedMetric.absCentError <= 25
? 'text-emerald-400'
: selectedMetric.absCentError <= 50
? 'text-amber-400'
: 'text-rose-400'
}`}
>
{selectedMetric.meanCentError >= 0 ? '+' : ''}
{selectedMetric.meanCentError.toFixed(1)}c
</dd>
<dd className="text-[10px] text-text-muted">
{selectedMetric.absCentError <= 25
? 'Accurate (<=25c)'
: selectedMetric.absCentError <= 50
? 'Marginal (25–50c)'
: 'Out of Tune (>50c)'}
</dd>
</div>

<div>
<dt className="text-[11px] text-slate-400">JI Reference</dt>
<dd className="font-mono font-semibold text-slate-200 tabular-nums mt-0.5">
{selectedMetric.jiLabel ?? 'Non-chord'}
</dd>
<dd className="text-[10px] font-mono text-text-muted tabular-nums">
Local {selectedMetric.localBpm.toFixed(1)} BPM
</dd>
</div>

<div>
<dt className="text-[11px] text-slate-400">Vibrato (4.2–8.2 Hz)</dt>
<dd className="font-mono font-semibold text-slate-200 tabular-nums mt-0.5">
±{selectedMetric.vibratoExtentCents.toFixed(1)}c
</dd>
<dd className="text-[10px] font-mono text-text-muted tabular-nums">
{selectedMetric.vibratoRateHz > 0
? `${selectedMetric.vibratoRateHz.toFixed(1)} Hz · Bloom ${selectedMetric.vibratoBloomRatio.toFixed(2)}x`
: 'Straight tone'}
</dd>
</div>

<div>
<dt className="text-[11px] text-slate-400">P-Center & Lead-In</dt>
<dd className="font-mono font-semibold text-slate-200 tabular-nums mt-0.5">
Δt {selectedMetric.pCenterDeltaMs >= 0 ? '+' : ''}
{selectedMetric.pCenterDeltaMs} ms
</dd>
<dd className="text-[10px] font-mono text-text-muted tabular-nums">
Pre-C {selectedMetric.preConsonantLeadMs} ms
</dd>
</div>

<div>
<dt className="text-[11px] text-slate-400">Coda CVR</dt>
<dd
className={`font-mono font-semibold tabular-nums mt-0.5 ${
selectedMetric.codaCvrDb === null
? 'text-text-muted'
: selectedMetric.codaDropped
? 'text-rose-400'
: 'text-emerald-400'
}`}
>
{selectedMetric.codaCvrDb !== null
? `${selectedMetric.codaCvrDb.toFixed(1)} dB`
: 'Open vowel'}
</dd>
<dd className="text-[10px] text-text-muted">
{selectedMetric.codaCvrDb === null
? 'No coda obstruent'
: selectedMetric.codaDropped
? `Dropped ${selectedSyl.codaPhoneme ?? ''} (< -27.5 dB)`
: `Intact ${selectedSyl.codaPhoneme ?? ''}`}
</dd>
</div>

<div>
<dt className="text-[11px] text-slate-400">Harmonic Role</dt>
<dd
className={`font-mono font-semibold uppercase tabular-nums mt-0.5 ${
selectedMetric.hasSustainedClash
? 'text-rose-400'
: selectedMetric.dominantConsonance === 'passing'
? 'text-amber-300'
: 'text-emerald-400'
}`}
>
{selectedMetric.hasSustainedClash ? 'CLASH >180ms' : selectedMetric.dominantConsonance}
</dd>
<dd className="text-[10px] text-text-muted">
{selectedMetric.hasDiphthongOffglide ? 'Diphthong glide' : 'Steady nucleus'}
</dd>
</div>

<div>
<dt className="text-[11px] text-slate-400">Spectral Tilt α / H1–H2</dt>
<dd className="font-mono font-semibold text-slate-200 tabular-nums mt-0.5">
{selectedMetric.meanSpectralTiltAlpha.toFixed(1)} dB
</dd>
<dd className="text-[10px] font-mono text-text-muted tabular-nums">
H1–H2: {selectedMetric.meanH1MinusH2Db >= 0 ? '+' : ''}
{selectedMetric.meanH1MinusH2Db.toFixed(1)} dB
</dd>
</div>

<div>
<dt className="text-[11px] text-slate-400">Ring vs Glare</dt>
<dd
className={`font-mono font-semibold tabular-nums mt-0.5 ${
selectedMetric.ringMinusGlareDb >= 0 ? 'text-emerald-400' : 'text-rose-400'
}`}
>
{selectedMetric.ringMinusGlareDb >= 0 ? '+' : ''}
{selectedMetric.ringMinusGlareDb.toFixed(1)} dB
</dd>
<dd className="text-[10px] font-mono text-text-muted tabular-nums">
R {selectedMetric.meanRingDb.toFixed(0)} / G {selectedMetric.meanGlareDb.toFixed(0)} dB
</dd>
</div>
</dl>
</div>
) : (
<p className="text-xs text-text-muted">
Click any notehead on the score to inspect its acoustic metrology.
</p>
)}
</section>
</aside>
);
};
