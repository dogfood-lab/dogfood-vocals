import { analyzeStemAudio } from './dsp';
import type { DspWorkerRequest, DspWorkerResponse } from './dsp.worker';
import type { ScoreData, StemAnalysis } from './types';

export interface WorkerLike {
  postMessage: (message: DspWorkerRequest, transfer?: Transferable[]) => void;
  terminate: () => void;
  onmessage: ((event: MessageEvent<DspWorkerResponse>) => void) | null;
  onerror: ((event: ErrorEvent | { message?: string }) => void) | null;
  onmessageerror?: ((event: MessageEvent) => void) | null;
}

export interface DspWorkerClientOptions {
  workerFactory?: () => WorkerLike | null;
  fallbackAnalyze?: typeof analyzeStemAudio;
  maxPoolSize?: number;
}

export interface DspWorkerClient {
  analyzeStemAudioAsync: (
    stemId: string,
    samples: Float32Array,
    sampleRate: number,
    score: ScoreData,
    signal?: AbortSignal
  ) => Promise<StemAnalysis>;
  dispose: () => void;
  getIdleWorkerCount: () => number;
  getActiveJobCount: () => number;
}

export function createAbortError(message = 'DSP analysis aborted'): Error {
  const err = new Error(message);
  err.name = 'AbortError';
  return err;
}

export function isAbortError(err: unknown): boolean {
  return err instanceof Error && err.name === 'AbortError';
}

function createBrowserDspWorker(): WorkerLike | null {
  if (typeof Worker !== 'function') {
    return null;
  }
  try {
    return new Worker(new URL('./dsp.worker.ts', import.meta.url), {
      type: 'module',
    }) as unknown as WorkerLike;
  } catch {
    return null;
  }
}

export function createDspWorkerClient(options: DspWorkerClientOptions = {}): DspWorkerClient {
  const workerFactory = options.workerFactory ?? createBrowserDspWorker;
  const fallbackAnalyze = options.fallbackAnalyze ?? analyzeStemAudio;
  const maxPoolSize = Math.max(1, options.maxPoolSize ?? 4);

  const idleWorkers: WorkerLike[] = [];
  let activeJobs = 0;
  let nextRequestId = 0;

  const acquireWorker = (): WorkerLike | null => {
    const recycled = idleWorkers.pop();
    if (recycled) return recycled;
    return workerFactory();
  };

  const releaseWorker = (worker: WorkerLike): void => {
    worker.onmessage = null;
    worker.onerror = null;
    if ('onmessageerror' in worker) {
      worker.onmessageerror = null;
    }
    if (idleWorkers.length < maxPoolSize) {
      idleWorkers.push(worker);
    } else {
      worker.terminate();
    }
  };

  const analyzeStemAudioAsync = async (
    stemId: string,
    samples: Float32Array,
    sampleRate: number,
    score: ScoreData,
    signal?: AbortSignal
  ): Promise<StemAnalysis> => {
    if (signal?.aborted) {
      throw createAbortError();
    }

    const worker = acquireWorker();
    if (!worker) {
      // Clean async fallback when Web Workers are unavailable (Node/jsdom tests or restricted CSP)
      await Promise.resolve();
      if (signal?.aborted) {
        throw createAbortError();
      }
      const analysis = fallbackAnalyze(stemId, samples, sampleRate, score);
      if (signal?.aborted) {
        throw createAbortError();
      }
      return analysis;
    }

    const requestId = ++nextRequestId;
    activeJobs += 1;

    return new Promise<StemAnalysis>((resolve, reject) => {
      let settled = false;

      const cleanup = () => {
        if (settled) return false;
        settled = true;
        activeJobs = Math.max(0, activeJobs - 1);
        worker.onmessage = null;
        worker.onerror = null;
        if ('onmessageerror' in worker) {
          worker.onmessageerror = null;
        }
        if (signal) {
          signal.removeEventListener('abort', onAbort);
        }
        return true;
      };

      const onAbort = () => {
        if (!cleanup()) return;
        // Terminate immediately so synchronous DSP work frees the worker CPU thread.
        worker.terminate();
        reject(createAbortError());
      };

      worker.onmessage = (event: MessageEvent<DspWorkerResponse>) => {
        const payload = event.data;
        if (!payload || payload.requestId !== requestId) {
          return;
        }
        if (!cleanup()) return;
        releaseWorker(worker);
        if (payload.ok) {
          resolve(payload.analysis);
        } else {
          reject(new Error(payload.error || 'DSP worker analysis failed'));
        }
      };

      worker.onerror = (event: ErrorEvent | { message?: string }) => {
        if (!cleanup()) return;
        worker.terminate();
        reject(new Error(event?.message || 'DSP worker execution error'));
      };

      if ('onmessageerror' in worker) {
        worker.onmessageerror = () => {
          if (!cleanup()) return;
          worker.terminate();
          reject(new Error('DSP worker message deserialization error'));
        };
      }

      if (signal) {
        if (signal.aborted) {
          onAbort();
          return;
        }
        signal.addEventListener('abort', onAbort, { once: true });
      }

      // Copy samples so transferring the buffer never detaches the caller's WebAudio Float32Array.
      const samplesCopy = new Float32Array(samples);
      const message: DspWorkerRequest = {
        requestId,
        stemId,
        samples: samplesCopy,
        sampleRate,
        score,
      };
      try {
        worker.postMessage(message, [samplesCopy.buffer]);
      } catch (err) {
        if (!cleanup()) return;
        worker.terminate();
        reject(err instanceof Error ? err : new Error(String(err)));
      }
    });
  };

  const dispose = (): void => {
    while (idleWorkers.length > 0) {
      const worker = idleWorkers.pop();
      worker?.terminate();
    }
  };

  return {
    analyzeStemAudioAsync,
    dispose,
    getIdleWorkerCount: () => idleWorkers.length,
    getActiveJobCount: () => activeJobs,
  };
}

const defaultDspWorkerClient = createDspWorkerClient();

export function analyzeStemAudioAsync(
  stemId: string,
  samples: Float32Array,
  sampleRate: number,
  score: ScoreData,
  signal?: AbortSignal
): Promise<StemAnalysis> {
  return defaultDspWorkerClient.analyzeStemAudioAsync(stemId, samples, sampleRate, score, signal);
}

export function disposeDspWorkerPool(): void {
  defaultDspWorkerClient.dispose();
}
