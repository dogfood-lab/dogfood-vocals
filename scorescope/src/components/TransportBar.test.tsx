import { act, fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { createPlaybackTimeStore } from '../playbackTimeStore';
import { createFixtureScoreAndBijection } from '../test/fixtures';
import { TransportBar } from './TransportBar';

describe('TransportBar', () => {
  it('wires play/pause, stop, speed, zoom, clef, import, and export controls and updates live timecode', () => {
    const { score, bijection } = createFixtureScoreAndBijection();
    const playbackTimeStore = createPlaybackTimeStore(0);
    const onTogglePlay = vi.fn();
    const onStop = vi.fn();
    const onChangeRate = vi.fn();
    const onChangeZoom = vi.fn();
    const onChangeClef = vi.fn();
    const onExportSvg = vi.fn();
    const onExportJson = vi.fn();
    const onOpenImport = vi.fn();

    render(
      <TransportBar
        score={score}
        bijection={bijection}
        isPlaying={false}
        playbackTimeStore={playbackTimeStore}
        playbackRate={1}
        zoom="8bars"
        clef="treble"
        onTogglePlay={onTogglePlay}
        onStop={onStop}
        onChangeRate={onChangeRate}
        onChangeZoom={onChangeZoom}
        onChangeClef={onChangeClef}
        onExportSvg={onExportSvg}
        onExportJson={onExportJson}
        onOpenImport={onOpenImport}
      />,
    );

    expect(screen.getByText('00:00.00')).toBeInTheDocument();

    act(() => {
      playbackTimeStore.setTime(2.5);
    });
    expect(screen.getByText('00:02.50')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Play synchronized stems' }));
    expect(onTogglePlay).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Stop and rewind to start' }));
    expect(onStop).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: '0.75x' }));
    expect(onChangeRate).toHaveBeenCalledWith(0.75);

    fireEvent.click(screen.getByRole('button', { name: '4 Bars' }));
    expect(onChangeZoom).toHaveBeenCalledWith('4bars');

    fireEvent.change(screen.getByLabelText('Staff Clef'), { target: { value: 'bass' } });
    expect(onChangeClef).toHaveBeenCalledWith('bass');

    fireEvent.click(screen.getByRole('button', { name: 'Import' }));
    expect(onOpenImport).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Export SVG' }));
    expect(onExportSvg).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'JSON Receipt' }));
    expect(onExportJson).toHaveBeenCalledTimes(1);
  });

  it('shows Pause aria-label when isPlaying is true', () => {
    const { score, bijection } = createFixtureScoreAndBijection();
    render(
      <TransportBar
        score={score}
        bijection={bijection}
        isPlaying={true}
        playbackTimeStore={createPlaybackTimeStore(0)}
        playbackRate={1}
        zoom="8bars"
        clef="treble"
        onTogglePlay={vi.fn()}
        onStop={vi.fn()}
        onChangeRate={vi.fn()}
        onChangeZoom={vi.fn()}
        onChangeClef={vi.fn()}
        onExportSvg={vi.fn()}
        onExportJson={vi.fn()}
        onOpenImport={vi.fn()}
      />,
    );
    expect(screen.getByRole('button', { name: 'Pause playback' })).toBeInTheDocument();
  });
});
