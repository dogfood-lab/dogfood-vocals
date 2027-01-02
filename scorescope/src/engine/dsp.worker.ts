/// <reference lib="webworker" />
import { analyzeStemAudio } from './dsp';
import type { ScoreData, StemAnalysis } from './types';

export interface DspWorkerRequest {
  requestId: number;
  stemId: string;
  samples: Float32Array;
  sampleRate: number;
  score: ScoreData;
}

export interface DspWorkerSuccessResponse {
  requestId: number;
  ok: true;
  analysis: StemAnalysis;
}

export interface DspWorkerErrorResponse {
  requestId: number;
  ok: false;
  error: string;
}

export type DspWorkerResponse = DspWorkerSuccessResponse | DspWorkerErrorResponse;

export function handleDspWorkerRequest(request: DspWorkerRequest): DspWorkerResponse {
  try {
    const analysis = analyzeStemAudio(
      request.stemId,
      request.samples,
      request.sampleRate,
      request.score
    );
    return {
      requestId: request.requestId,
      ok: true,
      analysis,
    };
  } catch (err) {
    return {
      requestId: request.requestId,
      ok: false,
      error: err instanceof Error ? err.message : String(err),
    };
  }
}

const workerScope =
  typeof self !== 'undefined' && typeof (self as { postMessage?: unknown }).postMessage === 'function'
    ? (self as unknown as DedicatedWorkerGlobalScope)
    : null;

if (workerScope) {
  workerScope.onmessage = (event: MessageEvent<DspWorkerRequest>) => {
    const response = handleDspWorkerRequest(event.data);
    workerScope.postMessage(response);
  };
}
