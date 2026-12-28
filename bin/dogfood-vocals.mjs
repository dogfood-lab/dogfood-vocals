#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import {
  VocalsCliError,
  getCatalogItem,
  getPackageVersion,
  getReferenceStudy,
  getScoreScopeUrls,
  listAllBenchmarks,
  listDrills,
  listLaws,
  listMonographs,
  listReferenceStudies,
  listSingers,
  listStandards,
} from "../src/index.mjs";

const PKG_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");

const HELP_TEXT = `dogfood-vocals — Open-source vocal craft drills, PD song benchmarks, glitch forensics & ScoreScope

Usage:
  dogfood-vocals list [--kind drill|standard] [--json]
  dogfood-vocals drills [--json]
  dogfood-vocals standards [--json]
  dogfood-vocals singers [--json]
  dogfood-vocals laws [--json]
  dogfood-vocals papers [--json]
  dogfood-vocals scorescope [--json]
  dogfood-vocals show <id-or-code> [--json]
  dogfood-vocals preview <item-id> --out-dir <dir> [--singer solomon|celeste] [--style studio_piano_bass|swung_jazz_blues|piano_ballad|arpeggio_68|drone_and_guide] [--arrangement-arc pyramid|homecoming_ballad] [--backing-only] [--no-png] [--no-salamander]
  dogfood-vocals preflight --score <score.json>
  dogfood-vocals expression-scan <wav> [--score <score.json>] [--json]
  dogfood-vocals vibrato-scan <wav> [--score <score.json>] [--json]
  dogfood-vocals scorecard <wav> [--score <score.json>] [--backing <wav>] [--max-rubato-lag-ms <ms>] [--scat-groove] [--json | --markdown] [--out-json <report.json>] [--no-fcpe]
  dogfood-vocals pocket-scan --vocal <dry.wav> --backing <wav> [--json]
  dogfood-vocals cry-scan <wav> [--f0 <hz>] [--json]
  dogfood-vocals scat-scan <wav> [--no-fcpe] [--no-archival-bandlimit] [--json]
  dogfood-vocals glitch-scan --vocal <dry.wav> [--score <score.json>] [--max-rubato-lag-ms <ms>] [--no-fcpe] [--out-json <report.json>]
  dogfood-vocals sheet-diff --vocal <dry.wav> --score <score.json> --out-dir <dir> [--no-basic-pitch] [--no-fcpe] [--no-png]
  dogfood-vocals shape-atlas (--manifest <manifest.json> | --vocal <dry.wav>) --out-dir <dir> [--score <score.json>] [--tier tier1_full_physics|tier2_pitch_rubato|synthetic_render] [--style folk_hymn|gospel_soul|lyric_classical] [--melody-template new_britain|calibration_notes] [--title <title>] [--no-fcpe] [--no-png]
  dogfood-vocals patterns <list|search|brief|record-critique|extract-shape|import-candidates|promote|critiques|stats> [options]
  dogfood-vocals studies <list|show <study_id>> [--json]
  dogfood-vocals studies analyze --study-id <REF-003> --manifest <manifest.json> --out-dir <dir> [--db <patterns.db>] [--json]
  dogfood-vocals originals compile <spec.json> [--out-score <score.json>] [--elastic-rubato] [--json]
  dogfood-vocals audit --vocal <dry.wav> [--backing <wav>] [--mix <wav>] [--score <score.json>] [--no-fcpe]
  dogfood-vocals --version
  dogfood-vocals --help

Options:
  --json     Emit deterministic JSON to stdout (or structured error JSON to stderr)
  --debug    Include diagnostic stack trace on unexpected runtime errors

Exit Codes:
  0  Success (or PASS/WARN audit verdict)
  1  Runtime error or FAIL audit verdict
  2  Invalid CLI usage or unknown catalog identifier
`;

function emitError(err, asJson, debug) {
  const structured =
    err instanceof VocalsCliError
      ? err
      : new VocalsCliError(
          "RUNTIME_UNEXPECTED",
          err instanceof Error ? err.message : String(err),
          "Run `dogfood-vocals --help` for usage details.",
          false,
          1,
        );
  if (asJson) {
    const payload = structured.toJSON();
    if (debug && err instanceof Error && err.stack) {
      payload.stack = err.stack;
    }
    process.stderr.write(`${JSON.stringify(payload, null, 2)}\n`);
  } else {
    process.stderr.write(
      `Error [${structured.code}]: ${structured.message}\nHint: ${structured.hint}\n`,
    );
    if (debug && err instanceof Error && err.stack) {
      process.stderr.write(`${err.stack}\n`);
    }
  }
  process.exitCode = structured.exitCode;
}

function parseNodeArgs(args, { valueFlags = [], booleanFlags = [], maxPositionals = 0, commandName = "" } = {}) {
  const valueSet = new Set(valueFlags);
  const boolSet = new Set(["--json", "--debug", "--help", "-h", ...booleanFlags]);
  const flags = new Set();
  const values = Object.create(null);
  const positionals = [];

  for (let i = 0; i < args.length; i += 1) {
    const token = args[i];
    if (token === "--") {
      positionals.push(...args.slice(i + 1));
      break;
    }
    if (token.startsWith("-") && token !== "-") {
      const eqIdx = token.indexOf("=");
      if (eqIdx !== -1) {
        const flag = token.slice(0, eqIdx);
        const val = token.slice(eqIdx + 1);
        if (valueSet.has(flag)) {
          if (val === "") {
            throw new VocalsCliError(
              "INPUT_MISSING_FLAG_VALUE",
              `Flag ${flag} requires a value.`,
              "Run `dogfood-vocals --help` for flag syntax.",
              false,
              2,
            );
          }
          values[flag] = val;
          continue;
        }
        if (boolSet.has(flag)) {
          throw new VocalsCliError(
            "INPUT_INVALID_FLAG",
            `Flag ${flag} does not accept a value.`,
            "Run `dogfood-vocals --help` for flag syntax.",
            false,
            2,
          );
        }
        throw new VocalsCliError(
          "INPUT_UNKNOWN_FLAG",
          `Unknown option '${flag}'.`,
          "Run `dogfood-vocals --help` for valid options.",
          false,
          2,
        );
      }
      if (boolSet.has(token)) {
        flags.add(token);
        continue;
      }
      if (valueSet.has(token)) {
        if (i + 1 >= args.length || args[i + 1].startsWith("-")) {
          throw new VocalsCliError(
            "INPUT_MISSING_FLAG_VALUE",
            `Flag ${token} requires a value.`,
            "Run `dogfood-vocals --help` for flag syntax.",
            false,
            2,
          );
        }
        values[token] = args[i + 1];
        i += 1;
        continue;
      }
      throw new VocalsCliError(
        "INPUT_UNKNOWN_FLAG",
        `Unknown option '${token}'.`,
        "Run `dogfood-vocals --help` for valid options.",
        false,
        2,
      );
    }
    positionals.push(token);
  }

  const help = flags.has("--help") || flags.has("-h");
  if (!help && positionals.length > maxPositionals) {
    throw new VocalsCliError(
      "INPUT_UNEXPECTED_ARG",
      `Unexpected argument '${positionals[maxPositionals]}'${commandName ? ` for '${commandName}'` : ""}.`,
      "Run `dogfood-vocals --help` for usage details.",
      false,
      2,
    );
  }

  return {
    help,
    asJson: flags.has("--json"),
    flags,
    values,
    positionals,
  };
}

function resolvePythonBin() {
  const winPy = join(PKG_ROOT, ".venv", "Scripts", "python.exe");
  const nixPy = join(PKG_ROOT, ".venv", "bin", "python");
  if (existsSync(winPy)) return winPy;
  if (existsSync(nixPy)) return nixPy;
  if (process.env.PYTHON) return process.env.PYTHON;
  if (process.platform !== "win32") {
    const probe = spawnSync("python3", ["--version"], { stdio: "ignore", shell: false });
    if (probe.status === 0) return "python3";
  }
  return "python";
}

function runPythonBridge(pyModule, pyArgs) {
  const pyBin = resolvePythonBin();
  const localSrc = join(PKG_ROOT, "src");
  const env = { ...process.env };
  if (existsSync(join(localSrc, "dogfood_vocals"))) {
    env.PYTHONPATH = env.PYTHONPATH
      ? `${localSrc}${process.platform === "win32" ? ";" : ":"}${env.PYTHONPATH}`
      : localSrc;
  }
  const res = spawnSync(pyBin, ["-m", pyModule, ...pyArgs], {
    cwd: process.cwd(),
    env,
    stdio: "inherit",
    shell: false,
  });
  if (res.error) {
    throw new VocalsCliError(
      "DEP_PYTHON_UNAVAILABLE",
      `Unable to launch Python DSP module '${pyModule}': ${res.error.message}`,
      "Install the Python package (`pip install dogfood-vocals[audio,sheet]`) and ensure `python` is on PATH.",
      false,
      1,
    );
  }
  process.exitCode = res.status ?? 1;
}

function run(argv) {
  if (argv.length === 0 || argv[0] === "--help" || argv[0] === "-h") {
    process.stdout.write(HELP_TEXT);
    return;
  }
  if (argv[0] === "--version" || argv[0] === "-v") {
    process.stdout.write(`${getPackageVersion()}\n`);
    return;
  }

  const cmd = argv[0];
  const cmdArgs = argv.slice(1);

  if (cmd === "list") {
    const parsed = parseNodeArgs(cmdArgs, { valueFlags: ["--kind"], commandName: "list" });
    if (parsed.help) {
      process.stdout.write(HELP_TEXT);
      return;
    }
    const kind = parsed.values["--kind"] ?? "all";
    if (!["all", "drill", "standard"].includes(kind)) {
      throw new VocalsCliError(
        "INPUT_INVALID_KIND",
        `Invalid --kind '${kind}'.`,
        "Choose `--kind drill` or `--kind standard` (or omit `--kind` for all).",
        false,
        2,
      );
    }
    const items =
      kind === "drill"
        ? listDrills()
        : kind === "standard"
          ? listStandards()
          : listAllBenchmarks();
    if (parsed.asJson) {
      process.stdout.write(`${JSON.stringify(items, null, 2)}\n`);
      return;
    }
    for (const r of items) {
      process.stdout.write(`[${r.kind.padEnd(8)}] ${r.id.padEnd(28)} | ${r.title}\n`);
    }
    return;
  }

  if (cmd === "drills") {
    const parsed = parseNodeArgs(cmdArgs, { commandName: "drills" });
    if (parsed.help) {
      process.stdout.write(HELP_TEXT);
      return;
    }
    const drills = listDrills();
    if (parsed.asJson) {
      process.stdout.write(`${JSON.stringify(drills, null, 2)}\n`);
      return;
    }
    for (const d of drills) {
      process.stdout.write(`${d.code}  ${d.id.padEnd(27)} ${d.title}\n     Lever: ${d.lever}\n`);
    }
    return;
  }

  if (cmd === "standards") {
    const parsed = parseNodeArgs(cmdArgs, { commandName: "standards" });
    if (parsed.help) {
      process.stdout.write(HELP_TEXT);
      return;
    }
    const standards = listStandards();
    if (parsed.asJson) {
      process.stdout.write(`${JSON.stringify(standards, null, 2)}\n`);
      return;
    }
    for (const s of standards) {
      process.stdout.write(`${s.code}  ${s.id.padEnd(27)} ${s.title} [${s.meter}]\n     Stress test: ${s.stress_test}\n`);
    }
    return;
  }

  if (cmd === "singers") {
    const parsed = parseNodeArgs(cmdArgs, { commandName: "singers" });
    if (parsed.help) {
      process.stdout.write(HELP_TEXT);
      return;
    }
    const singers = listSingers();
    if (parsed.asJson) {
      process.stdout.write(`${JSON.stringify(singers, null, 2)}\n`);
      return;
    }
    for (const s of singers) {
      process.stdout.write(
        `${s.id.padEnd(10)} ${s.voice_type.padEnd(11)} ${s.range_label} (MIDI ${s.sweep_low}-${s.sweep_hi}, center ${s.center_key})\n`,
      );
    }
    return;
  }

  if (cmd === "laws") {
    const parsed = parseNodeArgs(cmdArgs, { commandName: "laws" });
    if (parsed.help) {
      process.stdout.write(HELP_TEXT);
      return;
    }
    const laws = listLaws();
    if (parsed.asJson) {
      process.stdout.write(`${JSON.stringify(laws, null, 2)}\n`);
      return;
    }
    for (const l of laws) {
      process.stdout.write(`${l.id.padEnd(9)} ${l.title}\n          ${l.summary}\n`);
    }
    return;
  }

  if (cmd === "papers") {
    const parsed = parseNodeArgs(cmdArgs, { commandName: "papers" });
    if (parsed.help) {
      process.stdout.write(HELP_TEXT);
      return;
    }
    const papers = listMonographs();
    if (parsed.asJson) {
      process.stdout.write(`${JSON.stringify(papers, null, 2)}\n`);
      return;
    }
    for (const p of papers) {
      process.stdout.write(`${p.id} (${p.date}): ${p.title}\n  ${p.githubUrl}\n`);
    }
    return;
  }

  if (cmd === "scorescope") {
    const parsed = parseNodeArgs(cmdArgs, { commandName: "scorescope" });
    if (parsed.help) {
      process.stdout.write(HELP_TEXT);
      return;
    }
    const info = getScoreScopeUrls();
    if (parsed.asJson) {
      process.stdout.write(`${JSON.stringify(info, null, 2)}\n`);
      return;
    }
    process.stdout.write(
      `ScoreScope 5-Lens Instrument:\n  Live Web App: ${info.hostedUrl}\n  Handbook:     ${info.handbookUrl}\n  Local Source: ${info.localPath ?? "(clone repository for local Vite workspace)"}\n`,
    );
    return;
  }

  if (cmd === "show") {
    const parsed = parseNodeArgs(cmdArgs, { maxPositionals: 1, commandName: "show" });
    if (parsed.help) {
      process.stdout.write(HELP_TEXT);
      return;
    }
    const item = getCatalogItem(parsed.positionals[0]);
    process.stdout.write(`${JSON.stringify(item, null, 2)}\n`);
    return;
  }

  if (cmd === "preview") {
    const forward = cmdArgs.filter((a) => a !== "--debug");
    runPythonBridge("dogfood_vocals", ["preview", ...forward]);
    return;
  }

  if (cmd === "studies") {
    if (cmdArgs[0] === "analyze") {
      const forward = cmdArgs.filter((a) => a !== "--debug");
      runPythonBridge("dogfood_vocals.cli", [cmd, ...forward]);
      return;
    }
    if (cmdArgs.length === 0 || cmdArgs[0].startsWith("-")) {
      const parsed = parseNodeArgs(cmdArgs, { commandName: "studies" });
      if (parsed.help) {
        process.stdout.write(HELP_TEXT);
        return;
      }
      const studies = listReferenceStudies();
      if (parsed.asJson) {
        process.stdout.write(`${JSON.stringify(studies, null, 2)}\n`);
        return;
      }
      for (const s of studies) {
        process.stdout.write(`${s.study_id}  ${s.title.padEnd(28)} [${s.meter}, ${s.mode}, key ${s.recommended_key}]\n`);
      }
      return;
    }
    const subCmd = cmdArgs[0];
    const subArgs = cmdArgs.slice(1);
    if (subCmd === "list") {
      const parsed = parseNodeArgs(subArgs, { commandName: "studies list" });
      if (parsed.help) {
        process.stdout.write(HELP_TEXT);
        return;
      }
      const studies = listReferenceStudies();
      if (parsed.asJson) {
        process.stdout.write(`${JSON.stringify(studies, null, 2)}\n`);
        return;
      }
      for (const s of studies) {
        process.stdout.write(`${s.study_id}  ${s.title.padEnd(28)} [${s.meter}, ${s.mode}, key ${s.recommended_key}]\n`);
      }
      return;
    }
    if (subCmd === "show") {
      const parsed = parseNodeArgs(subArgs, { maxPositionals: 1, commandName: "studies show" });
      if (parsed.help) {
        process.stdout.write(HELP_TEXT);
        return;
      }
      const hit = getReferenceStudy(parsed.positionals[0]);
      if (parsed.asJson) {
        process.stdout.write(`${JSON.stringify(hit, null, 2)}\n`);
        return;
      }
      process.stdout.write(`${hit.study_id}: ${hit.title} (${hit.license})\n  Meter: ${hit.meter} | Mode: ${hit.mode} | Key: ${hit.recommended_key}\n  Voices: ${hit.target_voices.join(", ")}\n`);
      return;
    }
    throw new VocalsCliError(
      "INPUT_UNKNOWN_COMMAND",
      `Unknown studies subcommand '${subCmd}'.`,
      "Use `dogfood-vocals studies list [--json]`, `dogfood-vocals studies show <study_id> [--json]`, or `dogfood-vocals studies analyze --study-id <id> --manifest <path> --out-dir <dir>`.",
      false,
      2,
    );
  }

  if (cmd === "originals") {
    const forward = argv.slice(1).filter((a) => a !== "--debug");
    runPythonBridge("dogfood_vocals.cli", [cmd, ...forward]);
    return;
  }

  if (["preflight", "expression-scan", "vibrato-scan", "scorecard", "pocket-scan", "cry-scan", "scat-scan", "glitch-scan", "sheet-diff", "shape-atlas", "patterns", "audit"].includes(cmd)) {
    const forward = argv.slice(1).filter((a) => a !== "--debug");
    runPythonBridge("vocal_critic", [cmd, ...forward]);
    return;
  }

  throw new VocalsCliError(
    "INPUT_UNKNOWN_COMMAND",
    `Unknown command '${cmd}'.`,
    "Valid commands: list, drills, standards, singers, laws, papers, scorescope, show, preview, preflight, expression-scan, vibrato-scan, scorecard, pocket-scan, cry-scan, scat-scan, glitch-scan, sheet-diff, shape-atlas, patterns, studies, originals, audit. Run `dogfood-vocals --help`.",
    false,
    2,
  );
}

const debugMode = process.argv.includes("--debug");
try {
  run(process.argv.slice(2));
} catch (err) {
  emitError(err, process.argv.includes("--json"), debugMode);
}
