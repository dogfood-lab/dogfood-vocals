import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { TopBar } from './TopBar';

describe('TopBar', () => {
  it('renders navigation links and triggers callbacks for sections, import, benchmark, and live shootout', () => {
    const onLoadBenchmark = vi.fn();
    const onLoadLiveShootout = vi.fn();
    const onOpenImport = vi.fn();
    const onNavigateSection = vi.fn();

    render(
      <TopBar
        onLoadBenchmark={onLoadBenchmark}
        onLoadLiveShootout={onLoadLiveShootout}
        onOpenImport={onOpenImport}
        onNavigateSection={onNavigateSection}
        isAnalyzing={false}
      />,
    );

    fireEvent.click(screen.getByText('ScoreScope'));
    expect(onNavigateSection).toHaveBeenCalledWith('stage-section');

    fireEvent.click(screen.getAllByRole('button', { name: 'Phase Portraits' })[0]);
    expect(onNavigateSection).toHaveBeenCalledWith('portraits-section');

    fireEvent.click(screen.getAllByRole('button', { name: 'Metrology Table' })[0]);
    expect(onNavigateSection).toHaveBeenCalledWith('metrology-table-section');

    fireEvent.click(screen.getAllByRole('button', { name: 'Import Files' })[0]);
    expect(onOpenImport).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: /Load Live Engine Shootout/i }));
    expect(onLoadLiveShootout).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: /Calibration Benchmark/i }));
    expect(onLoadBenchmark).toHaveBeenCalledTimes(1);
  });

  it('disables quick-load buttons and displays analyzing state when isAnalyzing is true', () => {
    render(
      <TopBar
        onLoadBenchmark={vi.fn()}
        onLoadLiveShootout={vi.fn()}
        onOpenImport={vi.fn()}
        onNavigateSection={vi.fn()}
        isAnalyzing={true}
      />,
    );

    const liveBtn = screen.getByRole('button', { name: 'Analyzing Stems' });
    const benchBtn = screen.getByRole('button', { name: 'Analyzing PCM' });
    expect(liveBtn).toBeDisabled();
    expect(benchBtn).toBeDisabled();
    expect(liveBtn).toHaveTextContent('Analyzing Stems…');
    expect(benchBtn).toHaveTextContent('Analyzing PCM…');
  });

  it('moves focus back to the visible mobile menu toggle before opening Import from mobile nav', () => {
    const onOpenImport = vi.fn();
    render(
      <TopBar
        onLoadBenchmark={vi.fn()}
        onOpenImport={onOpenImport}
        onNavigateSection={vi.fn()}
        isAnalyzing={false}
      />,
    );

    const menuToggle = screen.getByRole('button', { name: 'Open navigation menu' });
    fireEvent.click(menuToggle);

    const mobileImportButtons = screen.getAllByRole('button', { name: 'Import Files' });
    const mobileImportBtn = mobileImportButtons[mobileImportButtons.length - 1];
    mobileImportBtn.focus();
    fireEvent.click(mobileImportBtn);

    expect(onOpenImport).toHaveBeenCalledTimes(1);
    expect(document.activeElement).toBe(menuToggle);
  });
});
