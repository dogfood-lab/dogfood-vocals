export type StemKey = 'fullMix' | 'dryVocal' | 'backingDuo';

export interface ListeningRoomTrack {
  id: string;
  slug: string;
  title: string;
  subtitle: string;
  kind: string;
  key: string;
  meter: string;
  bpm: number;
  singer: string;
  engine: string;
  license: string;
  verdictNote: string;
  patterns: string[];
  audio: {
    durationSec: number;
    peakDbfs: number;
    crestDb: number;
    clippedSamples: number;
  };
  scorecard: {
    overallVerdict: string;
    compositeScore: number;
    glitchHealth: number;
    vibratoScore: number;
    expressionScore: number;
    glitchFailCount: number;
    glitchWarnCount: number;
    cppsMedianDb: number;
    vibratoRateHz: number;
    vibratoExtentCents: number;
    expressionVerdict: string;
    glareToWarmthDb: number;
    mixPocketVerdict: string | null;
    mixPocketDeltaDb: number | null;
    actionItems: string[];
  };
  lyricsPreview: string[];
  stems: Record<StemKey, string>;
  spectrogram: string | null;
  scorescopeUrl: string;
}

export const STEM_LABELS: Record<StemKey, string> = {
  fullMix: 'Full Studio Mix · 44.1 kHz',
  dryVocal: 'Isolated Dry Vocal Stem · Audited by vocal-critic',
  backingDuo: 'Acoustic Salamander Piano + Upright Bass Duo',
};

export function formatListeningTime(sec: number): string {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, '0')}`;
}

export function initListeningRoom(root: HTMLElement): boolean {
  const dataEl = root.querySelector<HTMLScriptElement>('script[data-vlr-tracks]');
  if (!dataEl?.textContent) return false;
  const tracks = JSON.parse(dataEl.textContent) as ListeningRoomTrack[];
  if (tracks.length === 0) return false;

  const audio = root.querySelector<HTMLAudioElement>('[data-vlr-audio]');
  const playBtn = root.querySelector<HTMLButtonElement>('[data-vlr-play]');
  const playIcon = root.querySelector<HTMLElement>('[data-vlr-play-icon]');
  const playLabel = root.querySelector<HTMLElement>('[data-vlr-play-label]');
  const seekInput = root.querySelector<HTMLInputElement>('[data-vlr-seek]');
  const curEl = root.querySelector<HTMLElement>('[data-vlr-cur]');
  const durEl = root.querySelector<HTMLElement>('[data-vlr-dur]');
  const stemCapEl = root.querySelector<HTMLElement>('[data-vlr-stem-caption]');
  const muteBtn = root.querySelector<HTMLButtonElement>('[data-vlr-mute]');
  const volInput = root.querySelector<HTMLInputElement>('[data-vlr-vol]');
  const playhead = root.querySelector<HTMLElement>('[data-vlr-playhead]');
  const specStage = root.querySelector<HTMLElement>('[data-vlr-spec-stage]');
  const statusEl = root.querySelector<HTMLElement>('[data-vlr-status]');
  if (!audio || !playBtn || !seekInput) return false;

  const announce = (msg: string) => {
    if (statusEl) statusEl.textContent = msg;
  };

  let currentTrack = tracks.find((t) => t.id === root.dataset.initialTrack) ?? tracks[0];
  let currentStem: StemKey = 'fullMix';

  const syncPlayUi = () => {
    const playing = !audio.paused && !audio.ended;
    if (playIcon) playIcon.textContent = playing ? '❚❚' : '▶';
    if (playLabel) playLabel.textContent = playing ? 'Pause' : 'Play';
    playBtn.setAttribute('aria-label', playing ? 'Pause track' : 'Play track');
  };

  const renderTrack = (track: ListeningRoomTrack, autoplay = false) => {
    currentTrack = track;

    root.querySelectorAll<HTMLButtonElement>('[data-track-btn]').forEach((b) => {
      const active = b.dataset.trackBtn === track.id;
      b.classList.toggle('is-active', active);
      b.setAttribute('aria-pressed', active ? 'true' : 'false');
    });

    const setText = (sel: string, txt: string) => {
      const el = root.querySelector<HTMLElement>(sel);
      if (el) el.textContent = txt;
    };
    setText('[data-vlr-kind]', track.kind);
    setText('[data-vlr-key]', `${track.key} · ${track.meter} · ${track.bpm} BPM`);
    setText(
      '[data-vlr-verdict]',
      `Scorecard ${track.scorecard.compositeScore.toFixed(1)}/100 (${track.scorecard.overallVerdict})`,
    );
    setText('[data-vlr-title]', track.title);
    setText('[data-vlr-subtitle]', track.subtitle);
    setText('[data-vlr-singer]', `${track.singer} · ${track.engine}`);
    setText(
      '[data-vstat="vibrato"]',
      `${track.scorecard.vibratoScore.toFixed(1)}/100 · ${track.scorecard.vibratoExtentCents.toFixed(1)}c @ ${track.scorecard.vibratoRateHz.toFixed(2)} Hz`,
    );
    setText(
      '[data-vstat="expression"]',
      `${track.scorecard.expressionScore.toFixed(1)}/100 · ${track.scorecard.expressionVerdict}`,
    );
    setText(
      '[data-vstat="glitch"]',
      `${track.scorecard.glitchHealth.toFixed(1)}/100 · ${track.scorecard.glitchFailCount} FAIL / ${track.scorecard.glitchWarnCount} WARN`,
    );
    setText(
      '[data-vstat="cpps"]',
      `${track.scorecard.cppsMedianDb.toFixed(2)} dB CPPS · ${track.scorecard.glareToWarmthDb.toFixed(1)} dB glare`,
    );
    setText(
      '[data-vstat="pocket"]',
      track.scorecard.mixPocketVerdict
        ? `${track.scorecard.mixPocketVerdict} (${track.scorecard.mixPocketDeltaDb !== null ? `${track.scorecard.mixPocketDeltaDb >= 0 ? '+' : ''}${track.scorecard.mixPocketDeltaDb.toFixed(1)} dB` : 'n/a'})`
        : 'Dry vocal audited',
    );
    setText(
      '[data-vstat="audio"]',
      `${track.audio.peakDbfs.toFixed(2)} dBFS · ${track.audio.crestDb.toFixed(1)} dB crest · ${track.audio.clippedSamples} clips`,
    );
    setText('[data-vlr-note]', track.verdictNote);

    const ssLink = root.querySelector<HTMLAnchorElement>('[data-vlr-scorescope]');
    if (ssLink) ssLink.href = track.scorescopeUrl;

    const specImg = root.querySelector<HTMLImageElement>('[data-vlr-spec-img]');
    if (specImg && track.spectrogram) {
      specImg.src = track.spectrogram;
      specImg.alt = `Log-frequency Magma spectrogram for ${track.title}`;
    }

    const patEl = root.querySelector<HTMLElement>('[data-vlr-patterns]');
    if (patEl) {
      patEl.innerHTML = '';
      for (const p of track.patterns) {
        const sp = document.createElement('span');
        sp.className = 'vlr-pat-chip';
        sp.textContent = p;
        patEl.append(sp);
      }
    }

    const actEl = root.querySelector<HTMLElement>('[data-vlr-actions]');
    if (actEl) {
      actEl.innerHTML = '';
      const list =
        track.scorecard.actionItems.length > 0
          ? track.scorecard.actionItems
          : ['No open scorecard remediation items on this render.'];
      for (const line of list) {
        const li = document.createElement('li');
        li.textContent = line;
        actEl.append(li);
      }
    }

    const lyrEl = root.querySelector<HTMLElement>('[data-vlr-lyrics]');
    if (lyrEl) {
      lyrEl.innerHTML = '';
      for (const line of track.lyricsPreview) {
        const p = document.createElement('p');
        p.textContent = line;
        lyrEl.append(p);
      }
    }

    const licEl = root.querySelector<HTMLElement>('[data-vlr-license]');
    if (licEl) {
      licEl.innerHTML = '';
      const strong = document.createElement('strong');
      strong.textContent = 'Open License Chain: ';
      licEl.append(strong, document.createTextNode(track.license));
    }

    audio.src = track.stems[currentStem];
    audio.setAttribute('aria-label', `Audio player for ${track.title}`);
    seekInput.max = String(Math.max(1, Math.round(track.audio.durationSec)));
    seekInput.value = '0';
    if (curEl) curEl.textContent = '0:00';
    if (durEl) durEl.textContent = formatListeningTime(track.audio.durationSec);
    if (stemCapEl) stemCapEl.textContent = STEM_LABELS[currentStem];
    if (playhead) playhead.style.left = '0%';

    if (autoplay) audio.play().catch(() => {});
    else syncPlayUi();
  };

  const params = new URLSearchParams(window.location.search);
  const qTrack = params.get('track');
  if (qTrack) {
    const matched = tracks.find((t) => t.id === qTrack || t.slug === qTrack);
    if (matched && matched.id !== currentTrack.id) renderTrack(matched, false);
  }

  root.querySelectorAll<HTMLButtonElement>('[data-track-btn]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const found = tracks.find((t) => t.id === btn.dataset.trackBtn);
      if (!found) return;
      const wasPlaying = !audio.paused;
      renderTrack(found, wasPlaying);
      announce(`Selected track ${found.id}: ${found.title}`);
      try {
        const url = new URL(window.location.href);
        url.searchParams.set('track', found.id);
        window.history.replaceState({}, '', url);
      } catch {
        // Ignore history restriction errors in opaque origins
      }
    });
  });

  root.querySelectorAll<HTMLButtonElement>('[data-stem-btn]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const key = btn.dataset.stemBtn as StemKey;
      if (key === currentStem) return;
      const pos = audio.currentTime;
      const wasPlaying = !audio.paused;
      currentStem = key;
      root.querySelectorAll<HTMLButtonElement>('[data-stem-btn]').forEach((b) => {
        const active = b.dataset.stemBtn === key;
        b.classList.toggle('is-active', active);
        b.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
      if (stemCapEl) stemCapEl.textContent = STEM_LABELS[key];
      announce(`Switched stem to ${btn.textContent?.trim() ?? key} for ${currentTrack.title}`);
      audio.src = currentTrack.stems[key];
      audio.addEventListener(
        'loadedmetadata',
        () => {
          audio.currentTime = Math.min(pos, audio.duration || pos);
          if (wasPlaying) audio.play().catch(() => {});
        },
        { once: true },
      );
    });
  });

  playBtn.addEventListener('click', () => {
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  });

  root.querySelectorAll<HTMLButtonElement>('[data-vlr-skip]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const delta = Number(btn.dataset.vlrSkip ?? '0');
      const dur = Number.isFinite(audio.duration) ? audio.duration : currentTrack.audio.durationSec;
      audio.currentTime = Math.max(0, Math.min(dur, audio.currentTime + delta));
    });
  });

  seekInput.addEventListener('input', () => {
    audio.currentTime = Number(seekInput.value);
  });

  const syncMuteUi = () => {
    if (!muteBtn) return;
    const muted = audio.muted;
    muteBtn.setAttribute('aria-pressed', muted ? 'true' : 'false');
    muteBtn.textContent = muted ? 'Muted' : 'Vol';
    muteBtn.setAttribute('aria-label', muted ? 'Muted, unmute audio' : 'Vol, mute audio');
  };

  if (volInput) {
    audio.volume = Number(volInput.value);
    volInput.addEventListener('input', () => {
      audio.volume = Number(volInput.value);
      if (audio.muted && audio.volume > 0) {
        audio.muted = false;
        syncMuteUi();
      }
    });
  }

  muteBtn?.addEventListener('click', () => {
    audio.muted = !audio.muted;
    syncMuteUi();
  });

  specStage?.addEventListener('click', (ev) => {
    const rect = specStage.getBoundingClientRect();
    if (rect.width <= 0) return;
    const frac = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
    const dur =
      Number.isFinite(audio.duration) && audio.duration > 0
        ? audio.duration
        : currentTrack.audio.durationSec;
    audio.currentTime = frac * dur;
    audio.play().catch(() => {});
  });

  audio.addEventListener('play', syncPlayUi);
  audio.addEventListener('pause', syncPlayUi);
  audio.addEventListener('ended', syncPlayUi);
  audio.addEventListener('loadedmetadata', () => {
    if (Number.isFinite(audio.duration) && audio.duration > 0) {
      seekInput.max = String(audio.duration);
      if (durEl) durEl.textContent = formatListeningTime(audio.duration);
    }
  });
  audio.addEventListener('timeupdate', () => {
    const dur =
      Number.isFinite(audio.duration) && audio.duration > 0
        ? audio.duration
        : currentTrack.audio.durationSec;
    seekInput.value = String(audio.currentTime);
    if (curEl) curEl.textContent = formatListeningTime(audio.currentTime);
    if (playhead && dur > 0) playhead.style.left = `${Math.min(100, (audio.currentTime / dur) * 100)}%`;
  });

  const tabs = Array.from(root.querySelectorAll<HTMLButtonElement>('[data-vlr-tab]'));
  const activateTab = (tab: HTMLButtonElement, moveFocus = false) => {
    const key = tab.dataset.vlrTab;
    tabs.forEach((t) => {
      const active = t.dataset.vlrTab === key;
      t.classList.toggle('is-active', active);
      t.setAttribute('aria-selected', active ? 'true' : 'false');
      t.tabIndex = active ? 0 : -1;
    });
    root.querySelectorAll<HTMLElement>('[data-vlr-panel]').forEach((p) => {
      p.hidden = p.dataset.vlrPanel !== key;
    });
    if (moveFocus) tab.focus();
  };

  tabs.forEach((tab, idx) => {
    tab.addEventListener('click', () => activateTab(tab, false));
    tab.addEventListener('keydown', (ev) => {
      let nextIdx: number | null = null;
      if (ev.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
      else if (ev.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (ev.key === 'Home') nextIdx = 0;
      else if (ev.key === 'End') nextIdx = tabs.length - 1;
      if (nextIdx !== null) {
        ev.preventDefault();
        activateTab(tabs[nextIdx], true);
      }
    });
  });

  return true;
}

export function initAllListeningRooms(doc: ParentNode = document): number {
  let count = 0;
  doc.querySelectorAll<HTMLElement>('[data-vlr-root]').forEach((root) => {
    if (initListeningRoom(root)) count += 1;
  });
  return count;
}
