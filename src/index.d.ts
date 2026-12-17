export interface DrillItem {
  id: string;
  code: string;
  kind: "drill";
  title: string;
  lever: string;
  pedagogy: string;
}

export interface StandardItem {
  id: string;
  code: string;
  kind: "standard";
  title: string;
  origin: string;
  meter: string;
  stress_test: string;
}

export interface SingerAnchor {
  id: string;
  voice_type: string;
  range_label: string;
  sweep_low: number;
  sweep_hi: number;
  center_pitch: number;
  center_key: string;
  major_tonic: number;
  major_key: string;
  major_bass: number;
  minor_tonic: number;
  minor_key: string;
  minor_bass: number;
  low_tonic: number;
  low_key: string;
  low_bass: number;
}

export interface WhiteBoxSvsLaw {
  id: string;
  title: string;
  summary: string;
}

export interface MonographSummary {
  id: string;
  date: string;
  title: string;
  path: string;
  localPath?: string;
  githubUrl?: string;
}

export interface VocalsCatalog {
  schema_version: string;
  drills: DrillItem[];
  standards: StandardItem[];
  singers: SingerAnchor[];
  laws: WhiteBoxSvsLaw[];
  monographs: MonographSummary[];
}

export interface ScoreScopeUrls {
  hostedUrl: string;
  handbookUrl: string;
  localSourceAvailable: boolean;
  localPath: string | null;
}

export declare class VocalsCliError extends Error {
  code: string;
  hint: string;
  retryable: boolean;
  exitCode: number;
  cause?: string;
  constructor(
    code: string,
    message: string,
    hint: string,
    retryable?: boolean,
    exitCode?: number,
    cause?: string,
  );
  toJSON(): {
    code: string;
    message: string;
    hint: string;
    retryable: boolean;
    cause?: string;
  };
}

export declare function getPackageVersion(): string;
export declare function loadCatalog(): VocalsCatalog;
export declare function listDrills(): DrillItem[];
export declare function listStandards(): StandardItem[];
export declare function listAllBenchmarks(): Array<DrillItem | StandardItem>;
export declare function listSingers(): SingerAnchor[];
export declare function getSinger(idOrAlias: string): SingerAnchor;
export declare function listLaws(): WhiteBoxSvsLaw[];
export declare function listMonographs(): MonographSummary[];
export declare function getScoreScopeUrls(): ScoreScopeUrls;
export declare function getCatalogItem(idOrCode: string): Record<string, unknown>;
