import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createHoverStore, createPlaybackTimeStore } from './playbackTimeStore';
import { TransportTimecode } from './components/TransportBar';
import { HoverProbeReadout, TimelineProbeSlider } from './components/ScoreStage';
import { buildBijectionMap } from './engine/bijection';
import { buildCalibrationBenchmarkScore } from './engine/benchmarkSynth';
import type { StemTrack } from './engine/types';

test('PlaybackTimeStore notifies subscribers on time changes and supports unsubscribe', () => {
  const store = createPlaybackTimeStore(0);
  assert.equal(store.getTime(), 0);

  const seenA: number[] = [];
  const seenB: number[] = [];
  const unsubA = store.subscribe(() => seenA.push(store.getTime()));
  const unsubB = store.subscribe(() => seenB.push(store.getTime()));

  store.setTime(0); // identical value -> no notification
  assert.deepEqual(seenA, []);
  assert.deepEqual(seenB, []);

  store.setTime(1.25);
  assert.equal(store.getTime(), 1.25);
  assert.deepEqual(seenA, [1.25]);
  assert.deepEqual(seenB, [1.25]);

  unsubA();
  store.setTime(2.5);
  assert.deepEqual(seenA, [1.25]);
  assert.deepEqual(seenB, [1.25, 2.5]);

  unsubB();
  store.setTime(3.75);
  assert.deepEqual(seenB, [1.25, 2.5]);
  assert.equal(store.getTime(), 3.75);
});

test('HoverStore notifies subscribers on coordinate changes and ignores duplicate values', () => {
  const store = createHoverStore(null);
  assert.equal(store.getHoverX(), null);

  const seen: Array<number | null> = [];
  const unsub = store.subscribe(() => seen.push(store.getHoverX()));

  store.setHoverX(null);
  assert.deepEqual(seen, []);

  store.setHoverX(320.5);
  store.setHoverX(320.5);
  store.setHoverX(480);
  store.setHoverX(null);

  assert.deepEqual(seen, [320.5, 480, null]);
  unsub();

  store.setHoverX(512);
  assert.deepEqual(seen, [320.5, 480, null]);
});

test('TransportTimecode reads live time and Bar.Beat directly from PlaybackTimeStore', () => {
  const score = buildCalibrationBenchmarkScore();
  const bijection = buildBijectionMap(score, '8bars', 1120);
  const store = createPlaybackTimeStore(0);

  const htmlStart = renderToStaticMarkup(
    React.createElement(TransportTimecode, {
      playbackTimeStore: store,
      bijection,
      beatsPerBar: score.beatsPerBar,
      totalDurationSec: score.totalDurationSec,
    })
  );
  assert.match(htmlStart, /00:00\.00/);
  assert.match(htmlStart, /Bar 1\.1/);

  const targetSec = score.syllables[4]?.start_sec ?? 2.5;
  store.setTime(targetSec);

  const htmlMid = renderToStaticMarkup(
    React.createElement(TransportTimecode, {
      playbackTimeStore: store,
      bijection,
      beatsPerBar: score.beatsPerBar,
      totalDurationSec: score.totalDurationSec,
    })
  );
  assert.ok(!htmlMid.includes('00:00.00'), 'Expected updated timecode after store.setTime()');
  assert.match(htmlMid, /Bar \d+\.\d/);
});

test('HoverProbeReadout reads live hover coordinate from HoverStore without ScoreStage state', () => {
  const score = buildCalibrationBenchmarkScore();
  const bijection = buildBijectionMap(score, '8bars', 1120);
  const hoverStore = createHoverStore(null);

  const fakeStem = {
    id: 'stem_test',
    name: 'Test Stem',
    color: '#22d3ee',
    visible: true,
    muted: false,
    solo: false,
    gain: 1,
    samples: new Float32Array(0),
    sampleRate: 44100,
    analysis: {
      stemId: 'stem_test',
      hopSec: 0.01,
      frames: Array.from({ length: 400 }, (_, i) => ({
        timeSec: i * 0.01,
        isVoiced: true,
        f0Hz: 277.2,
        midiFloat: 61,
        centError: -4.2,
        vibratoExtentCents: 18,
        rmsDb: -18,
        vowelBandRmsDb: -20,
        spectralTiltAlpha: -12,
        h1MinusH2Db: 4,
        ringDb: -28,
        glareDb: -46,
        consonanceRole: 'root' as const,
      })),
      syllableMetrics: [],
      breaths: [],
      clashes: [],
      glitches: [],
      summary: {} as StemTrack['analysis']['summary'],
    },
  } as unknown as StemTrack;

  const idleHtml = renderToStaticMarkup(
    React.createElement(HoverProbeReadout, {
      hoverStore,
      activeStem: fakeStem,
      bijection,
      beatsPerBar: score.beatsPerBar,
    })
  );
  assert.match(idleHtml, /Hover stage to probe/);

  const hoverX = bijection.timeToX(1.5);
  hoverStore.setHoverX(hoverX);

  const activeHtml = renderToStaticMarkup(
    React.createElement(HoverProbeReadout, {
      hoverStore,
      activeStem: fakeStem,
      bijection,
      beatsPerBar: score.beatsPerBar,
    })
  );
  assert.match(activeHtml, /Bar \d+\.\d/);
  assert.match(activeHtml, /1\.500s/);
  assert.match(activeHtml, /277\.2 Hz \(-4\.2c\)/);
  assert.match(activeHtml, /Ring -28 \/ Glare -46 dB/);
});

test('App and ScoreStage isolate playback time and hover coordinates from React component state', () => {
  const appSrc = fs.readFileSync(path.resolve(import.meta.dirname, 'App.tsx'), 'utf8');
  const stageSrc = fs.readFileSync(path.resolve(import.meta.dirname, 'components/ScoreStage.tsx'), 'utf8');

  assert.doesNotMatch(appSrc, /setCurrentTimeSec/, 'App.tsx must not store currentTimeSec in React state');
  assert.match(appSrc, /createPlaybackTimeStore/, 'App.tsx must create a PlaybackTimeStore');
  assert.doesNotMatch(stageSrc, /setHoverX\]/, 'ScoreStage.tsx must not store hoverX in React state');
  assert.match(stageSrc, /createHoverStore/, 'ScoreStage.tsx must use a local HoverStore ref');
  assert.match(stageSrc, /playbackTimeStore\.subscribe/, 'ScoreStage.tsx must subscribe to PlaybackTimeStore imperatively');

  // Verify ScoreStage main component body preserves 0 React store subscriptions during 60 Hz playback & hover
  const scoreStageBodyIdx = stageSrc.indexOf('export const ScoreStage:');
  assert.ok(scoreStageBodyIdx > 0, 'Expected exported ScoreStage component');
  const scoreStageBody = stageSrc.slice(scoreStageBodyIdx);
  assert.doesNotMatch(
    scoreStageBody,
    /useSyncExternalStore/,
    'ScoreStage main body must not call useSyncExternalStore (isolated inside HoverProbeReadout & TimelineProbeSlider)'
  );
  assert.match(
    scoreStageBody,
    /<TimelineProbeSlider\b/,
    'ScoreStage must render extracted TimelineProbeSlider subcomponent'
  );
});

test('TimelineProbeSlider subscribes to playbackTimeStore and hoverStore in isolation', () => {
  const score = buildCalibrationBenchmarkScore();
  const bijection = buildBijectionMap(score, '8bars', 1120);
  const playbackStore = createPlaybackTimeStore(1.25);
  const hoverStore = createHoverStore(null);

  const htmlPlayhead = renderToStaticMarkup(
    React.createElement(TimelineProbeSlider, {
      hoverStore,
      playbackTimeStore: playbackStore,
      activeStem: null,
      bijection,
      beatsPerBar: score.beatsPerBar,
      totalDurationSec: score.totalDurationSec,
      onSeekTime: () => {},
    })
  );
  assert.match(htmlPlayhead, /id="timeline-probe-slider"/);
  assert.match(htmlPlayhead, /value="1\.25"/);
  assert.match(htmlPlayhead, /1\.25s \//);

  hoverStore.setHoverX(bijection.timeToX(2.5));
  const htmlHover = renderToStaticMarkup(
    React.createElement(TimelineProbeSlider, {
      hoverStore,
      playbackTimeStore: playbackStore,
      activeStem: null,
      bijection,
      beatsPerBar: score.beatsPerBar,
      totalDurationSec: score.totalDurationSec,
      onSeekTime: () => {},
    })
  );
  assert.match(htmlHover, /2\.50s \//);
});
