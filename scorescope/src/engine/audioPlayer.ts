import { StemTrack } from './types';

/**
* Sample-accurate multi-stem WebAudio playback engine.
* Supports up to 4 vocal stems + optional backing mix with mute/solo/gain and 1x / 0.75x / 0.5x playback rates.
*/
export class MultiStemAudioPlayer {
private ctx: AudioContext | null = null;
private sources: AudioBufferSourceNode[] = [];
private gains: Map<string, GainNode> = new Map();
private bufferCache: Map<string, AudioBuffer> = new Map();

private isPlaying = false;
private playbackRate = 1.0;
private startContextTime = 0;
private startOffsetSec = 0;
private durationSec = 0;

private ensureContext(): AudioContext {
if (!this.ctx) {
const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
this.ctx = new AudioCtx();
}
if (this.ctx.state === 'suspended') {
void this.ctx.resume();
}
return this.ctx;
}

private getOrCreateBuffer(id: string, samples: Float32Array, sampleRate: number): AudioBuffer {
const key = `${id}_${samples.length}_${sampleRate}`;
const cached = this.bufferCache.get(key);
if (cached) return cached;

const ctx = this.ensureContext();
const buf = ctx.createBuffer(1, samples.length, sampleRate);
buf.getChannelData(0).set(samples);
this.bufferCache.set(key, buf);
return buf;
}

public async decodeAudioFile(file: File): Promise<{ samples: Float32Array; sampleRate: number }> {
const ctx = this.ensureContext();
const arrayBuf = await file.arrayBuffer();
const decoded = await ctx.decodeAudioData(arrayBuf);
const len = decoded.length;
const mono = new Float32Array(len);
const numCh = decoded.numberOfChannels;
for (let ch = 0; ch < numCh; ch++) {
const data = decoded.getChannelData(ch);
for (let i = 0; i < len; i++) {
mono[i] += data[i] / numCh;
}
}
return { samples: mono, sampleRate: decoded.sampleRate };
}

public play(
stems: StemTrack[],
backing: { samples: Float32Array; sampleRate: number; enabled: boolean; gain: number } | null,
fromSec: number,
rate: number,
totalDurationSec: number
): void {
this.stopSourcesOnly();
const ctx = this.ensureContext();
this.playbackRate = rate;
this.durationSec = totalDurationSec;
this.startOffsetSec = Math.max(0, Math.min(fromSec, totalDurationSec));
this.startContextTime = ctx.currentTime;
this.isPlaying = true;

const anySolo = stems.some((s) => s.solo);

for (const stem of stems) {
const buf = this.getOrCreateBuffer(stem.id, stem.samples, stem.sampleRate);
const src = ctx.createBufferSource();
src.buffer = buf;
src.playbackRate.value = rate;

const gainNode = ctx.createGain();
const audible = anySolo ? stem.solo : !stem.muted;
gainNode.gain.value = audible ? stem.gain : 0;

src.connect(gainNode);
gainNode.connect(ctx.destination);

if (this.startOffsetSec < buf.duration) {
src.start(0, this.startOffsetSec);
this.sources.push(src);
this.gains.set(stem.id, gainNode);
}
}

if (backing && backing.samples.length > 0) {
const buf = this.getOrCreateBuffer('__backing__', backing.samples, backing.sampleRate);
const src = ctx.createBufferSource();
src.buffer = buf;
src.playbackRate.value = rate;

const gainNode = ctx.createGain();
gainNode.gain.value = backing.enabled ? backing.gain : 0;

src.connect(gainNode);
gainNode.connect(ctx.destination);

if (this.startOffsetSec < buf.duration) {
src.start(0, this.startOffsetSec);
this.sources.push(src);
this.gains.set('__backing__', gainNode);
}
}
}

public updateMix(
stems: StemTrack[],
backing: { enabled: boolean; gain: number; samples?: Float32Array; sampleRate?: number } | null
): void {
const anySolo = stems.some((s) => s.solo);
for (const stem of stems) {
const g = this.gains.get(stem.id);
if (g) {
const audible = anySolo ? stem.solo : !stem.muted;
g.gain.value = audible ? stem.gain : 0;
}
}
const existingBackingGain = this.gains.get('__backing__');
if (backing) {
if (existingBackingGain) {
existingBackingGain.gain.value = backing.enabled ? backing.gain : 0;
} else if (
this.isPlaying &&
this.ctx &&
backing.samples &&
backing.samples.length > 0 &&
backing.sampleRate
) {
const currentOffset = this.getCurrentTime();
if (this.isPlaying) {
const buf = this.getOrCreateBuffer('__backing__', backing.samples, backing.sampleRate);
if (currentOffset < buf.duration) {
const src = this.ctx.createBufferSource();
src.buffer = buf;
src.playbackRate.value = this.playbackRate;

const gainNode = this.ctx.createGain();
gainNode.gain.value = backing.enabled ? backing.gain : 0;

src.connect(gainNode);
gainNode.connect(this.ctx.destination);
src.start(0, currentOffset);
this.sources.push(src);
this.gains.set('__backing__', gainNode);
}
}
}
} else if (existingBackingGain) {
existingBackingGain.gain.value = 0;
}
}

public pause(): number {
const current = this.getCurrentTime();
this.stopSourcesOnly();
this.isPlaying = false;
this.startOffsetSec = current;
return current;
}

public stop(): void {
this.stopSourcesOnly();
this.isPlaying = false;
this.startOffsetSec = 0;
}

public getCurrentTime(): number {
if (!this.isPlaying || !this.ctx) return this.startOffsetSec;
const elapsed = (this.ctx.currentTime - this.startContextTime) * this.playbackRate;
const pos = this.startOffsetSec + elapsed;
if (this.durationSec > 0 && pos >= this.durationSec) {
this.stopSourcesOnly();
this.isPlaying = false;
this.startOffsetSec = 0;
return this.durationSec;
}
return pos;
}

public getIsPlaying(): boolean {
return this.isPlaying;
}

private stopSourcesOnly(): void {
for (const s of this.sources) {
try {
s.stop();
s.disconnect();
} catch {
// Already ended
}
}
this.sources = [];
this.gains.clear();
}

public dispose(): void {
this.stopSourcesOnly();
this.bufferCache.clear();
if (this.ctx) {
void this.ctx.close();
this.ctx = null;
}
}
}
