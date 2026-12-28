import { BijectionMap, MetrologyReceipt, ScoreData, StemTrack } from './types';

export function buildMetrologyReceipt(
score: ScoreData,
bijection: BijectionMap,
stems: StemTrack[]
): MetrologyReceipt {
return {
instrument: 'ScoreScope Multi-Lens Sheet-Music & Vocal Physics Instrument',
exportedAtIso: new Date().toISOString(),
score: {
title: score.title,
key: score.key,
bpm: score.bpm,
time_signature: score.time_signature,
syllableCount: score.syllables.length,
chordCount: score.chords.length,
durationSec: Math.round(score.totalDurationSec * 1000) / 1000,
},
bijectionAnchors: bijection.anchors.map((a) => ({
phi: Math.round(a.phi * 1000) / 1000,
t: Math.round(a.t * 10000) / 10000,
x: Math.round(a.x * 100) / 100,
label: a.label,
})),
stems: stems.map((s) => ({
id: s.id,
name: s.name,
sampleRate: s.sampleRate,
summary: s.analysis.summary,
breaths: s.analysis.breaths,
clashes: s.analysis.clashes,
syllableMetrics: s.analysis.syllableMetrics,
})),
};
}

function triggerDownload(blob: Blob, filename: string): void {
const url = URL.createObjectURL(blob);
const a = document.createElement('a');
a.href = url;
a.download = filename;
document.body.appendChild(a);
a.click();
document.body.removeChild(a);
setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function exportMetrologyReceiptJson(
score: ScoreData,
bijection: BijectionMap,
stems: StemTrack[]
): MetrologyReceipt {
const receipt = buildMetrologyReceipt(score, bijection, stems);
const safeName = score.title.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');
const blob = new Blob([JSON.stringify(receipt, null, 2)], { type: 'application/json' });
triggerDownload(blob, `${safeName || 'scorescope'}_metrology_receipt.json`);
return receipt;
}

const SVG_AXIS_FALLBACK_HEX = '#94a3b8';

export function resolveSvgTokenVariables(
  svgMarkup: string,
  axisColor: string = SVG_AXIS_FALLBACK_HEX
): string {
  const resolved = axisColor.trim() || SVG_AXIS_FALLBACK_HEX;
  return svgMarkup.replace(/var\(\s*--color-svg-axis(?:\s*,\s*[^)]+)?\)/g, resolved);
}

export function exportHighResSvg(svgEl: SVGSVGElement | null, title: string): boolean {
if (!svgEl) return false;
const clone = svgEl.cloneNode(true) as SVGSVGElement;
// Strip interactive keyboard focus rings so standalone SVGs never render hidden focus halos
clone.querySelectorAll('.notehead-focus-ring').forEach((el) => el.remove());
clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
clone.setAttribute('xmlns:xlink', 'http://www.w3.org/1999/xlink');

const computedAxis =
typeof window !== 'undefined' && typeof window.getComputedStyle === 'function'
? window.getComputedStyle(svgEl).getPropertyValue('--color-svg-axis').trim()
: '';
const resolvedAxis = computedAxis || SVG_AXIS_FALLBACK_HEX;

// Inject self-contained font styling & semantic token fallback for crisp standalone viewing
const styleEl = document.createElementNS('http://www.w3.org/2000/svg', 'style');
styleEl.textContent = `
:root { --color-svg-axis: ${resolvedAxis}; }
text { font-family: "IBM Plex Sans", -apple-system, BlinkMacSystemFont, sans-serif; }
.mono { font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace; }
`;
clone.insertBefore(styleEl, clone.firstChild);

const serializer = new XMLSerializer();
const rawSvgString = `<?xml version="1.0" encoding="UTF-8"?>\n${serializer.serializeToString(clone)}`;
const svgString = resolveSvgTokenVariables(rawSvgString, resolvedAxis);
const safeName = title.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');
const blob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
triggerDownload(blob, `${safeName || 'scorescope'}_stage.svg`);
return true;
}
