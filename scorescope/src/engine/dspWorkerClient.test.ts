import { describe, expect, it, vi } from 'vitest';
import { buildCalibrationBenchmarkScore, synthesizeCalibrationBenchmarkAudio } from './benchmarkSynth';
import { analyzeStemAudio } from './dsp';
import {
  handleDspWorkerRequest,
  type DspWorkerRequest,
  type DspWorkerResponse,
} from './dsp.worker';
import {
  createDspWorkerClient,
  isAbortError,
  type WorkerLike,
} from './dspWorkerClient';
import type { ScoreData } from './types';

function makeTinyScore(): ScoreData {
  const full = buildCalibrationBenchmarkScore();
  return {
    ...full,
    totalDurationSec: 0.4,
    syllables: full.syllables.slice(0, 2).map((s, idx) => ({
      ...s,
      start_sec: idx * 0.2,
      duration_sec: 0.18,
    })),
    phrases: full.phrases.slice(0, 1),
    chords: full.chords.slice(0, 1),
  };
}

function makeTinyAudio(sampleRate = 16000, durationSec = 0.4): Float32Array {
  const n = Math.floor(sampleRate * durationSec);
  const samples = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const t = i / sampleRate;
    samples[i] = 0.25 * Math.sin(2 * Math.PI * 220 * t) + 0.1 * Math.sin(2 * Math.PI * 440 * t);
  }
  return samples;
}

class MockDspWorker implements WorkerLike {
  public onmessage: ((event: MessageEvent<DspWorkerResponse>) => void) | null = null;
  public onerror: ((event: ErrorEvent | { message?: string }) => void) | null = null;
  public onmessageerror: ((event: MessageEvent) => void) | null = null;
  public terminated = false;
  public postedRequests: Array<{ message: DspWorkerRequest; transfer?: Transferable[] }> = [];

  constructor(private readonly autoRespond: boolean = true) {}

  public postMessage(message: DspWorkerRequest, transfer?: Transferable[]): void {
    this.postedRequests.push({ message, transfer });
    if (this.autoRespond) {
      queueMicrotask(() => {
        if (this.terminated || !this.onmessage) return;
        const response = handleDspWorkerRequest(message);
        this.onmessage({ data: response } as MessageEvent<DspWorkerResponse>);
      });
    }
  }

  public terminate(): void {
    this.terminated = true;
  }

  public triggerError(message: string): void {
    if (this.onerror) {
      this.onerror({ message });
    }
  }
}

describe('dspWorkerClient', () => {
  it('offloads DSP analysis to Web Workers with exact numeric parity and preserves caller Float32Array', async () => {
    const workers: MockDspWorker[] = [];
    const client = createDspWorkerClient({
      workerFactory: () => {
        const w = new MockDspWorker(true);
        workers.push(w);
        return w;
      },
    });

    const score = makeTinyScore();
    const samples = makeTinyAudio();
    const samplesSnapshot = new Float32Array(samples);

    const expected = analyzeStemAudio('stem_parity', samples, 16000, score);
    const actual = await client.analyzeStemAudioAsync('stem_parity', samples, 16000, score);

    expect(workers.length).toBe(1);
    expect(workers[0].postedRequests.length).toBe(1);
    // Caller samples must NOT be detached or mutated even though worker payload transfers a copy buffer
    expect(samples.length).toBe(samplesSnapshot.length);
    expect(samples[0]).toBe(samplesSnapshot[0]);
    expect(workers[0].postedRequests[0].transfer?.length).toBe(1);
    expect(workers[0].postedRequests[0].message.samples.buffer).not.toBe(samples.buffer);

    expect(actual).toEqual(expected);
    expect(client.getIdleWorkerCount()).toBe(1);
    expect(client.getActiveJobCount()).toBe(0);

    client.dispose();
    expect(workers[0].terminated).toBe(true);
    expect(client.getIdleWorkerCount()).toBe(0);
  });

  it('executes multi-stem analyses in parallel across distinct workers with unique requestIds', async () => {
    const workers: MockDspWorker[] = [];
    const client = createDspWorkerClient({
      workerFactory: () => {
        const w = new MockDspWorker(false);
        workers.push(w);
        return w;
      },
    });

    const score = makeTinyScore();
    const s1 = makeTinyAudio();
    const s2 = makeTinyAudio();

    const p1 = client.analyzeStemAudioAsync('stem_a', s1, 16000, score);
    const p2 = client.analyzeStemAudioAsync('stem_b', s2, 16000, score);

    // Both jobs must be dispatched concurrently on separate workers
    expect(workers.length).toBe(2);
    expect(client.getActiveJobCount()).toBe(2);
    const req1 = workers[0].postedRequests[0].message;
    const req2 = workers[1].postedRequests[0].message;
    expect(req1.requestId).not.toBe(req2.requestId);

    // Complete worker 2 first, then worker 1
    workers[1].onmessage?.({ data: handleDspWorkerRequest(req2) } as MessageEvent<DspWorkerResponse>);
    workers[0].onmessage?.({ data: handleDspWorkerRequest(req1) } as MessageEvent<DspWorkerResponse>);

    const [res1, res2] = await Promise.all([p1, p2]);
    expect(res1.stemId).toBe('stem_a');
    expect(res2.stemId).toBe('stem_b');
    expect(client.getActiveJobCount()).toBe(0);
    expect(client.getIdleWorkerCount()).toBe(2);

    client.dispose();
  });

  it('immediately terminates worker and rejects with AbortError on AbortSignal cancellation', async () => {
    const workers: MockDspWorker[] = [];
    const client = createDspWorkerClient({
      workerFactory: () => {
        const w = new MockDspWorker(false);
        workers.push(w);
        return w;
      },
    });

    const score = makeTinyScore();
    const samples = makeTinyAudio();

    // 1. Pre-aborted signal must reject immediately without spawning a worker
    const preAborted = new AbortController();
    preAborted.abort();
    await expect(
      client.analyzeStemAudioAsync('stem_pre', samples, 16000, score, preAborted.signal)
    ).rejects.toSatisfy((err: unknown) => isAbortError(err));
    expect(workers.length).toBe(0);

    // 2. Mid-flight abort must terminate the worker and not return it to the idle pool
    const controller = new AbortController();
    const pending = client.analyzeStemAudioAsync('stem_cancel', samples, 16000, score, controller.signal);
    expect(workers.length).toBe(1);
    expect(workers[0].terminated).toBe(false);

    controller.abort();
    await expect(pending).rejects.toSatisfy((err: unknown) => isAbortError(err));
    expect(workers[0].terminated).toBe(true);
    expect(client.getIdleWorkerCount()).toBe(0);
    expect(client.getActiveJobCount()).toBe(0);
  });

  it('falls back cleanly with exact numeric parity and abort support when Web Worker is unavailable', async () => {
    const spyFallback = vi.fn(analyzeStemAudio);
    const client = createDspWorkerClient({
      workerFactory: () => null,
      fallbackAnalyze: spyFallback,
    });

    const score = makeTinyScore();
    const samples = makeTinyAudio();
    const expected = analyzeStemAudio('stem_fallback', samples, 16000, score);

    const actual = await client.analyzeStemAudioAsync('stem_fallback', samples, 16000, score);
    expect(spyFallback).toHaveBeenCalledTimes(1);
    expect(actual).toEqual(expected);

    // Abort before fallback runs
    const controller = new AbortController();
    const pending = client.analyzeStemAudioAsync('stem_abort_fb', samples, 16000, score, controller.signal);
    controller.abort();
    await expect(pending).rejects.toSatisfy((err: unknown) => isAbortError(err));
    expect(spyFallback).toHaveBeenCalledTimes(1);
  });

  it('terminates worker and rejects on worker execution error', async () => {
    const workers: MockDspWorker[] = [];
    const client = createDspWorkerClient({
      workerFactory: () => {
        const w = new MockDspWorker(false);
        workers.push(w);
        return w;
      },
    });

    const score = makeTinyScore();
    const samples = makeTinyAudio();
    const pending = client.analyzeStemAudioAsync('stem_err', samples, 16000, score);
    workers[0].triggerError('Simulated worker crash');

    await expect(pending).rejects.toThrow('Simulated worker crash');
    expect(workers[0].terminated).toBe(true);
    expect(client.getIdleWorkerCount()).toBe(0);
  });

  it('matches calibration benchmark audio analysis via worker request handler', () => {
    const score = buildCalibrationBenchmarkScore();
    const { humanSamples, sampleRate } = synthesizeCalibrationBenchmarkAudio(score, 16000);
    const expected = analyzeStemAudio('bench_human', humanSamples, sampleRate, score);
    const response = handleDspWorkerRequest({
      requestId: 42,
      stemId: 'bench_human',
      samples: humanSamples,
      sampleRate,
      score,
    });
    expect(response.ok).toBe(true);
    if (response.ok) {
      expect(response.requestId).toBe(42);
      expect(response.analysis).toEqual(expected);
    }
  });
});
