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

    fireEvent.click(screen.getByRole('button', { name: 'Phase Portraits' }));
    expect(onNavigateSection).toHaveBeenCalledWith('portraits-section');

    fireEvent.click(screen.getByRole('button', { name: 'Metrology Table' }));
    expect(onNavigateSection).toHaveBeenCalledWith('metrology-table-section');

    fireEvent.click(screen.getByRole('button', { name: 'Import Files' }));
    expect(onOpenImport).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: /Load Live Multi-Engine/i }));
    expect(onLoadLiveShootout).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: /Load Built-In Calibration Benchmark/i }));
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

    const liveBtn = screen.getByRole('button', { name: /Load Live Multi-Engine/i });
    const benchBtn = screen.getByRole('button', { name: /Load Built-In Calibration Benchmark/i });
    expect(liveBtn).toBeDisabled();
    expect(benchBtn).toBeDisabled();
    expect(liveBtn).toHaveTextContent('Analyzing Stems…');
    expect(benchBtn).toHaveTextContent('Analyzing PCM…');
  });
});
