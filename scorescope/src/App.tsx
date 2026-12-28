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
import { analyzeStemAudio } from './engine/dsp';
import { parseMusicXml, parseScoreJson } from './engine/parsers';
import { MultiStemAudioPlayer } from './engine/audioPlayer';
import { exportHighResSvg, exportMetrologyReceiptJson } from './engine/exportUtils';
import { TopBar } from './components/TopBar';
import { TransportBar } from './components/TransportBar';
import { ControlSidebar } from './components/ControlSidebar';
import { ScoreStage } from './components/ScoreStage';
import { PhasePortraitsPanel } from './components/PhasePortraitsPanel';
import { ImportModal } from './components/ImportModal';
const STEM_PALETTE = ['#22d3ee', '#f59e0b', '#a78bfa', '#fb7185'];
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
  const [currentTimeSec, setCurrentTimeSec] = useState<number>(0);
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
  if (!playerRef.current) {
    playerRef.current = new MultiStemAudioPlayer();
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
  // Load Built-In Calibration Benchmark (Amazing Grace — Db Major 3/4) with real 44.1 kHz PCM + DSP
  const loadCalibrationBenchmark = useCallback(() => {
    playerRef.current?.stop();
    setIsPlaying(false);
    setCurrentTimeSec(0);
    setIsAnalyzing(true);
    setImportError(null);
    setStatusAnnouncement('Analyzing calibration benchmark PCM audio…');
    // Yield one animation frame so analyzing state paints cleanly
    window.setTimeout(() => {
      const benchScore = buildCalibrationBenchmarkScore();
      const { humanSamples, syntheticSamples, backingSamples, sampleRate } =
        synthesizeCalibrationBenchmarkAudio(benchScore, 44100);
      const humanAnalysis = analyzeStemAudio('stem_human', humanSamples, sampleRate, benchScore);
      const synthAnalysis = analyzeStemAudio('stem_synth', syntheticSamples, sampleRate, benchScore);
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
    }, 20);
  }, []);
  // Load Live Multi-Engine Amazing Grace Shootout Stems directly from Studio Review Server (../engines/)
  const loadLiveEngineShootout = useCallback(async () => {
    const player = playerRef.current;
    if (!player) return;
    player.stop();
    setIsPlaying(false);
    setCurrentTimeSec(0);
    setIsAnalyzing(true);
    setImportError(null);
    setStatusAnnouncement('Analyzing live engine shootout stems…');
    try {
      const scoreResp = await fetch('../engines/amazing_grace_v4_score.json?v=412', { cache: 'no-store' });
      if (!scoreResp.ok) {
        throw new Error('Live multi-engine stems not found at ../engines/ (use Import Files if running standalone).');
      }
      const parsedScore = parseScoreJson(await scoreResp.text());
      const candidates = [
        {
          id: 'stem_sembridge_v41',
          name: '#1 SemBridge 44.1k v4.1 (White-Box Zero-Hiccup)',
          url: '../engines/sembridge_v4_1_whitebox_vocal.mp3?v=412',
          color: STEM_PALETTE[0],
          muted: false,
        },
        {
          id: 'stem_soulx_svc_v41',
          name: '#2 SoulX-SVC v4.1 (Cosine RK2 + Whisper-Stabilized)',
          url: '../engines/soulx_svc_v4_1_whitebox_vocal.mp3?v=412',
          color: STEM_PALETTE[1],
          muted: true,
        },
      ];
      const loadedStems: StemTrack[] = [];
      for (const c of candidates) {
        const r = await fetch(c.url, { cache: 'no-store' });
        if (!r.ok) continue;
        const blob = await r.blob();
        const file = new File([blob], `${c.id}.mp3`, { type: 'audio/mpeg' });
        const { samples, sampleRate } = await player.decodeAudioFile(file);
        const analysis = analyzeStemAudio(c.id, samples, sampleRate, parsedScore);
        loadedStems.push({
          id: c.id,
          name: c.name,
          color: c.color,
          visible: true,
          muted: c.muted,
          solo: false,
          gain: 0.92,
          samples,
          sampleRate,
          analysis,
        });
      }
      if (loadedStems.length === 0) {
        throw new Error('No rendered engine vocal stems could be fetched from ../engines/.');
      }
      const backResp = await fetch('../engines/amazing_grace_v4_backing_44k.wav');
      if (backResp.ok) {
        const bBlob = await backResp.blob();
        const bFile = new File([bBlob], 'backing.wav', { type: 'audio/wav' });
        const bDec = await player.decodeAudioFile(bFile);
        setBackingAudio(bDec);
        setBackingEnabled(true);
      }
      setScore(parsedScore);
      setStems(loadedStems);
      setActiveStemId(loadedStems[0].id);
      setSelectedSyllableId(parsedScore.syllables[3]?.id ?? parsedScore.syllables[0]?.id ?? null);
      showTransientNotice(
        `Loaded full 4-verse Amazing Grace (${parsedScore.syllables.length} syllables) + ${loadedStems.length} real SVS/SVC stems!`
      );
    } catch (err) {
      showTransientNotice(`Live shootout fetch note: ${(err as Error).message}`);
    } finally {
      setIsAnalyzing(false);
    }
  }, [showTransientNotice]);

  // Load a staged Vocal Listening Room showcase from ../media/<slug>/ when linked via ?showcase=<slug>
  const loadShowcaseFromMedia = useCallback(
    async (slug: string): Promise<boolean> => {
      const player = playerRef.current;
      if (!player || !/^[a-z0-9-]+$/i.test(slug)) return false;
      player.stop();
      setIsPlaying(false);
      setCurrentTimeSec(0);
      setIsAnalyzing(true);
      setImportError(null);
      try {
        const baseMedia = `../media/${slug}`;
        const scoreResp = await fetch(`${baseMedia}/score.json`, { cache: 'no-store' });
        if (!scoreResp.ok) {
          throw new Error(`Showcase score.json not found at ${baseMedia}/score.json`);
        }
        const parsedScore = parseScoreJson(await scoreResp.text());
        let stemLabel = `${slug} · Dry Vocal`;
        try {
          const manifestResp = await fetch(`${baseMedia}/manifest.json`, { cache: 'no-store' });
          if (manifestResp.ok) {
            const meta = (await manifestResp.json()) as { title?: string; singer?: string; engine?: string };
            if (meta.title) parsedScore.title = meta.title;
            if (meta.singer || meta.engine) {
              stemLabel = [meta.singer, meta.engine].filter(Boolean).join(' · ');
            }
          }
        } catch {
          // Optional manifest metadata; proceed with score.json defaults.
        }

        const vocalResp = await fetch(`${baseMedia}/dry_vocal.mp3`, { cache: 'no-store' });
        if (!vocalResp.ok) {
          throw new Error(`Showcase dry vocal not found at ${baseMedia}/dry_vocal.mp3`);
        }
        const vBlob = await vocalResp.blob();
        const vFile = new File([vBlob], `${slug}_dry_vocal.mp3`, { type: 'audio/mpeg' });
        const { samples, sampleRate } = await player.decodeAudioFile(vFile);
        const stemId = `stem_showcase_${slug}`;
        const analysis = analyzeStemAudio(stemId, samples, sampleRate, parsedScore);
        const showcaseStem: StemTrack = {
          id: stemId,
          name: stemLabel,
          color: STEM_PALETTE[0],
          visible: true,
          muted: false,
          solo: false,
          gain: 0.92,
          samples,
          sampleRate,
          analysis,
        };

        const backResp = await fetch(`${baseMedia}/backing_duo.mp3`, { cache: 'no-store' });
        if (backResp.ok) {
          const bBlob = await backResp.blob();
          const bFile = new File([bBlob], `${slug}_backing_duo.mp3`, { type: 'audio/mpeg' });
          const bDec = await player.decodeAudioFile(bFile);
          setBackingAudio(bDec);
          setBackingEnabled(true);
        } else {
          setBackingAudio(null);
        }

        setScore(parsedScore);
        setStems([showcaseStem]);
        setActiveStemId(stemId);
        setSelectedSyllableId(parsedScore.syllables[3]?.id ?? parsedScore.syllables[0]?.id ?? null);
        showTransientNotice(
          `Loaded showcase "${parsedScore.title}" (${parsedScore.syllables.length} syllables) from Listening Room.`
        );
        return true;
      } catch (err) {
        showTransientNotice(`Showcase load fallback: ${(err as Error).message}`);
        return false;
      } finally {
        setIsAnalyzing(false);
      }
    },
    [showTransientNotice]
  );

  // Boot with ?showcase=<slug> when linked from the Vocal Listening Room, else Calibration Benchmark
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const showcase = params.get('showcase')?.trim() ?? '';
    if (showcase && /^[a-z0-9-]+$/i.test(showcase)) {
      void loadShowcaseFromMedia(showcase).then((ok) => {
        if (!ok) loadCalibrationBenchmark();
      });
    } else {
      loadCalibrationBenchmark();
    }
    return () => {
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
      setCurrentTimeSec(t);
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
  }, [isPlaying]);
  // Keep live audio mix synchronized when toggling mute/solo/backing while playing
  useEffect(() => {
    playerRef.current?.updateMix(
      stems,
      backingAudio ? { enabled: backingEnabled, gain: backingGain } : null
    );
  }, [stems, backingAudio, backingEnabled, backingGain]);
  const handleTogglePlay = useCallback(() => {
    const player = playerRef.current;
    if (!player || stems.length === 0) return;
    if (isPlaying) {
      const pausedAt = player.pause();
      setCurrentTimeSec(pausedAt);
      setIsPlaying(false);
    } else {
      const startAt = currentTimeSec >= score.totalDurationSec - 0.05 ? 0 : currentTimeSec;
      player.play(
        stems,
        backingAudio ? { ...backingAudio, enabled: backingEnabled, gain: backingGain } : null,
        startAt,
        playbackRate,
        score.totalDurationSec
      );
      setIsPlaying(true);
    }
  }, [isPlaying, stems, currentTimeSec, score.totalDurationSec, backingAudio, backingEnabled, backingGain, playbackRate]);
  const handleStop = useCallback(() => {
    playerRef.current?.stop();
    setIsPlaying(false);
    setCurrentTimeSec(0);
  }, []);
  const handleSeekTime = useCallback(
    (sec: number) => {
      const clamped = Math.max(0, Math.min(score.totalDurationSec, sec));
      setCurrentTimeSec(clamped);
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
    [score.totalDurationSec, isPlaying, stems, backingAudio, backingEnabled, backingGain, playbackRate]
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
      setIsAnalyzing(true);
      setImportError(null);
      try {
        const text = await file.text();
        const lower = file.name.toLowerCase();
        const parsed = lower.endsWith('.json') ? parseScoreJson(text) : parseMusicXml(text);
        // Re-analyze any loaded vocal stems against the newly imported score!
        const reanalyzedStems = stems.map((s) => ({
          ...s,
          analysis: analyzeStemAudio(s.id, s.samples, s.sampleRate, parsed),
        }));
        playerRef.current?.stop();
        setIsPlaying(false);
        setCurrentTimeSec(0);
        setScore(parsed);
        setStems(reanalyzedStems);
        setSelectedSyllableId(parsed.syllables[0]?.id ?? null);
        setImportOpen(false);
        showTransientNotice(`Loaded score "${parsed.title}" (${parsed.syllables.length} syllables).`);
      } catch (err) {
        setImportError((err as Error).message || 'Failed to parse symbolic score file.');
      } finally {
        setIsAnalyzing(false);
      }
    },
    [stems, showTransientNotice]
  );
  const handleImportAudioStem = useCallback(
    async (file: File, role: 'vocal' | 'backing') => {
      setIsAnalyzing(true);
      setImportError(null);
      try {
        const player = playerRef.current;
        if (!player) throw new Error('WebAudio engine not initialized.');
        const { samples, sampleRate } = await player.decodeAudioFile(file);
        if (role === 'backing') {
          setBackingAudio({ samples, sampleRate });
          setBackingEnabled(true);
          setImportOpen(false);
          showTransientNotice(`Loaded backing mix "${file.name}".`);
        } else {
          if (stems.length >= 4) {
            throw new Error('Maximum of 4 simultaneous vocal stems reached. Remove a stem first.');
          }
          const id = `stem_${Date.now()}_${Math.floor(Math.random() * 1000)}`;
          const color = STEM_PALETTE[stems.length % STEM_PALETTE.length];
          const cleanName = file.name.replace(/\.[^.]+$/, '');
          const analysis = analyzeStemAudio(id, samples, sampleRate, score);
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
        setImportError((err as Error).message || 'Failed to decode audio file.');
      } finally {
        setIsAnalyzing(false);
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
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, []);
  // Compute formatted current Bar.Beat coordinate from live playhead time
  const currentBarBeat = useMemo(() => {
    const phi = bijection.timeToPhi(currentTimeSec);
    const bar = Math.max(1, Math.floor(phi / score.beatsPerBar) + 1);
    const beat = Math.max(1, phi - (bar - 1) * score.beatsPerBar + 1);
    return `Bar ${bar}.${beat.toFixed(1)}`;
  }, [bijection, currentTimeSec, score.beatsPerBar]);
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
        isPlaying={isPlaying}
        currentTimeSec={currentTimeSec}
        currentBarBeat={currentBarBeat}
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
                currentTimeSec={currentTimeSec}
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
