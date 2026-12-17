# Scorecard

**Repo:** `dogfood-lab/dogfood-vocals`
**Date:** `2026-12-17`
**Type tags:** `[all] [npm] [cli] [pypi]`

## Pre-Remediation Assessment

| Category | Score | Notes |
| :--- | :--- | :--- |
| A. Security | 5/10 | Offline Python DSP & React client code only; lacked `SECURITY.md`, README threat model, Private Vulnerability Reporting, and pruned `scorescope/` template dependencies. |
| B. Error Handling | 5/10 | Python `argparse` exited raw on bad arguments; lacked Node CLI/SDK and structured JSON error envelope (`code`, `message`, `hint`, `retryable`). |
| C. Operator Docs | 6/10 | Single English `README.md` and two research monographs (`papers/`), but no `CHANGELOG.md`, `AGENTS.md`, or searchable Starlight handbook. |
| D. Shipping Hygiene | 6/10 | PyPI `v0.1.0` OIDC workflow present, but no `package.json`, Node lockfile, SHA-pinned CI matrix, Dependabot config, `shipcheck` gates, or dual npm + PyPI Immutable Release workflow. |
| E. Identity (soft) | 4/10 | Local `assets/logo.png` (`1024x1024`) present, but not registered in `mcp-tool-shop-org/brand`, no 7-language translations, no landing page/handbook, and unset GitHub homepage/topics. |
| **Overall** | **26/50** | Initial PyPI `v0.1.0` commit (`abcadb0`). |

## Key Gaps Remediated

1. Added dual-ecosystem `@dogfood-lab/dogfood-vocals@0.2.0` Node `>= 22` CLI (`bin/dogfood-vocals.mjs`) & typed ESM SDK (`src/index.mjs`, `src/index.d.ts`) backed by 1-to-1 pytest-verified `catalog/catalog.json`, structured `VocalsCliError` JSON envelopes (`0`/`1`/`2` exit codes), and zero-shell (`shell: false`) Python DSP bridges.
2. Authored `SECURITY.md` (enabling GitHub Private Vulnerability Reporting & Dependabot vulnerability alerts), `CHANGELOG.md`, `AGENTS.md`, `.github/dependabot.yml`, `SHIP_GATE.md`, and pruned unused template dependencies from `scorescope/package.json` (`0` high/critical vulnerabilities across `/`, `/scorescope`, and `/site`).
3. Registered `logos/dogfood-vocals/readme.png` in `mcp-tool-shop-org/brand` (`#143`, `2a67b65`), translated `README.md` into all 7 `polyglot-mcp` languages (`0` lost spans), built the `@mcptoolshop/site-theme@2.3.0` Astro landing page + 8-page Pagefind Starlight handbook + browser-mounted 5-lens `ScoreScope` app (`pa11y` `WCAG2AA`), recorded the full `repo-knowledge` relational DB entry, and wired commit-SHA-pinned `ci.yml`, `pages.yml`, and dual npm + PyPI OIDC `release.yml`.

## Post-Remediation

| Category | Before | After |
| :--- | ---: | ---: |
| A. Security | 5/10 | 10/10 |
| B. Error Handling | 5/10 | 10/10 |
| C. Operator Docs | 6/10 | 10/10 |
| D. Shipping Hygiene | 6/10 | 10/10 |
| E. Identity (soft) | 4/10 | 10/10 |
| **Overall** | **26/50** | **50/50** |
