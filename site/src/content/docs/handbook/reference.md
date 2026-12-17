---
title: CLI & SDK Reference
description: Complete command-line flags, exit codes, structured error envelope, Node.js ESM exports, and Python APIs.
sidebar:
  order: 6
---

## Node.js CLI (`npx @dogfood-lab/dogfood-vocals`)

Requires **Node.js `>= 22.0.0`**. Zero third-party npm runtime dependencies.

```text
dogfood-vocals list [--kind drill|standard] [--json]
dogfood-vocals drills [--json]
dogfood-vocals standards [--json]
dogfood-vocals singers [--json]
dogfood-vocals laws [--json]
dogfood-vocals papers [--json]
dogfood-vocals scorescope [--json]
dogfood-vocals show <id-or-code> [--json]
dogfood-vocals preview <item-id> --out-dir <dir> [--singer solomon|celeste] [--backing-only] [--no-png] [--no-salamander]
dogfood-vocals preflight --score <score.json>
dogfood-vocals glitch-scan --vocal <dry.wav> [--score <score.json>] [--no-fcpe] [--out-json <report.json>]
dogfood-vocals sheet-diff --vocal <dry.wav> --score <score.json> --out-dir <dir> [--no-basic-pitch] [--no-fcpe] [--no-png]
dogfood-vocals audit --vocal <dry.wav> [--backing <wav>] [--mix <wav>] [--score <score.json>] [--no-fcpe]
dogfood-vocals --version
dogfood-vocals --help
```

### Exit Codes & Structured Error Shape

| Exit Code | Meaning |
| :--- | :--- |
| `0` | Success (or `PASS` / `WARN` critic verdict) |
| `1` | Runtime error, missing Python DSP dependency on bridged commands, or `FAIL` critic verdict |
| `2` | Invalid CLI usage, missing flag value, or unknown catalog ID |

When `--json` is passed, errors emit pure JSON to `stderr` matching the org-wide Structured Error Shape:

```json
{
  "code": "INPUT_UNKNOWN_ITEM",
  "message": "No catalog item matched 'S99'.",
  "hint": "Try one of: M01_vowel_sustain, ..., S04_swing_low_sweet_chariot",
  "retryable": false
}
```

Pass `--debug` to include diagnostic stack traces on unexpected runtime exceptions.

---

## Node.js ESM SDK (`@dogfood-lab/dogfood-vocals`)

Full TypeScript declarations ship in `src/index.d.ts`:

```ts
import {
  VocalsCliError,
  getPackageVersion,
  loadCatalog,
  listDrills,
  listStandards,
  listAllBenchmarks,
  listSingers,
  getSinger,
  listLaws,
  listMonographs,
  getScoreScopeUrls,
  getCatalogItem,
} from "@dogfood-lab/dogfood-vocals";
```

| Function | Return Type | Description |
| :--- | :--- | :--- |
| `getPackageVersion()` | `string` | Current semver version (`"0.2.0"`). |
| `loadCatalog()` | `VocalsCatalog` | Parses `catalog/catalog.json` (`dogfood-vocals-catalog/v1`). |
| `listDrills()` | `DrillItem[]` | Returns Bel Canto mechanics drills `M01–M07`. |
| `listStandards()` | `StandardItem[]` | Returns worldwide public-domain standards `S01–S04`. |
| `listAllBenchmarks()` | `(DrillItem \| StandardItem)[]` | Combined 11-item benchmark catalog. |
| `listSingers()` / `getSinger(id)` | `SingerAnchor[]` / `SingerAnchor` | Verified sweet-spot MIDI bounds and tonic anchors for `solomon` and `celeste`. |
| `listLaws()` | `WhiteBoxSvsLaw[]` | The 8 falsifiable White-Box Flow-Matching SVS Laws (`LAW-I` .. `LAW-VIII`). |
| `listMonographs()` | `MonographSummary[]` | Metadata, local paths, and GitHub URLs for Monographs I & II. |
| `getScoreScopeUrls()` | `ScoreScopeUrls` | Live GitHub Pages URL, handbook URL, and local source path for `ScoreScope`. |
| `getCatalogItem(idOrCode)` | `Record<string, unknown>` | Resolves short codes (`"M01"`, `"S01"`, `"LAW-V"`) or full IDs. |

---

## Python CLI & API (`dogfood-vocals` on PyPI)

Requires **Python `>= 3.11`** (`numpy>=1.26`, `scipy>=1.12`).

### Console Scripts

- `dogfood-vocals list [--json]`
- `dogfood-vocals preview <item_id|all> --out-dir <dir> [--singer solomon|celeste] [--backing-only] [--no-png] [--no-salamander]`
- `vocal-critic preflight --score <score.json>`
- `vocal-critic glitch-scan --vocal <dry.wav> [--score <score.json>] [--no-fcpe] [--out-json <path>]`
- `vocal-critic sheet-diff --vocal <dry.wav> --score <score.json> --out-dir <dir> [--stem <name>] [--no-basic-pitch] [--no-fcpe] [--no-png] [--ledger <lever_matrix.json>]`
- `vocal-critic shape-atlas (--manifest <list.json> | --vocal <dry.wav>) --out-dir <dir> [--tier ...] [--style ...] [--no-fcpe]`
- `vocal-critic audit --vocal <dry.wav> [--backing <wav>] [--mix <wav>] [--score <score.json>] [--svg <out.svg>] [--png <out.png>] [--no-fcpe]`

### Key Python Imports

```python
from dogfood_vocals import ALL_CATALOG, DRILL_CATALOG, STANDARDS_CATALOG, render_clean_vocal_guide
from vocal_critic.preflight import audit_score_preflight
from vocal_critic.glitch_forensics import audit_vocal_glitches
from vocal_critic.sheet_diff import run_sheet_diff_audit, build_diff_musicxml
from vocal_critic.shape_profiler import profile_vocal_recording
```
