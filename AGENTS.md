# AGENTS.md

Operating contract for coding agents working in `dogfood-lab/dogfood-vocals`.

## Verification Commands

- Node CLI, SDK & catalog tests (`Node >= 22`): `npm run verify`
- npm tarball & shipcheck verification: `npm run pack:check && npx @mcptoolshop/shipcheck@1.0.10 pack`
- Python drills, PD standards, 3-staff sheet-diff & 4-gate glitch forensics (`Python >= 3.11`): `PYTHONPATH=src pytest -v`
- `ScoreScope` 5-lens TypeScript engine & Vite production build: `cd scorescope && npm run verify`
- Astro landing page & Starlight handbook build: `cd site && npm run build`

## Repository Boundaries

- Keep `.cache/`, `out/`, `scratch/`, `.venv/`, `scorescope/dist/`, and `site/public/scorescope/` untracked in `.gitignore`.
- Keep `catalog/catalog.json` synchronized 1-to-1 with `DRILL_CATALOG`, `STANDARDS_CATALOG`, and `SINGER_DRILL_ANCHORS` in `src/dogfood_vocals/` (enforced by `test_catalog_json_matches_python_drills_standards_and_singers`).
- Regenerate `atlas/` (`npx @dogfood-lab/atlas@1.29.0 map`) whenever tracked files or module boundaries change.
