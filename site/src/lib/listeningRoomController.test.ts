import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  formatListeningTime,
  initAllListeningRooms,
  initListeningRoom,
  STEM_LABELS,
  type ListeningRoomTrack,
} from './listeningRoomController';

const TRACKS: ListeningRoomTrack[] = [
  {
    id: '001',
    slug: 'amazing-grace',
    title: 'Amazing Grace (New Britain)',
    subtitle: 'Bel Canto 3/4 Standard',
    kind: 'Standard',
    key: 'Db Major',
    meter: '3/4',
    bpm: 72,
    singer: 'Celeste',
    engine: 'SemBridge v4.1',
    license: 'Public Domain + MIT',
    verdictNote: 'Studio-ready legato with clean vibrato bloom.',
    patterns: ['PAT-001', 'PAT-030'],
    audio: { durationSec: 120, peakDbfs: -1.12, crestDb: 12.4, clippedSamples: 0 },
    scorecard: {
      overallVerdict: 'STUDIO_READY',
      compositeScore: 93.4,
      glitchHealth: 98.0,
      vibratoScore: 91.5,
      expressionScore: 89.2,
      glitchFailCount: 0,
      glitchWarnCount: 1,
      cppsMedianDb: 14.35,
      vibratoRateHz: 5.5,
      vibratoExtentCents: 28.4,
      expressionVerdict: 'EXPRESSIVE',
      glareToWarmthDb: -8.2,
      mixPocketVerdict: 'LOCKED',
      mixPocketDeltaDb: 1.4,
      actionItems: ['Verify breath decay before verse 2.'],
    },
    lyricsPreview: ['Amazing grace, how sweet the sound', 'That saved a wretch like me'],
    stems: {
      fullMix: '/media/amazing-grace/full_mix.mp3',
      dryVocal: '/media/amazing-grace/dry_vocal.mp3',
      backingDuo: '/media/amazing-grace/backing_duo.mp3',
    },
    spectrogram: '/media/amazing-grace/spectrogram.png',
    scorescopeUrl: '/scorescope/?showcase=amazing-grace',
  },
  {
    id: '002',
    slug: 'wayfaring-stranger',
    title: 'Wayfaring Stranger',
    subtitle: 'Dorian Acoustic Ballad',
    kind: 'Ballad',
    key: 'D minor',
    meter: '4/4',
    bpm: 64,
    singer: 'Solomon',
    engine: 'SoulX-SVC',
    license: 'Public Domain',
    verdictNote: 'Dry vocal audited with zero remediation items.',
    patterns: ['PAT-012'],
    audio: { durationSec: 95, peakDbfs: -2.05, crestDb: 14.1, clippedSamples: 0 },
    scorecard: {
      overallVerdict: 'NEEDS_POLISH',
      compositeScore: 82.0,
      glitchHealth: 86.0,
      vibratoScore: 79.0,
      expressionScore: 80.5,
      glitchFailCount: 1,
      glitchWarnCount: 2,
      cppsMedianDb: 12.1,
      vibratoRateHz: 5.1,
      vibratoExtentCents: 22.0,
      expressionVerdict: 'STEADY',
      glareToWarmthDb: -6.5,
      mixPocketVerdict: null,
      mixPocketDeltaDb: null,
      actionItems: [],
    },
    lyricsPreview: ['I am a poor wayfaring stranger'],
    stems: {
      fullMix: '/media/wayfaring-stranger/full_mix.mp3',
      dryVocal: '/media/wayfaring-stranger/dry_vocal.mp3',
      backingDuo: '/media/wayfaring-stranger/backing_duo.mp3',
    },
    spectrogram: '/media/wayfaring-stranger/spectrogram.png',
    scorescopeUrl: '/scorescope/?showcase=wayfaring-stranger',
  },
];

function mountListeningRoomDom(initialTrack = '001'): HTMLElement {
  const initial = TRACKS.find((t) => t.id === initialTrack) ?? TRACKS[0];
  document.body.innerHTML = `
    <div class="vlr-shell" data-vlr-root="vlr-test" data-initial-track="${initial.id}">
      <script type="application/json" data-vlr-tracks>${JSON.stringify(TRACKS)}</script>
      <button type="button" class="vlr-track-btn is-active" data-track-btn="001" aria-pressed="true">001</button>
      <button type="button" class="vlr-track-btn" data-track-btn="002" aria-pressed="false">002</button>
      <span data-vlr-kind>${initial.kind}</span>
      <span data-vlr-key></span>
      <span data-vlr-verdict></span>
      <h2 data-vlr-title>${initial.title}</h2>
      <p data-vlr-subtitle></p>
      <p data-vlr-singer></p>
      <button type="button" class="vlr-stem-btn is-active" data-stem-btn="fullMix" aria-pressed="true">Full Mix</button>
      <button type="button" class="vlr-stem-btn" data-stem-btn="dryVocal" aria-pressed="false">Dry Vocal</button>
      <button type="button" class="vlr-stem-btn" data-stem-btn="backingDuo" aria-pressed="false">Backing Duo</button>
      <a data-vlr-scorescope href="${initial.scorescopeUrl}">ScoreScope</a>
      <audio data-vlr-audio src="${initial.stems.fullMix}"></audio>
      <button type="button" data-vlr-play aria-label="Play track">
        <span data-vlr-play-icon>▶</span>
        <span data-vlr-play-label>Play</span>
      </button>
      <button type="button" data-vlr-skip="-15">-15s</button>
      <button type="button" data-vlr-skip="15">+15s</button>
      <input type="range" data-vlr-seek min="0" max="${initial.audio.durationSec}" step="0.1" value="0" />
      <span data-vlr-cur>0:00</span>
      <span data-vlr-stem-caption>${STEM_LABELS.fullMix}</span>
      <span data-vlr-dur>2:00</span>
      <button type="button" data-vlr-mute aria-label="Vol, mute audio" aria-pressed="false">Vol</button>
      <input type="range" data-vlr-vol min="0" max="1" step="0.02" value="0.92" />
      <strong data-vstat="vibrato"></strong>
      <strong data-vstat="expression"></strong>
      <strong data-vstat="glitch"></strong>
      <strong data-vstat="cpps"></strong>
      <strong data-vstat="pocket"></strong>
      <strong data-vstat="audio"></strong>
      <button type="button" role="tab" class="vlr-tab is-active" aria-selected="true" tabindex="0" data-vlr-tab="spec">Spec</button>
      <button type="button" role="tab" class="vlr-tab" aria-selected="false" tabindex="-1" data-vlr-tab="notes">Notes</button>
      <button type="button" role="tab" class="vlr-tab" aria-selected="false" tabindex="-1" data-vlr-tab="lyrics">Lyrics</button>
      <div data-vlr-panel="spec">
        <div data-vlr-spec-stage>
          <img data-vlr-spec-img src="${initial.spectrogram}" alt="" />
          <div data-vlr-playhead style="left:0%"></div>
        </div>
      </div>
      <div data-vlr-panel="notes" hidden>
        <p data-vlr-note></p>
        <div data-vlr-patterns></div>
        <ul data-vlr-actions></ul>
      </div>
      <div data-vlr-panel="lyrics" hidden>
        <div data-vlr-lyrics></div>
        <p data-vlr-license></p>
      </div>
      <div data-vlr-status></div>
    </div>
  `;
  return document.querySelector<HTMLElement>('[data-vlr-root]')!;
}

function instrumentAudioElement(audio: HTMLAudioElement, initialDuration = 120) {
  let paused = true;
  let ended = false;
  let duration = initialDuration;
  let currentTime = 0;

  Object.defineProperty(audio, 'paused', {
    configurable: true,
    get: () => paused,
  });
  Object.defineProperty(audio, 'ended', {
    configurable: true,
    get: () => ended,
  });
  Object.defineProperty(audio, 'duration', {
    configurable: true,
    get: () => duration,
    set: (v: number) => {
      duration = v;
    },
  });
  Object.defineProperty(audio, 'currentTime', {
    configurable: true,
    get: () => currentTime,
    set: (v: number) => {
      currentTime = v;
    },
  });

  const playSpy = vi.spyOn(audio, 'play').mockImplementation(() => {
    paused = false;
    ended = false;
    audio.dispatchEvent(new Event('play'));
    return Promise.resolve();
  });
  const pauseSpy = vi.spyOn(audio, 'pause').mockImplementation(() => {
    paused = true;
    audio.dispatchEvent(new Event('pause'));
  });

  return {
    playSpy,
    pauseSpy,
    setEnded(v: boolean) {
      ended = v;
    },
    setDuration(v: number) {
      duration = v;
    },
  };
}

describe('listeningRoomController', () => {
  beforeEach(() => {
    window.history.replaceState({}, '', '/listen/');
  });

  afterEach(() => {
    document.body.innerHTML = '';
    vi.restoreAllMocks();
  });

  it('formats listening timestamps cleanly', () => {
    expect(formatListeningTime(0)).toBe('0:00');
    expect(formatListeningTime(-5)).toBe('0:00');
    expect(formatListeningTime(65.9)).toBe('1:05');
    expect(formatListeningTime(125)).toBe('2:05');
  });

  it('hydrates initial track from ?track= query parameter', () => {
    window.history.replaceState({}, '', '/listen/?track=wayfaring-stranger');
    const root = mountListeningRoomDom('001');
    const audio = root.querySelector<HTMLAudioElement>('[data-vlr-audio]')!;
    instrumentAudioElement(audio);

    expect(initAllListeningRooms()).toBe(1);
    expect(root.querySelector('[data-vlr-title]')?.textContent).toBe('Wayfaring Stranger');
    expect(root.querySelector('[data-vstat="pocket"]')?.textContent).toBe('Dry vocal audited');
    expect(root.querySelector('[data-vlr-actions]')?.textContent).toContain(
      'No open scorecard remediation items',
    );
  });

  it('switches tracks, updates DOM telemetry/metadata, announces status, and syncs URL query', () => {
    const root = mountListeningRoomDom('001');
    const audio = root.querySelector<HTMLAudioElement>('[data-vlr-audio]')!;
    const media = instrumentAudioElement(audio);
    expect(initListeningRoom(root)).toBe(true);

    // Start playing track 001 so switching to 002 autoplays
    root.querySelector<HTMLButtonElement>('[data-vlr-play]')!.click();
    expect(media.playSpy).toHaveBeenCalledTimes(1);

    const btn002 = root.querySelector<HTMLButtonElement>('[data-track-btn="002"]')!;
    btn002.click();

    expect(btn002.classList.contains('is-active')).toBe(true);
    expect(btn002.getAttribute('aria-pressed')).toBe('true');
    expect(root.querySelector('[data-track-btn="001"]')?.getAttribute('aria-pressed')).toBe('false');
    expect(root.querySelector('[data-vlr-title]')?.textContent).toBe('Wayfaring Stranger');
    expect(root.querySelector('[data-vlr-scorescope]')?.getAttribute('href')).toBe(
      '/scorescope/?showcase=wayfaring-stranger',
    );
    expect(root.querySelector<HTMLImageElement>('[data-vlr-spec-img]')?.getAttribute('src')).toBe(
      '/media/wayfaring-stranger/spectrogram.png',
    );
    expect(root.querySelector('[data-vlr-patterns]')?.textContent).toBe('PAT-012');
    expect(root.querySelector('[data-vlr-lyrics]')?.textContent).toContain('wayfaring stranger');
    expect(root.querySelector('[data-vlr-license]')?.textContent).toContain('Public Domain');
    expect(root.querySelector('[data-vlr-status]')?.textContent).toBe(
      'Selected track 002: Wayfaring Stranger',
    );
    expect(new URLSearchParams(window.location.search).get('track')).toBe('002');
    expect(media.playSpy).toHaveBeenCalledTimes(2);
  });

  it('switches stems while preserving playhead position and playback state', () => {
    const root = mountListeningRoomDom('001');
    const audio = root.querySelector<HTMLAudioElement>('[data-vlr-audio]')!;
    const media = instrumentAudioElement(audio, 120);
    initListeningRoom(root);

    root.querySelector<HTMLButtonElement>('[data-vlr-play]')!.click();
    audio.currentTime = 42.5;

    const dryBtn = root.querySelector<HTMLButtonElement>('[data-stem-btn="dryVocal"]')!;
    dryBtn.click();

    expect(dryBtn.classList.contains('is-active')).toBe(true);
    expect(dryBtn.getAttribute('aria-pressed')).toBe('true');
    expect(root.querySelector('[data-vlr-stem-caption]')?.textContent).toBe(STEM_LABELS.dryVocal);
    expect(audio.getAttribute('src')).toBe('/media/amazing-grace/dry_vocal.mp3');
    expect(root.querySelector('[data-vlr-status]')?.textContent).toContain('Switched stem to Dry Vocal');

    // Simulate metadata load on newly assigned stem src
    audio.currentTime = 0;
    audio.dispatchEvent(new Event('loadedmetadata'));
    expect(audio.currentTime).toBe(42.5);
    expect(media.playSpy).toHaveBeenCalledTimes(2);

    // Clicking the already active stem is a no-op
    dryBtn.click();
    expect(media.playSpy).toHaveBeenCalledTimes(2);
  });

  it('handles play/pause, skip clamping, seek input, mute toggle, volume unmute, and spectrogram scrubbing', () => {
    const root = mountListeningRoomDom('001');
    const audio = root.querySelector<HTMLAudioElement>('[data-vlr-audio]')!;
    const media = instrumentAudioElement(audio, 120);
    initListeningRoom(root);

    const playBtn = root.querySelector<HTMLButtonElement>('[data-vlr-play]')!;
    const seekInput = root.querySelector<HTMLInputElement>('[data-vlr-seek]')!;
    const muteBtn = root.querySelector<HTMLButtonElement>('[data-vlr-mute]')!;
    const volInput = root.querySelector<HTMLInputElement>('[data-vlr-vol]')!;
    const playhead = root.querySelector<HTMLElement>('[data-vlr-playhead]')!;
    const specStage = root.querySelector<HTMLElement>('[data-vlr-spec-stage]')!;

    // Play & pause UI sync
    playBtn.click();
    expect(playBtn.getAttribute('aria-label')).toBe('Pause track');
    expect(root.querySelector('[data-vlr-play-label]')?.textContent).toBe('Pause');
    playBtn.click();
    expect(media.pauseSpy).toHaveBeenCalledTimes(1);
    expect(playBtn.getAttribute('aria-label')).toBe('Play track');

    // Seek input and skip buttons
    seekInput.value = '30';
    seekInput.dispatchEvent(new Event('input'));
    expect(audio.currentTime).toBe(30);

    root.querySelector<HTMLButtonElement>('[data-vlr-skip="15"]')!.click();
    expect(audio.currentTime).toBe(45);

    root.querySelector<HTMLButtonElement>('[data-vlr-skip="-15"]')!.click();
    expect(audio.currentTime).toBe(30);

    // timeupdate updates readout and playhead percentage
    audio.dispatchEvent(new Event('timeupdate'));
    expect(root.querySelector('[data-vlr-cur]')?.textContent).toBe('0:30');
    expect(playhead.style.left).toBe('25%');

    // Mute toggle and raising volume unmutes automatically
    muteBtn.click();
    expect(audio.muted).toBe(true);
    expect(muteBtn.textContent).toBe('Muted');
    expect(muteBtn.getAttribute('aria-pressed')).toBe('true');

    volInput.value = '0.5';
    volInput.dispatchEvent(new Event('input'));
    expect(audio.volume).toBe(0.5);
    expect(audio.muted).toBe(false);
    expect(muteBtn.textContent).toBe('Vol');

    // Spectrogram click scrubbing seeks to proportional timestamp and plays
    vi.spyOn(specStage, 'getBoundingClientRect').mockReturnValue({
      left: 100,
      width: 400,
      top: 0,
      right: 500,
      bottom: 100,
      height: 100,
      x: 100,
      y: 0,
      toJSON: () => ({}),
    });
    specStage.dispatchEvent(new MouseEvent('click', { clientX: 300, bubbles: true }));
    expect(audio.currentTime).toBe(60);
    expect(media.playSpy).toHaveBeenCalled();

    // Ended event resets play UI
    media.setEnded(true);
    audio.dispatchEvent(new Event('ended'));
    expect(playBtn.getAttribute('aria-label')).toBe('Play track');
  });

  it('supports inspector tab clicks and keyboard navigation (ArrowRight, ArrowLeft, Home, End)', () => {
    const root = mountListeningRoomDom('001');
    const audio = root.querySelector<HTMLAudioElement>('[data-vlr-audio]')!;
    instrumentAudioElement(audio);
    initListeningRoom(root);

    const specTab = root.querySelector<HTMLButtonElement>('[data-vlr-tab="spec"]')!;
    const notesTab = root.querySelector<HTMLButtonElement>('[data-vlr-tab="notes"]')!;
    const lyricsTab = root.querySelector<HTMLButtonElement>('[data-vlr-tab="lyrics"]')!;
    const specPanel = root.querySelector<HTMLElement>('[data-vlr-panel="spec"]')!;
    const notesPanel = root.querySelector<HTMLElement>('[data-vlr-panel="notes"]')!;
    const lyricsPanel = root.querySelector<HTMLElement>('[data-vlr-panel="lyrics"]')!;

    specTab.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    expect(notesTab.getAttribute('aria-selected')).toBe('true');
    expect(notesPanel.hidden).toBe(false);
    expect(specPanel.hidden).toBe(true);

    notesTab.dispatchEvent(new KeyboardEvent('keydown', { key: 'End', bubbles: true }));
    expect(lyricsTab.getAttribute('aria-selected')).toBe('true');
    expect(lyricsPanel.hidden).toBe(false);

    lyricsTab.dispatchEvent(new KeyboardEvent('keydown', { key: 'Home', bubbles: true }));
    expect(specTab.getAttribute('aria-selected')).toBe('true');
    expect(specPanel.hidden).toBe(false);

    specTab.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }));
    expect(lyricsTab.getAttribute('aria-selected')).toBe('true');
  });

  it('returns false gracefully when required DOM elements are missing', () => {
    const empty = document.createElement('div');
    expect(initListeningRoom(empty)).toBe(false);
  });
});
