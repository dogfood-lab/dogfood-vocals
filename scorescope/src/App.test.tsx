import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createFixtureScoreAndBijection, createFixtureStem } from './test/fixtures';

const mockPlayer = {
  play: vi.fn(),
  pause: vi.fn().mockReturnValue(1.25),
  stop: vi.fn(),
  updateMix: vi.fn(),
  getCurrentTime: vi.fn().mockReturnValue(0.5),
  getIsPlaying: vi.fn().mockReturnValue(false),
  decodeAudioFile: vi.fn().mockResolvedValue({
    samples: new Float32Array(256),
    sampleRate: 44100,
  }),
  dispose: vi.fn(),
};

vi.mock('./engine/audioPlayer', () => ({
  MultiStemAudioPlayer: vi.fn(function () {
    return mockPlayer;
  }),
}));

vi.mock('./engine/benchmarkSynth', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./engine/benchmarkSynth')>();
  return {
    ...actual,
    synthesizeCalibrationBenchmarkAudio: vi.fn(() => ({
      humanSamples: new Float32Array(256),
      syntheticSamples: new Float32Array(256),
      backingSamples: new Float32Array(256),
      sampleRate: 44100,
    })),
  };
});

vi.mock('./engine/dsp', () => ({
  analyzeStemAudio: vi.fn((stemId: string) => {
    const { score } = createFixtureScoreAndBijection();
    return createFixtureStem(score, { id: stemId }).analysis;
  }),
}));

vi.mock('./engine/exportUtils', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./engine/exportUtils')>();
  return {
    ...actual,
    exportHighResSvg: vi.fn().mockReturnValue(true),
    exportMetrologyReceiptJson: vi.fn(),
  };
});

import App from './App';
import { exportHighResSvg, exportMetrologyReceiptJson } from './engine/exportUtils';

describe('App', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    window.history.replaceState({}, '', '/');
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('boots with Calibration Benchmark, supports transport playback, lens toggling, import modal, and exports', async () => {
    render(<App />);

    // Advance past the 20ms calibration benchmark timeout and flush async worker dispatch
    await act(async () => {
      vi.advanceTimersByTime(50);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByText('Vocal Stems (2/4)')).toBeInTheDocument();
    expect(screen.getByText(/Lens 5 · Multi-Engine Differential/i)).toBeInTheDocument();

    // Play -> Pause -> Stop cycle via TransportBar
    fireEvent.click(screen.getByRole('button', { name: 'Play synchronized stems' }));
    expect(mockPlayer.play).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Pause playback' }));
    expect(mockPlayer.pause).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Stop and rewind to start' }));
    expect(mockPlayer.stop).toHaveBeenCalled();

    // Toggle Lens 5 off hides PhasePortraitsPanel
    fireEvent.click(screen.getByLabelText('5. Phase Portraits & Table'));
    expect(screen.queryByText(/Lens 5 · Multi-Engine Differential/i)).not.toBeInTheDocument();

    // Open and close Import modal
    fireEvent.click(screen.getAllByRole('button', { name: 'Import Files' })[0]);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close import dialog' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    // Trigger SVG and JSON exports and confirm transient status notice
    fireEvent.click(screen.getByRole('button', { name: 'Export SVG' }));
    expect(exportHighResSvg).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('status')).toHaveTextContent('Exported High-Res Vector SVG stage.');

    fireEvent.click(screen.getByRole('button', { name: 'JSON Receipt' }));
    expect(exportMetrologyReceiptJson).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('status')).toHaveTextContent('Exported JSON Metrology Receipt.');
  });
});
