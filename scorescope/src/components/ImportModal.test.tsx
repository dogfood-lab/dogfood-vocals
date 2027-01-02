import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ImportModal } from './ImportModal';

describe('ImportModal', () => {
  it('renders nothing when closed', () => {
    const { container } = render(
      <ImportModal
        isOpen={false}
        stemCount={1}
        errorMsg={null}
        isProcessing={false}
        onClose={vi.fn()}
        onImportScoreFile={vi.fn()}
        onImportAudioStem={vi.fn()}
      />,
    );
    expect(container.firstChild).toBeNull();
  });

  it('routes dropped score/audio files, rejects unsupported files, and closes dialog', async () => {
    const onClose = vi.fn();
    const onImportScoreFile = vi.fn().mockResolvedValue(undefined);
    const onImportAudioStem = vi.fn().mockResolvedValue(undefined);

    render(
      <ImportModal
        isOpen={true}
        stemCount={2}
        errorMsg={null}
        isProcessing={false}
        onClose={onClose}
        onImportScoreFile={onImportScoreFile}
        onImportAudioStem={onImportAudioStem}
      />,
    );

    expect(screen.getByRole('dialog')).toBeInTheDocument();

    const dropZone = screen.getByText(/Drag and drop score\.json/i).closest('div')!;
    const scoreFile = new File(['{}'], 'take.json', { type: 'application/json' });
    const wavFile = new File(['RIFF'], 'vocal.wav', { type: 'audio/wav' });
    const badFile = new File(['abc'], 'notes.txt', { type: 'text/plain' });

    fireEvent.dragOver(dropZone);
    fireEvent.drop(dropZone, {
      dataTransfer: { files: [scoreFile, wavFile, badFile] },
    });

    await waitFor(() => {
      expect(onImportScoreFile).toHaveBeenCalledWith(scoreFile);
      expect(onImportAudioStem).toHaveBeenCalledWith(wavFile, 'vocal');
      expect(screen.getByRole('alert')).toHaveTextContent('Unsupported file "notes.txt"');
    });

    fireEvent.click(screen.getByRole('button', { name: 'Close import dialog' }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('disables vocal stem button when stemCount reaches 4 and shows external errorMsg', () => {
    render(
      <ImportModal
        isOpen={true}
        stemCount={4}
        errorMsg="Maximum stems reached"
        isProcessing={false}
        onClose={vi.fn()}
        onImportScoreFile={vi.fn()}
        onImportAudioStem={vi.fn()}
      />,
    );

    expect(screen.getByRole('alert')).toHaveTextContent('Maximum stems reached');
    expect(screen.getByRole('button', { name: /Add Vocal Stem \(4\/4\)/i })).toBeDisabled();
  });

  it('restores focus to a visible fallback control when the triggering button is hidden on close', () => {
    const renderTree = (menuVisible: boolean, modalOpen: boolean) => (
      <div>
        <button type="button" aria-controls="mobile-primary-nav">
          Menu
        </button>
        <div style={{ display: menuVisible ? 'block' : 'none' }}>
          <button type="button">Mobile Import Trigger</button>
        </div>
        <ImportModal
          isOpen={modalOpen}
          stemCount={1}
          errorMsg={null}
          isProcessing={false}
          onClose={vi.fn()}
          onImportScoreFile={vi.fn()}
          onImportAudioStem={vi.fn()}
        />
      </div>
    );

    const { rerender } = render(renderTree(true, false));
    const menuBtn = screen.getByRole('button', { name: 'Menu' });
    const triggerBtn = screen.getByRole('button', { name: 'Mobile Import Trigger' });
    triggerBtn.focus();
    expect(document.activeElement).toBe(triggerBtn);

    // Open modal as the mobile menu hides the trigger button
    rerender(renderTree(false, true));
    // Close modal — focus must restore to the visible Menu fallback instead of document.body
    rerender(renderTree(false, false));

    expect(document.activeElement).toBe(menuBtn);
  });
});
