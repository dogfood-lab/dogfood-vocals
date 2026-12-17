---
title: Security & Provenance
description: Offline threat model, file and subprocess boundaries, vulnerability reporting, and OIDC Sigstore provenance verification.
sidebar:
  order: 7
---

## Offline Zero-Telemetry Threat Model

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` on npm and `dogfood-vocals` on PyPI) and the `ScoreScope` 5-lens browser instrument are engineered for **100% offline execution**:

- **No telemetry or analytics:** Zero telemetry, crash pings, or background HTTP calls exist anywhere in the Node CLI, Python DSP modules, or `ScoreScope` client bundle.
- **Data touched:**
  - Packaged JSON catalog (`catalog/catalog.json`) and Markdown research monographs (`papers/`).
  - User-specified input WAV/FLAC audio stems (`--vocal`, `--backing`, `--mix`) and symbolic score files (`--score`).
  - User-specified output paths (`--out-dir`, `--out-json`, `--svg`, `--png`, `--ledger`).
  - In `ScoreScope`, user-imported audio and MusicXML/`score.json` files are decoded exclusively in browser `WebAudio` / `ArrayBuffer` memory and never uploaded to any server.
- **Data NOT touched:** Never accesses environment secrets, API tokens, SSH keys, browser cookies, or directories outside explicit CLI input/output flags.
- **Zero-shell subprocess delegation:** When `npx @dogfood-lab/dogfood-vocals` bridges DSP subcommands (`preview`, `preflight`, `glitch-scan`, `sheet-diff`, `audit`) to Python, `bin/dogfood-vocals.mjs` calls `child_process.spawnSync(pyBin, ["-m", pyModule, ...args], { shell: false })`, eliminating shell metacharacter injection.

## Supply-Chain & OIDC Provenance Verification

Releases are built exclusively on GitHub Actions from commit-SHA-pinned workflows (`.github/workflows/release.yml`) using:

1. **npm OIDC Trusted Publishing (`--provenance`)** with Sigstore transparency log entries.
2. **PyPI OIDC Trusted Publishing (`attestations: true`)** via the protected `pypi` environment.
3. **SLSA Build Provenance (`actions/attest-build-provenance`)** and `SHA256SUMS` sealed inside **GitHub Immutable Releases**.

Verify any downloaded release artifact locally:

```bash
# Verify npm registry Sigstore provenance signatures
npm audit signatures

# Verify GitHub SLSA build attestation on any release tarball or wheel
gh attestation verify dogfood-lab-dogfood-vocals-0.2.0.tgz --owner dogfood-lab
gh attestation verify dogfood_vocals-0.2.0-py3-none-any.whl --owner dogfood-lab
```

## Reporting a Vulnerability

Report security issues privately via **GitHub Private Vulnerability Reporting**:

- <https://github.com/dogfood-lab/dogfood-vocals/security/advisories/new>

We acknowledge reports within **48 hours**, complete severity triage within **7 days**, and target patched advisories within **30 days**.
