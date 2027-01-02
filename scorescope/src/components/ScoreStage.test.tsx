import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { createPlaybackTimeStore } from '../playbackTimeStore';
import {
  createFixtureScoreAndBijection,
  createFixtureStem,
  DEFAULT_LENSES,
} from '../test/fixtures';
import { ScoreStage } from './ScoreStage';

describe('ScoreStage', () => {
  it('renders synchronized SVG stage, updates hover probe readout, seeks on stage click, and selects noteheads', () => {
    const { score, bijection } = createFixtureScoreAndBijection();
    const stem = createFixtureStem(score);
    const playbackTimeStore = createPlaybackTimeStore(0);
    const svgRef = React.createRef<SVGSVGElement | null>();
    const onSelectSyllable = vi.fn();
    const onSeekTime = vi.fn();

    const { container } = render(
      <ScoreStage
        svgRef={svgRef}
        score={score}
        bijection={bijection}
        stems={[stem]}
        activeStemId={stem.id}
        clef="treble"
        lenses={DEFAULT_LENSES}
        playbackTimeStore={playbackTimeStore}
        selectedSyllableId={score.syllables[0].id}
        onSelectSyllable={onSelectSyllable}
        onSeekTime={onSeekTime}
      />,
    );

    const svg = svgRef.current ?? container.querySelector('svg')!;
    expect(svg).toBeInTheDocument();
    expect(screen.getByRole('slider', { name: 'Timeline Probe & Seek' })).toHaveAttribute('aria-valuetext');
    expect(screen.getByText(/Hover stage to probe/i)).toBeInTheDocument();

    vi.spyOn(svg, 'getBoundingClientRect').mockReturnValue({
      left: 0,
      top: 0,
      right: bijection.totalWidthPx,
      bottom: 800,
      width: bijection.totalWidthPx,
      height: 800,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });

    // Hovering updates the live probe readout
    const probeX = bijection.timeToX(score.syllables[1].start_sec + 0.05);
    fireEvent.mouseMove(svg, { clientX: probeX, clientY: 100 });
    expect(screen.queryByText(/Hover stage to probe/i)).not.toBeInTheDocument();
    expect(screen.getByText(/F0/)).toBeInTheDocument();

    // Clicking on the SVG stage seeks to the corresponding time
    fireEvent.click(svg, { clientX: probeX, clientY: 100 });
    expect(onSeekTime).toHaveBeenCalledTimes(1);

    // Leaving the SVG clears the hover probe readout
    fireEvent.mouseLeave(svg);
    expect(screen.getByText(/Hover stage to probe/i)).toBeInTheDocument();

    // Clicking a notehead selects its syllable
    const firstNotehead = container.querySelector('[role="button"]');
    expect(firstNotehead).not.toBeNull();
    fireEvent.click(firstNotehead!);
    expect(onSelectSyllable).toHaveBeenCalledTimes(1);

    // Imperative playbackTimeStore updates move playhead without throwing
    act(() => {
      playbackTimeStore.setTime(score.syllables[2].start_sec);
    });
  });

  it('respects toggled-off lenses by reducing rendered SVG height', () => {
    const { score, bijection } = createFixtureScoreAndBijection();
    const stem = createFixtureStem(score);
    const playbackTimeStore = createPlaybackTimeStore(0);

    const fullRef = React.createRef<SVGSVGElement | null>();
    const { unmount } = render(
      <ScoreStage
        svgRef={fullRef}
        score={score}
        bijection={bijection}
        stems={[stem]}
        activeStemId={stem.id}
        clef="bass"
        lenses={DEFAULT_LENSES}
        playbackTimeStore={playbackTimeStore}
        selectedSyllableId={null}
        onSelectSyllable={vi.fn()}
        onSeekTime={vi.fn()}
      />,
    );
    const fullHeight = Number(fullRef.current?.getAttribute('height') ?? '0');
    unmount();

    const minimalRef = React.createRef<SVGSVGElement | null>();
    render(
      <ScoreStage
        svgRef={minimalRef}
        score={score}
        bijection={bijection}
        stems={[stem]}
        activeStemId={stem.id}
        clef="treble8vb"
        lenses={{
          ...DEFAULT_LENSES,
          lens1Vernier: false,
          lens2Prosody: false,
          lens3Spectral: false,
          lens4Consonance: false,
        }}
        playbackTimeStore={playbackTimeStore}
        selectedSyllableId={null}
        onSelectSyllable={vi.fn()}
        onSeekTime={vi.fn()}
      />,
    );
    const minimalHeight = Number(minimalRef.current?.getAttribute('height') ?? '0');
    expect(minimalHeight).toBeGreaterThan(0);
    expect(minimalHeight).toBeLessThan(fullHeight);
  });
});
