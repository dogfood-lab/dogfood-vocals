import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  createFixtureScoreAndBijection,
  createFixtureStem,
  DEFAULT_LENSES,
} from '../test/fixtures';
import { ControlSidebar } from './ControlSidebar';

describe('ControlSidebar', () => {
  it('renders stem deck, backing controls, lens toggles, and notehead metrology inspector', () => {
    const { score } = createFixtureScoreAndBijection();
    const s1 = createFixtureStem(score, { id: 's1', name: 'Human Ref' });
    const s2 = createFixtureStem(score, { id: 's2', name: 'Synthetic Ref', muted: true });

    const onSelectActiveStem = vi.fn();
    const onToggleStemVisible = vi.fn();
    const onToggleStemSolo = vi.fn();
    const onToggleStemMute = vi.fn();
    const onRemoveStem = vi.fn();
    const onToggleBacking = vi.fn();
    const onChangeBackingGain = vi.fn();
    const onToggleLens = vi.fn();
    const onOpenImport = vi.fn();

    render(
      <ControlSidebar
        score={score}
        stems={[s1, s2]}
        activeStemId="s1"
        selectedSyllableId={score.syllables[0].id}
        lenses={DEFAULT_LENSES}
        backingEnabled={true}
        backingGain={0.35}
        hasBacking={true}
        onSelectActiveStem={onSelectActiveStem}
        onToggleStemVisible={onToggleStemVisible}
        onToggleStemSolo={onToggleStemSolo}
        onToggleStemMute={onToggleStemMute}
        onRemoveStem={onRemoveStem}
        onToggleBacking={onToggleBacking}
        onChangeBackingGain={onChangeBackingGain}
        onToggleLens={onToggleLens}
        onOpenImport={onOpenImport}
      />,
    );

    expect(screen.getByText('Vocal Stems (2/4)')).toBeInTheDocument();
    expect(screen.getByText('Notehead Inspector')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Add Stem/i }));
    expect(onOpenImport).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Synthetic Ref' }));
    expect(onSelectActiveStem).toHaveBeenCalledWith('s2');

    const overlayToggle = screen.getByRole('button', { name: 'Toggle Human Ref overlay' });
    expect(overlayToggle).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(overlayToggle);
    expect(onToggleStemVisible).toHaveBeenCalledWith('s1');

    fireEvent.click(screen.getByRole('button', { name: 'Solo Human Ref' }));
    expect(onToggleStemSolo).toHaveBeenCalledWith('s1');

    fireEvent.click(screen.getByRole('button', { name: 'Mute Synthetic Ref' }));
    expect(onToggleStemMute).toHaveBeenCalledWith('s2');

    fireEvent.click(screen.getByRole('button', { name: 'Remove Synthetic Ref' }));
    expect(onRemoveStem).toHaveBeenCalledWith('s2');

    fireEvent.click(screen.getByRole('button', { name: /Backing Chords/i }));
    expect(onToggleBacking).toHaveBeenCalledTimes(1);

    fireEvent.change(screen.getByLabelText('Backing chords gain'), { target: { value: '0.6' } });
    expect(onChangeBackingGain).toHaveBeenCalledWith(0.6);

    fireEvent.click(screen.getByLabelText('1. Vernier Cent Strip (±100c)'));
    expect(onToggleLens).toHaveBeenCalledWith('lens1Vernier');
  });

  it('shows empty inspector prompt when no stems are loaded', () => {
    const { score } = createFixtureScoreAndBijection();
    render(
      <ControlSidebar
        score={score}
        stems={[]}
        activeStemId=""
        selectedSyllableId={null}
        lenses={DEFAULT_LENSES}
        backingEnabled={false}
        backingGain={0.35}
        hasBacking={false}
        onSelectActiveStem={vi.fn()}
        onToggleStemVisible={vi.fn()}
        onToggleStemSolo={vi.fn()}
        onToggleStemMute={vi.fn()}
        onRemoveStem={vi.fn()}
        onToggleBacking={vi.fn()}
        onChangeBackingGain={vi.fn()}
        onToggleLens={vi.fn()}
        onOpenImport={vi.fn()}
      />,
    );
    expect(screen.getByText(/Click any notehead on the score/i)).toBeInTheDocument();
  });
});
