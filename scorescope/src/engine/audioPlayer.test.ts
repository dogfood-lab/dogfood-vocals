import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MultiStemAudioPlayer } from './audioPlayer';
import type { StemTrack } from './types';

interface MockSourceNode {
  buffer: AudioBuffer | null;
  playbackRate: { value: number };
  connect: ReturnType<typeof vi.fn>;
  start: ReturnType<typeof vi.fn>;
  stop: ReturnType<typeof vi.fn>;
  disconnect: ReturnType<typeof vi.fn>;
}

interface MockGainNode {
  gain: { value: number };
  connect: ReturnType<typeof vi.fn>;
}

class MockAudioContext {
  public state: AudioContextState = 'suspended';
  public currentTime = 0;
  public destination = {} as AudioDestinationNode;
  public createdBuffers: AudioBuffer[] = [];
  public createdSources: MockSourceNode[] = [];
  public createdGains: MockGainNode[] = [];
  public resume = vi.fn().mockImplementation(() => {
    this.state = 'running';
    return Promise.resolve();
  });
  public close = vi.fn().mockResolvedValue(undefined);
  public decodeAudioData = vi.fn();

  public createBuffer(channels: number, length: number, sampleRate: number): AudioBuffer {
    const channelData = Array.from({ length: channels }, () => new Float32Array(length));
    const buf = {
      numberOfChannels: channels,
      length,
      sampleRate,
      duration: length / sampleRate,
      getChannelData: (ch: number) => channelData[ch],
    } as unknown as AudioBuffer;
    this.createdBuffers.push(buf);
    return buf;
  }

  public createBufferSource(): AudioBufferSourceNode {
    const src: MockSourceNode = {
      buffer: null,
      playbackRate: { value: 1 },
      connect: vi.fn(),
      start: vi.fn(),
      stop: vi.fn(),
      disconnect: vi.fn(),
    };
    this.createdSources.push(src);
    return src as unknown as AudioBufferSourceNode;
  }

  public createGain(): GainNode {
    const gain: MockGainNode = {
      gain: { value: 1 },
      connect: vi.fn(),
    };
    this.createdGains.push(gain);
    return gain as unknown as GainNode;
  }
}

function makeStem(id: string, opts: Partial<StemTrack> = {}): StemTrack {
  return {
    id,
    name: id,
    color: '#22d3ee',
    visible: true,
    muted: false,
    solo: false,
    gain: 0.8,
    samples: new Float32Array(44100 * 4),
    sampleRate: 44100,
    analysis: {} as StemTrack['analysis'],
    ...opts,
  };
}

describe('MultiStemAudioPlayer', () => {
  let mockCtx: MockAudioContext;

  beforeEach(() => {
    mockCtx = new MockAudioContext();
    vi.stubGlobal(
      'AudioContext',
      vi.fn(function () {
        return mockCtx;
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('plays stems and backing mix with mute, solo, gain, rate scaling, and buffer caching', () => {
    const player = new MultiStemAudioPlayer();
    const s1 = makeStem('s1', { gain: 0.9, muted: false, solo: false });
    const s2 = makeStem('s2', { gain: 0.7, muted: true, solo: false });
    const backing = {
      samples: new Float32Array(44100 * 4),
      sampleRate: 44100,
      enabled: true,
      gain: 0.4,
    };

    mockCtx.currentTime = 10;
    player.play([s1, s2], backing, 1.0, 0.5, 4.0);

    expect(mockCtx.resume).toHaveBeenCalledTimes(1);
    expect(player.getIsPlaying()).toBe(true);
    expect(mockCtx.createdSources).toHaveLength(3);
    expect(mockCtx.createdGains[0].gain.value).toBe(0.9);
    expect(mockCtx.createdGains[1].gain.value).toBe(0); // muted
    expect(mockCtx.createdGains[2].gain.value).toBe(0.4); // backing enabled
    for (const src of mockCtx.createdSources) {
      expect(src.playbackRate.value).toBe(0.5);
      expect(src.start).toHaveBeenCalledWith(0, 1.0);
    }

    // Advance context time by 2s at 0.5x rate -> +1.0s audio progress (1.0 + 1.0 = 2.0s)
    mockCtx.currentTime = 12;
    expect(player.getCurrentTime()).toBeCloseTo(2.0, 5);

    // Solo s2 live via updateMix and disable backing
    s2.solo = true;
    player.updateMix([s1, s2], { enabled: false, gain: 0.4 });
    expect(mockCtx.createdGains[0].gain.value).toBe(0);
    expect(mockCtx.createdGains[1].gain.value).toBe(0.7);
    expect(mockCtx.createdGains[2].gain.value).toBe(0);

    // Pause captures exact scaled position and stops active sources
    const pausedAt = player.pause();
    expect(pausedAt).toBeCloseTo(2.0, 5);
    expect(player.getIsPlaying()).toBe(false);
    expect(player.getCurrentTime()).toBeCloseTo(2.0, 5);

    // Replaying reuses cached AudioBuffers (still 3 buffers total)
    const buffersBefore = mockCtx.createdBuffers.length;
    player.play([s1, s2], backing, pausedAt, 1.0, 4.0);
    expect(mockCtx.createdBuffers.length).toBe(buffersBefore);
    // Solo still honored on fresh play
    expect(mockCtx.createdGains[3].gain.value).toBe(0);
    expect(mockCtx.createdGains[4].gain.value).toBe(0.7);

    // Advancing past totalDurationSec auto-stops and returns durationSec
    mockCtx.currentTime = 20;
    expect(player.getCurrentTime()).toBe(4.0);
    expect(player.getIsPlaying()).toBe(false);
    expect(player.getCurrentTime()).toBe(0);
  });

  it('stop resets playhead to 0 and dispose closes AudioContext', () => {
    const player = new MultiStemAudioPlayer();
    const s1 = makeStem('s1');
    mockCtx.currentTime = 1;
    player.play([s1], null, 0.5, 1.0, 4.0);
    mockCtx.currentTime = 2;
    player.stop();
    expect(player.getIsPlaying()).toBe(false);
    expect(player.getCurrentTime()).toBe(0);

    player.dispose();
    expect(mockCtx.close).toHaveBeenCalledTimes(1);
  });

  it('decodes stereo audio files into averaged mono Float32Array', async () => {
    const player = new MultiStemAudioPlayer();
    const left = new Float32Array([0.2, 0.6, -0.4]);
    const right = new Float32Array([0.4, 0.2, 0.0]);
    mockCtx.decodeAudioData.mockResolvedValue({
      numberOfChannels: 2,
      length: 3,
      sampleRate: 48000,
      getChannelData: (ch: number) => (ch === 0 ? left : right),
    });

    const fakeFile = {
      arrayBuffer: vi.fn().mockResolvedValue(new ArrayBuffer(16)),
    } as unknown as File;

    const decoded = await player.decodeAudioFile(fakeFile);
    expect(decoded.sampleRate).toBe(48000);
    expect(decoded.samples).toHaveLength(3);
    expect(decoded.samples[0]).toBeCloseTo(0.3, 5);
    expect(decoded.samples[1]).toBeCloseTo(0.4, 5);
    expect(decoded.samples[2]).toBeCloseTo(-0.2, 5);
  });

  it('handles stop() errors gracefully when sources already ended', () => {
    const player = new MultiStemAudioPlayer();
    const s1 = makeStem('s1');
    player.play([s1], null, 0, 1.0, 4.0);
    mockCtx.createdSources[0].stop.mockImplementation(() => {
      throw new Error('InvalidStateError');
    });
    expect(() => player.stop()).not.toThrow();
  });
});
