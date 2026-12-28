import React from 'react';

interface TopBarProps {
onLoadBenchmark: () => void;
onLoadLiveShootout?: () => void;
onOpenImport: () => void;
onNavigateSection: (sectionId: string) => void;
isAnalyzing: boolean;
}

export const TopBar: React.FC<TopBarProps> = ({
onLoadBenchmark,
onLoadLiveShootout,
onOpenImport,
onNavigateSection,
isAnalyzing,
}) => {
return (
<header className="sticky top-0 z-30 flex items-center justify-between gap-8 px-6 h-14 bg-[#0b1120]/95 backdrop-blur-sm border-b border-slate-800">
{/* Zone 1: Single-element brand wordmark */}
<a
href="#stage-section"
onClick={(e) => {
e.preventDefault();
onNavigateSection('stage-section');
}}
className="text-lg font-bold tracking-tight text-slate-100 whitespace-nowrap shrink-0"
>
ScoreScope
</a>

{/* Zone 2: Concise single-line navigation links */}
<nav aria-label="Primary sections" className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-400">
<a
href="../listen/"
className="text-cyan-300 hover:text-cyan-200 transition-colors whitespace-nowrap shrink-0"
>
← Listening Room
</a>
<button
type="button"
onClick={() => onNavigateSection('stage-section')}
className="hover:text-slate-100 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
Score Stage
</button>
<button
type="button"
onClick={() => onNavigateSection('portraits-section')}
className="hover:text-slate-100 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
Phase Portraits
</button>
<button
type="button"
onClick={() => onNavigateSection('metrology-table-section')}
className="hover:text-slate-100 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
Metrology Table
</button>
<button
type="button"
onClick={onOpenImport}
className="hover:text-slate-100 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
Import Files
</button>
</nav>

{/* Zone 3: Quick-load actions (Live Multi-Engine Shootout + Built-In Calibration Benchmark) */}
<div className="flex items-center gap-2.5 shrink-0">
{onLoadLiveShootout && (
<button
type="button"
onClick={onLoadLiveShootout}
disabled={isAnalyzing}
aria-label="Load Live Multi-Engine Amazing Grace Shootout (SemBridge v4 vs SoulX-SVC vs Seed-VC)"
className="px-3.5 py-2 text-xs font-semibold text-slate-950 bg-emerald-400 hover:bg-emerald-300 disabled:opacity-50 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
{isAnalyzing ? 'Analyzing Stems…' : 'Load Live Engine Shootout'}
</button>
)}
<button
type="button"
onClick={onLoadBenchmark}
disabled={isAnalyzing}
aria-label="Load Built-In Calibration Benchmark (Amazing Grace — Db Major 3/4)"
className="px-3.5 py-2 text-xs font-semibold text-slate-950 bg-cyan-400 hover:bg-cyan-300 disabled:opacity-50 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
>
{isAnalyzing ? 'Analyzing PCM…' : 'Calibration Benchmark'}
</button>
</div>
</header>
);
};
