import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CLI = join(ROOT, "bin", "dogfood-vocals.mjs");

const STRICT_CROSS_RUNTIME =
  process.env.CI === "true" ||
  process.env.CI === "1" ||
  process.env.REQUIRE_CROSS_RUNTIME === "1" ||
  process.env.REQUIRE_CROSS_RUNTIME === "true";

/**
 * Mirrors `resolvePythonBin()` in `bin/dogfood-vocals.mjs` so dependency checks
 * and WAV test-fixture generation always target the exact same Python interpreter
 * that the Node CLI bridge will spawn.
 */
function resolvePythonBin(env = process.env) {
  const winPy = join(ROOT, ".venv", "Scripts", "python.exe");
  const nixPy = join(ROOT, ".venv", "bin", "python");
  if (existsSync(winPy)) return winPy;
  if (existsSync(nixPy)) return nixPy;
  if (env.PYTHON) return env.PYTHON;
  if (process.platform !== "win32") {
    const probe = spawnSync("python3", ["--version"], { stdio: "ignore", shell: false });
    if (probe.status === 0) return "python3";
  }
  return "python";
}

function probePythonDeps(env = process.env) {
  const pyBin = resolvePythonBin(env);
  const probe = spawnSync(pyBin, ["-c", "import numpy, scipy"], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
    shell: false,
  });
  if (probe.status === 0) {
    return { ok: true, pyBin, reason: null };
  }
  const detail = (probe.stderr || probe.error?.message || `exit status ${probe.status}`).trim();
  const reason =
    `Python cross-runtime dependencies (numpy, scipy) are unavailable via '${pyBin}' (${detail}). ` +
    `Install with: uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"`;
  return { ok: false, pyBin, reason };
}

const PYTHON_DEPS = probePythonDeps();

if (STRICT_CROSS_RUNTIME && !PYTHON_DEPS.ok) {
  throw new Error(`Strict cross-runtime verification failed: ${PYTHON_DEPS.reason}`);
}

function requirePythonDeps(t) {
  if (!PYTHON_DEPS.ok) {
    if (STRICT_CROSS_RUNTIME) {
      assert.fail(`Strict cross-runtime verification failed: ${PYTHON_DEPS.reason}`);
    }
    t.skip(PYTHON_DEPS.reason);
    return null;
  }
  return PYTHON_DEPS.pyBin;
}

function runCli(args, env = process.env) {
  return spawnSync(process.execPath, [CLI, ...args], {
    cwd: ROOT,
    env,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
}

test("Fix A/D: cross-runtime preview emits WAV/MusicXML and rejects invalid singer with exit code 2", (t) => {
  const pyBin = requirePythonDeps(t);
  if (!pyBin) return;

  const outDir = mkdtempSync(join(tmpdir(), "dv-cross-runtime-"));
  try {
    const res = runCli([
      "preview",
      "S01",
      "--singer",
      "celeste",
      "--out-dir",
      outDir,
      "--no-salamander",
      "--no-png",
    ]);
    assert.equal(res.status, 0, `stderr: ${res.stderr}`);
    const payload = JSON.parse(res.stdout);
    assert.equal(payload.length, 1);
    assert.equal(payload[0].id, "S01_amazing_grace");
    assert.equal(payload[0].singer, "celeste");
    assert.ok(existsSync(payload[0].score_path));
    assert.ok(existsSync(payload[0].musicxml_path));
    assert.ok(existsSync(payload[0].wav_path));

    const badSinger = runCli([
      "preview",
      "S01",
      "--singer",
      "baritone-invalid",
      "--out-dir",
      outDir,
      "--no-salamander",
      "--no-png",
    ]);
    assert.equal(badSinger.status, 2);
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});

test("Sprint 4: expression-scan runs cross-runtime and returns structured JSON metrics", (t) => {
  const pyBin = requirePythonDeps(t);
  if (!pyBin) return;

  const outDir = mkdtempSync(join(tmpdir(), "dv-expr-scan-"));
  try {
    const wavPath = join(outDir, "flat.wav");
    const gen = spawnSync(
      pyBin,
      [
        "-c",
        `import wave, numpy as np; sr=16000; t=np.arange(sr)/sr; y=(0.2*np.sin(2*np.pi*261.63*t)*32767).astype(np.int16); w=wave.open(${JSON.stringify(wavPath)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes()); w.close()`,
      ],
      { encoding: "utf8", shell: false },
    );
    assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);
    const res = runCli(["expression-scan", wavPath, "--json"]);
    assert.ok(res.status === 0 || res.status === 1, `unexpected exit ${res.status}: ${res.stderr}`);
    const payload = JSON.parse(res.stdout);
    assert.equal(typeof payload.verdict, "string");
    assert.equal(typeof payload.glare_to_warmth_db, "number");
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});

test("Sprint 11: vibrato-scan runs cross-runtime and detects straight tone", (t) => {
  const pyBin = requirePythonDeps(t);
  if (!pyBin) return;

  const outDir = mkdtempSync(join(tmpdir(), "dv-vib-scan-"));
  try {
    const wavPath = join(outDir, "flat.wav");
    const gen = spawnSync(
      pyBin,
      [
        "-c",
        `import wave, numpy as np; sr=16000; t=np.arange(int(sr*1.2))/sr; y=(0.25*np.sin(2*np.pi*261.63*t)*32767).astype(np.int16); w=wave.open(${JSON.stringify(wavPath)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes()); w.close()`,
      ],
      { encoding: "utf8", shell: false },
    );
    assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);
    const res = runCli(["vibrato-scan", wavPath, "--json"]);
    assert.ok(res.status === 0 || res.status === 1, `unexpected exit ${res.status}: ${res.stderr}`);
    const payload = JSON.parse(res.stdout);
    assert.equal(payload.verdict, "STRAIGHT_FLAT");
    assert.equal(typeof payload.vibrato_score_0_100, "number");
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});

test("Sprint 13: scorecard runs cross-runtime and emits v1 schema metrics", (t) => {
  const pyBin = requirePythonDeps(t);
  if (!pyBin) return;

  const outDir = mkdtempSync(join(tmpdir(), "dv-scorecard-"));
  try {
    const wavPath = join(outDir, "flat.wav");
    const gen = spawnSync(
      pyBin,
      [
        "-c",
        `import wave, numpy as np; sr=16000; t=np.arange(int(sr*1.2))/sr; y=(0.25*np.sin(2*np.pi*261.63*t)*32767).astype(np.int16); w=wave.open(${JSON.stringify(wavPath)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes()); w.close()`,
      ],
      { encoding: "utf8", shell: false },
    );
    assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);
    const res = runCli(["scorecard", wavPath, "--json"]);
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
});

test("Sprint 23: patterns extract-shape and import-candidates work cross-runtime", (t) => {
  const pyBin = requirePythonDeps(t);
  if (!pyBin) return;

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
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});

test("Sprint 39: pocket-scan and cry-scan run cross-runtime", (t) => {
  const pyBin = requirePythonDeps(t);
  if (!pyBin) return;

  const outDir = mkdtempSync(join(tmpdir(), "dv-s39-cli-"));
  try {
    const vocalWav = join(outDir, "vocal.wav");
    const backingWav = join(outDir, "backing.wav");
    const gen = spawnSync(
      pyBin,
      [
        "-c",
        `import wave, numpy as np; sr=16000; t=np.arange(sr)/sr; wv=lambda p,y:(lambda w:(w.setnchannels(1),w.setsampwidth(2),w.setframerate(sr),w.writeframes((np.clip(y,-1,1)*32767).astype(np.int16).tobytes()),w.close()))(wave.open(p,'wb')); wv(${JSON.stringify(backingWav)}, 0.1*np.sin(2*np.pi*600*t)); wv(${JSON.stringify(vocalWav)}, 0.1*(10**(5/20))*np.sin(2*np.pi*600*t))`,
      ],
      { encoding: "utf8", shell: false },
    );
    assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);

    const pRes = runCli(["pocket-scan", "--vocal", vocalWav, "--backing", backingWav, "--json"]);
    assert.equal(pRes.status, 0, `stderr: ${pRes.stderr}`);
    const pPayload = JSON.parse(pRes.stdout);
    assert.equal(pPayload.verdict, "PASS");

    const cRes = runCli(["cry-scan", vocalWav, "--f0", "600", "--json"]);
    assert.ok(cRes.status === 0 || cRes.status === 1, `unexpected exit ${cRes.status}: ${cRes.stderr}`);
    const cPayload = JSON.parse(cRes.stdout);
    assert.equal(typeof cPayload.verdict, "string");
    assert.equal(typeof cPayload.h1_minus_h2_db, "number");
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});

test("Sprint 46: scat-scan runs cross-runtime and emits scat-shape v1 schema", (t) => {
  const pyBin = requirePythonDeps(t);
  if (!pyBin) return;

  const outDir = mkdtempSync(join(tmpdir(), "dv-s46-cli-"));
  try {
    const scatWav = join(outDir, "scat.wav");
    const gen = spawnSync(
      pyBin,
      [
        "-c",
        `import wave, numpy as np; sr=16000; parts=[]; dur_seq=[0.22,0.13,0.22,0.13,0.22,0.13,0.22,0.13];` +
          `[parts.extend([0.35*np.sin(2*np.pi*260*np.arange(int(0.08*sr))/sr)*np.hanning(int(0.08*sr)), np.zeros(int(max(0.02,d-0.08)*sr))]) for d in dur_seq];` +
          `y=np.concatenate(parts); w=wave.open(${JSON.stringify(scatWav)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(y,-1,1)*32767).astype(np.int16).tobytes()); w.close()`,
      ],
      { encoding: "utf8", shell: false },
    );
    assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);

    const sRes = runCli(["scat-scan", scatWav, "--no-fcpe", "--json"]);
    assert.ok(sRes.status === 0 || sRes.status === 1, `unexpected exit ${sRes.status}: ${sRes.stderr}`);
    const payload = JSON.parse(sRes.stdout);
    assert.equal(payload.schema_version, "vocal-critic-scat-shape/v1");
    assert.equal(typeof payload.verdict, "string");
    assert.equal(typeof payload.swing_bounce_ratio, "number");
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});

test("Sprint 48: scorecard --scat-groove runs cross-runtime", (t) => {
  const pyBin = requirePythonDeps(t);
  if (!pyBin) return;

  const outDir = mkdtempSync(join(tmpdir(), "dv-s48-cli-"));
  try {
    const wavPath = join(outDir, "swing_check.wav");
    const gen = spawnSync(
      pyBin,
      [
        "-c",
        `import wave, numpy as np; sr=16000; parts=[]; dur_seq=[0.22,0.13,0.22,0.13,0.22,0.13,0.22,0.13];` +
          `[parts.extend([0.35*np.sin(2*np.pi*260*np.arange(int(0.08*sr))/sr)*np.hanning(int(0.08*sr)), np.zeros(int(max(0.02,d-0.08)*sr))]) for d in dur_seq];` +
          `y=np.concatenate(parts); w=wave.open(${JSON.stringify(wavPath)},'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(y,-1,1)*32767).astype(np.int16).tobytes()); w.close()`,
      ],
      { encoding: "utf8", shell: false },
    );
    assert.equal(gen.status, 0, `stderr: ${gen.stderr}`);

    const res = runCli(["scorecard", wavPath, "--scat-groove", "--no-fcpe", "--json"]);
    assert.ok(res.status === 0 || res.status === 1, `unexpected exit ${res.status}: ${res.stderr}`);
    const payload = JSON.parse(res.stdout);
    assert.equal(payload.schema_version, "vocal-critic-scorecard/v1");
    assert.ok(payload.scat_groove && payload.scat_groove.schema_version === "vocal-critic-scat-shape/v1");
  } finally {
    rmSync(outDir, { recursive: true, force: true });
  }
});
