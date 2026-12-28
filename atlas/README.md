# dogfood-vocals: how it works

Mapped at 2026-12-28 from commit 7746eb1 by Atlas 1.29.0.

## What this is

11 parts, mostly Python (47 files), TypeScript (22), JavaScript (5), Astro (4), CSS (3) and HTML (1). Work enters through 7 doors; CI and Release each reach 3 parts, and CI is followed because a pull request goes through it. It publishes to npm and PyPI. It deploys a site to GitHub Pages. People run dogfood-vocals and vocal-critic. People import @dogfood-lab/dogfood-vocals.

## What changed since 2026-12-19 (059c7b4)

- Deploy site to GitHub Pages's push trigger now also names `showcases/**`.
- Deploy site to GitHub Pages now also runs site/scripts/stage-media.mjs.
- site/public/media is now written by site/scripts/stage-media.mjs.
- site/public/media/* is now written by site/scripts/stage-media.mjs.
- showcases/ is now read by site/scripts/stage-media.mjs.
- And 25 more new writers and readers of places.
- showcases is a new part, drawn from `showcases/**`.
- 35 files added and 25 changed content, across 8 parts.

## What comes in

1. **CI.** On a pull request to main; on a push to main; or by hand. Runs scorescope/src/engine/engine.test.ts, tests/node-cli.test.mjs, scorescope/src/ and 16 more; checks scorescope/.
2. **Release.** When a tag matching `v*.*.*` is pushed; or by hand. Runs scorescope/src/engine/engine.test.ts, tests/node-cli.test.mjs, scorescope/src/ and 1 more; checks scorescope/.
3. **Deploy site to GitHub Pages.** On a push to main touching 4 paths; or by hand. Runs scorescope/src/engine/engine.test.ts, site/scripts/stage-media.mjs, scorescope/src/ and 5 more; checks scorescope/.
4. **dogfood-vocals** (a command people run, from package.json). Runs bin/dogfood-vocals.mjs.
5. **@dogfood-lab/dogfood-vocals** (the package people import). Loads src/index.d.ts and src/index.mjs.
6. **dogfood-vocals** (a command people run, from pyproject.toml). Runs src/dogfood_vocals/cli.py.
7. **vocal-critic** (a command people run). Runs src/vocal_critic/cli.py.

## What happens through CI

1. The workflow runs scorescope/src/engine/engine.test.ts, scorescope/src/ and scorescope/vite.config.ts in scorescope and tests/node-cli.test.mjs and tests/ in tests; it checks scorescope/ in scorescope.
2. That reaches src (32 files).

## Who reads the results

CI writes nothing this map can see.

## The other doors

**Release** runs scorescope/src/engine/engine.test.ts, tests/node-cli.test.mjs, scorescope/src/ and 1 more, checks scorescope/, reaches src, writes to scorescope/release-assets, which is not tracked, publishes to npm and PyPI, creates a GitHub release, and uploads release-assets/* to the release.

**Deploy site to GitHub Pages** runs scorescope/src/engine/engine.test.ts, site/scripts/stage-media.mjs, scorescope/src/ and 5 more, checks scorescope/, writes to site/public/media/ and site/public/scorescope, which are not tracked, and deploys the site.

**dogfood-vocals** (a command people run, from package.json) runs bin/dogfood-vocals.mjs and reaches src.

**@dogfood-lab/dogfood-vocals** (the package people import) loads src/index.d.ts and src/index.mjs.

**dogfood-vocals** (a command people run, from pyproject.toml) runs src/dogfood_vocals/cli.py.

**vocal-critic** (a command people run) runs src/vocal_critic/cli.py.

## What breaks what

- **src** is imported by 1 part (bin), and by 1 more only from tests; it sits on the path of 6 doors.
- **scorescope** is imported by no other part and sits on the path of 3 doors.
- **tests** is imported by no other part and sits on the path of 2 doors.

## What tends to change together

- **scorescope/src/components/PhasePortraitsPanel.tsx** and **scorescope/src/engine/dsp.ts** changed together in 5 of 5 commits, inside the scorescope part.
- **scorescope/src/components/PhasePortraitsPanel.tsx** and **scorescope/src/engine/engine.test.ts** changed together in 5 of 5 commits, inside the scorescope part.
- **scorescope/src/components/PhasePortraitsPanel.tsx** and **scorescope/src/engine/types.ts** changed together in 5 of 5 commits, inside the scorescope part.
- **scorescope/src/engine/dsp.ts** and **scorescope/src/engine/engine.test.ts** changed together in 5 of 5 commits, inside the scorescope part.
- **scorescope/src/engine/dsp.ts** and **scorescope/src/engine/types.ts** changed together in 5 of 5 commits, inside the scorescope part.

4 files changed together with their own tests, as expected.

Confidence is low: fewer than 25 source files reach 10 revisions in the window.

Window: 180 days; a pair counts from 3 shared commits, since 7 source files reach 10 revisions; the floor rises to 10 when 25 do.

## What no test touches

Every code part is touched by at least one test.

bin is touched by tests only through a spawn: a test runs its files as a child process.

## Written but never read

No place this map can see is written, so none goes unread.

## Helpers that look duplicated

No two parts export a helper that looks alike.

## Generated, never hand-edited

Nothing in this repository writes to a tracked place this map can see.

## Hand-authored

People write .github/, papers/, the repository root and site/. The data in assets/, catalog/ and showcases/ is written by no code this map names; 1 write with a path built at run time may land here.

## Where to start

.github/workflows/ci.yml → scorescope/src/engine/benchmarkSynth.ts → scorescope/src/engine/parsers.ts → scorescope/src/engine/types.ts

Read those in order to follow one pull request end to end.

## What this map cannot see

- 2 imports could not be resolved: `src/dogfood_vocals/__init__.py` imports a path built at run time; `src/vocal_critic/__init__.py` imports a path built at run time.
- 1 write and 2 reads use paths built at run time and are not named here.
- 5 writes go to places this repository does not track, so they are not listed as generated.
- 23 writes and 26 reads go to a path their caller passes, not to this repository.
- 6 reads go to the directory the command is run in (showcases/), not to this repository.
- 15 commands are built at run time and not followed, 14 of them in tests.
- Statistics confidence is low: fewer than 25 source files reach 10 revisions in the window.

Regenerate with `npx --yes @dogfood-lab/atlas map`.
