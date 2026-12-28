import { describe, expect, it } from 'vitest';
import { loadVocalShowcases } from './showcases';

describe('loadVocalShowcases', () => {
  it('loads showcase manifests from the repository showcases/ directory', () => {
    const tracks = loadVocalShowcases('/dogfood-vocals');
    expect(tracks.length).toBeGreaterThan(0);

    for (const track of tracks) {
      expect(track.id).toBeTruthy();
      expect(track.slug).toBeTruthy();
      expect(track.title).toBeTruthy();
      expect(track.audio.durationSec).toBeGreaterThan(0);
      expect(track.stems.fullMix).toBe(`/dogfood-vocals/media/${track.slug}/full_mix.mp3`);
      expect(track.stems.dryVocal).toBe(`/dogfood-vocals/media/${track.slug}/dry_vocal.mp3`);
      expect(track.stems.backingDuo).toBe(`/dogfood-vocals/media/${track.slug}/backing_duo.mp3`);
      expect(track.scorescopeUrl).toBe(
        `/dogfood-vocals/scorescope/?showcase=${encodeURIComponent(track.slug)}`,
      );
      if (track.spectrogram !== null) {
        expect(track.spectrogram).toBe(`/dogfood-vocals/media/${track.slug}/spectrogram.png`);
      }
    }
  });

  it('normalizes trailing slashes identically on baseUrl', () => {
    const withoutSlash = loadVocalShowcases('/prefix');
    const withSlash = loadVocalShowcases('/prefix/');
    expect(withoutSlash).toEqual(withSlash);
  });
});
