/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

export type StoreListener = () => void;

export interface PlaybackTimeStore {
  getTime: () => number;
  setTime: (sec: number) => void;
  subscribe: (listener: StoreListener) => () => void;
}

export function createPlaybackTimeStore(initialTimeSec = 0): PlaybackTimeStore {
  let timeSec = initialTimeSec;
  const listeners = new Set<StoreListener>();

  return {
    getTime: () => timeSec,
    setTime: (sec: number) => {
      if (Object.is(timeSec, sec)) return;
      timeSec = sec;
      for (const listener of listeners) {
        listener();
      }
    },
    subscribe: (listener: StoreListener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
}

export interface HoverStore {
  getHoverX: () => number | null;
  setHoverX: (x: number | null) => void;
  subscribe: (listener: StoreListener) => () => void;
}

export function createHoverStore(initialHoverX: number | null = null): HoverStore {
  let hoverX = initialHoverX;
  const listeners = new Set<StoreListener>();

  return {
    getHoverX: () => hoverX,
    setHoverX: (x: number | null) => {
      if (Object.is(hoverX, x)) return;
      hoverX = x;
      for (const listener of listeners) {
        listener();
      }
    },
    subscribe: (listener: StoreListener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
}
