import React, { useEffect, useRef, useState } from 'react';
import { Menu, X } from 'lucide-react';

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
const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
const menuButtonRef = useRef<HTMLButtonElement | null>(null);

useEffect(() => {
if (!mobileMenuOpen) return;
const handleKeyDown = (event: KeyboardEvent) => {
if (event.key === 'Escape') {
setMobileMenuOpen(false);
menuButtonRef.current?.focus();
}
};
document.addEventListener('keydown', handleKeyDown);
return () => document.removeEventListener('keydown', handleKeyDown);
}, [mobileMenuOpen]);

const handleMobileNavigate = (sectionId: string) => {
setMobileMenuOpen(false);
onNavigateSection(sectionId);
};

const handleMobileImport = () => {
setMobileMenuOpen(false);
menuButtonRef.current?.focus();
onOpenImport();
};

return (
<header className="relative md:sticky md:top-0 z-30 bg-[#0b1120]/95 backdrop-blur-sm border-b border-slate-800">
<div className="flex flex-wrap md:flex-nowrap items-center justify-between gap-x-4 gap-y-2 md:gap-8 px-3 sm:px-6 py-2 md:py-0 md:h-14">
{/* Zone 1: Single-element brand wordmark + mobile menu toggle */}
<div className="flex items-center justify-between w-full md:w-auto gap-3">
<h1 className="text-lg font-bold tracking-tight text-slate-100 whitespace-nowrap shrink-0">
<a
href="#stage-section"
onClick={(e) => {
e.preventDefault();
onNavigateSection('stage-section');
}}
className="hover:text-cyan-200 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 rounded-sm"
>
ScoreScope
</a>
</h1>

<button
ref={menuButtonRef}
type="button"
onClick={() => setMobileMenuOpen((open) => !open)}
aria-expanded={mobileMenuOpen}
aria-controls="mobile-primary-nav"
aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
className="md:hidden inline-flex items-center justify-center p-2 rounded-md text-slate-300 hover:text-slate-100 hover:bg-slate-800 border border-slate-700/80 transition-colors cursor-pointer"
>
{mobileMenuOpen ? (
<X className="w-4 h-4" aria-hidden="true" />
) : (
<Menu className="w-4 h-4" aria-hidden="true" />
)}
</button>
</div>

{/* Zone 2: Concise single-line navigation links (desktop) */}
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
<div className="flex flex-wrap md:flex-nowrap items-center gap-2 md:gap-2.5 w-full md:w-auto md:shrink-0">
{onLoadLiveShootout && (
<button
type="button"
onClick={onLoadLiveShootout}
disabled={isAnalyzing}
aria-label={
isAnalyzing
? 'Analyzing Stems'
: 'Load Live Engine Shootout: Amazing Grace (SemBridge v4 vs SoulX-SVC vs Seed-VC)'
}
className="px-3 md:px-3.5 py-1.5 md:py-2 text-xs font-semibold text-slate-950 bg-emerald-400 hover:bg-emerald-300 disabled:opacity-50 rounded-md transition-colors whitespace-normal sm:whitespace-nowrap shrink-0 cursor-pointer"
>
{isAnalyzing ? 'Analyzing Stems…' : 'Load Live Engine Shootout'}
</button>
)}
<button
type="button"
onClick={onLoadBenchmark}
disabled={isAnalyzing}
aria-label={
isAnalyzing
? 'Analyzing PCM'
: 'Calibration Benchmark: Load Built-In Amazing Grace (Db Major 3/4)'
}
className="px-3 md:px-3.5 py-1.5 md:py-2 text-xs font-semibold text-slate-950 bg-cyan-400 hover:bg-cyan-300 disabled:opacity-50 rounded-md transition-colors whitespace-normal sm:whitespace-nowrap shrink-0 cursor-pointer"
>
{isAnalyzing ? 'Analyzing PCM…' : 'Calibration Benchmark'}
</button>
</div>
</div>

{/* Mobile navigation panel (< md) */}
<nav
id="mobile-primary-nav"
aria-label="Primary sections"
className={
mobileMenuOpen
? 'md:hidden flex flex-col gap-1 px-3 py-2.5 border-t border-slate-800 bg-[#0b1120] text-sm font-medium text-slate-300'
: 'hidden'
}
>
<a
href="../listen/"
onClick={() => setMobileMenuOpen(false)}
className="px-2 py-2 rounded text-cyan-300 hover:text-cyan-200 hover:bg-slate-800/70 transition-colors"
>
← Listening Room
</a>
<button
type="button"
onClick={() => handleMobileNavigate('stage-section')}
className="px-2 py-2 rounded text-left hover:text-slate-100 hover:bg-slate-800/70 transition-colors cursor-pointer"
>
Score Stage
</button>
<button
type="button"
onClick={() => handleMobileNavigate('portraits-section')}
className="px-2 py-2 rounded text-left hover:text-slate-100 hover:bg-slate-800/70 transition-colors cursor-pointer"
>
Phase Portraits
</button>
<button
type="button"
onClick={() => handleMobileNavigate('metrology-table-section')}
className="px-2 py-2 rounded text-left hover:text-slate-100 hover:bg-slate-800/70 transition-colors cursor-pointer"
>
Metrology Table
</button>
<button
type="button"
onClick={handleMobileImport}
className="px-2 py-2 rounded text-left hover:text-slate-100 hover:bg-slate-800/70 transition-colors cursor-pointer"
>
Import Files
</button>
</nav>
</header>
);
};
