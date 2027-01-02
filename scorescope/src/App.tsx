/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ClefType,
  LensVisibility,
  ScoreData,
  StemTrack,
  SyllableNote,
  ZoomPreset,
} from './engine/types';
import {
  buildCalibrationBenchmarkScore,
  synthesizeCalibrationBenchmarkAudio,
} from './engine/benchmarkSynth';
import { buildBijectionMap } from './engine/bijection';
import {
  analyzeStemAudioAsync,
  disposeDspWorkerPool,
  isAbortError,
} from './engine/dspWorkerClient';
import { parseMusicXml, parseScoreJson } from './engine/parsers';
import { MultiStemAudioPlayer } from './engine/audioPlayer';
import {
  LoadSessionManager,
  STEM_PALETTE,
  loadLiveShootoutAssets,
  loadShowcaseAssets,
} from './engine/assetLoader';
import { exportHighResSvg, exportMetrologyReceiptJson } from './engine/exportUtils';
import { TopBar } from './components/TopBar';
import { TransportBar } from './components/TransportBar';
import { ControlSidebar } from './components/ControlSidebar';
import { ScoreStage } from './components/ScoreStage';
import { PhasePortraitsPanel } from './components/PhasePortraitsPanel';
import { ImportModal } from './components/ImportModal';
import { createPlaybackTimeStore, PlaybackTimeStore } from './playbackTimeStore';
export default function App() {
  const [score, setScore] = useState<ScoreData>(() => buildCalibrationBenchmarkScore());
  const [stems, setStems] = useState<StemTrack[]>([]);
  const [activeStemId, setActiveStemId] = useState<string>('');
  const [backingAudio, setBackingAudio] = useState<{
    samples: Float32Array;
    sampleRate: number;
  } | null>(null);
  const [backingEnabled, setBackingEnabled] = useState<boolean>(true);
  const [backingGain, setBackingGain] = useState<number>(0.35);
  const [zoom, setZoom] = useState<ZoomPreset>('8bars');
  const [clef, setClef] = useState<ClefType>('treble');
  const [playbackRate, setPlaybackRate] = useState<number>(1.0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [playbackTimeStore] = useState<PlaybackTimeStore>(() => createPlaybackTimeStore(0));
  const [selectedSyllableId, setSelectedSyllableId] = useState<string | null>('syl_4');
  const [lenses, setLenses] = useState<LensVisibility>({
    lens1Vernier: true,
    lens2Prosody: true,
    lens3Spectral: true,
    lens4Consonance: true,
    lens5Portraits: true,
    showJustIntonation: true,
    showStaffF0Overlay: true,
    showVibratoRibbon: true,
  });
  const [isAnalyzing, setIsAnalyzing] = useState<boolean>(true);
  const [importOpen, setImportOpen] = useState<boolean>(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [statusAnnouncement, setStatusAnnouncement] = useState<string>('');
  const svgRef = useRef<SVGSVGElement | null>(null);
  const playerRef = useRef<MultiStemAudioPlayer | null>(null);
  const rafRef = useRef<number | null>(null);
  const loadSessionRef = useRef<LoadSessionManager | null>(null);
  const stemImportAbortRef = useRef<AbortController | null>(null);
  if (!playerRef.current) {
    playerRef.current = new MultiStemAudioPlayer();
  }
  if (!loadSessionRef.current) {
    loadSessionRef.current = new LoadSessionManager();
  }
  // Exact Piecewise-Linear Score-to-Pixel Bijection
  const bijection = useMemo(() => buildBijectionMap(score, zoom, 1120), [score, zoom]);
  const showTransientNotice = useCallback((msg: string) => {
    setNotice(msg);
    setStatusAnnouncement(msg);
    window.setTimeout(() => {
      setNotice((prev) => (prev === msg ? null : prev));
    }, 3500);
  }, []);
  // Load Built-In Calibration Benchmark (Amazing Grace — Db Major 3/4) with real 44.1 kHz PCM + Web Worker DSP
  const loadCalibrationBenchmark = useCallback(() => {
    stemImportAbortRef.current?.abort();
    stemImportAbortRef.current = null;
    const session = loadSessionRef.current?.begin();
    if (!session) return;
    playerRef.current?.stop();
    setIsPlaying(false);
    playbackTimeStore.setTime(0);
    setIsAnalyzing(true);
    setImportError(null);
    setStatusAnnouncement('Analyzing calibration benchmark PCM audio…');
    // Yield one animation frame so analyzing state paints cleanly
    session.setTimer(() => {
      void (async () => {
        if (!session.isCurrent()) return;
        try {
          const benchScore = buildCalibrationBenchmarkScore();
          const { humanSamples, syntheticSamples, backingSamples, sampleRate } =
            synthesizeCalibrationBenchmarkAudio(benchScore, 44100);
          const [humanAnalysis, synthAnalysis] = await Promise.all([
            analyzeStemAudioAsync('stem_human', humanSamples, sampleRate, benchScore, session.signal),
            analyzeStemAudioAsync('stem_synth', syntheticSamples, sampleRate, benchScore, session.signal),
          ]);
          if (!session.isCurrent()) return;
          const benchStems: StemTrack[] = [
            {
              id: 'stem_human',
              name: 'Coupled Human-Physics Ref',
              color: STEM_PALETTE[0],
              visible: true,
              muted: false,
              solo: false,
              gain: 0.9,
              samples: humanSamples,
              sampleRate,
              analysis: humanAnalysis,
            },
            {
              id: 'stem_synth',
              name: 'Dead-Flat Top-Hat Synthetic',
              color: STEM_PALETTE[1],
              visible: true,
              muted: true,
              solo: false,
              gain: 0.85,
              samples: syntheticSamples,
              sampleRate,
              analysis: synthAnalysis,
            },
          ];
          setScore(benchScore);
          setStems(benchStems);
          setActiveStemId('stem_human');
          setBackingAudio({ samples: backingSamples, sampleRate });
          setSelectedSyllableId(benchScore.syllables[4]?.id ?? benchScore.syllables[0]?.id ?? null);
          setIsAnalyzing(false);
          setStatusAnnouncement(
            `Calibration benchmark ready: ${benchScore.title} (${benchStems.length} vocal stems analyzed).`
          );
        } catch (err) {
          if (!session.isCurrent() || isAbortError(err)) return;
          setImportError((err as Error).message || 'Calibration benchmark analysis failed.');
          setIsAnalyzing(false);
        }
      })();
    }, 20);
  }, [playbackTimeStore]);
  // Load Live Multi-Engine Amazing Grace Shootout Stems directly from Studio Review Server (../engines/)
  const loadLiveEngineShootout = useCallback(async () => {
    const player = playerRef.current;
    const sessionManager = loadSessionRef.current;
    if (!player || !sessionManager) return;
    stemImportAbortRef.current?.abort();
    stemImportAbortRef.current = null;
    const session = sessionManager.begin();
    player.stop();
    setIsPlaying(false);
    playbackTimeStore.setTime(0);
    setIsAnalyzing(true);
    setImportError(null);
    setStatusAnnouncement('Analyzing live engine shootout stems…');
    try {
      const loaded = await loadLiveShootoutAssets(
        {
          decodeAudio: (file) => player.decodeAudioFile(file),
        },
        session.signal
      );
      if (!session.isCurrent()) return;
      setScore(loaded.score);
      setStems(loaded.stems);
      setActiveStemId(loaded.activeStemId);
      setBackingAudio(null);
      setSelectedSyllableId(loaded.selectedSyllableId);
      setIsAnalyzing(false);
      showTransientNotice(loaded.notice);

      void loaded.backingPromise.then((bDec) => {
        if (!session.isCurrent()) return;
        if (bDec) {
          setBackingAudio(bDec);
          setBackingEnabled(true);
        } else {
          setBackingAudio(null);
        }
      });
    } catch (err) {
      if (!session.isCurrent()) return;
      session.abort();
      showTransientNotice(`Live shootout fetch note: ${(err as Error).message}`);
      setIsAnalyzing(false);
    }
  }, [playbackTimeStore, showTransientNotice]);

  // Load a staged Vocal Listening Room showcase from ../media/<slug>/ when linked via ?showcase=<slug>
  const loadShowcaseFromMedia = useCallback(
    async (slug: string): Promise<'loaded' | 'failed' | 'superseded'> => {
      const player = playerRef.current;
      const sessionManager = loadSessionRef.current;
      if (!player || !sessionManager || !/^[a-z0-9-]+$/i.test(slug)) return 'failed';
      stemImportAbortRef.current?.abort();
      stemImportAbortRef.current = null;
      const session = sessionManager.begin();
      player.stop();
      setIsPlaying(false);
      playbackTimeStore.setTime(0);
      setIsAnalyzing(true);
      setImportError(null);
      try {
        const loaded = await loadShowcaseAssets(
          slug,
          {
            decodeAudio: (file) => player.decodeAudioFile(file),
          },
          session.signal
        );
        if (!session.isCurrent()) return 'superseded';
        setScore(loaded.score);
        setStems(loaded.stems);
        setActiveStemId(loaded.activeStemId);
        setBackingAudio(null);
        setSelectedSyllableId(loaded.selectedSyllableId);
        setIsAnalyzing(false);
        showTransientNotice(loaded.notice);

        void loaded.backingPromise.then((bDec) => {
          if (!session.isCurrent()) return;
          if (bDec) {
            setBackingAudio(bDec);
            setBackingEnabled(true);
          } else {
            setBackingAudio(null);
          }
        });
        return 'loaded';
      } catch (err) {
        if (!session.isCurrent()) return 'superseded';
        session.abort();
        showTransientNotice(`Showcase load fallback: ${(err as Error).message}`);
        setIsAnalyzing(false);
        return 'failed';
      }
    },
    [playbackTimeStore, showTransientNotice]
  );

  // Boot with ?showcase=<slug> when linked from the Vocal Listening Room, else Calibration Benchmark
  useEffect(() => {
    let active = true;
    const params = new URLSearchParams(window.location.search);
    const showcase = params.get('showcase')?.trim() ?? '';
    if (showcase && /^[a-z0-9-]+$/i.test(showcase)) {
      void loadShowcaseFromMedia(showcase).then((status) => {
        if (active && status === 'failed') loadCalibrationBenchmark();
      });
    } else {
      loadCalibrationBenchmark();
    }
    return () => {
      active = false;
      stemImportAbortRef.current?.abort();
      stemImportAbortRef.current = null;
      loadSessionRef.current?.invalidate();
      disposeDspWorkerPool();
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      playerRef.current?.dispose();
    };
  }, [loadCalibrationBenchmark, loadShowcaseFromMedia]);
  // Synchronized requestAnimationFrame playhead loop
  useEffect(() => {
    if (!isPlaying) {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      return;
    }
    const tick = () => {
      const player = playerRef.current;
      if (!player) return;
      const t = player.getCurrentTime();
      playbackTimeStore.setTime(t);
      if (!player.getIsPlaying()) {
        setIsPlaying(false);
        return;
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    };
  }, [isPlaying, playbackTimeStore]);
  // Keep live audio mix synchronized when toggling mute/solo/backing while playing
  useEffect(() => {
    playerRef.current?.updateMix(
      stems,
      backingAudio ? { ...backingAudio, enabled: backingEnabled, gain: backingGain } : null
    );
  }, [stems, backingAudio, backingEnabled, backingGain]);
  const handleTogglePlay = useCallback(() => {
    const player = playerRef.current;
    if (!player || stems.length === 0) return;
    if (isPlaying) {
      const pausedAt = player.pause();
      playbackTimeStore.setTime(pausedAt);
      setIsPlaying(false);
    } else {
      const current = playbackTimeStore.getTime();
      const startAt = current >= score.totalDurationSec - 0.05 ? 0 : current;
      playbackTimeStore.setTime(startAt);
      player.play(
        stems,
        backingAudio ? { ...backingAudio, enabled: backingEnabled, gain: backingGain } : null,
        startAt,
        playbackRate,
        score.totalDurationSec
      );
      setIsPlaying(true);
    }
  }, [isPlaying, stems, playbackTimeStore, score.totalDurationSec, backingAudio, backingEnabled, backingGain, playbackRate]);
  const handleStop = useCallback(() => {
    playerRef.current?.stop();
    setIsPlaying(false);
    playbackTimeStore.setTime(0);
  }, [playbackTimeStore]);
  const handleSeekTime = useCallback(
    (sec: number) => {
      const clamped = Math.max(0, Math.min(score.totalDurationSec, sec));
      playbackTimeStore.setTime(clamped);
      if (isPlaying && playerRef.current) {
        playerRef.current.play(
          stems,
          backingAudio ? { ...backingAudio, enabled: backingEnabled, gain: backingGain } : null,
          clamped,
          playbackRate,
          score.totalDurationSec
        );
      }
    },
    [score.totalDurationSec, playbackTimeStore, isPlaying, stems, backingAudio, backingEnabled, backingGain, playbackRate]
  );
  const handleChangeRate = useCallback(
    (rate: number) => {
      setPlaybackRate(rate);
      if (isPlaying && playerRef.current) {
        const nowAt = playerRef.current.getCurrentTime();
        playerRef.current.play(
          stems,
          backingAudio ? { ...backingAudio, enabled: backingEnabled, gain: backingGain } : null,
          nowAt,
          rate,
          score.totalDurationSec
        );
      }
    },
    [isPlaying, stems, backingAudio, backingEnabled, backingGain, score.totalDurationSec]
  );
  const handleSelectSyllable = useCallback(
    (syl: SyllableNote) => {
      setSelectedSyllableId(syl.id);
      handleSeekTime(syl.start_sec);
    },
    [handleSeekTime]
  );
  const handleImportScoreFile = useCallback(
    async (file: File) => {
      stemImportAbortRef.current?.abort();
      stemImportAbortRef.current = null;
      loadSessionRef.current?.invalidate();
      const session = loadSessionRef.current?.begin();
      setIsAnalyzing(true);
      setImportError(null);
      try {
        const text = await file.text();
        if (session && !session.isCurrent()) return;
        const lower = file.name.toLowerCase();
        const parsed = lower.endsWith('.json') ? parseScoreJson(text) : parseMusicXml(text);
        // Re-analyze any loaded vocal stems in parallel off the main thread against the newly imported score!
        const reanalyzedStems = await Promise.all(
          stems.map(async (s) => ({
            ...s,
            analysis: await analyzeStemAudioAsync(
              s.id,
              s.samples,
              s.sampleRate,
              parsed,
              session?.signal
            ),
          }))
        );
        if (session && !session.isCurrent()) return;
        playerRef.current?.stop();
        setIsPlaying(false);
        playbackTimeStore.setTime(0);
        setScore(parsed);
        setStems(reanalyzedStems);
        setSelectedSyllableId(parsed.syllables[0]?.id ?? null);
        setImportOpen(false);
        showTransientNotice(`Loaded score "${parsed.title}" (${parsed.syllables.length} syllables).`);
      } catch (err) {
        if ((session && !session.isCurrent()) || isAbortError(err)) return;
        setImportError((err as Error).message || 'Failed to parse symbolic score file.');
      } finally {
        if (!session || session.isCurrent()) {
          setIsAnalyzing(false);
        }
      }
    },
    [stems, playbackTimeStore, showTransientNotice]
  );
  const handleImportAudioStem = useCallback(
    async (file: File, role: 'vocal' | 'backing') => {
      setIsAnalyzing(true);
      setImportError(null);
      let importController: AbortController | null = null;
      try {
        const player = playerRef.current;
        if (!player) throw new Error('WebAudio engine not initialized.');
        const { samples, sampleRate } = await player.decodeAudioFile(file);
        if (role === 'backing') {
          loadSessionRef.current?.invalidate();
          setBackingAudio({ samples, sampleRate });
          setBackingEnabled(true);
          setImportOpen(false);
          showTransientNotice(`Loaded backing mix "${file.name}".`);
        } else {
          if (stems.length >= 4) {
            throw new Error('Maximum of 4 simultaneous vocal stems reached. Remove a stem first.');
          }
          stemImportAbortRef.current?.abort();
          importController = new AbortController();
          stemImportAbortRef.current = importController;
          const id = `stem_${Date.now()}_${Math.floor(Math.random() * 1000)}`;
          const color = STEM_PALETTE[stems.length % STEM_PALETTE.length];
          const cleanName = file.name.replace(/\.[^.]+$/, '');
          const analysis = await analyzeStemAudioAsync(
            id,
            samples,
            sampleRate,
            score,
            importController.signal
          );
          if (importController.signal.aborted) return;
          const newStem: StemTrack = {
            id,
            name: cleanName,
            color,
            visible: true,
            muted: false,
            solo: false,
            gain: 0.9,
            samples,
            sampleRate,
            analysis,
          };
          setStems((prev) => [...prev, newStem]);
          setActiveStemId(id);
          setImportOpen(false);
          showTransientNotice(`Analyzed vocal stem "${cleanName}" via 5 ms MPM + 2048-pt Hann FFT.`);
        }
      } catch (err) {
        if (isAbortError(err)) return;
        setImportError((err as Error).message || 'Failed to decode audio file.');
      } finally {
        if (!importController || stemImportAbortRef.current === importController) {
          if (importController && stemImportAbortRef.current === importController) {
            stemImportAbortRef.current = null;
          }
          setIsAnalyzing(false);
        }
      }
    },
    [stems.length, score, showTransientNotice]
  );
  const handleExportSvg = useCallback(() => {
    const ok = exportHighResSvg(svgRef.current, score.title);
    if (ok) showTransientNotice('Exported High-Res Vector SVG stage.');
  }, [score.title, showTransientNotice]);
  const handleExportJson = useCallback(() => {
    exportMetrologyReceiptJson(score, bijection, stems);
    showTransientNotice('Exported JSON Metrology Receipt.');
  }, [score, bijection, stems, showTransientNotice]);
  const handleNavigateSection = useCallback((id: string) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (!el.hasAttribute('tabindex')) {
      el.setAttribute('tabindex', '-1');
    }
    el.focus({ preventScroll: true });
  }, []);
  return (
    <div className="min-h-screen flex flex-col bg-[#0b1120] text-slate-100">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-3.5 focus:py-2 focus:rounded-md focus:bg-cyan-400 focus:text-slate-950 focus:text-xs focus:font-semibold focus:shadow-lg focus:outline-none focus:ring-2 focus:ring-white"
      >
        Skip to main content
      </a>
      <TopBar
        onLoadBenchmark={loadCalibrationBenchmark}
        onLoadLiveShootout={loadLiveEngineShootout}
        onOpenImport={() => {
          setImportError(null);
          setImportOpen(true);
        }}
        onNavigateSection={handleNavigateSection}
        isAnalyzing={isAnalyzing}
      />
      <TransportBar
        score={score}
        bijection={bijection}
        isPlaying={isPlaying}
        playbackTimeStore={playbackTimeStore}
        playbackRate={playbackRate}
        zoom={zoom}
        clef={clef}
        onTogglePlay={handleTogglePlay}
        onStop={handleStop}
        onChangeRate={handleChangeRate}
        onChangeZoom={setZoom}
        onChangeClef={setClef}
        onExportSvg={handleExportSvg}
        onExportJson={handleExportJson}
        onOpenImport={() => {
          setImportError(null);
          setImportOpen(true);
        }}
      />
      <div
        role="status"
        aria-live="polite"
        aria-atomic="true"
        className={
          notice
            ? 'px-4 py-1.5 bg-cyan-950/80 border-b border-cyan-800/60 text-xs font-mono text-cyan-200'
            : 'sr-only'
        }
      >
        {notice ?? statusAnnouncement}
      </div>
      {/* Main Asymmetric Split Console: Left Parameter & Inspector Rack + Right Synchronized Stage & Portraits */}
      <div className="flex-1 flex flex-col lg:flex-row min-h-0">
        <ControlSidebar
          score={score}
          stems={stems}
          activeStemId={activeStemId}
          selectedSyllableId={selectedSyllableId}
          lenses={lenses}
          backingEnabled={backingEnabled}
          backingGain={backingGain}
          hasBacking={backingAudio !== null}
          onSelectActiveStem={setActiveStemId}
          onToggleStemVisible={(id) =>
            setStems((prev) =>
              prev.map((s) => (s.id === id ? { ...s, visible: !s.visible } : s))
            )
          }
          onToggleStemSolo={(id) =>
            setStems((prev) =>
              prev.map((s) => (s.id === id ? { ...s, solo: !s.solo } : s))
            )
          }
          onToggleStemMute={(id) =>
            setStems((prev) =>
              prev.map((s) => (s.id === id ? { ...s, muted: !s.muted } : s))
            )
          }
          onRemoveStem={(id) => {
            setStems((prev) => {
              const next = prev.filter((s) => s.id !== id);
              if (activeStemId === id && next.length > 0) setActiveStemId(next[0].id);
              return next;
            });
          }}
          onToggleBacking={() => setBackingEnabled((b) => !b)}
          onChangeBackingGain={setBackingGain}
          onToggleLens={(key) =>
            setLenses((prev) => ({ ...prev, [key]: !prev[key] }))
          }
          onOpenImport={() => {
            setImportError(null);
            setImportOpen(true);
          }}
        />
        <main id="main-content" tabIndex={-1} className="flex-1 min-w-0 flex flex-col focus:outline-none">
          {stems.length > 0 && (
            <>
              <ScoreStage
                svgRef={svgRef}
                score={score}
                bijection={bijection}
                stems={stems}
                activeStemId={activeStemId}
                clef={clef}
                lenses={lenses}
                playbackTimeStore={playbackTimeStore}
                selectedSyllableId={selectedSyllableId}
                onSelectSyllable={handleSelectSyllable}
                onSeekTime={handleSeekTime}
              />
              {lenses.lens5Portraits && (
                <PhasePortraitsPanel
                  score={score}
                  stems={stems}
                  activeStemId={activeStemId}
                  selectedSyllableId={selectedSyllableId}
                  onSelectSyllable={handleSelectSyllable}
                />
              )}
            </>
          )}
        </main>
      </div>
      <ImportModal
        isOpen={importOpen}
        stemCount={stems.length}
        errorMsg={importError}
        isProcessing={isAnalyzing}
        onClose={() => setImportOpen(false)}
        onImportScoreFile={handleImportScoreFile}
        onImportAudioStem={handleImportAudioStem}
      />
    </div>
  );
}
