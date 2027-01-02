import { analyzeStemAudioAsync } from './dspWorkerClient';
import { parseScoreJson } from './parsers';
import { ScoreData, StemAnalysis, StemTrack } from './types';

export const STEM_PALETTE = ['#22d3ee', '#f59e0b', '#a78bfa', '#fb7185'] as const;

export interface DecodedAudio {
  samples: Float32Array;
  sampleRate: number;
}

export type StemAnalyzerFn = (
  stemId: string,
  samples: Float32Array,
  sampleRate: number,
  score: ScoreData,
  signal?: AbortSignal
) => StemAnalysis | Promise<StemAnalysis>;

export interface AssetLoaderDeps {
  fetchFn?: typeof fetch;
  decodeAudio: (file: File) => Promise<DecodedAudio>;
  analyzeStem?: StemAnalyzerFn;
}

export interface LoadedStageAssets {
  score: ScoreData;
  stems: StemTrack[];
  activeStemId: string;
  selectedSyllableId: string | null;
  notice: string;
  backingPromise: Promise<DecodedAudio | null>;
}

export interface ShootoutCandidate {
  id: string;
  name: string;
  url: string;
  color: string;
  muted: boolean;
}

export const SHOOTOUT_SCORE_URL = '../engines/amazing_grace_v4_score.json?v=412';
export const SHOOTOUT_BACKING_URL = '../engines/amazing_grace_v4_backing_44k.wav';

export const SHOOTOUT_CANDIDATES: readonly ShootoutCandidate[] = [
  {
    id: 'stem_sembridge_v41',
    name: '#1 SemBridge 44.1k v4.1 (White-Box Zero-Hiccup)',
    url: '../engines/sembridge_v4_1_whitebox_vocal.mp3?v=412',
    color: STEM_PALETTE[0],
    muted: false,
  },
  {
    id: 'stem_soulx_svc_v41',
    name: '#2 SoulX-SVC v4.1 (Cosine RK2 + Whisper-Stabilized)',
    url: '../engines/soulx_svc_v4_1_whitebox_vocal.mp3?v=412',
    color: STEM_PALETTE[1],
    muted: true,
  },
];

export interface LoadSession {
  readonly generation: number;
  readonly signal: AbortSignal;
  isCurrent: () => boolean;
  abort: () => void;
  setTimer: (fn: () => void, delayMs: number) => void;
}

/**
 * Coordinates mutually exclusive asset load generations so a newer loader
 * aborts in-flight fetches, clears pending timers, and discards stale results.
 */
export class LoadSessionManager {
  private generation = 0;
  private controller: AbortController | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;

  public begin(): LoadSession {
    this.invalidate();
    const generation = this.generation;
    const controller = new AbortController();
    this.controller = controller;
    return {
      generation,
      signal: controller.signal,
      isCurrent: () => this.generation === generation && !controller.signal.aborted,
      abort: () => {
        if (this.controller === controller) {
          controller.abort();
        }
      },
      setTimer: (fn: () => void, delayMs: number) => {
        if (this.generation !== generation) return;
        if (this.timer !== null) {
          clearTimeout(this.timer);
        }
        this.timer = setTimeout(() => {
          if (this.generation === generation && !controller.signal.aborted) {
            this.timer = null;
            fn();
          }
        }, delayMs);
      },
    };
  }

  public invalidate(): void {
    this.generation += 1;
    if (this.controller) {
      this.controller.abort();
      this.controller = null;
    }
    if (this.timer !== null) {
      clearTimeout(this.timer);
      this.timer = null;
    }
  }
}

function createAbortError(): Error {
  const err = new Error('Load aborted');
  err.name = 'AbortError';
  return err;
}

/**
 * Concurrently fetches showcase score, optional manifest, dry vocal, and optional backing audio.
 * Resolves as soon as score + dry vocal analysis complete; backing audio settles via backingPromise.
 */
export async function loadShowcaseAssets(
  slug: string,
  deps: AssetLoaderDeps,
  signal?: AbortSignal
): Promise<LoadedStageAssets> {
  if (!/^[a-z0-9-]+$/i.test(slug)) {
    throw new Error(`Invalid showcase slug: ${slug}`);
  }
  const fetchFn = deps.fetchFn ?? fetch;
  const analyzeStem = deps.analyzeStem ?? analyzeStemAudioAsync;
  const baseMedia = `../media/${slug}`;

  const scorePromise = (async () => {
    const scoreResp = await fetchFn(`${baseMedia}/score.json`, { cache: 'no-store', signal });
    if (!scoreResp.ok) {
      throw new Error(`Showcase score.json not found at ${baseMedia}/score.json`);
    }
    return parseScoreJson(await scoreResp.text());
  })();

  const manifestPromise = (async (): Promise<{ title?: string; singer?: string; engine?: string } | null> => {
    try {
      const manifestResp = await fetchFn(`${baseMedia}/manifest.json`, { cache: 'no-store', signal });
      if (!manifestResp.ok) return null;
      return (await manifestResp.json()) as { title?: string; singer?: string; engine?: string };
    } catch {
      // Optional manifest metadata; proceed with score.json defaults.
      return null;
    }
  })();

  const vocalPromise = (async () => {
    const vocalResp = await fetchFn(`${baseMedia}/dry_vocal.mp3`, { cache: 'no-store', signal });
    if (!vocalResp.ok) {
      throw new Error(`Showcase dry vocal not found at ${baseMedia}/dry_vocal.mp3`);
    }
    const vBlob = await vocalResp.blob();
    const vFile = new File([vBlob], `${slug}_dry_vocal.mp3`, { type: 'audio/mpeg' });
    return deps.decodeAudio(vFile);
  })();

  const backingPromise: Promise<DecodedAudio | null> = (async () => {
    try {
      const backResp = await fetchFn(`${baseMedia}/backing_duo.mp3`, { cache: 'no-store', signal });
      if (!backResp.ok) return null;
      const bBlob = await backResp.blob();
      const bFile = new File([bBlob], `${slug}_backing_duo.mp3`, { type: 'audio/mpeg' });
      return await deps.decodeAudio(bFile);
    } catch {
      return null;
    }
  })();

  const [scoreRes, manifestRes, vocalRes] = await Promise.allSettled([
    scorePromise,
    manifestPromise,
    vocalPromise,
  ]);

  if (signal?.aborted) throw createAbortError();
  if (scoreRes.status === 'rejected') throw scoreRes.reason;
  if (vocalRes.status === 'rejected') throw vocalRes.reason;

  const parsedScore = scoreRes.value;
  let stemLabel = `${slug} · Dry Vocal`;
  const meta = manifestRes.status === 'fulfilled' ? manifestRes.value : null;
  if (meta) {
    if (meta.title) parsedScore.title = meta.title;
    if (meta.singer || meta.engine) {
      stemLabel = [meta.singer, meta.engine].filter(Boolean).join(' · ');
    }
  }

  const { samples, sampleRate } = vocalRes.value;
  const stemId = `stem_showcase_${slug}`;
  const analysis = await analyzeStem(stemId, samples, sampleRate, parsedScore, signal);
  if (signal?.aborted) throw createAbortError();
  const showcaseStem: StemTrack = {
    id: stemId,
    name: stemLabel,
    color: STEM_PALETTE[0],
    visible: true,
    muted: false,
    solo: false,
    gain: 0.92,
    samples,
    sampleRate,
    analysis,
  };

  return {
    score: parsedScore,
    stems: [showcaseStem],
    activeStemId: stemId,
    selectedSyllableId: parsedScore.syllables[3]?.id ?? parsedScore.syllables[0]?.id ?? null,
    notice: `Loaded showcase "${parsedScore.title}" (${parsedScore.syllables.length} syllables) from Listening Room.`,
    backingPromise,
  };
}

/**
 * Concurrently fetches shootout score JSON, all candidate vocal stems, and backing WAV.
 * Decodes all audio payloads in parallel before running vocal DSP analysis, and defers
 * optional backing audio attachment via backingPromise.
 */
export async function loadLiveShootoutAssets(
  deps: AssetLoaderDeps,
  signal?: AbortSignal
): Promise<LoadedStageAssets> {
  const fetchFn = deps.fetchFn ?? fetch;
  const analyzeStem = deps.analyzeStem ?? analyzeStemAudioAsync;

  const scorePromise = (async () => {
    const scoreResp = await fetchFn(SHOOTOUT_SCORE_URL, { cache: 'no-store', signal });
    if (!scoreResp.ok) {
      throw new Error(
        'Live multi-engine stems not found at ../engines/ (use Import Files if running standalone).'
      );
    }
    return parseScoreJson(await scoreResp.text());
  })();

  const candidatePromises = SHOOTOUT_CANDIDATES.map(async (c) => {
    const r = await fetchFn(c.url, { cache: 'no-store', signal });
    if (!r.ok) return null;
    const blob = await r.blob();
    const file = new File([blob], `${c.id}.mp3`, { type: 'audio/mpeg' });
    const decoded = await deps.decodeAudio(file);
    return { candidate: c, decoded };
  });

  const backingPromise: Promise<DecodedAudio | null> = (async () => {
    try {
      const backResp = await fetchFn(SHOOTOUT_BACKING_URL, { signal });
      if (!backResp.ok) return null;
      const bBlob = await backResp.blob();
      const bFile = new File([bBlob], 'backing.wav', { type: 'audio/wav' });
      return await deps.decodeAudio(bFile);
    } catch {
      return null;
    }
  })();

  const [scoreRes, ...candidateResults] = await Promise.allSettled([
    scorePromise,
    ...candidatePromises,
  ]);

  if (signal?.aborted) throw createAbortError();
  if (scoreRes.status === 'rejected') throw scoreRes.reason;

  const parsedScore = scoreRes.value;
  const validCandidates: Array<{ candidate: ShootoutCandidate; decoded: DecodedAudio }> = [];

  for (const res of candidateResults) {
    if (res.status === 'rejected') throw res.reason;
    if (!res.value) continue;
    validCandidates.push(res.value);
  }

  if (validCandidates.length === 0) {
    throw new Error('No rendered engine vocal stems could be fetched from ../engines/.');
  }
  if (signal?.aborted) throw createAbortError();

  const loadedStems: StemTrack[] = await Promise.all(
    validCandidates.map(async ({ candidate: c, decoded }) => {
      const analysis = await analyzeStem(
        c.id,
        decoded.samples,
        decoded.sampleRate,
        parsedScore,
        signal
      );
      if (signal?.aborted) throw createAbortError();
      return {
        id: c.id,
        name: c.name,
        color: c.color,
        visible: true,
        muted: c.muted,
        solo: false,
        gain: 0.92,
        samples: decoded.samples,
        sampleRate: decoded.sampleRate,
        analysis,
      };
    })
  );
  if (signal?.aborted) throw createAbortError();

  return {
    score: parsedScore,
    stems: loadedStems,
    activeStemId: loadedStems[0].id,
    selectedSyllableId: parsedScore.syllables[3]?.id ?? parsedScore.syllables[0]?.id ?? null,
    notice: `Loaded full 4-verse Amazing Grace (${parsedScore.syllables.length} syllables) + ${loadedStems.length} real SVS/SVC stems!`,
    backingPromise,
  };
}
