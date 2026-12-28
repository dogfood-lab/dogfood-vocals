import { ChordEvent, Phrase, ScoreData, SyllableNote } from './types';

function parseTimeSig(ts: string): { beatsPerBar: number; beatUnit: number } {
const parts = (ts || '4/4').split('/');
const beatsPerBar = Math.max(1, parseInt(parts[0], 10) || 4);
const beatUnit = Math.max(1, parseInt(parts[1], 10) || 4);
return { beatsPerBar, beatUnit };
}

function detectCodaConsonant(sylText: string, word: string): { has: boolean; phoneme?: string } {
const cleaned = sylText.replace(/[^a-zA-Z]/g, '').toLowerCase();
if (!cleaned) return { has: false };
// Detect trailing coda obstruents/fricatives (/s, z, t, d, v, k, ch/)
const m = cleaned.match(/(ch|sh|ng|st|nd|ed|ce|se|ze|[sztdvkfp])$/);
if (!m) return { has: false };
// Ignore trailing silent-e except -ce/-se/-ze/-ed
const token = m[1];
const phonemeMap: Record<string, string> = {
ce: '/s/',
se: '/z/',
ze: '/z/',
ed: '/d/',
ch: '/tʃ/',
sh: '/ʃ/',
st: '/st/',
nd: '/nd/',
s: '/s/',
z: '/z/',
t: '/t/',
d: '/d/',
v: '/v/',
k: '/k/',
f: '/f/',
p: '/p/',
ng: '/ŋ/',
};
// Only flag coda on final syllable of word or explicit consonant ending
const isWordEnd = word.toLowerCase().replace(/[^a-z]/g, '').endsWith(cleaned);
if (!isWordEnd && token === 'ng') return { has: false };
return { has: true, phoneme: phonemeMap[token] ?? `/${token}/` };
}

function detectPreConsonant(sylText: string): boolean {
const cleaned = sylText.replace(/[^a-zA-Z]/g, '').toLowerCase();
return /^[bcdfghjklmnpqrstvwxyz]/.test(cleaned);
}

function detectDiphthong(sylText: string): boolean {
const cleaned = sylText.replace(/[^a-zA-Z]/g, '').toLowerCase();
return /(ai|ay|ei|ey|oi|oy|ou|ow|au|aw|igh|ace|ound|ave|ike)/.test(cleaned);
}

/**
* Parses a dogfood-vocals compatible score.json string into normalized ScoreData.
*/
export function parseScoreJson(rawText: string): ScoreData {
let obj: Record<string, unknown>;
try {
obj = JSON.parse(rawText);
} catch (err) {
throw new Error(`Invalid JSON syntax: ${(err as Error).message}`);
}

if (!obj || typeof obj !== 'object') {
throw new Error('score.json must be a JSON object.');
}

const title = typeof obj.title === 'string' && obj.title.trim() ? obj.title.trim() : 'Untitled Score';
const key = typeof obj.key === 'string' && obj.key.trim() ? obj.key.trim() : 'C';
const bpm = typeof obj.bpm === 'number' && obj.bpm > 10 ? obj.bpm : 80;
const timeSignature =
  typeof obj.time_signature === 'string' && obj.time_signature.trim()
    ? obj.time_signature
    : typeof obj.meter === 'string' && obj.meter.trim()
      ? obj.meter
      : '4/4';
const { beatsPerBar, beatUnit } = parseTimeSig(timeSignature);
const secPerBeat = 60 / bpm;

const rawChords = Array.isArray(obj.chords) ? obj.chords : [];
const chords: ChordEvent[] = rawChords
.map((c: Record<string, unknown>) => ({
start_sec: Number(c.start_sec ?? 0),
end_sec: Number(c.end_sec ?? 0),
symbol: String(c.symbol ?? c.name ?? 'N.C.'),
name: typeof c.name === 'string' ? c.name : undefined,
bass_midi: Number(c.bass_midi ?? 48),
voicing_midis: Array.isArray(c.voicing_midis) ? c.voicing_midis.map(Number) : [],
}))
.filter((c) => c.end_sec > c.start_sec);

const rawPhrases = Array.isArray(obj.phrases) ? obj.phrases : [];
if (rawPhrases.length === 0) {
throw new Error('score.json must contain a non-empty "phrases" array with syllables.');
}

const phrases: Phrase[] = [];
const allSyllables: SyllableNote[] = [];
let globalIdx = 0;
let maxRawPhiEnd = 0;
let maxRawEndSec = 0;

const isRestMarker = (
  raw: Record<string, unknown>,
  pitch: number,
  word: string,
  sylText: string
): boolean =>
  !Number.isFinite(pitch) ||
  pitch <= 0 ||
  raw.note_type === 1 ||
  word.trim().toLowerCase() === '<sp>' ||
  sylText.trim().toLowerCase() === '<sp>';

for (let pIdx = 0; pIdx < rawPhrases.length; pIdx++) {
const rp = rawPhrases[pIdx] as Record<string, unknown>;
const pid = (rp.pid as string | number) ?? pIdx + 1;
const lyrics = typeof rp.lyrics === 'string' ? rp.lyrics : '';
const rawSyls = Array.isArray(rp.syllables) ? rp.syllables : [];
const parsedSyls: SyllableNote[] = [];

for (const rs of rawSyls) {
const s = rs as Record<string, unknown>;
const hasBarBeat = typeof s.bar === 'number' && Number.isFinite(s.bar);
const rawStartSec = typeof s.start_sec === 'number' && Number.isFinite(s.start_sec) ? Math.max(0, s.start_sec) : null;
const rawDurSec = typeof s.duration_sec === 'number' && Number.isFinite(s.duration_sec) && s.duration_sec > 0 ? s.duration_sec : null;

let bar: number;
let beat: number;
let durationBeats: number;
let phiStart: number;
if (hasBarBeat) {
  bar = Number(s.bar);
  beat = Number(s.beat ?? 1);
  durationBeats = Math.max(
    0.125,
    typeof s.duration_beats === 'number' && Number.isFinite(s.duration_beats)
      ? s.duration_beats
      : rawDurSec !== null
        ? rawDurSec / secPerBeat
        : 1
  );
  phiStart = (bar - 1) * beatsPerBar + (beat - 1);
} else if (rawStartSec !== null) {
  phiStart = Math.round((rawStartSec / secPerBeat) * 1e6) / 1e6;
  bar = Math.floor((phiStart + 1e-6) / beatsPerBar) + 1;
  beat = Math.max(1, Math.round(((phiStart - (bar - 1) * beatsPerBar) + 1) * 100) / 100);
  durationBeats = Math.max(
    0.125,
    typeof s.duration_beats === 'number' && Number.isFinite(s.duration_beats)
      ? s.duration_beats
      : rawDurSec !== null
        ? rawDurSec / secPerBeat
        : 1
  );
} else {
  bar = 1;
  beat = 1;
  durationBeats = Math.max(0.125, Number(s.duration_beats ?? 1));
  phiStart = 0;
}
const phiEnd = phiStart + durationBeats;
const startSec = rawStartSec !== null ? rawStartSec : Math.max(0, phiStart * secPerBeat);
const durationSec = rawDurSec !== null ? rawDurSec : durationBeats * secPerBeat;
maxRawPhiEnd = Math.max(maxRawPhiEnd, phiEnd);
maxRawEndSec = Math.max(maxRawEndSec, startSec + durationSec);

const pitch = Number(s.pitch ?? 60);
const word = String(s.word ?? s.syl_text ?? '');
const sylText = String(s.syl_text ?? s.word ?? '');
if (isRestMarker(s, pitch, word, sylText)) {
  continue;
}
const coda = detectCodaConsonant(sylText, word);

const rawStress = s.stress;
const stressNum =
typeof rawStress === 'number' && Number.isFinite(rawStress)
? rawStress
: rawStress === 'primary'
? 1
: rawStress === 'secondary'
? 0.5
: 0;

const syl: SyllableNote = {
id: `syl_${globalIdx}`,
pid,
index: globalIdx,
word,
syl_text: sylText,
bar,
beat,
duration_beats: durationBeats,
start_sec: startSec,
duration_sec: durationSec,
pitch,
stress: stressNum,
phi_start: phiStart,
phi_end: phiEnd,
tieStart: Boolean(s.tieStart),
tieEnd: Boolean(s.tieEnd),
hasCodaConsonant:
typeof s.hasCodaConsonant === 'boolean' ? s.hasCodaConsonant : coda.has,
codaPhoneme: typeof s.codaPhoneme === 'string' ? s.codaPhoneme : coda.phoneme,
hasPreConsonant:
typeof s.hasPreConsonant === 'boolean'
? s.hasPreConsonant
: detectPreConsonant(sylText),
isDiphthong:
typeof s.isDiphthong === 'boolean' ? s.isDiphthong : detectDiphthong(sylText),
};
parsedSyls.push(syl);
allSyllables.push(syl);
globalIdx++;
}

phrases.push({ pid, lyrics, syllables: parsedSyls });
}

if (allSyllables.length === 0) {
throw new Error('score.json contains no syllables to render.');
}

allSyllables.sort((a, b) => a.phi_start - b.phi_start || a.start_sec - b.start_sec);

const startBar = Math.min(...allSyllables.map((s) => s.bar));
const endBar = Math.max(...allSyllables.map((s) => s.bar));
const totalBeats = Math.max(maxRawPhiEnd, ...allSyllables.map((s) => s.phi_end));
const maxSylSec = Math.max(maxRawEndSec, ...allSyllables.map((s) => s.start_sec + s.duration_sec));
const maxChordSec = chords.length > 0 ? Math.max(...chords.map((c) => c.end_sec)) : 0;

return {
title,
key,
bpm,
time_signature: timeSignature,
beatsPerBar,
beatUnit,
chords,
phrases,
syllables: allSyllables,
totalBeats,
totalDurationSec: Math.max(maxSylSec, maxChordSec),
startBar,
endBar,
};
}

const FIFTHS_TO_MAJOR_KEY: Record<number, string> = {
[-7]: 'Cb', [-6]: 'Gb', [-5]: 'Db', [-4]: 'Ab', [-3]: 'Eb', [-2]: 'Bb', [-1]: 'F',
0: 'C', 1: 'G', 2: 'D', 3: 'A', 4: 'E', 5: 'B', 6: 'F#', 7: 'C#',
};

const STEP_TO_SEMITONE: Record<string, number> = {
C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11,
};

function buildVoicingFromRootAndKind(rootPc: number, kind: string): { bass: number; voicing: number[] } {
const bass = 48 + rootPc;
const k = kind.toLowerCase();
let intervals = [0, 4, 7];
if (k.includes('minor-seventh') || k === 'm7') intervals = [0, 3, 7, 10];
else if (k.includes('major-seventh') || k === 'maj7') intervals = [0, 4, 7, 11];
else if (k.includes('dominant') || k === '7') intervals = [0, 4, 7, 10];
else if (k.includes('minor') || k === 'm') intervals = [0, 3, 7];
else if (k.includes('diminished')) intervals = [0, 3, 6];
else if (k.includes('augmented')) intervals = [0, 4, 8];

return {
bass,
voicing: intervals.map((iv) => 60 + ((rootPc + iv) % 12)),
};
}

function getTagText(block: string, tag: string): string | null {
const re = new RegExp(`<${tag}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${tag}>`, 'i');
const m = block.match(re);
return m ? m[1].trim() : null;
}

/**
* Pure TypeScript MusicXML (.musicxml / .xml) parser that works identically in Browser and Node.
* Extracts title, key signature, time signature, tempo, harmony chords, measures, notes, ties, and lyrics.
*/
export function parseMusicXml(xmlText: string): ScoreData {
if (!xmlText || !xmlText.includes('<measure')) {
throw new Error('File does not appear to be a valid MusicXML score (missing <measure> elements).');
}

const title =
getTagText(xmlText, 'work-title') ||
getTagText(xmlText, 'movement-title') ||
'Imported MusicXML Score';

// Extract tempo from <sound tempo="..."> or <per-minute>
let bpm = 80;
const soundTempoMatch = xmlText.match(/<sound[^>]*tempo="([0-9.]+)"/i);
if (soundTempoMatch) {
bpm = parseFloat(soundTempoMatch[1]) || 80;
} else {
const perMin = getTagText(xmlText, 'per-minute');
if (perMin) bpm = parseFloat(perMin) || 80;
}

// Extract first key signature
const fifthsStr = getTagText(xmlText, 'fifths');
const fifths = fifthsStr !== null ? parseInt(fifthsStr, 10) : 0;
const key = FIFTHS_TO_MAJOR_KEY[fifths] ?? 'C';

// Extract first time signature
const beatsStr = getTagText(xmlText, 'beats');
const beatTypeStr = getTagText(xmlText, 'beat-type');
const beatsPerBar = Math.max(1, parseInt(beatsStr ?? '4', 10) || 4);
const beatUnit = Math.max(1, parseInt(beatTypeStr ?? '4', 10) || 4);
const timeSignature = `${beatsPerBar}/${beatUnit}`;

let divisions = 1;
const secPerBeat = 60 / bpm;

// Extract all <measure ...>...</measure> blocks from the first <part>
const firstPartMatch = xmlText.match(/<part\b[^>]*>([\s\S]*?)<\/part>/i);
const partBody = firstPartMatch ? firstPartMatch[1] : xmlText;
const measureRegex = /<measure\b([^>]*)>([\s\S]*?)<\/measure>/gi;

const syllables: SyllableNote[] = [];
const rawChords: Array<{ phi: number; symbol: string; bass_midi: number; voicing_midis: number[] }> = [];

let measureMatch: RegExpExecArray | null;
let measureIdx = 0;

while ((measureMatch = measureRegex.exec(partBody)) !== null) {
measureIdx++;
const attrs = measureMatch[1];
const body = measureMatch[2];
const numMatch = attrs.match(/number="(\d+)"/i);
const barNumber = numMatch ? Math.max(1, parseInt(numMatch[1], 10)) : measureIdx;

const divStr = getTagText(body, 'divisions');
if (divStr) divisions = Math.max(1, parseInt(divStr, 10) || divisions);

// Walk <harmony> and <note> in document order
const tokenRegex = /<(harmony|note)\b[^>]*>([\s\S]*?)<\/\1>/gi;
let tok: RegExpExecArray | null;
let beatCursor = 0; // 0-based beats inside this bar

while ((tok = tokenRegex.exec(body)) !== null) {
const kind = tok[1].toLowerCase();
const inner = tok[2];
const phi = (barNumber - 1) * beatsPerBar + beatCursor;

if (kind === 'harmony') {
const rootStep = getTagText(inner, 'root-step') ?? 'C';
const rootAlter = parseInt(getTagText(inner, 'root-alter') ?? '0', 10) || 0;
const chordKind = getTagText(inner, 'kind') ?? 'major';
const alterStr = rootAlter === -1 ? 'b' : rootAlter === 1 ? '#' : '';
const suffix =
chordKind.includes('minor-seventh') ? 'm7'
: chordKind.includes('major-seventh') ? 'maj7'
: chordKind.includes('dominant') ? '7'
: chordKind.includes('minor') ? 'm'
: chordKind.includes('diminished') ? 'dim'
: '';
const symbol = `${rootStep}${alterStr}${suffix}`;
const rootPc = (((STEP_TO_SEMITONE[rootStep] ?? 0) + rootAlter) % 12 + 12) % 12;
const { bass, voicing } = buildVoicingFromRootAndKind(rootPc, chordKind);
rawChords.push({ phi, symbol, bass_midi: bass, voicing_midis: voicing });
} else if (kind === 'note') {
const isChordTone = /<chord\s*\/>/i.test(inner);
const isRest = /<rest\b/i.test(inner);
const durRaw = parseFloat(getTagText(inner, 'duration') ?? String(divisions)) || divisions;
const durBeats = (durRaw / divisions) * (beatUnit / 4);

if (!isRest && !isChordTone) {
const step = getTagText(inner, 'step') ?? 'C';
const alter = parseInt(getTagText(inner, 'alter') ?? '0', 10) || 0;
const octave = parseInt(getTagText(inner, 'octave') ?? '4', 10) || 4;
const midi = (octave + 1) * 12 + (STEP_TO_SEMITONE[step] ?? 0) + alter;
const lyricText = getTagText(inner, 'text') ?? '';
const tieStart = /<tie[^>]*type="start"/i.test(inner);
const tieEnd = /<tie[^>]*type="stop"/i.test(inner);
const coda = detectCodaConsonant(lyricText, lyricText);

syllables.push({
id: `syl_${syllables.length}`,
pid: Math.floor((barNumber - 1) / 4) + 1,
index: syllables.length,
word: lyricText || `n${syllables.length + 1}`,
syl_text: lyricText || '—',
bar: barNumber,
beat: Math.round((beatCursor + 1) * 100) / 100,
duration_beats: durBeats,
start_sec: phi * secPerBeat,
duration_sec: durBeats * secPerBeat,
pitch: midi,
stress: beatCursor === 0 ? 1 : 0,
phi_start: phi,
phi_end: phi + durBeats,
tieStart,
tieEnd,
hasCodaConsonant: coda.has,
codaPhoneme: coda.phoneme,
hasPreConsonant: detectPreConsonant(lyricText),
isDiphthong: detectDiphthong(lyricText),
});
}

if (!isChordTone) {
beatCursor += durBeats;
}
}
}
}

if (syllables.length === 0) {
throw new Error('No pitched notes found inside the MusicXML file.');
}

const totalBeats = Math.max(...syllables.map((s) => s.phi_end));
const totalDurationSec = Math.max(...syllables.map((s) => s.start_sec + s.duration_sec));

// Build ChordEvent timeline
const chords: ChordEvent[] = rawChords.map((rc, idx) => {
const nextPhi = idx + 1 < rawChords.length ? rawChords[idx + 1].phi : totalBeats;
return {
start_sec: rc.phi * secPerBeat,
end_sec: Math.max((rc.phi + 0.5) * secPerBeat, nextPhi * secPerBeat),
symbol: rc.symbol,
bass_midi: rc.bass_midi,
voicing_midis: rc.voicing_midis,
start_phi: rc.phi,
end_phi: nextPhi,
};
});

// Group syllables into phrases by pid
const phraseMap = new Map<string | number, SyllableNote[]>();
for (const s of syllables) {
const arr = phraseMap.get(s.pid) ?? [];
arr.push(s);
phraseMap.set(s.pid, arr);
}
const phrases: Phrase[] = Array.from(phraseMap.entries()).map(([pid, syls]) => ({
pid,
lyrics: syls.map((s) => s.syl_text).join(' '),
syllables: syls,
}));

return {
title,
key,
bpm,
time_signature: timeSignature,
beatsPerBar,
beatUnit,
chords,
phrases,
syllables,
totalBeats,
totalDurationSec,
startBar: Math.min(...syllables.map((s) => s.bar)),
endBar: Math.max(...syllables.map((s) => s.bar)),
};
}
