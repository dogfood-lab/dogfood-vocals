import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  VocalsCliError,
  getCatalogItem,
  getPackageVersion,
  getScoreScopeUrls,
  getSinger,
  listAllBenchmarks,
  listDrills,
  listLaws,
  listMonographs,
  listSingers,
  listStandards,
  loadCatalog,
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
