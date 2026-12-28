import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  VocalsCliError,
  getCatalogItem,
  getPackageVersion,
  getPattern,
  getReferenceStudy,
  getScoreScopeUrls,
  getSinger,
  listAllBenchmarks,
  listDrills,
  listLaws,
  listMonographs,
  listPatterns,
  listReferenceStudies,
  listSingers,
  listStandards,
  loadCatalog,
  loadPatternsCatalog,
  loadReferenceStudiesCatalog,
} from "../src/index.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CLI = join(ROOT, "bin", "dogfood-vocals.mjs");

function runCli(args) {
  return spawnSync(process.execPath, [CLI, ...args], {
    cwd: ROOT,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
}

test("catalog exposes M01-M07 Bel Canto drills, S01-S04 PD standards, singers, laws, and monographs", () => {
  const catalog = loadCatalog();
  assert.equal(catalog.schema_version, "dogfood-vocals-catalog/v1");
  assert.equal(listDrills().length, 7);
  assert.equal(listStandards().length, 4);
  assert.equal(listAllBenchmarks().length, 11);
  assert.equal(listSingers().length, 2);
  assert.equal(listLaws().length, 8);
  assert.equal(listMonographs().length, 2);

  const solomon = getSinger("solomon");
  assert.equal(solomon.voice_type, "baritone");
  assert.equal(solomon.sweep_low, 50);
  assert.equal(solomon.sweep_hi, 65);

  const celeste = getSinger("celeste");
  assert.equal(celeste.voice_type, "warm_alto");
  assert.equal(celeste.sweep_low, 53);
  assert.equal(celeste.sweep_hi, 68);

  assert.equal(getCatalogItem("M01").id, "M01_vowel_sustain");
  assert.equal(getCatalogItem("S01").id, "S01_amazing_grace");
  assert.equal(getCatalogItem("LAW-VIII").id, "LAW-VIII");

  for (const paper of listMonographs()) {
    assert.ok(existsSync(paper.localPath), `Missing monograph file: ${paper.localPath}`);
  }

  const scope = getScoreScopeUrls();
  assert.equal(scope.hostedUrl, "https://dogfood-lab.github.io/dogfood-vocals/scorescope/");
  assert.equal(scope.localSourceAvailable, true);
});

test("shipped CLI binary satisfies --version, --help, JSON commands, and structured exit code 2 on bad args", () => {
  const ver = runCli(["--version"]);
  assert.equal(ver.status, 0);
  assert.equal(ver.stdout.trim(), getPackageVersion());

  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /glitch-scan/);
  assert.match(help.stdout, /scorescope/);

  const allJson = runCli(["list", "--json"]);
  assert.equal(allJson.status, 0);
  assert.equal(JSON.parse(allJson.stdout).length, 11);

  const drillsOnly = runCli(["list", "--kind", "drill", "--json"]);
  assert.equal(drillsOnly.status, 0);
  assert.equal(JSON.parse(drillsOnly.stdout).length, 7);

  const lawsJson = runCli(["laws", "--json"]);
  assert.equal(lawsJson.status, 0);
  assert.equal(JSON.parse(lawsJson.stdout).length, 8);

  const showS01 = runCli(["show", "S01", "--json"]);
  assert.equal(showS01.status, 0);
  assert.equal(JSON.parse(showS01.stdout).id, "S01_amazing_grace");

  const badCmd = runCli(["unknown-subcommand", "--json"]);
  assert.equal(badCmd.status, 2);
  const errObj = JSON.parse(badCmd.stderr);
  assert.equal(errObj.code, "INPUT_UNKNOWN_COMMAND");
  assert.equal(typeof errObj.hint, "string");
  assert.equal(errObj.retryable, false);

  const badFlag = runCli(["list", "--kind", "--json"]);
  assert.equal(badFlag.status, 2);
  assert.equal(JSON.parse(badFlag.stderr).code, "INPUT_MISSING_FLAG_VALUE");

  assert.throws(
    () => getSinger("nonexistent-voice"),
    (err) => err instanceof VocalsCliError && err.code === "INPUT_UNKNOWN_SINGER" && err.exitCode === 2,
  );
});

test("Fix B/C: shape-atlas appears in help and unknown-command hint, getCatalogItem matches voice_type and hints all entity IDs", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals shape-atlas/);
  assert.match(help.stdout, /--manifest/);
  assert.match(help.stdout, /--melody-template/);

  const badCmd = runCli(["nonexistent-cmd", "--json"]);
  assert.equal(badCmd.status, 2);
  const badCmdErr = JSON.parse(badCmd.stderr);
  assert.match(badCmdErr.hint, /shape-atlas/);

  const baritone = getCatalogItem("BARITONE");
  assert.equal(baritone.kind, "singer");
  assert.equal(baritone.id, "solomon");

  const warmAlto = getCatalogItem("warm_alto");
  assert.equal(warmAlto.kind, "singer");
  assert.equal(warmAlto.id, "celeste");

  assert.throws(
    () => getCatalogItem("does-not-exist"),
    (err) => {
      assert.ok(err instanceof VocalsCliError);
      assert.equal(err.code, "INPUT_UNKNOWN_ITEM");
      assert.equal(err.exitCode, 2);
      assert.match(err.hint, /solomon/);
      assert.match(err.hint, /celeste/);
      assert.match(err.hint, /LAW-I/);
      assert.match(err.hint, /monograph|M01_vowel_sustain/);
      return true;
    },
  );
});

test("Fix A/D: cross-runtime preview resolves POSIX python3 fallback and emits WAV/MusicXML when numpy+scipy are installed", () => {
  const outDir = mkdtempSync(join(tmpdir(), "dv-cross-runtime-"));
  try {
    if (process.platform !== "win32" && !existsSync(join(ROOT, ".venv"))) {
      const fakeBin = join(outDir, "fake-bin");
      mkdtempSync(join(outDir, "sub-"));
      spawnSync("mkdir", ["-p", fakeBin]);
      const shim = join(fakeBin, "python3");
      writeFileSync(
        shim,
        '#!/bin/sh\nif [ "$1" = "--version" ]; then echo "Python 3.11.0"; exit 0; fi\necho "FORWARDED:$*"\nexit 0\n',
        "utf8",
      );
      chmodSync(shim, 0o755);
      const shimEnv = { ...process.env, PATH: `${fakeBin}:${process.env.PATH || ""}` };
      delete shimEnv.PYTHON;
      const shimRes = spawnSync(
        process.execPath,
        [CLI, "preview", "S01", "--out-dir", outDir],
        { cwd: ROOT, env: shimEnv, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
      );
      assert.equal(shimRes.status, 0, `stderr: ${shimRes.stderr}`);
      assert.match(shimRes.stdout, /FORWARDED:-m dogfood_vocals preview S01/);
    }

    const cleanEnv = { ...process.env };
    delete cleanEnv.PYTHON;
    const pyCandidate =
      process.platform === "win32"
        ? existsSync(join(ROOT, ".venv", "Scripts", "python.exe"))
          ? join(ROOT, ".venv", "Scripts", "python.exe")
          : "python"
        : existsSync(join(ROOT, ".venv", "bin", "python"))
          ? join(ROOT, ".venv", "bin", "python")
          : "python3";
    const depProbe = spawnSync(pyCandidate, ["-c", "import numpy, scipy"], {
      stdio: "ignore",
      shell: false,
    });
    if (depProbe.status === 0) {
      const res = spawnSync(
        process.execPath,
        [CLI, "preview", "S01", "--singer", "celeste", "--out-dir", outDir, "--no-salamander", "--no-png"],
        {
          cwd: ROOT,
          env: cleanEnv,
          encoding: "utf8",
          stdio: ["ignore", "pipe", "pipe"],
        },
      );
      assert.equal(res.status, 0, `stderr: ${res.stderr}`);
      const payload = JSON.parse(res.stdout);
      assert.equal(payload.length, 1);
      assert.equal(payload[0].id, "S01_amazing_grace");
      assert.equal(payload[0].singer, "celeste");
      assert.ok(existsSync(payload[0].score_path));
      assert.ok(existsSync(payload[0].musicxml_path));
      assert.ok(existsSync(payload[0].wav_path));

      const badSinger = spawnSync(
        process.execPath,
        [CLI, "preview", "S01", "--singer", "baritone-invalid", "--out-dir", outDir, "--no-salamander", "--no-png"],
        {
          cwd: ROOT,
          env: cleanEnv,
          encoding: "utf8",
          stdio: ["ignore", "pipe", "pipe"],
        },
      );
      assert.equal(badSinger.status, 2);
    }
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});


test("Sprint 4: expression-scan appears in help/hints and runs cross-runtime when numpy+scipy are installed", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals expression-scan/);

  const badCmd = runCli(["unknown-sprint4-cmd", "--json"]);
  assert.equal(badCmd.status, 2);
  const errObj = JSON.parse(badCmd.stderr);
  assert.match(errObj.hint, /expression-scan/);

  const cleanEnv = { ...process.env };
  delete cleanEnv.PYTHON;
  const pyCandidate =
    process.platform === "win32"
      ? existsSync(join(ROOT, ".venv", "Scripts", "python.exe"))
        ? join(ROOT, ".venv", "Scripts", "python.exe")
        : "python"
      : existsSync(join(ROOT, ".venv", "bin", "python"))
        ? join(ROOT, ".venv", "bin", "python")
        : "python3";
  const depProbe = spawnSync(pyCandidate, ["-c", "import numpy, scipy"], {
    stdio: "ignore",
    shell: false,
  });
  if (depProbe.status === 0) {
    const outDir = mkdtempSync(join(tmpdir(), "dv-expr-scan-"));
    try {
      const wavPath = join(outDir, "flat.wav");
      const gen = spawnSync(
        pyCandidate,
        [
          "-c",
          `import wave, numpy as np; sr=16000; t=np.arange(sr)/sr; y=(0.2*np.sin(2*np.pi*261.63*t)*32767).astype(np.int16); w=wave.open(${JSON.stringify(wavPath)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes()); w.close()`,
        ],
        { encoding: "utf8", shell: false },
      );
      assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);
      const res = spawnSync(
        process.execPath,
        [CLI, "expression-scan", wavPath, "--json"],
        { cwd: ROOT, env: cleanEnv, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
      );
      assert.ok(res.status === 0 || res.status === 1, `unexpected exit ${res.status}: ${res.stderr}`);
      const payload = JSON.parse(res.stdout);
      assert.equal(typeof payload.verdict, "string");
      assert.equal(typeof payload.glare_to_warmth_db, "number");
    } finally {
      rmSync(outDir, { recursive: true, force: true });
    }
  }
});


test("Sprint 11: vibrato-scan appears in help/hints and runs cross-runtime when numpy+scipy are installed", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals vibrato-scan/);

  const badCmd = runCli(["unknown-sprint11-cmd", "--json"]);
  assert.equal(badCmd.status, 2);
  const errObj = JSON.parse(badCmd.stderr);
  assert.match(errObj.hint, /vibrato-scan/);

  const cleanEnv = { ...process.env };
  delete cleanEnv.PYTHON;
  const pyCandidate =
    process.platform === "win32"
      ? existsSync(join(ROOT, ".venv", "Scripts", "python.exe"))
        ? join(ROOT, ".venv", "Scripts", "python.exe")
        : "python"
      : existsSync(join(ROOT, ".venv", "bin", "python"))
        ? join(ROOT, ".venv", "bin", "python")
        : "python3";
  const depProbe = spawnSync(pyCandidate, ["-c", "import numpy, scipy"], {
    stdio: "ignore",
    shell: false,
  });
  if (depProbe.status === 0) {
    const outDir = mkdtempSync(join(tmpdir(), "dv-vib-scan-"));
    try {
      const wavPath = join(outDir, "flat.wav");
      const gen = spawnSync(
        pyCandidate,
        [
          "-c",
          `import wave, numpy as np; sr=16000; t=np.arange(int(sr*1.2))/sr; y=(0.25*np.sin(2*np.pi*261.63*t)*32767).astype(np.int16); w=wave.open(${JSON.stringify(wavPath)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes()); w.close()`,
        ],
        { encoding: "utf8", shell: false },
      );
      assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);
      const res = spawnSync(
        process.execPath,
        [CLI, "vibrato-scan", wavPath, "--json"],
        { cwd: ROOT, env: cleanEnv, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
      );
      assert.ok(res.status === 0 || res.status === 1, `unexpected exit ${res.status}: ${res.stderr}`);
      const payload = JSON.parse(res.stdout);
      assert.equal(payload.verdict, "STRAIGHT_FLAT");
      assert.equal(typeof payload.vibrato_score_0_100, "number");
    } finally {
      rmSync(outDir, { recursive: true, force: true });
    }
  }
});


test("Sprint 13: scorecard appears in help/hints and runs cross-runtime when numpy+scipy are installed", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals scorecard/);

  const badCmd = runCli(["unknown-sprint13-cmd", "--json"]);
  assert.equal(badCmd.status, 2);
  const errObj = JSON.parse(badCmd.stderr);
  assert.match(errObj.hint, /scorecard/);

  const cleanEnv = { ...process.env };
  delete cleanEnv.PYTHON;
  const pyCandidate =
    process.platform === "win32"
      ? existsSync(join(ROOT, ".venv", "Scripts", "python.exe"))
        ? join(ROOT, ".venv", "Scripts", "python.exe")
        : "python"
      : existsSync(join(ROOT, ".venv", "bin", "python"))
        ? join(ROOT, ".venv", "bin", "python")
        : "python3";
  const depProbe = spawnSync(pyCandidate, ["-c", "import numpy, scipy"], {
    stdio: "ignore",
    shell: false,
  });
  if (depProbe.status === 0) {
    const outDir = mkdtempSync(join(tmpdir(), "dv-scorecard-"));
    try {
      const wavPath = join(outDir, "flat.wav");
      const gen = spawnSync(
        pyCandidate,
        [
          "-c",
          `import wave, numpy as np; sr=16000; t=np.arange(int(sr*1.2))/sr; y=(0.25*np.sin(2*np.pi*261.63*t)*32767).astype(np.int16); w=wave.open(${JSON.stringify(wavPath)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes()); w.close()`,
        ],
        { encoding: "utf8", shell: false },
      );
      assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);
      const res = spawnSync(
        process.execPath,
        [CLI, "scorecard", wavPath, "--json"],
        { cwd: ROOT, env: cleanEnv, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
      );
      assert.ok(res.status === 0 || res.status === 1, `unexpected exit ${res.status}: ${res.stderr}`);
      const payload = JSON.parse(res.stdout);
      assert.equal(payload.schema_version, "vocal-critic-scorecard/v1");
      assert.equal(typeof payload.overall_verdict, "string");
      assert.equal(typeof payload.composite_score_0_100, "number");
      assert.equal(typeof payload.glitch.health_score_0_100, "number");
      assert.equal(typeof payload.vibrato.vibrato_score_0_100, "number");
      assert.equal(typeof payload.expression.expression_score_0_100, "number");
      assert.ok(Array.isArray(payload.action_items));
    } finally {
      rmSync(outDir, { recursive: true, force: true });
    }
  }
});


test("Sprint 19: patterns appears in help/hints and runs cross-runtime list/search JSON", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals patterns/);

  const badCmd = runCli(["unknown-sprint19-cmd", "--json"]);
  assert.equal(badCmd.status, 2);
  const errObj = JSON.parse(badCmd.stderr);
  assert.match(errObj.hint, /patterns/);

  const listRes = runCli(["patterns", "list", "--json"]);
  assert.equal(listRes.status, 0, `stderr: ${listRes.stderr}`);
  const listed = JSON.parse(listRes.stdout);
  assert.equal(listed.length, 46);
  assert.equal(listed[0].pattern_id, "PAT-001");

  const searchRes = runCli(["patterns", "search", "vibrato", "--json"]);
  assert.equal(searchRes.status, 0, `stderr: ${searchRes.stderr}`);
  const found = JSON.parse(searchRes.stdout);
  assert.ok(found.some((row) => row.pattern_id === "PAT-007"));
});


test("Sprint 23: patterns extract-shape and import-candidates appear in help and work cross-runtime", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /extract-shape/);
  assert.match(help.stdout, /import-candidates/);

  const badCmd = runCli(["unknown-sprint23-cmd", "--json"]);
  assert.equal(badCmd.status, 2);
  const errObj = JSON.parse(badCmd.stderr);
  assert.match(errObj.hint, /patterns/);

  const outDir = mkdtempSync(join(tmpdir(), "dv-s23-patterns-"));
  try {
    const contoursPath = join(outDir, "contours.json");
    const candPath = join(outDir, "candidates.json");
    const reportPath = join(outDir, "report.md");
    const dbPath = join(outDir, "patterns.sqlite");
    writeFileSync(
      contoursPath,
      JSON.stringify({
        song_title: "Amazing Grace",
        recordings: [
          {
            recording_id: "r1",
            performer: "A",
            phrases: [{ phrase_index: 0, label: "P1", vibrato_extent_cents: 22, vibrato_bloom_ratio: 1.5, rms_swell_db: 4.0, rubato_stretch_ratio: 1.05, breath_count: 1, breath_timings_norm: [0.1] }],
          },
          {
            recording_id: "r2",
            performer: "B",
            phrases: [{ phrase_index: 0, label: "P1", vibrato_extent_cents: 24, vibrato_bloom_ratio: 1.6, rms_swell_db: 4.4, rubato_stretch_ratio: 1.08, breath_count: 1, breath_timings_norm: [0.12] }],
          },
        ],
      }),
      "utf8",
    );

    const pyCandidate =
      process.platform === "win32"
        ? existsSync(join(ROOT, ".venv", "Scripts", "python.exe"))
          ? join(ROOT, ".venv", "Scripts", "python.exe")
          : "python"
        : existsSync(join(ROOT, ".venv", "bin", "python"))
          ? join(ROOT, ".venv", "bin", "python")
          : "python3";
    const depProbe = spawnSync(pyCandidate, ["-c", "import numpy"], { stdio: "ignore", shell: false });
    if (depProbe.status === 0) {
      const extRes = runCli([
        "patterns", "extract-shape",
        "--in-json", contoursPath,
        "--out-json", candPath,
        "--report-md", reportPath,
        "--json",
      ]);
      assert.equal(extRes.status, 0, `stderr: ${extRes.stderr}`);
      const extPayload = JSON.parse(extRes.stdout);
      assert.equal(extPayload.schema_version, "vocal-patterns/v1");
      assert.equal(extPayload.patterns.length, 4);
      assert.ok(existsSync(candPath));
      assert.ok(existsSync(reportPath));

      const impRes = runCli([
        "patterns", "import-candidates",
        "--db", dbPath,
        "--in-json", candPath,
        "--json",
      ]);
      assert.equal(impRes.status, 0, `stderr: ${impRes.stderr}`);
      const impPayload = JSON.parse(impRes.stdout);
      assert.equal(impPayload.imported, 4);
      assert.equal(impPayload.promote_status, null);
    }
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});


test("Sprint 25: studies list/show run pure-Node and originals compile roundtrips JSON spec zero-NumPy", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals studies/);
  assert.match(help.stdout, /dogfood-vocals originals compile/);

  const badCmd = runCli(["unknown-sprint25-cmd", "--json"]);
  assert.equal(badCmd.status, 2);
  const badCmdErr = JSON.parse(badCmd.stderr);
  assert.match(badCmdErr.hint, /studies/);
  assert.match(badCmdErr.hint, /originals/);

  const listRes = runCli(["studies", "list", "--json"]);
  assert.equal(listRes.status, 0, `stderr: ${listRes.stderr}`);
  const studies = JSON.parse(listRes.stdout);
  assert.equal(studies.length, 8);
  assert.equal(studies[0].study_id, "REF-001");

  const showRes = runCli(["studies", "show", "REF-003", "--json"]);
  assert.equal(showRes.status, 0, `stderr: ${showRes.stderr}`);
  const wayfaring = JSON.parse(showRes.stdout);
  assert.equal(wayfaring.title, "Wayfaring Stranger");
  assert.equal(wayfaring.license, "Public Domain");

  const showSlug = runCli(["studies", "show", "wayfaring_stranger", "--json"]);
  assert.equal(showSlug.status, 0, `stderr: ${showSlug.stderr}`);
  assert.equal(JSON.parse(showSlug.stdout).study_id, "REF-003");

  const badStudy = runCli(["studies", "show", "REF-999", "--json"]);
  assert.equal(badStudy.status, 2);
  const badStudyErr = JSON.parse(badStudy.stderr);
  assert.equal(badStudyErr.code, "INPUT_UNKNOWN_STUDY");
  assert.match(badStudyErr.hint, /REF-001/);

  const outDir = mkdtempSync(join(tmpdir(), "dv-s25-originals-"));
  try {
    const specPath = join(outDir, "spec.json");
    const outScore = join(outDir, "score.json");
    writeFileSync(
      specPath,
      JSON.stringify({
        song_id: "porch_light_demo",
        title: "Porch Light Still On",
        key: "F",
        bpm: 60,
        meter: "4/4",
        phrases: [
          {
            pid: "v0_p0",
            verse: 0,
            start_beat: 0,
            cadence: true,
            syllables: [
              { text: "Grace", midi: 53, beats: 1 },
              { text: "appear", midi: 57, beats: 2 },
            ],
          },
        ],
        chords: [{ symbol: "F", start_beat: 0, beats: 4, bass_midi: 41, voicing_midis: [53, 57, 60] }],
      }),
      "utf8",
    );
    const compRes = runCli(["originals", "compile", specPath, "--out-score", outScore, "--json"]);
    assert.equal(compRes.status, 0, `stderr: ${compRes.stderr}`);
    const payload = JSON.parse(compRes.stdout);
    assert.equal(payload.song_id, "porch_light_demo");
    assert.equal(payload.craft_preflight.micro_rests_inserted, 1);
    assert.ok(existsSync(outScore));
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});


test("Sprint 26: studies analyze appears in help/hints and validates unknown studies subcommand", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals studies analyze/);

  const badSub = runCli(["studies", "bogus-sub", "--json"]);
  assert.equal(badSub.status, 2);
  const badSubErr = JSON.parse(badSub.stderr);
  assert.equal(badSubErr.code, "INPUT_UNKNOWN_COMMAND");
  assert.match(badSubErr.hint, /studies analyze/);
});


test("Sprint 27: Node SDK exposes patterns and reference studies catalog helpers with typed errors", () => {
  const patCat = loadPatternsCatalog();
  assert.equal(patCat.schema_version, "vocal-patterns/v1");
  const allPatterns = listPatterns();
  assert.ok(allPatterns.length >= 19, `expected >= 19 patterns, got ${allPatterns.length}`);

  const dictionPatterns = listPatterns({ domain: "diction" });
  assert.ok(dictionPatterns.length >= 1);
  assert.ok(dictionPatterns.every((p) => p.domain.toLowerCase() === "diction"));

  const proven = listPatterns({ status: "PROVEN" });
  const falsified = listPatterns({ status: "FALSIFIED" });
  assert.ok(proven.length > 0 && falsified.length > 0);
  assert.ok(proven.every((p) => p.status === "PROVEN"));
  assert.ok(falsified.every((p) => p.status === "FALSIFIED"));

  assert.equal(getPattern("PAT-001").pattern_id, "PAT-001");
  assert.equal(getPattern("pat-019").pattern_id, "PAT-019");

  assert.throws(
    () => getPattern("   "),
    (err) => err instanceof VocalsCliError && err.code === "INPUT_PATTERN_REQUIRED" && err.exitCode === 2,
  );
  assert.throws(
    () => getPattern("PAT-999"),
    (err) => err instanceof VocalsCliError && err.code === "INPUT_UNKNOWN_PATTERN" && err.exitCode === 2,
  );

  const studyCat = loadReferenceStudiesCatalog();
  assert.equal(studyCat.schema_version, "reference-studies/v1");
  const studies = listReferenceStudies();
  assert.equal(studies.length, 8);

  assert.equal(getReferenceStudy("REF-003").title, "Wayfaring Stranger");
  assert.equal(getReferenceStudy("wayfaring-stranger").study_id, "REF-003");
  assert.equal(getReferenceStudy("amazing-grace").study_id, "REF-001");

  assert.throws(
    () => getReferenceStudy(""),
    (err) => err instanceof VocalsCliError && err.code === "INPUT_STUDY_REQUIRED" && err.exitCode === 2,
  );
  assert.throws(
    () => getReferenceStudy("REF-999"),
    (err) => err instanceof VocalsCliError && err.code === "INPUT_UNKNOWN_STUDY" && err.exitCode === 2,
  );
});



test("Sprint 31: patterns promote, critiques, and stats work cross-runtime zero-NumPy", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /promote\|critiques\|stats/);

  const outDir = mkdtempSync(join(tmpdir(), "dv-s31-patterns-"));
  try {
    const dbPath = join(outDir, "patterns.sqlite");
    const rec = runCli([
      "patterns", "record-critique",
      "--db", dbPath,
      "--song-id", "orig_s31",
      "--song-kind", "original",
      "--reviewer", "director",
      "--patterns", "PAT-020",
      "--summary", "Clean harmony gate pass.",
      "--json",
    ]);
    assert.equal(rec.status, 0, `stderr: ${rec.stderr}`);

    const prom = runCli([
      "patterns", "promote", "PAT-020",
      "--status", "PROVEN",
      "--evidence", "Confirmed in Sprint 31",
      "--db", dbPath,
      "--json",
    ]);
    assert.equal(prom.status, 0, `stderr: ${prom.stderr}`);
    const promObj = JSON.parse(prom.stdout);
    assert.equal(promObj.pattern_id, "PAT-020");
    assert.equal(promObj.status, "PROVEN");
    assert.match(promObj.evidence, /Confirmed in Sprint 31/);

    const crits = runCli([
      "patterns", "critiques",
      "--song-id", "orig_s31",
      "--db", dbPath,
      "--json",
    ]);
    assert.equal(crits.status, 0, `stderr: ${crits.stderr}`);
    const critList = JSON.parse(crits.stdout);
    assert.equal(critList.length, 1);
    assert.equal(critList[0].song_id, "orig_s31");

    const stats = runCli(["patterns", "stats", "--db", dbPath, "--json"]);
    assert.equal(stats.status, 0, `stderr: ${stats.stderr}`);
    const statsObj = JSON.parse(stats.stdout);
    assert.equal(statsObj.total_patterns, 46);
    assert.equal(statsObj.total_critiques, 1);
    assert.equal(statsObj.unique_songs_audited, 1);
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});


test("Sprint 39: pocket-scan and cry-scan appear in help/hints and run cross-runtime", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals pocket-scan/);
  assert.match(help.stdout, /dogfood-vocals cry-scan/);

  const badCmd = runCli(["unknown-sprint39-cmd", "--json"]);
  assert.equal(badCmd.status, 2);
  const errObj = JSON.parse(badCmd.stderr);
  assert.match(errObj.hint, /pocket-scan/);
  assert.match(errObj.hint, /cry-scan/);

  const cleanEnv = { ...process.env };
  delete cleanEnv.PYTHON;
  const pyCandidate =
    process.platform === "win32"
      ? existsSync(join(ROOT, ".venv", "Scripts", "python.exe"))
        ? join(ROOT, ".venv", "Scripts", "python.exe")
        : "python"
      : existsSync(join(ROOT, ".venv", "bin", "python"))
        ? join(ROOT, ".venv", "bin", "python")
        : "python3";
  const depProbe = spawnSync(pyCandidate, ["-c", "import numpy, scipy"], {
    stdio: "ignore",
    shell: false,
  });
  if (depProbe.status === 0) {
    const outDir = mkdtempSync(join(tmpdir(), "dv-s39-cli-"));
    try {
      const vocalWav = join(outDir, "vocal.wav");
      const backingWav = join(outDir, "backing.wav");
      const gen = spawnSync(
        pyCandidate,
        [
          "-c",
          `import wave, numpy as np; sr=16000; t=np.arange(sr)/sr; wv=lambda p,y:(lambda w:(w.setnchannels(1),w.setsampwidth(2),w.setframerate(sr),w.writeframes((np.clip(y,-1,1)*32767).astype(np.int16).tobytes()),w.close()))(wave.open(p,'wb')); wv(${JSON.stringify(backingWav)}, 0.1*np.sin(2*np.pi*600*t)); wv(${JSON.stringify(vocalWav)}, 0.1*(10**(5/20))*np.sin(2*np.pi*600*t))`,
        ],
        { encoding: "utf8", shell: false },
      );
      assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);

      const pRes = spawnSync(
        process.execPath,
        [CLI, "pocket-scan", "--vocal", vocalWav, "--backing", backingWav, "--json"],
        { cwd: ROOT, env: cleanEnv, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
      );
      assert.equal(pRes.status, 0, `stderr: ${pRes.stderr}`);
      const pPayload = JSON.parse(pRes.stdout);
      assert.equal(pPayload.verdict, "PASS");

      const cRes = spawnSync(
        process.execPath,
        [CLI, "cry-scan", vocalWav, "--f0", "600", "--json"],
        { cwd: ROOT, env: cleanEnv, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
      );
      assert.ok(cRes.status === 0 || cRes.status === 1, `unexpected exit ${cRes.status}: ${cRes.stderr}`);
      const cPayload = JSON.parse(cRes.stdout);
      assert.equal(typeof cPayload.verdict, "string");
      assert.equal(typeof cPayload.h1_minus_h2_db, "number");
    } finally {
      rmSync(outDir, { recursive: true, force: true });
    }
  }
});


test("Sprint 46: scat-scan appears in help/hints and runs cross-runtime", () => {
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /dogfood-vocals scat-scan/);
  assert.match(help.stdout, /--no-archival-bandlimit/);
  assert.match(help.stdout, /swung_jazz_blues/);

  const bad = runCli(["bogus-cmd-s46", "--json"]);
  assert.equal(bad.status, 2);
  const errObj = JSON.parse(bad.stderr);
  assert.match(errObj.hint, /scat-scan/);

  const cleanEnv = { ...process.env };
  delete cleanEnv.PYTHON;
  const pyCandidate =
    process.platform === "win32"
      ? existsSync(join(ROOT, ".venv", "Scripts", "python.exe"))
        ? join(ROOT, ".venv", "Scripts", "python.exe")
        : "python"
      : existsSync(join(ROOT, ".venv", "bin", "python"))
        ? join(ROOT, ".venv", "bin", "python")
        : "python3";
  const depProbe = spawnSync(pyCandidate, ["-c", "import numpy, scipy"], {
    stdio: "ignore",
    shell: false,
  });
  if (depProbe.status === 0) {
    const outDir = mkdtempSync(join(tmpdir(), "dv-s46-cli-"));
    try {
      const scatWav = join(outDir, "scat.wav");
      const gen = spawnSync(
        pyCandidate,
        [
          "-c",
          `import wave, numpy as np; sr=16000; parts=[]; dur_seq=[0.22,0.13,0.22,0.13,0.22,0.13,0.22,0.13];` +
            `[parts.extend([0.35*np.sin(2*np.pi*260*np.arange(int(0.08*sr))/sr)*np.hanning(int(0.08*sr)), np.zeros(int(max(0.02,d-0.08)*sr))]) for d in dur_seq];` +
            `y=np.concatenate(parts); w=wave.open(${JSON.stringify(scatWav)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(y,-1,1)*32767).astype(np.int16).tobytes()); w.close()`,
        ],
        { encoding: "utf8", shell: false },
      );
      assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);

      const sRes = spawnSync(
        process.execPath,
        [CLI, "scat-scan", scatWav, "--no-fcpe", "--json"],
        { cwd: ROOT, env: cleanEnv, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
      );
      assert.ok(sRes.status === 0 || sRes.status === 1, `unexpected exit ${sRes.status}: ${sRes.stderr}`);
      const payload = JSON.parse(sRes.stdout);
      assert.equal(payload.schema_version, "vocal-critic-scat-shape/v1");
      assert.equal(typeof payload.verdict, "string");
      assert.equal(typeof payload.swing_bounce_ratio, "number");
    } finally {
      rmSync(outDir, { recursive: true, force: true });
    }
  }
});

test("Sprint 48: scorecard --scat-groove appears in help and runs cross-runtime", () => {
  const cleanEnv = { ...process.env };
  delete cleanEnv.PYTHONHOME;
  const help = runCli(["--help"]);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /scorecard.*--scat-groove/);

  const pyCandidate = process.env.DOGFOOD_VOCALS_PYTHON || "python3";
  const depProbe = spawnSync(pyCandidate, ["-c", "import numpy, scipy"], {
    stdio: "ignore",
    shell: false,
  });
  if (depProbe.status === 0) {
    const outDir = mkdtempSync(join(tmpdir(), "dv-s48-cli-"));
    try {
      const wavPath = join(outDir, "swing_check.wav");
      const gen = spawnSync(
        pyCandidate,
        [
          "-c",
          `import wave, numpy as np; sr=16000; parts=[]; dur_seq=[0.22,0.13,0.22,0.13,0.22,0.13,0.22,0.13];` +
            `[parts.extend([0.35*np.sin(2*np.pi*260*np.arange(int(0.08*sr))/sr)*np.hanning(int(0.08*sr)), np.zeros(int(max(0.02,d-0.08)*sr))]) for d in dur_seq];` +
            `y=np.concatenate(parts); w=wave.open(${JSON.stringify(wavPath)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(y,-1,1)*32767).astype(np.int16).tobytes()); w.close()`,
        ],
        { encoding: "utf8", shell: false },
      );
      assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);

      const res = spawnSync(
        process.execPath,
        [CLI, "scorecard", wavPath, "--scat-groove", "--no-fcpe", "--json"],
        { cwd: ROOT, env: cleanEnv, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
      );
      assert.ok(res.status === 0 || res.status === 1, `unexpected exit ${res.status}: ${res.stderr}`);
      const payload = JSON.parse(res.stdout);
      assert.equal(payload.schema_version, "vocal-critic-scorecard/v1");
      assert.ok(payload.scat_groove && payload.scat_groove.schema_version === "vocal-critic-scat-shape/v1");
    } finally {
      rmSync(outDir, { recursive: true, force: true });
    }
  }
});

test("CLI regressions: subcommand --help forwarding, strict flag parsing, hyphenated study slugs, and read-only patterns DB guard", () => {
  // 1. Subcommand --help forwards to Python parser instead of top-level HELP_TEXT
  const prevHelp = runCli(["preview", "--help"]);
  assert.equal(prevHelp.status, 0, `stderr: ${prevHelp.stderr}`);
  assert.match(prevHelp.stdout, /usage: dogfood-vocals preview/i);
  assert.match(prevHelp.stdout, /swung_jazz_blues/);
  assert.doesNotMatch(prevHelp.stdout, /Exit Codes:/);

  const preflightHelp = runCli(["preflight", "-h"]);
  assert.equal(preflightHelp.status, 0, `stderr: ${preflightHelp.stderr}`);
  assert.match(preflightHelp.stdout, /usage: vocal-critic preflight/i);

  // 2. Strict flag parser: --flag=value works, unknown flags and extra positionals exit 2
  const drillsEq = runCli(["list", "--kind=drill", "--json"]);
  assert.equal(drillsEq.status, 0, `stderr: ${drillsEq.stderr}`);
  assert.equal(JSON.parse(drillsEq.stdout).length, 7);

  const bogusList = runCli(["list", "--bogus", "--json"]);
  assert.equal(bogusList.status, 2);
  assert.equal(JSON.parse(bogusList.stderr).code, "INPUT_UNKNOWN_FLAG");

  const bogusEq = runCli(["list", "--bogus=1", "--json"]);
  assert.equal(bogusEq.status, 2);
  assert.equal(JSON.parse(bogusEq.stderr).code, "INPUT_UNKNOWN_FLAG");

  const emptyEq = runCli(["list", "--kind=", "--json"]);
  assert.equal(emptyEq.status, 2);
  assert.equal(JSON.parse(emptyEq.stderr).code, "INPUT_MISSING_FLAG_VALUE");

  const extraPos = runCli(["list", "unexpected-positional", "--json"]);
  assert.equal(extraPos.status, 2);
  assert.equal(JSON.parse(extraPos.stderr).code, "INPUT_UNEXPECTED_ARG");

  const bogusDrills = runCli(["drills", "--bogus", "--json"]);
  assert.equal(bogusDrills.status, 2);
  assert.equal(JSON.parse(bogusDrills.stderr).code, "INPUT_UNKNOWN_FLAG");

  const extraShow = runCli(["show", "S01", "extra", "--json"]);
  assert.equal(extraShow.status, 2);
  assert.equal(JSON.parse(extraShow.stderr).code, "INPUT_UNEXPECTED_ARG");

  // 3. studies show accepts hyphenated slugs via getReferenceStudy()
  const hyphenSlug = runCli(["studies", "show", "wayfaring-stranger", "--json"]);
  assert.equal(hyphenSlug.status, 0, `stderr: ${hyphenSlug.stderr}`);
  assert.equal(JSON.parse(hyphenSlug.stdout).study_id, "REF-003");

  const studiesBogus = runCli(["studies", "list", "--bogus", "--json"]);
  assert.equal(studiesBogus.status, 2);
  assert.equal(JSON.parse(studiesBogus.stderr).code, "INPUT_UNKNOWN_FLAG");

  // 6. Read-only patterns query with missing --db exits 2 without creating parent dir or DB file
  const tmpBase = mkdtempSync(join(tmpdir(), "dv-missing-db-"));
  try {
    const missingDir = join(tmpBase, "does-not-exist");
    const missingDb = join(missingDir, "test.db");
    const patRes = runCli(["patterns", "list", "--db", missingDb]);
    assert.equal(patRes.status, 2, `stdout: ${patRes.stdout}, stderr: ${patRes.stderr}`);
    assert.match(patRes.stderr, /not found/i);
    assert.equal(existsSync(missingDb), false);
    assert.equal(existsSync(missingDir), false);
  } finally {
    rmSync(tmpBase, { recursive: true, force: true });
  }
});
