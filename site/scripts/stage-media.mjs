#!/usr/bin/env node
/**
 * Stages vocal showcase stems, spectrograms, scores, and manifests from
 * ../showcases/ into gitignored site/public/media/<slug>/ so both the
 * Listening Room and 5-Lens ScoreScope (?showcase=<slug>) load them directly
 * from the same origin without duplicating binary assets in git.
 */
import { cpSync, existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const siteDir = resolve(__dirname, '..');
const repoRoot = resolve(siteDir, '..');
const showcasesRoot = join(repoRoot, 'showcases');
const mediaOut = join(siteDir, 'public', 'media');

const MEDIA_FILES = [
  'full_mix.mp3',
  'dry_vocal.mp3',
  'backing_duo.mp3',
  'spectrogram.png',
  'score.json',
  'manifest.json',
];

rmSync(mediaOut, { recursive: true, force: true });
mkdirSync(mediaOut, { recursive: true });

if (!existsSync(showcasesRoot)) {
  console.log('stage-media: no showcases/ directory found — skipping');
  process.exit(0);
}

const dirs = readdirSync(showcasesRoot, { withFileTypes: true })
  .filter((d) => d.isDirectory() && existsSync(join(showcasesRoot, d.name, 'manifest.json')))
  .map((d) => d.name)
  .sort();

let copied = 0;
for (const slug of dirs) {
  const srcDir = join(showcasesRoot, slug);
  const dstDir = join(mediaOut, slug);
  mkdirSync(dstDir, { recursive: true });
  for (const fname of MEDIA_FILES) {
    const src = join(srcDir, fname);
    if (existsSync(src)) {
      cpSync(src, join(dstDir, fname));
      copied += 1;
    }
  }
}

console.log(`stage-media: staged ${copied} files across ${dirs.length} vocal showcases into site/public/media/`);
