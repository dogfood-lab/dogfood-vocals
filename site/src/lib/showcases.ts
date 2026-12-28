import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

export interface VocalShowcaseTrack {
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
    sampleRate: number;
    peakDbfs: number;
    rmsDbfs: number;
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
    vibratoVerdict: string;
    vibratoRateHz: number;
    vibratoExtentCents: number;
    expressionVerdict: string;
    glareToWarmthDb: number;
    phraseRmsRangeDb: number;
    mixPocketVerdict: string | null;
    mixPocketDeltaDb: number | null;
    breathSwooshVerdict: string | null;
    scatGrooveVerdict: string | null;
    actionItems: string[];
  };
  lyricsPreview: string[];
  stems: {
    fullMix: string;
    dryVocal: string;
    backingDuo: string;
  };
  spectrogram: string | null;
  scorescopeUrl: string;
}

function repoRoot(): string {
  const cwd = process.cwd();
  if (existsSync(join(cwd, 'showcases'))) return cwd;
  return resolve(cwd, '..');
}

export function loadVocalShowcases(baseUrl: string): VocalShowcaseTrack[] {
  const root = repoRoot();
  const showcasesDir = join(root, 'showcases');
  if (!existsSync(showcasesDir)) return [];
  const normBase = baseUrl.endsWith('/') ? baseUrl : `${baseUrl}/`;

  const slugs = readdirSync(showcasesDir, { withFileTypes: true })
    .filter((d) => d.isDirectory() && existsSync(join(showcasesDir, d.name, 'manifest.json')))
    .map((d) => d.name)
    .sort();

  return slugs.map((slug) => {
    const dir = join(showcasesDir, slug);
    const raw = JSON.parse(readFileSync(join(dir, 'manifest.json'), 'utf8'));
    const a = raw.audio ?? {};
    const sc = raw.scorecard ?? {};
    const mediaBase = `${normBase}media/${slug}/`;

    return {
      id: String(raw.id ?? slug.slice(0, 3)),
      slug,
      title: String(raw.title ?? slug),
      subtitle: String(raw.subtitle ?? ''),
      kind: String(raw.kind ?? 'Showcase'),
      key: String(raw.key ?? ''),
      meter: String(raw.meter ?? ''),
      bpm: Number(raw.bpm ?? 0),
      singer: String(raw.singer ?? ''),
      engine: String(raw.engine ?? ''),
      license: String(raw.license ?? ''),
      verdictNote: String(raw.verdict_note ?? ''),
      patterns: Array.isArray(raw.patterns) ? raw.patterns.map(String) : [],
      audio: {
        durationSec: Number(a.duration_sec ?? 0),
        sampleRate: Number(a.sample_rate ?? 44100),
        peakDbfs: Number(a.peak_dbfs ?? 0),
        rmsDbfs: Number(a.rms_dbfs ?? 0),
        crestDb: Number(a.crest_db ?? 0),
        clippedSamples: Number(a.clipped_samples ?? 0),
      },
      scorecard: {
        overallVerdict: String(sc.overall_verdict ?? 'UNKNOWN'),
        compositeScore: Number(sc.composite_score_0_100 ?? 0),
        glitchHealth: Number(sc.glitch_health_0_100 ?? 0),
        vibratoScore: Number(sc.vibrato_score_0_100 ?? 0),
        expressionScore: Number(sc.expression_score_0_100 ?? 0),
        glitchFailCount: Number(sc.glitch_fail_count ?? 0),
        glitchWarnCount: Number(sc.glitch_warn_count ?? 0),
        cppsMedianDb: Number(sc.cpps_median_db ?? 0),
        vibratoVerdict: String(sc.vibrato_verdict ?? 'UNKNOWN'),
        vibratoRateHz: Number(sc.vibrato_rate_hz ?? 0),
        vibratoExtentCents: Number(sc.vibrato_extent_cents ?? 0),
        expressionVerdict: String(sc.expression_verdict ?? 'UNKNOWN'),
        glareToWarmthDb: Number(sc.glare_to_warmth_db ?? 0),
        phraseRmsRangeDb: Number(sc.phrase_rms_range_db ?? 0),
        mixPocketVerdict: sc.mix_pocket_verdict ? String(sc.mix_pocket_verdict) : null,
        mixPocketDeltaDb: typeof sc.mix_pocket_delta_db === 'number' ? sc.mix_pocket_delta_db : null,
        breathSwooshVerdict: sc.breath_swoosh_verdict ? String(sc.breath_swoosh_verdict) : null,
        scatGrooveVerdict: sc.scat_groove_verdict ? String(sc.scat_groove_verdict) : null,
        actionItems: Array.isArray(sc.action_items) ? sc.action_items.map(String) : [],
      },
      lyricsPreview: Array.isArray(raw.lyrics_preview) ? raw.lyrics_preview.map(String) : [],
      stems: {
        fullMix: `${mediaBase}full_mix.mp3`,
        dryVocal: `${mediaBase}dry_vocal.mp3`,
        backingDuo: `${mediaBase}backing_duo.mp3`,
      },
      spectrogram: existsSync(join(dir, 'spectrogram.png')) ? `${mediaBase}spectrogram.png` : null,
      scorescopeUrl: `${normBase}scorescope/?showcase=${encodeURIComponent(slug)}`,
    };
  });
}
