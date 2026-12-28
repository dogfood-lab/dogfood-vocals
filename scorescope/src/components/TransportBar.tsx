import React, { useSyncExternalStore } from 'react';
import { Play, Pause, Square, Download, FileJson, Upload } from 'lucide-react';
import { BijectionMap, ClefType, ScoreData, ZoomPreset } from '../engine/types';
import { PlaybackTimeStore } from '../playbackTimeStore';

interface TransportBarProps {
score: ScoreData;
bijection: BijectionMap;
isPlaying: boolean;
playbackTimeStore: PlaybackTimeStore;
playbackRate: number;
zoom: ZoomPreset;
clef: ClefType;
onTogglePlay: () => void;
onStop: () => void;
onChangeRate: (rate: number) => void;
onChangeZoom: (zoom: ZoomPreset) => void;
onChangeClef: (clef: ClefType) => void;
onExportSvg: () => void;
onExportJson: () => void;
onOpenImport: () => void;
}

function formatTime(sec: number): string {
const clamped = Math.max(0, sec);
const mins = Math.floor(clamped / 60);
const rem = clamped - mins * 60;
return `${String(mins).padStart(2, '0')}:${rem.toFixed(2).padStart(5, '0')}`;
}

interface TransportTimecodeProps {
playbackTimeStore: PlaybackTimeStore;
bijection: BijectionMap;
beatsPerBar: number;
totalDurationSec: number;
}

export const TransportTimecode: React.FC<TransportTimecodeProps> = ({
playbackTimeStore,
bijection,
beatsPerBar,
totalDurationSec,
}) => {
const currentTimeSec = useSyncExternalStore(
playbackTimeStore.subscribe,
playbackTimeStore.getTime,
playbackTimeStore.getTime
);
const phi = bijection.timeToPhi(currentTimeSec);
const bar = Math.max(1, Math.floor(phi / beatsPerBar) + 1);
const beat = Math.max(1, phi - (bar - 1) * beatsPerBar + 1);
const currentBarBeat = `Bar ${bar}.${beat.toFixed(1)}`;

return (
<div className="flex items-center gap-2 px-2.5 h-8 bg-[#0b1120] border border-slate-800 rounded font-mono text-xs tabular-nums whitespace-nowrap">
<span className="text-cyan-300 font-semibold">{formatTime(currentTimeSec)}</span>
<span className="text-text-muted" aria-hidden="true">/</span>
<span className="text-slate-400">{formatTime(totalDurationSec)}</span>
<span className="text-text-muted" aria-hidden="true">·</span>
<span className="text-slate-200">{currentBarBeat}</span>
</div>
);
};

export const TransportBar: React.FC<TransportBarProps> = ({
score,
bijection,
isPlaying,
playbackTimeStore,
playbackRate,
zoom,
clef,
onTogglePlay,
onStop,
onChangeRate,
onChangeZoom,
onChangeClef,
onExportSvg,
onExportJson,
onOpenImport,
}) => {
return (
<div
role="region"
aria-label="Playback transport and export controls"
className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 bg-[#0f172a] border-b border-slate-800"
>
{/* Left: Transport & Monospace Timecode */}
<div className="flex flex-wrap items-center gap-2 min-w-0">
<div className="flex items-center gap-1">
<button
type="button"
onClick={onTogglePlay}
aria-label={isPlaying ? 'Pause playback' : 'Play synchronized stems'}
className="inline-flex items-center justify-center w-8 h-8 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/40 hover:bg-cyan-500/25 transition-colors cursor-pointer"
>
{isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
</button>
<button
type="button"
onClick={onStop}
aria-label="Stop and rewind to start"
className="inline-flex items-center justify-center w-8 h-8 rounded bg-slate-800/80 text-slate-300 border border-ui-border hover:text-slate-100 hover:bg-slate-800 transition-colors cursor-pointer"
>
<Square className="w-3 h-3" />
</button>
</div>

<TransportTimecode
playbackTimeStore={playbackTimeStore}
bijection={bijection}
beatsPerBar={score.beatsPerBar}
totalDurationSec={score.totalDurationSec}
/>

{/* Speed Selector */}
<div role="group" aria-label="Playback speed" className="flex items-center p-0.5 bg-[#0b1120] border border-ui-border rounded">
{[1, 0.75, 0.5].map((rate) => (
<button
key={rate}
type="button"
onClick={() => onChangeRate(rate)}
aria-pressed={playbackRate === rate}
className={`px-2 py-1 text-xs font-mono tabular-nums rounded-sm transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
playbackRate === rate
? 'bg-slate-700 text-cyan-300 font-semibold'
: 'text-slate-400 hover:text-slate-200'
}`}
>
{rate}x
</button>
))}
</div>
</div>

{/* Center: Active Score Metadata (Unboxed clean text with typographic separators) */}
<div className="hidden 2xl:flex items-center gap-2 text-xs text-slate-400 truncate max-w-xs">
<span className="font-semibold text-slate-200 truncate">{score.title}</span>
<span aria-hidden="true">·</span>
<span className="font-mono text-slate-300 whitespace-nowrap">{score.key}</span>
<span aria-hidden="true">·</span>
<span className="font-mono text-slate-300 whitespace-nowrap">{score.time_signature}</span>
<span aria-hidden="true">·</span>
<span className="font-mono text-slate-300 whitespace-nowrap">{score.bpm} BPM</span>
</div>

{/* Right: Zoom, Clef, Import & High-Res Exports */}
<div className="flex flex-wrap items-center gap-1.5">
<div role="group" aria-label="Horizontal score zoom" className="flex items-center p-0.5 bg-[#0b1120] border border-ui-border rounded">
{(
[
{ id: '4bars', label: '4 Bars' },
{ id: '8bars', label: '8 Bars' },
{ id: 'full', label: 'Full Stanza' },
] as const
).map((z) => (
<button
key={z.id}
type="button"
onClick={() => onChangeZoom(z.id)}
aria-pressed={zoom === z.id}
className={`px-2 py-1 text-xs font-medium rounded-sm transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
zoom === z.id
? 'bg-slate-700 text-slate-100'
: 'text-slate-400 hover:text-slate-200'
}`}
>
{z.label}
</button>
))}
</div>

<label className="sr-only" htmlFor="clef-select">
Staff Clef
</label>
<select
id="clef-select"
value={clef}
onChange={(e) => onChangeClef(e.target.value as ClefType)}
aria-label="Staff Clef"
className="h-8 px-2 text-xs font-medium bg-[#0b1120] text-slate-200 border border-ui-border rounded focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-cyan-400 focus:border-cyan-500 cursor-pointer"
>
<option value="treble">Treble Clef</option>
<option value="treble8vb">Treble 8vb</option>
<option value="bass">Bass Clef</option>
</select>

<button
type="button"
onClick={onOpenImport}
className="inline-flex items-center gap-1.5 px-2.5 h-8 text-xs font-medium text-slate-200 bg-slate-800/80 hover:bg-slate-700 border border-ui-border rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
<Upload className="w-3.5 h-3.5 text-cyan-400" />
Import
</button>

<button
type="button"
onClick={onExportSvg}
className="inline-flex items-center gap-1.5 px-2.5 h-8 text-xs font-medium text-slate-200 bg-slate-800/80 hover:bg-slate-700 border border-ui-border rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
<Download className="w-3.5 h-3.5 text-slate-300" />
Export SVG
</button>

<button
type="button"
onClick={onExportJson}
className="inline-flex items-center gap-1.5 px-2.5 h-8 text-xs font-medium text-slate-200 bg-slate-800/80 hover:bg-slate-700 border border-ui-border rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
<FileJson className="w-3.5 h-3.5 text-slate-300" />
JSON Receipt
</button>
</div>
</div>
);
};
