import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  buildMetrologyReceipt,
  exportHighResSvg,
  exportMetrologyReceiptJson,
  resolveSvgTokenVariables,
} from './exportUtils';
import { createFixtureScoreAndBijection, createFixtureStem } from '../test/fixtures';

describe('exportUtils', () => {
  const createdAnchors: HTMLAnchorElement[] = [];
  let createObjectURLSpy: ReturnType<typeof vi.fn>;
  let revokeObjectURLSpy: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.useFakeTimers();
    createdAnchors.length = 0;

    createObjectURLSpy = vi.fn().mockReturnValue('blob:mock-url');
    revokeObjectURLSpy = vi.fn();
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: createObjectURLSpy,
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: revokeObjectURLSpy,
    });

    const origCreateElement = document.createElement.bind(document);
    vi.spyOn(document, 'createElement').mockImplementation(((tagName: string, opts?: ElementCreationOptions) => {
      const el = origCreateElement(tagName, opts);
      if (tagName.toLowerCase() === 'a') {
        vi.spyOn(el as HTMLAnchorElement, 'click').mockImplementation(() => {});
        createdAnchors.push(el as HTMLAnchorElement);
      }
      return el;
    }) as typeof document.createElement);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('buildMetrologyReceipt rounds score duration and bijection anchors deterministically', () => {
    const { score, bijection } = createFixtureScoreAndBijection();
    score.totalDurationSec = 12.345678;
    bijection.anchors = [
      { phi: 1.23456, t: 0.987654, x: 123.4567, label: 'Bar 1' },
    ];
    const stem = createFixtureStem(score);

    const receipt = buildMetrologyReceipt(score, bijection, [stem]);

    expect(receipt.score.durationSec).toBe(12.346);
    expect(receipt.score.syllableCount).toBe(score.syllables.length);
    expect(receipt.bijectionAnchors[0]).toEqual({
      phi: 1.235,
      t: 0.9877,
      x: 123.46,
      label: 'Bar 1',
    });
    expect(receipt.stems).toHaveLength(1);
    expect(receipt.stems[0].id).toBe(stem.id);
  });

  it('exportMetrologyReceiptJson sanitizes filenames, triggers download, and revokes object URL', () => {
    const { score, bijection } = createFixtureScoreAndBijection();
    score.title = '  Amazing Grace!! (Db Major 3/4)  ';
    const stem = createFixtureStem(score);

    const receipt = exportMetrologyReceiptJson(score, bijection, [stem]);
    expect(receipt.score.title).toBe(score.title);
    expect(createObjectURLSpy).toHaveBeenCalledTimes(1);
    expect(createdAnchors).toHaveLength(1);
    expect(createdAnchors[0].download).toBe('amazing_grace_db_major_3_4_metrology_receipt.json');
    expect(createdAnchors[0].click).toHaveBeenCalledTimes(1);

    vi.advanceTimersByTime(1000);
    expect(revokeObjectURLSpy).toHaveBeenCalledWith('blob:mock-url');

    // Empty / punctuation-only title falls back to "scorescope"
    score.title = '!!!';
    exportMetrologyReceiptJson(score, bijection, [stem]);
    expect(createdAnchors[1].download).toBe('scorescope_metrology_receipt.json');
  });

  it('resolveSvgTokenVariables replaces CSS variable references and respects fallback hex', () => {
    expect(resolveSvgTokenVariables('<line stroke="var(--color-svg-axis)" />', '#abcdef')).toBe(
      '<line stroke="#abcdef" />',
    );
    expect(
      resolveSvgTokenVariables('<line stroke="var(--color-svg-axis, #111111)" />', '   '),
    ).toBe('<line stroke="#94a3b8" />');
  });

  it('exportHighResSvg handles null elements and exports serialized standalone SVG', () => {
    expect(exportHighResSvg(null, 'Anything')).toBe(false);

    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    line.setAttribute('stroke', 'var(--color-svg-axis)');
    svg.appendChild(line);

    vi.spyOn(window, 'getComputedStyle').mockReturnValue({
      getPropertyValue: (prop: string) => (prop === '--color-svg-axis' ? '#cbd5e1' : ''),
    } as CSSStyleDeclaration);

    const serializeSpy = vi
      .spyOn(XMLSerializer.prototype, 'serializeToString')
      .mockReturnValue('<svg xmlns="http://www.w3.org/2000/svg"><line stroke="var(--color-svg-axis)"/></svg>');

    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((blob: Blob) => {
      capturedBlob = blob;
      return 'blob:svg-url';
    });

    const ok = exportHighResSvg(svg, 'My Stage / Take #1');
    expect(ok).toBe(true);
    expect(serializeSpy).toHaveBeenCalledTimes(1);
    expect(createdAnchors[0].download).toBe('my_stage_take_1_stage.svg');
    expect(capturedBlob).not.toBeNull();

    vi.advanceTimersByTime(1000);
    expect(revokeObjectURLSpy).toHaveBeenCalledWith('blob:svg-url');
  });
});
