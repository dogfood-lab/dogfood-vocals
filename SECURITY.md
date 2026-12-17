# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.2.x` (`main`) | Yes |
| `0.1.x` | Security fixes only |

## Reporting a Vulnerability

Please report security vulnerabilities privately through **GitHub Private Vulnerability Reporting**:

- **Report URL:** <https://github.com/dogfood-lab/dogfood-vocals/security/advisories/new>

Include:
- Description of the vulnerability and affected surface (`bin/dogfood-vocals.mjs`, `src/dogfood_vocals/`, `src/vocal_critic/`, or `scorescope/`)
- Minimal reproduction command, score JSON, or MusicXML/WAV input
- Version or commit SHA affected
- Potential impact

### Response Timeline

| Action | Target |
| :--- | :--- |
| Acknowledge report | 48 hours |
| Assess severity & triage | 7 days |
| Release fix & advisory | 30 days |

## Threat Model & Data Scope

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` on npm and `dogfood-vocals` on PyPI) and the `ScoreScope` 5-lens scientific instrument operate **100% locally and offline**:

- **Data touched:** Reads packaged catalog metadata (`catalog/catalog.json`), user-supplied vocal audio files (`--vocal`, `--backing`, `--mix`), symbolic `VocalScoreIR` / MusicXML files (`--score`), and writes rendered scores, MusicXML/SVG/PNG sheets, WAV previews, and JSON diagnostics strictly into user-specified `--out-dir` or `--out-json` paths. `ScoreScope` processes imported audio/MusicXML files entirely inside the browser's client-side `WebAudio` / `FileReader` memory.
- **Data NOT touched:** Does not read browser cookies, SSH keys, cloud credentials, environment secrets, or files outside the package directory and explicit CLI input/output arguments.
- **Network egress:** **Off by default (`0` outbound telemetry or analytics requests).** Both the Node CLI (`dogfood-vocals`), the Python DSP/sheet-diff/glitch-forensics engine (`vocal-critic`), and the `ScoreScope` web app execute completely offline with zero telemetry, zero analytics, and zero cloud API calls.
- **Subprocess boundaries:** The Node CLI delegates DSP commands (`preview`, `preflight`, `glitch-scan`, `sheet-diff`, `audit`) to the local Python interpreter via `child_process.spawnSync` with an explicit argument array (`shell: false`), preventing shell metacharacter injection.

## Artifact Verification

Published npm (`@dogfood-lab/dogfood-vocals`) and PyPI (`dogfood-vocals`) releases and GitHub Immutable Releases are built via GitHub Actions OIDC Trusted Publishing with Sigstore SLSA build provenance and digital attestations:

```bash
npm audit signatures
gh attestation verify <artifact> --owner dogfood-lab
```
