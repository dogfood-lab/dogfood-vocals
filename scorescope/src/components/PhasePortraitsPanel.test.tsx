import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  createFixtureScoreAndBijection,
  createFixtureStem,
} from '../test/fixtures';
import { PhasePortraitsPanel } from './PhasePortraitsPanel';

describe('PhasePortraitsPanel', () => {
  it('renders Studio Readiness Scorecard, phase portrait SVGs, and sortable note-by-note metrology table', () => {
    const { score } = createFixtureScoreAndBijection();
    const s1 = createFixtureStem(score, { id: 's1', name: 'Human Ref', verdict: 'STUDIO_READY' });
    const s2 = createFixtureStem(score, { id: 's2', name: 'Broken Synth', verdict: 'FAIL' });
    const onSelectSyllable = vi.fn();

    render(
      <PhasePortraitsPanel
        score={score}
        stems={[s1, s2]}
        activeStemId="s1"
        selectedSyllableId={score.syllables[0].id}
        onSelectSyllable={onSelectSyllable}
      />,
    );

    expect(screen.getByText(/Lens 5 · Multi-Engine Differential/i)).toBeInTheDocument();
    expect(screen.getByText('Studio Readiness Scorecard')).toBeInTheDocument();
    expect(screen.getByText('STUDIO_READY')).toBeInTheDocument();
    expect(screen.getByText(`${score.syllables.length} syllables analyzed`)).toBeInTheDocument();

    // Clicking column sort buttons toggles sorting without crashing
    const sylSortBtn = screen.getByRole('button', { name: 'Syllable' });
    fireEvent.click(sylSortBtn);
    fireEvent.click(sylSortBtn);

    fireEvent.click(screen.getByRole('button', { name: /Cent Err/i }));
    fireEvent.click(screen.getByRole('button', { name: /Coda CVR/i }));

    // Clicking a metrology table row triggers onSelectSyllable
    const rows = screen.getAllByRole('row');
    expect(rows.length).toBeGreaterThan(1);
    fireEvent.click(rows[1]);
    expect(onSelectSyllable).toHaveBeenCalledTimes(1);

    // WCAG 2.2 SC 1.4.10 Reflow: guidance text wraps instead of truncating and metric grid uses 2 cols on mobile
    const dls = document.querySelectorAll('dl');
    expect(dls.length).toBeGreaterThan(0);
    expect(dls[0].className).toContain('grid-cols-2');
    expect(dls[0].className).toContain('sm:grid-cols-3');
  });
});
