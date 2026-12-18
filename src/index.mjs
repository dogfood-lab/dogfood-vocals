import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const PKG_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const GITHUB_BASE = "https://github.com/dogfood-lab/dogfood-vocals/blob/main";
const PAGES_BASE = "https://dogfood-lab.github.io/dogfood-vocals";

export class VocalsCliError extends Error {
  /**
   * @param {string} code
   * @param {string} message
   * @param {string} hint
   * @param {boolean} [retryable=false]
   * @param {number} [exitCode=1]
   * @param {string} [cause]
   */
  constructor(code, message, hint, retryable = false, exitCode = 1, cause = undefined) {
    super(message);
    this.name = "VocalsCliError";
    this.code = code;
    this.hint = hint;
    this.retryable = retryable;
    this.exitCode = exitCode;
    if (cause !== undefined) {
      this.cause = cause;
    }
  }

  toJSON() {
    const out = {
      code: this.code,
      message: this.message,
      hint: this.hint,
      retryable: this.retryable,
    };
    if (this.cause !== undefined) {
      out.cause = String(this.cause);
    }
    return out;
  }
}

export function getPackageVersion() {
  const pkg = JSON.parse(readFileSync(join(PKG_ROOT, "package.json"), "utf8"));
  return String(pkg.version);
}

export function loadCatalog() {
  const p = join(PKG_ROOT, "catalog", "catalog.json");
  if (!existsSync(p)) {
    throw new VocalsCliError(
      "IO_CATALOG_NOT_FOUND",
      `Catalog manifest missing at ${p}`,
      "Ensure catalog/catalog.json is present in the @dogfood-lab/dogfood-vocals package tree.",
      false,
      1,
    );
  }
  return JSON.parse(readFileSync(p, "utf8"));
}

export function listDrills() {
  return loadCatalog().drills;
}

export function listStandards() {
  return loadCatalog().standards;
}

export function listAllBenchmarks() {
  const cat = loadCatalog();
  return [...cat.drills, ...cat.standards];
}

export function listSingers() {
  return loadCatalog().singers;
}

export function getSinger(idOrAlias) {
  const q = String(idOrAlias || "").trim().toLowerCase();
  if (!q) {
    throw new VocalsCliError(
      "INPUT_SINGER_REQUIRED",
      "A singer ID is required (e.g. solomon or celeste).",
      "Run `dogfood-vocals singers` to list verified singer sweet-spot anchors.",
      false,
      2,
    );
  }
  const singers = listSingers();
  const hit = singers.find(
    (s) => s.id.toLowerCase() === q || s.voice_type.toLowerCase() === q,
  );
  if (!hit) {
    const valid = singers.map((s) => `${s.id} (${s.range_label})`).join(", ");
    throw new VocalsCliError(
      "INPUT_UNKNOWN_SINGER",
      `No singer anchor matched '${idOrAlias}'.`,
      `Valid singer anchors: ${valid}`,
      false,
      2,
    );
  }
  return hit;
}

export function listLaws() {
  return loadCatalog().laws;
}

export function listMonographs() {
  return loadCatalog().monographs.map((m) => ({
    ...m,
    localPath: join(PKG_ROOT, m.path),
    githubUrl: `${GITHUB_BASE}/${m.path}`,
  }));
}

export function getScoreScopeUrls() {
  const localDir = join(PKG_ROOT, "scorescope");
  return {
    hostedUrl: `${PAGES_BASE}/scorescope/`,
    handbookUrl: `${PAGES_BASE}/handbook/scorescope/`,
    localSourceAvailable: existsSync(join(localDir, "package.json")),
    localPath: existsSync(join(localDir, "package.json")) ? localDir : null,
  };
}

export function getCatalogItem(idOrCode) {
  const q = String(idOrCode || "").trim().toLowerCase();
  if (!q) {
    throw new VocalsCliError(
      "INPUT_TARGET_REQUIRED",
      "A drill, standard, singer, law, or monograph identifier is required.",
      "Run `dogfood-vocals list`, `dogfood-vocals singers`, or `dogfood-vocals laws` to view valid IDs.",
      false,
      2,
    );
  }
  const cat = loadCatalog();
  for (const item of [...cat.drills, ...cat.standards]) {
    if (item.id.toLowerCase() === q || item.code.toLowerCase() === q) {
      return item;
    }
  }
  for (const singer of cat.singers) {
    if (singer.id.toLowerCase() === q || singer.voice_type.toLowerCase() === q) {
      return { kind: "singer", ...singer };
    }
  }
  for (const law of cat.laws) {
    if (law.id.toLowerCase() === q) {
      return { kind: "law", ...law };
    }
  }
  for (const paper of listMonographs()) {
    if (paper.id.toLowerCase() === q) {
      return { kind: "monograph", ...paper };
    }
  }
  const validIds = [
    ...cat.drills.map((d) => d.id),
    ...cat.standards.map((s) => s.id),
    ...cat.singers.map((s) => s.id),
    ...cat.laws.map((l) => l.id),
    ...cat.monographs.map((m) => m.id),
  ].join(", ");
  throw new VocalsCliError(
    "INPUT_UNKNOWN_ITEM",
    `No catalog item matched '${idOrCode}'.`,
    `Try one of: ${validIds}`,
    false,
    2,
  );
}

export function loadPatternsCatalog() {
  const p = join(PKG_ROOT, "catalog", "patterns.json");
  if (!existsSync(p)) {
    throw new VocalsCliError(
      "IO_PATTERNS_NOT_FOUND",
      `Patterns catalog missing at ${p}`,
      "Ensure catalog/patterns.json is present in the @dogfood-lab/dogfood-vocals package tree.",
      false,
      1,
    );
  }
  return JSON.parse(readFileSync(p, "utf8"));
}

export function listPatterns({ domain, status } = {}) {
  const items = loadPatternsCatalog().patterns;
  const normDomain = domain ? String(domain).trim().toLowerCase() : "";
  const normStatus = status ? String(status).trim().toLowerCase() : "";
  return items.filter((item) => {
    if (normDomain && String(item.domain || "").toLowerCase() !== normDomain) {
      return false;
    }
    if (normStatus && String(item.status || "").toLowerCase() !== normStatus) {
      return false;
    }
    return true;
  });
}

export function getPattern(patternId) {
  const q = String(patternId || "").trim().toLowerCase();
  if (!q) {
    throw new VocalsCliError(
      "INPUT_PATTERN_REQUIRED",
      "A pattern ID is required (e.g. PAT-001).",
      "Run `dogfood-vocals patterns list` to view available pattern IDs.",
      false,
      2,
    );
  }
  const patterns = loadPatternsCatalog().patterns;
  const hit = patterns.find((item) => String(item.pattern_id || "").toLowerCase() === q);
  if (!hit) {
    const valid = patterns.map((item) => item.pattern_id).join(", ");
    throw new VocalsCliError(
      "INPUT_UNKNOWN_PATTERN",
      `No pattern matched '${patternId}'.`,
      `Valid pattern IDs: ${valid}`,
      false,
      2,
    );
  }
  return hit;
}

export function loadReferenceStudiesCatalog() {
  const p = join(PKG_ROOT, "catalog", "reference_studies.json");
  if (!existsSync(p)) {
    throw new VocalsCliError(
      "IO_STUDIES_NOT_FOUND",
      `Reference studies catalog missing at ${p}`,
      "Ensure catalog/reference_studies.json is present in the @dogfood-lab/dogfood-vocals package tree.",
      false,
      1,
    );
  }
  return JSON.parse(readFileSync(p, "utf8"));
}

export function listReferenceStudies() {
  return loadReferenceStudiesCatalog().studies;
}

export function getReferenceStudy(idOrSlug) {
  const q = String(idOrSlug || "").trim().toLowerCase();
  if (!q) {
    throw new VocalsCliError(
      "INPUT_STUDY_REQUIRED",
      "A reference study ID or title slug is required (e.g. REF-003 or wayfaring-stranger).",
      "Run `dogfood-vocals studies list` to view available reference studies.",
      false,
      2,
    );
  }
  const normSlug = (value) =>
    String(value || "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "");
  const qSlug = normSlug(q);
  const studies = listReferenceStudies();
  const hit = studies.find(
    (s) => String(s.study_id || "").toLowerCase() === q || normSlug(s.title) === qSlug,
  );
  if (!hit) {
    const valid = studies.map((s) => `${s.study_id} (${s.title})`).join(", ");
    throw new VocalsCliError(
      "INPUT_UNKNOWN_STUDY",
      `No reference study matched '${idOrSlug}'.`,
      `Valid study IDs: ${valid}`,
      false,
      2,
    );
  }
  return hit;
}

