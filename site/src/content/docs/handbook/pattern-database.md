---
title: Pattern Knowledge Database
description: How catalog/patterns.json, the stdlib SQLite FTS5 store, and the patterns CLI turn empirical vocal audits into reusable songwriting briefs.
sidebar:
  order: 5
---

The **Pattern Knowledge Database** (`vocal_critic.pattern_db`) is a zero-dependency SQLite FTS5 knowledge base and critique ledger built with Python stdlib (`sqlite3`, `json`, `dataclasses`). It captures empirical vocal craft findings across Waves 1–19 so every original song, reference analysis, and blind ear audit informs the next songwriting brief.

## 1. Seed Catalog (`catalog/patterns.json`)

The bundled seed catalog lives at `catalog/patterns.json` under schema `"vocal-patterns/v1"`. Each pattern record captures a concrete, falsifiable rule:

| Field | Type | Description |
| :--- | :--- | :--- |
| `pattern_id` | `string` | Stable identifier (e.g., `PAT-001`). |
| `title` | `string` | Concise pattern name. |
| `domain` | `string` | Craft domain (`melody`, `diction`, `evaluation`, `prompting`, `mixing`, etc.). |
| `status` | `enum` | `PROVEN`, `FALSIFIED`, or `CANDIDATE`. |
| `wave` | `string` | Research wave provenance (e.g., `Waves 1-18`, `Wave 19`). |
| `summary` | `string` | One-sentence empirical finding. |
| `evidence` | `string` | Controlled A/B or audit evidence backing the status. |
| `actionable_rule` | `string` | Direct rule applied during composition, synthesis, or QA. |
| `tags` | `string[]` | Searchable keywords indexed by SQLite FTS5. |
| `applies_to_original_songs` | `boolean` | Whether the pattern is included in original-song briefs. |

## 2. SQLite FTS5 Store & `patterns` CLI

`PatternDatabase` initializes two core tables (`patterns` and `critiques`) plus an FTS5 virtual table over titles, domains, summaries, rules, and tags. User queries are safely tokenized into prefix `AND` matches.

Use the `vocal-critic patterns` subcommands to query the knowledge base and log critiques:

```bash
# List all empirical patterns (filter optionally by domain or status)
vocal-critic patterns list
vocal-critic patterns list --domain prompting --status PROVEN --json

# Full-text FTS5 search across titles, summaries, rules, and tags
vocal-critic patterns search "baritone octave"
vocal-critic patterns search "whisper wer" --json

# Export a genre-scoped Markdown songwriting brief from PROVEN and FALSIFIED rules
vocal-critic patterns brief --genre ballad --out briefs/ballad-brief.md

# Record a timestamped critique linked to one or more pattern IDs
vocal-critic patterns record-critique \
  --song-id orig_001 \
  --song-kind original \
  --reviewer director \
  --patterns PAT-001,PAT-005 \
  --scores-json '{"naturalness": 4.5, "diction": 5.0}' \
  --summary "Tight ballad onsets with clean scale-locked ornament on phrase 3."
```

Valid critique metadata values are:
- **`song_kind`**: `original`, `reference`, `standard`
- **`reviewer`**: `director`, `ai_studio`, `gemini_agent`, `white_box`

## 3. The Empirical Flywheel

Every production cycle closes a three-stage feedback loop:

1. **Original Song** — Export a songwriting brief (`patterns brief`) that pulls `PROVEN` levers forward and explicitly warns against `FALSIFIED` traps (such as Whisper-only WER checks or synthetic self-bootstrap prompting).
2. **Honest Critique** — Run white-box acoustics (`glitch-scan`, `sheet-diff`, `expression-scan`) alongside blind human or multimodal ear audits, then persist linked findings with `patterns record-critique`.
3. **Reference Shape Atlas** — Distill recurring measured traits and failure modes back into `catalog/patterns.json` (`PROVEN`, `FALSIFIED`, or `CANDIDATE`) and the human vocal shape atlas so future originals start from verified craft baselines rather than guesswork.
