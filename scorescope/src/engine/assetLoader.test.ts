import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  LoadSessionManager,
  SHOOTOUT_BACKING_URL,
  SHOOTOUT_CANDIDATES,
  SHOOTOUT_SCORE_URL,
  loadLiveShootoutAssets,
  loadShowcaseAssets,
} from './assetLoader';
import { MultiStemAudioPlayer } from './audioPlayer';

function createDeferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function makeMinimalScoreJson(title = 'Test Showcase') {
  return JSON.stringify({
    schema_version: 'dogfood-vocals-score/v1',
    title,
    key: 'Db Major',
    bpm: 75,
    meter: '3/4',
    phrases: [
      {
        pid: 'p1',
        lyrics: 'Grace',
        syllables: [
          { word: 'A', pitch: 56, start_sec: 0.0, duration_sec: 0.4 },
          { word: 'ma', pitch: 61, start_sec: 0.4, duration_sec: 0.4 },
          { word: 'zing', pitch: 65, start_sec: 0.8, duration_sec: 0.4 },
          { word: 'grace', pitch: 61, start_sec: 1.2, duration_sec: 0.6 },
        ],
      },
    ],
  });
}

function makeStubAnalysis(stemId: string) {
  return {
    stemId,
    sampleRate: 44100,
    hopSec: 0.005,
    durationSec: 0.5,
    frames: [],
    syllableMetrics: [],
    breaths: [],
    clashes: [],
    glitches: [],
    bloomArch: [],
    rmsTiltScatter: [],
    summary: {} as never,
  };
}

test('loadShowcaseAssets fetches all 4 assets concurrently and resolves ScoreStage payload before backing finishes', async () => {
  const requested: Array<{ url: string; cache?: RequestCache; hasSignal: boolean }> = [];
  const gates = new Map<string, ReturnType<typeof createDeferred<Response>>>();

  const fetchFn: typeof fetch = (input, init) => {
    const url = String(input);
    requested.push({ url, cache: init?.cache, hasSignal: Boolean(init?.signal) });
    const deferred = createDeferred<Response>();
    gates.set(url, deferred);
    return deferred.promise;
  };

  const sampleRate = 44100;
  const vocalSamples = new Float32Array(22050);
  const backingSamples = new Float32Array(22050);
  backingSamples[0] = 0.25;

  const decodedFiles: string[] = [];
  const decodeAudio = async (file: File) => {
    decodedFiles.push(file.name);
    if (file.name.includes('backing')) {
      return { samples: backingSamples, sampleRate };
    }
    return { samples: vocalSamples, sampleRate };
  };

  const controller = new AbortController();
  const loadPromise = loadShowcaseAssets(
    '001-test-slug',
    {
      fetchFn,
      decodeAudio,
      analyzeStem: (stemId) => makeStubAnalysis(stemId),
    },
    controller.signal
  );

  // Regression guard: all 4 fetches must be initiated concurrently BEFORE any response resolves.
  assert.equal(requested.length, 4, `Expected 4 concurrent fetches, saw ${requested.length}`);
  assert.deepEqual(
    requested.map((r) => r.url),
    [
      '../media/001-test-slug/score.json',
      '../media/001-test-slug/manifest.json',
      '../media/001-test-slug/dry_vocal.mp3',
      '../media/001-test-slug/backing_duo.mp3',
    ]
  );
  for (const r of requested) {
    assert.equal(r.cache, 'no-store', `Expected cache: 'no-store' for ${r.url}`);
    assert.equal(r.hasSignal, true, `Expected AbortSignal on ${r.url}`);
  }

  // Resolve score, manifest, and vocal while keeping backing pending.
  gates.get('../media/001-test-slug/score.json')!.resolve(new Response(makeMinimalScoreJson('Original Title'), { status: 200 }));
  gates.get('../media/001-test-slug/manifest.json')!.resolve(
    new Response(JSON.stringify({ title: 'Manifest Title', singer: 'Elena', engine: 'SemBridge' }), { status: 200 })
  );
  gates.get('../media/001-test-slug/dry_vocal.mp3')!.resolve(new Response(new Uint8Array([1, 2, 3]), { status: 200 }));

  const loaded = await loadPromise;
  assert.equal(loaded.score.title, 'Manifest Title');
  assert.equal(loaded.stems.length, 1);
  assert.equal(loaded.stems[0].id, 'stem_showcase_001-test-slug');
  assert.equal(loaded.stems[0].name, 'Elena · SemBridge');
  assert.equal(loaded.activeStemId, 'stem_showcase_001-test-slug');
  assert.equal(loaded.selectedSyllableId, loaded.score.syllables[3].id);

  // Backing must still be pending after ScoreStage payload is ready.
  let backingSettled = false;
  void loaded.backingPromise.then(() => {
    backingSettled = true;
  });
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(backingSettled, false, 'Expected backingPromise to remain pending while throttled');

  // Now complete backing fetch and confirm it attaches cleanly.
  gates.get('../media/001-test-slug/backing_duo.mp3')!.resolve(new Response(new Uint8Array([4, 5, 6]), { status: 200 }));
  const backing = await loaded.backingPromise;
  assert.ok(backing);
  assert.equal(backing.samples[0], 0.25);

  // Also verify optional backing 404 resolves backingPromise to null without failing showcase load.
  const loadedNoBacking = await loadShowcaseAssets('002-no-back', {
    fetchFn: async (input) => {
      const url = String(input);
      if (url.endsWith('score.json')) return new Response(makeMinimalScoreJson('No Backing'), { status: 200 });
      if (url.endsWith('dry_vocal.mp3')) return new Response(new Uint8Array([1]), { status: 200 });
      return new Response('', { status: 404 });
    },
    decodeAudio,
    analyzeStem: (stemId) => makeStubAnalysis(stemId),
  });
  assert.equal(loadedNoBacking.stems[0].name, '002-no-back · Dry Vocal');
  assert.equal(await loadedNoBacking.backingPromise, null);
});

test('loadLiveShootoutAssets fetches and decodes stems concurrently before analyzeStemAudio and defers backing', async () => {
  const requested: Array<{ url: string; cache?: RequestCache }> = [];
  const fetchGates = new Map<string, ReturnType<typeof createDeferred<Response>>>();
  const decodeGates = new Map<string, ReturnType<typeof createDeferred<{ samples: Float32Array; sampleRate: number }>>>();
  let analyzeCalls = 0;

  const fetchFn: typeof fetch = (input, init) => {
    const url = String(input);
    requested.push({ url, cache: init?.cache });
    const deferred = createDeferred<Response>();
    fetchGates.set(url, deferred);
    return deferred.promise;
  };

  const decodeAudio = (file: File) => {
    assert.equal(analyzeCalls, 0, 'Expected audio decodes to start before analyzeStemAudio runs');
    const deferred = createDeferred<{ samples: Float32Array; sampleRate: number }>();
    decodeGates.set(file.name, deferred);
    return deferred.promise;
  };

  const loadPromise = loadLiveShootoutAssets({
    fetchFn,
    decodeAudio,
    analyzeStem: (stemId) => {
      analyzeCalls += 1;
      return makeStubAnalysis(stemId);
    },
  });

  // All 4 fetches (score + 2 candidate stems + backing) must start concurrently.
  assert.equal(requested.length, 4);
  assert.deepEqual(
    requested.map((r) => r.url),
    [SHOOTOUT_SCORE_URL, SHOOTOUT_CANDIDATES[0].url, SHOOTOUT_CANDIDATES[1].url, SHOOTOUT_BACKING_URL]
  );
  assert.equal(requested[0].cache, 'no-store');
  assert.equal(requested[1].cache, 'no-store');
  assert.equal(requested[2].cache, 'no-store');

  // Resolve all fetch responses; both vocal stems and backing must enter decodeAudio concurrently.
  fetchGates.get(SHOOTOUT_SCORE_URL)!.resolve(new Response(makeMinimalScoreJson('Amazing Grace v4'), { status: 200 }));
  fetchGates.get(SHOOTOUT_CANDIDATES[0].url)!.resolve(new Response(new Uint8Array([1]), { status: 200 }));
  fetchGates.get(SHOOTOUT_CANDIDATES[1].url)!.resolve(new Response(new Uint8Array([2]), { status: 200 }));
  fetchGates.get(SHOOTOUT_BACKING_URL)!.resolve(new Response(new Uint8Array([3]), { status: 200 }));

  // Wait a microtask turn for blob() -> decodeAudio() calls to be issued in parallel.
  await new Promise((r) => setTimeout(r, 15));
  assert.ok(decodeGates.has(`${SHOOTOUT_CANDIDATES[0].id}.mp3`), 'First candidate decode should be in flight');
  assert.ok(decodeGates.has(`${SHOOTOUT_CANDIDATES[1].id}.mp3`), 'Second candidate decode should be in flight concurrently');
  assert.ok(decodeGates.has('backing.wav'), 'Backing decode should be in flight concurrently');
  assert.equal(analyzeCalls, 0, 'analyzeStemAudio should wait until vocal decodes settle');

  // Resolve candidate #2 before candidate #1 to verify original candidate ordering is preserved.
  decodeGates.get(`${SHOOTOUT_CANDIDATES[1].id}.mp3`)!.resolve({ samples: new Float32Array([0.2]), sampleRate: 44100 });
  decodeGates.get(`${SHOOTOUT_CANDIDATES[0].id}.mp3`)!.resolve({ samples: new Float32Array([0.1]), sampleRate: 44100 });

  const loaded = await loadPromise;
  assert.deepEqual(
    loaded.stems.map((s) => s.id),
    [SHOOTOUT_CANDIDATES[0].id, SHOOTOUT_CANDIDATES[1].id]
  );
  assert.equal(loaded.activeStemId, SHOOTOUT_CANDIDATES[0].id);
  assert.equal(analyzeCalls, 2);

  // Backing decode still pending; resolve it and verify deferred attachment.
  decodeGates.get('backing.wav')!.resolve({ samples: new Float32Array([0.75]), sampleRate: 44100 });
  const backing = await loaded.backingPromise;
  assert.ok(backing);
  assert.equal(backing.samples[0], 0.75);
});

test('LoadSessionManager aborts superseded loads and discards stale backing results and timers', async () => {
  const manager = new LoadSessionManager();
  const s1 = manager.begin();
  let timerFired = false;
  s1.setTimer(() => {
    timerFired = true;
  }, 15);

  let aborted = false;
  s1.signal.addEventListener('abort', () => {
    aborted = true;
  });

  const s2 = manager.begin();
  assert.equal(aborted, true, 'Starting a new session must abort the previous AbortController');
  assert.equal(s1.isCurrent(), false);
  assert.equal(s2.isCurrent(), true);
  assert.ok(s2.generation > s1.generation);

  await new Promise((r) => setTimeout(r, 30));
  assert.equal(timerFired, false, 'Superseded session timer must be cancelled');

  manager.invalidate();
  assert.equal(s2.isCurrent(), false);
  assert.equal(s2.signal.aborted, true);
});

test('MultiStemAudioPlayer.updateMix attaches late backing audio when playing without starting playback when stopped', () => {
  const startedSources: Array<{ offset: number; rate: number; gain: number }> = [];
  let mockTime = 1.25;

  class MockAudioContext {
    state = 'running';
    destination = {};
    get currentTime() {
      return mockTime;
    }
    resume() {
      return Promise.resolve();
    }
    close() {
      return Promise.resolve();
    }
    createBuffer(_ch: number, len: number, sr: number) {
      const data = new Float32Array(len);
      return {
        duration: len / sr,
        sampleRate: sr,
        length: len,
        numberOfChannels: 1,
        getChannelData: () => data,
      };
    }
    createGain() {
      return {
        gain: { value: 1 },
        connect: () => {},
      };
    }
    createBufferSource() {
      let connectedGain: { gain: { value: number } } | null = null;
      const src = {
        buffer: null as unknown,
        playbackRate: { value: 1 },
        connect: (node: { gain?: { value: number } }) => {
          if (node.gain) connectedGain = node as { gain: { value: number } };
        },
        start: (_when: number, offset = 0) => {
          startedSources.push({
            offset,
            rate: src.playbackRate.value,
            gain: connectedGain ? connectedGain.gain.value : 0,
          });
        },
        stop: () => {},
        disconnect: () => {},
      };
      return src;
    }
  }

  const prevWindow = (globalThis as Record<string, unknown>).window;
  (globalThis as Record<string, unknown>).window = { AudioContext: MockAudioContext };
  try {
    const player = new MultiStemAudioPlayer();
    const stem = {
      id: 'stem_1',
      name: 'Stem 1',
      color: '#22d3ee',
      visible: true,
      muted: false,
      solo: false,
      gain: 0.9,
      samples: new Float32Array(44100 * 5),
      sampleRate: 44100,
      analysis: {} as never,
    };
    const backing = { samples: new Float32Array(44100 * 5), sampleRate: 44100, enabled: true, gain: 0.35 };

    // Before user interaction (stopped), updateMix must NOT start any AudioBufferSourceNode.
    player.updateMix([stem], backing);
    assert.equal(startedSources.length, 0);

    // Start playback without backing audio.
    player.play([stem], null, 0.5, 1.0, 5.0);
    assert.equal(startedSources.length, 1);

    // Advance playhead by 0.75s (to 1.25s offset), then attach deferred backing audio via updateMix.
    mockTime = 2.0;
    player.updateMix([stem], backing);
    assert.equal(startedSources.length, 2, 'Expected deferred backing source to start during active playback');
    assert.ok(Math.abs(startedSources[1].offset - 1.25) < 1e-6);
    assert.equal(startedSources[1].rate, 1.0);
    assert.equal(startedSources[1].gain, 0.35);

    player.dispose();
  } finally {
    if (prevWindow === undefined) delete (globalThis as Record<string, unknown>).window;
    else (globalThis as Record<string, unknown>).window = prevWindow;
  }
});

test('manual score import invalidates in-flight backingPromise so stale backingAudio cannot overwrite', async () => {
  const manager = new LoadSessionManager();
  const session = manager.begin();
  const backingGate = createDeferred<Response>();

  const fetchFn: typeof fetch = (input, init) => {
    const url = String(input);
    if (url.endsWith('score.json')) {
      return Promise.resolve(new Response(makeMinimalScoreJson('Showcase Score'), { status: 200 }));
    }
    if (url.endsWith('dry_vocal.mp3')) {
      return Promise.resolve(new Response(new Uint8Array([1, 2, 3]), { status: 200 }));
    }
    if (url.endsWith('backing_duo.mp3')) {
      assert.equal(init?.signal, session.signal);
      return backingGate.promise;
    }
    return Promise.resolve(new Response('', { status: 404 }));
  };

  const loaded = await loadShowcaseAssets(
    '003-manual-import-race',
    {
      fetchFn,
      decodeAudio: async (file) => ({
        samples: new Float32Array(file.name.includes('backing') ? [0.99] : [0.11]),
        sampleRate: 44100,
      }),
      analyzeStem: (stemId) => makeStubAnalysis(stemId),
    },
    session.signal
  );

  let appliedBacking: { samples: Float32Array; sampleRate: number } | null = null;
  const backingAttachment = loaded.backingPromise.then((bDec) => {
    if (!session.isCurrent()) return;
    appliedBacking = bDec;
  });

  // Simulate manual score import invalidating the active load session before backing resolves.
  manager.invalidate();
  assert.equal(session.isCurrent(), false);
  assert.equal(session.signal.aborted, true);

  // Even if the in-flight backing fetch/decode resolves late, it must never overwrite backingAudio.
  backingGate.resolve(new Response(new Uint8Array([9, 9, 9]), { status: 200 }));
  await backingAttachment;
  assert.equal(appliedBacking, null, 'Stale backingPromise must be ignored after invalidate()');

  // Verify App.tsx wires loadSessionRef.current?.invalidate() inside handleImportScoreFile.
  const appSrc = fs.readFileSync(path.resolve(import.meta.dirname, '../App.tsx'), 'utf8');
  const importHandlerMatch = appSrc.match(/const handleImportScoreFile = useCallback\(([\s\S]*?)\n  \);/);
  assert.ok(importHandlerMatch, 'Expected handleImportScoreFile callback in App.tsx');
  assert.match(
    importHandlerMatch[1],
    /loadSessionRef\.current\?\.invalidate\(\)/,
    'handleImportScoreFile must call loadSessionRef.current?.invalidate()'
  );
});

test('loadLiveShootoutAssets dispatches multi-stem async analysis in parallel and respects AbortSignal', async () => {
  const analyzeGates = new Map<string, ReturnType<typeof createDeferred<ReturnType<typeof makeStubAnalysis>>>>();
  const startedStems: string[] = [];
  const receivedSignals: Array<AbortSignal | undefined> = [];

  const fetchFn: typeof fetch = async (input) => {
    const url = String(input);
    if (url === SHOOTOUT_SCORE_URL) {
      return new Response(makeMinimalScoreJson('Parallel Shootout'), { status: 200 });
    }
    return new Response(new Uint8Array([1, 2, 3]), { status: 200 });
  };

  const controller = new AbortController();
  const loadPromise = loadLiveShootoutAssets(
    {
      fetchFn,
      decodeAudio: async () => ({ samples: new Float32Array([0.1, 0.2]), sampleRate: 44100 }),
      analyzeStem: (stemId, _samples, _sr, _score, signal) => {
        startedStems.push(stemId);
        receivedSignals.push(signal);
        const gate = createDeferred<ReturnType<typeof makeStubAnalysis>>();
        analyzeGates.set(stemId, gate);
        return gate.promise;
      },
    },
    controller.signal
  );

  // Wait for fetch + decode to settle so parallel analyzeStem calls are issued.
  await new Promise((r) => setTimeout(r, 20));
  assert.deepEqual(
    startedStems,
    [SHOOTOUT_CANDIDATES[0].id, SHOOTOUT_CANDIDATES[1].id],
    'Both shootout stems must be dispatched for analysis concurrently before either resolves'
  );
  assert.equal(receivedSignals.every((s) => s === controller.signal), true);

  // Resolve in reverse order and confirm candidate ordering is preserved.
  analyzeGates.get(SHOOTOUT_CANDIDATES[1].id)!.resolve(makeStubAnalysis(SHOOTOUT_CANDIDATES[1].id));
  analyzeGates.get(SHOOTOUT_CANDIDATES[0].id)!.resolve(makeStubAnalysis(SHOOTOUT_CANDIDATES[0].id));

  const loaded = await loadPromise;
  assert.deepEqual(
    loaded.stems.map((s) => s.id),
    [SHOOTOUT_CANDIDATES[0].id, SHOOTOUT_CANDIDATES[1].id]
  );

  // Verify abort during async analysis rejects with AbortError.
  const abortController = new AbortController();
  const abortPromise = loadLiveShootoutAssets(
    {
      fetchFn,
      decodeAudio: async () => ({ samples: new Float32Array([0.1]), sampleRate: 44100 }),
      analyzeStem: (_stemId, _samples, _sr, _score, signal) =>
        new Promise((_resolve, reject) => {
          signal?.addEventListener('abort', () => {
            const err = new Error('DSP analysis aborted');
            err.name = 'AbortError';
            reject(err);
          });
        }),
    },
    abortController.signal
  );

  await new Promise((r) => setTimeout(r, 15));
  abortController.abort();
  await assert.rejects(abortPromise, (err: unknown) => err instanceof Error && err.name === 'AbortError');
});
