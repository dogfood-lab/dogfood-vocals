import React, { useRef, useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { Upload, X, FileText, Music, AlertCircle } from 'lucide-react';

interface ImportModalProps {
isOpen: boolean;
stemCount: number;
errorMsg: string | null;
isProcessing: boolean;
onClose: () => void;
onImportScoreFile: (file: File) => Promise<void>;
onImportAudioStem: (file: File, role: 'vocal' | 'backing') => Promise<void>;
}

export const ImportModal: React.FC<ImportModalProps> = ({
isOpen,
stemCount,
errorMsg,
isProcessing,
onClose,
onImportScoreFile,
onImportAudioStem,
}) => {
const [isDragging, setIsDragging] = useState(false);
const [localError, setLocalError] = useState<string | null>(null);
const scoreInputRef = useRef<HTMLInputElement>(null);
const vocalInputRef = useRef<HTMLInputElement>(null);
const backingInputRef = useRef<HTMLInputElement>(null);
const prevOpenRef = useRef(false);
const openerRef = useRef<HTMLElement | null>(null);

if (isOpen && !prevOpenRef.current) {
openerRef.current =
document.activeElement instanceof HTMLElement ? document.activeElement : null;
}
prevOpenRef.current = isOpen;

const handleFiles = async (files: FileList | null) => {
if (!files || files.length === 0) return;
setLocalError(null);
for (const file of Array.from(files)) {
const lower = file.name.toLowerCase();
if (lower.endsWith('.json') || lower.endsWith('.musicxml') || lower.endsWith('.xml')) {
await onImportScoreFile(file);
} else if (lower.endsWith('.wav') || lower.endsWith('.mp3') || lower.endsWith('.ogg') || lower.endsWith('.flac')) {
await onImportAudioStem(file, 'vocal');
} else {
setLocalError(
`Unsupported file "${file.name}". Please upload score.json, .musicxml/.xml, or .wav/.mp3 audio.`
);
}
}
};

const displayError = localError || errorMsg;

return (
<Dialog.Root
open={isOpen}
onOpenChange={(open) => {
if (!open) {
setLocalError(null);
onClose();
}
}}
>
<Dialog.Portal>
<Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-xs" />
<Dialog.Content
onCloseAutoFocus={(event) => {
if (openerRef.current && openerRef.current.isConnected) {
event.preventDefault();
openerRef.current.focus();
openerRef.current = null;
}
}}
className="fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-xl max-h-[calc(100vh-2rem)] overflow-y-auto -translate-x-1/2 -translate-y-1/2 bg-[#0f172a] border border-slate-700 rounded-md focus:outline-none"
>
<div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-800">
<Dialog.Title className="text-sm font-semibold text-slate-100">
Import Symbolic Score & Audio Stems
</Dialog.Title>
<Dialog.Close asChild>
<button
type="button"
aria-label="Close import dialog"
className="p-1 text-slate-400 hover:text-slate-100 rounded transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400"
>
<X className="w-4 h-4" />
</button>
</Dialog.Close>
</div>

<div className="p-5 space-y-4">
{/* Drag-and-Drop Zone */}
<div
onDragOver={(e) => {
e.preventDefault();
setIsDragging(true);
}}
onDragLeave={() => setIsDragging(false)}
onDrop={(e) => {
e.preventDefault();
setIsDragging(false);
void handleFiles(e.dataTransfer.files);
}}
className={`p-6 border border-dashed rounded text-center transition-colors ${
isDragging
? 'border-cyan-400 bg-cyan-500/10'
: 'border-slate-700 bg-[#0b1120] hover:border-slate-600'
}`}
>
<Upload className="w-6 h-6 text-cyan-400 mx-auto mb-2" />
<p className="text-sm font-medium text-slate-200">
Drag and drop score.json, MusicXML, or vocal .wav/.mp3 stems here
</p>
<Dialog.Description className="text-xs text-slate-400 mt-1">
All decoding, 2048-pt Hann FFT spectral integration, and 5 ms MPM pitch tracking execute locally in your browser.
</Dialog.Description>
</div>

{displayError && (
<div
role="alert"
className="flex items-start gap-2 p-3 bg-rose-950/60 border border-rose-700/70 rounded text-xs text-rose-200"
>
<AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
<span>{displayError}</span>
</div>
)}

{/* Explicit File Picker Controls */}
<div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
<button
type="button"
disabled={isProcessing}
onClick={() => scoreInputRef.current?.click()}
className="flex flex-col items-center gap-1.5 p-3 bg-[#0b1120] hover:bg-slate-800/70 border border-slate-800 rounded text-center transition-colors cursor-pointer disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400"
>
<FileText className="w-4 h-4 text-cyan-400" />
<span className="text-xs font-semibold text-slate-200">Load Score</span>
<span className="text-[11px] text-slate-400 font-mono">.json / .musicxml</span>
</button>

<button
type="button"
disabled={isProcessing || stemCount >= 4}
onClick={() => vocalInputRef.current?.click()}
className="flex flex-col items-center gap-1.5 p-3 bg-[#0b1120] hover:bg-slate-800/70 border border-slate-800 rounded text-center transition-colors cursor-pointer disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400"
>
<Music className="w-4 h-4 text-emerald-400" />
<span className="text-xs font-semibold text-slate-200">
Add Vocal Stem ({stemCount}/4)
</span>
<span className="text-[11px] text-slate-400 font-mono">.wav / .mp3</span>
</button>

<button
type="button"
disabled={isProcessing}
onClick={() => backingInputRef.current?.click()}
className="flex flex-col items-center gap-1.5 p-3 bg-[#0b1120] hover:bg-slate-800/70 border border-slate-800 rounded text-center transition-colors cursor-pointer disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400"
>
<Music className="w-4 h-4 text-amber-400" />
<span className="text-xs font-semibold text-slate-200">Backing Mix</span>
<span className="text-[11px] text-slate-400 font-mono">Optional .wav / .mp3</span>
</button>
</div>

<input
ref={scoreInputRef}
type="file"
accept=".json,.musicxml,.xml"
className="hidden"
onChange={(e) => {
const f = e.target.files?.[0];
if (f) void onImportScoreFile(f);
e.target.value = '';
}}
/>
<input
ref={vocalInputRef}
type="file"
accept=".wav,.mp3,.ogg,.flac,audio/*"
multiple
className="hidden"
onChange={(e) => {
if (e.target.files) {
for (const f of Array.from(e.target.files)) {
void onImportAudioStem(f, 'vocal');
}
}
e.target.value = '';
}}
/>
<input
ref={backingInputRef}
type="file"
accept=".wav,.mp3,.ogg,.flac,audio/*"
className="hidden"
onChange={(e) => {
const f = e.target.files?.[0];
if (f) void onImportAudioStem(f, 'backing');
e.target.value = '';
}}
/>

<div className="pt-2 border-t border-slate-800 text-[11px] text-slate-400 font-mono leading-relaxed">
Schema: <span className="text-slate-300">{'{title, key, bpm, time_signature, chords:[...], phrases:[{pid, lyrics, syllables:[...]}]}'}</span> or standard Partwise MusicXML.
</div>
</div>
</Dialog.Content>
</Dialog.Portal>
</Dialog.Root>
);
};
