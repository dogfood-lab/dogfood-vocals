# Ship Gate

> No repo is "done" until every applicable line is checked.
> Copy this into your repo root. Check items off per-release.

**Tags:** `[all]` every repo · `[npm]` `[pypi]` `[vsix]` `[desktop]` `[container]` published artifacts · `[mcp]` MCP servers · `[cli]` CLI tools

---

## A. Security Baseline

- [x] `[all]` SECURITY.md exists (report email, supported versions, response timeline) — executed by `npx @mcptoolshop/shipcheck security-docs` (2026-12-17: GitHub Private Vulnerability Reporting enabled + documented)
- [x] `[all]` README includes threat model paragraph (data touched, data NOT touched, permissions required) — executed by `npx @mcptoolshop/shipcheck security-docs` (2026-12-17)
- [x] `[all]` No secrets, tokens, or credentials in source or diagnostics output — executed by `npx @mcptoolshop/shipcheck secrets` & `identity-scan.py` `RESULT CLEAN` (2026-12-17)
- [x] `[all]` No telemetry by default — state it explicitly even if obvious (2026-12-17)

### Default safety posture

- [ ] `[cli|mcp|desktop]` SKIP: CLI performs no destructive kill, delete, or service-restart operations
- [x] `[cli|mcp|desktop]` File operations constrained to known directories (`catalog/`, `papers/`, and explicit `--out-dir` / `--out-json` target paths) (2026-12-17)
- [ ] `[mcp]` SKIP: not an MCP server
- [ ] `[mcp]` SKIP: not an MCP server

## B. Error Handling

- [x] `[all]` Errors follow the Structured Error Shape: `code`, `message`, `hint`, `cause?`, `retryable?` (`VocalsCliError` in `src/index.mjs`, 2026-12-17)
- [x] `[cli]` Exit codes: 0 ok · 1 runtime/audit-fail error · 2 usage/validation error (verified in `tests/node-cli.test.mjs`, 2026-12-17)
- [x] `[cli]` No raw stack traces without `--debug` (2026-12-17)
- [ ] `[mcp]` SKIP: not an MCP server
- [ ] `[mcp]` SKIP: not an MCP server
- [ ] `[desktop]` SKIP: not a desktop GUI application
- [ ] `[vscode]` SKIP: not a VS Code extension

## C. Operator Docs

- [x] `[all]` README is current: what it does, install, usage, supported platforms + runtime versions (2026-12-17)
- [x] `[all]` CHANGELOG.md (Keep a Changelog format, `[0.1.0]`, `[0.2.0]`, & `[0.3.0] - 2026-12-19`)
- [x] `[all]` LICENSE file present and repo states support status (`MIT`, 2026-12-17)
- [x] `[cli]` `--help` output accurate for all commands and flags (`bin/dogfood-vocals.mjs`, `dogfood_vocals.cli`, `vocal_critic.cli`, 2026-12-17)
- [x] `[cli|mcp|desktop]` Logging levels defined: clean stdout / `--json` machine output / structured stderr / `--debug` stacks — zero secrets handled (2026-12-17)
- [ ] `[mcp]` SKIP: not an MCP server
- [x] `[complex]` Comprehensive 7-page Starlight Handbook (`site/src/content/docs/handbook/`): getting started, drills & PD standards, vocal-critic & glitch-scan, 5-lens ScoreScope, research monographs, CLI/SDK reference, and security (2026-12-17)

## D. Shipping Hygiene

- [x] `[all]` `verify` script exists (`npm run verify` + `scorescope` `npm run verify` + CI Python `pytest`, 2026-12-17)
- [x] `[all]` Version in manifest matches git tag (`0.3.0` lockstep across `package.json` & `pyproject.toml`, verified via `shipcheck manifest` and `release.yml`, 2026-12-19)
- [x] `[all]` Dependency scanning runs in CI (`.github/dependabot.yml` + GitHub vulnerability alerts + `npm audit --audit-level=high` across `scorescope/` & `site/`, 2026-12-17)
- [x] `[all]` No known high/critical vulnerabilities in any dependency tree, and Dependabot alerts are enabled (`0` vulnerabilities across `/`, `/scorescope`, and `/site`, verified via `shipcheck deps`, 2026-12-17)
- [x] `[all]` Automated dependency **update** mechanism exists (`.github/dependabot.yml` configured across npm `/`, `/scorescope`, `/site`, `pip`, and `github-actions`, 2026-12-17)
- [x] `[npm]` Published via OIDC trusted publishing with `--provenance` — configured in `.github/workflows/release.yml` (`npm@11.5.1` OIDC sandbox + `NPM_CONFIG_PROVENANCE=true` + PyPI OIDC `attestations: true` + `actions/attest-build-provenance`, 2026-12-17)
- [x] `[npm]` **Every publishable package** passes `npx @mcptoolshop/shipcheck pack` (`@dogfood-lab/dogfood-vocals@0.3.0`, 2026-12-19)
- [x] `[npm]` `engines.node` set (`>=22.0.0`) · `[pypi]` `requires-python` set (`>=3.11`) (2026-12-17)
- [x] `[npm]` Lockfile committed (`package-lock.json`, `scorescope/package-lock.json`, `site/package-lock.json`) · `[pypi]` Clean wheel + sdist build (`python -m build && twine check --strict dist/*`) (2026-12-17)
- [ ] `[vsix]` SKIP: not a VS Code extension
- [ ] `[desktop]` SKIP: not a desktop installer

## E. Identity (soft gate — does not block ship)

- [x] `[all]` Logo in README header (`mcp-tool-shop-org/brand` `logos/dogfood-vocals/readme.png`, `1024x1024`, PR `#143` merged `2a67b65`, 2026-12-17)
- [x] `[all]` Translations (`polyglot-mcp`, 8 languages: `en`, `ja`, `zh`, `es`, `fr`, `hi`, `it`, `pt-BR`, 0 lost spans, 2026-12-17)
- [x] `[org]` Landing page (`@mcptoolshop/site-theme@2.3.0`) + 8-page Pagefind Starlight Handbook + hosted 5-lens `ScoreScope` (`https://dogfood-lab.github.io/dogfood-vocals/`, 2026-12-17)
- [x] `[all]` GitHub repo metadata: description, homepage (`https://dogfood-lab.github.io/dogfood-vocals/`), and 8 topics (`dogfood-lab/dogfood-vocals`, 2026-12-17)
