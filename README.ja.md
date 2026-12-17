<p align="center">
  <a href="README.md">English</a> | <a href="README.zh.md">中文</a> | <a href="README.es.md">Español</a> | <a href="README.fr.md">Français</a> | <a href="README.hi.md">हिन्दी</a> | <a href="README.it.md">Italiano</a> | <a href="README.pt-BR.md">Português (BR)</a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/mcp-tool-shop-org/brand/main/logos/dogfood-vocals/readme.png" alt="dogfood-vocals — Sing true. Measure first." width="400" />
</p>

<p align="center">
  <a href="https://github.com/dogfood-lab/dogfood-vocals/actions/workflows/ci.yml"><img src="https://github.com/dogfood-lab/dogfood-vocals/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://pypi.org/project/dogfood-vocals/"><img src="https://img.shields.io/pypi/v/dogfood-vocals" alt="PyPI" /></a>
  <a href="https://github.com/dogfood-lab/dogfood-vocals/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT" /></a>
  <a href="https://dogfood-lab.github.io/dogfood-vocals/"><img src="https://img.shields.io/badge/Landing_Page-live-blue" alt="Landing Page" /></a>
  <a href="https://dogfood-lab.github.io/dogfood-vocals/handbook/"><img src="https://img.shields.io/badge/Handbook-Starlight-emerald" alt="Handbook" /></a>
  <a href="https://dogfood-lab.github.io/dogfood-vocals/scorescope/"><img src="https://img.shields.io/badge/ScoreScope-5--Lens_Instrument-violet" alt="ScoreScope" /></a>
</p>

ジャンルにとらわれず、100%オープンソースの**ボーカルクラフト、メカニクスの練習、および標準的な楽曲ベンチマークラボ**。

`dogfood-vocals`は、**歌声合成（SVS）の評価**を特定のジャンルの楽曲制作から分離し、すべてのボーカルモデル（`SemBridge`、`SoulX-Singer`、`DiffSinger`、`ACE-Step`、`Qwen3-TTS`、`VoxCPM2`、またはカスタムエンジン）を、実際の制作に使用する前に客観的に調整および監査できるようにします。

---

## 主要機能

### 1. ベルカントのボーカルメカニクスと歌詞の練習（`M01–M07`）

古典的なボーカル指導（ヴァッカイ1832年、コンコーネ1848年）に触発された、ピッチの安定性、音程の急激な変化、母音の純度、リズムの俊敏性、および調和的な要素を排除した発音を分離する、7つのシングルレバーによる調整練習。

| コード | ID | 分離されたレバー |
| :--- | :--- | :--- |
| `M01` | `M01_vowel_sustain` | 純粋なイタリア語の5つの母音を持続させる（`Ah / Eh / Ee / Oh / Oo`）、スペクトルの平坦性、音の始まりの滑らかな変化、ビブラートの開花 |
| `M02` | `M02_five_note_scales` | 段階的な音階と、長調（`+400c`）と短調（`+300c`）のモードチューニングの切り替え |
| `M03` | `M03_interval_leap_ladder` | 正確な半音の音程の変化をマッピングした、制御された音階（`2nd → Octave`）から`lever_matrix.json`へ |
| `M04` | `M04_duration_agility` | 短い音符を飲み込むような音の最低レベル（`< 0.38 s`）と、数秒間保持する音の最高レベル |
| `M05` | `M05_diction_clarity` | 子音と母音のG2Pによる発音、破裂音のVOT（声門閉鎖時間）、および硬い音程の変化のない音素エラー率 |
| `M06` | `M06_register_sweep` | 低い胸声から*パッサッジョ*を経て、頭声ミックスへと移行し、各歌手の経験的なMIDIの最適な音域を特定 |
| `M07` | `M07_vaccai_cantabile` | 8小節のカンタービレのボーカル練習で、導入部、経過音、単一のクライマックス、および完全終止形を統合 |

### 2. 世界中のパブリックドメインのボーカルスタンダード（`S01–S04`）

1900年以前または著作権保護期間が終了した（70年後+）4つの普遍的に認められたメロディーと歌詞を、シンボリックな形式（`VocalScoreIR`）で新たに作成（MITライセンス、サードパーティのMIDIデータの使用なし）、直接検証された歌手の最適な音域（`solomon`バリトン、`D3–F4`MIDI、`50–65`；`celeste`暖かく豊かなアルト、`F3–Ab4`MIDI、`53–68`）に転調。

| コード | ID | 拍子 | 耐久性と表現力をテスト |
| :--- | :--- | :--- | :--- |
| `S01` | `S01_amazing_grace` | `3/4`長調 | 4つのスタンザすべてを歌い切る、長調ペンタトニックスケールの正確な音程、ペアになった8小節の息継ぎのタイミング |
| `S02` | `S02_house_of_the_rising_sun` | `6/8`短調 | 複合拍子のスウィングと、4つのスタンザにわたる短調のダイナミクス |
| `S03` | `S03_danny_boy` | `4/4`長調 | 15半音にわたる広い音域で、長くレガートでフレーズを演奏し、感情的な高まりを遅らせる |
| `S04` | `S04_swing_low_sweet_chariot` | `4/4`スピリチュアル | 5つのセクションに分かれたゴスペル/ソウルのコール＆レスポンスのシンコペーションと、リフレインの持続 |

### 3. 閉ループの`vocal-critic` v4と、50ミリ秒未満のグリッチのフォレンジック分析

- **`vocal-critic preflight`** — GPUを使用する前の段階で、歌いやすさ、節の強弱、最適な音域、およびコードとメロディーの不協和音を検証します。
- **`vocal-critic sheet-diff`** — 生のボーカル音源を書き起こし（`Basic Pitch` ONNX + `torchfcpe` / YIN）、3つの譜表を持つ`Intended vs. Performed` MusicXML 4.0とVerovio SVG/PNGによる診断シートを作成します。
- **`vocal-critic shape-atlas`** — 10個の変数を持つP-centerボーカル形状プロファイル（`Gate A` & `Gate B`）を抽出し、12件の録音によるクリーンルーム実証ヒューマン・ア・カペラ・アトラスと比較してベンチマークテストを行います。
- **`vocal-critic glitch-scan`** — 4つの`5 ms`ステップのホワイトボックス型音響ゲート（外側の翼状の破裂音-VOTを考慮した中母音Vノッチ検出器、ホモセダスティックなパンクチャード・クオンタイルLPC-12クリック検出器、前奏の孤立したチャープ検出器、および30ミリ秒未満のボイシング・フリッカーゲート）を使用して、マクロレベルの`Audiobox MixPQ`およびトークンあたり約32ミリ秒のマルチモーダル音声LLMでは検出されない、50ミリ秒未満のフローに一致しないSVS/SVCの欠陥を検出します。
- **`vocal-critic audit`** — 5つの柱で構成される統一されたボーカル技術レポートを作成し、オプションでローカルの`Apache-2.0` Ear/Eyeによるクロスチェックを行います。

### 4. `ScoreScope`（`scorescope/`）— 5つのレンズを備えたクライアント側の科学的機器

正確な`< 1e-6 px`ルバートの時間とスタッフの対応関係（`5 ms` MPMピッチ + `2048-pt` Hann FFT）を、5つの同期されたレンズにわたって実行する、ライブブラウザ楽器（<https://dogfood-lab.github.io/dogfood-vocals/scorescope/>）。
1. **セント偏差リボンと、純正音階のティック**
2. **サブ音節の母音/コーダ/グリッチの解剖**
3. **調和の共鳴レーダー**
4. **マルチステムのオーバーレイ**
5. **ビブラートの開花と、`RMS ↔ Spectral Tilt`の位相ポートレート**

---

## インストールとクイックスタート

### Node.js CLIとESM SDK（`Node >= 22`）

```bash
# Inspect drills, public-domain standards, singer sweet spots, and the 8 White-Box SVS Laws
npx @dogfood-lab/dogfood-vocals list
npx @dogfood-lab/dogfood-vocals laws
npx @dogfood-lab/dogfood-vocals show S01 --json
```

```js
import { listDrills, listStandards, getSinger, listLaws } from "@dogfood-lab/dogfood-vocals";

console.log(getSinger("celeste")); // { id: 'celeste', voice_type: 'warm_alto', range_label: 'F3-Ab4', ... }
console.log(listDrills().length, listStandards().length, listLaws().length); // 7, 4, 8
```

### Python DSP、シート差分、およびグリッチスキャンスイート（`Python >= 3.11`）

```bash
pip install "dogfood-vocals[audio,sheet]"

# List all 11 drills and public-domain standards
dogfood-vocals list

# Preflight + engrave MusicXML/SVG + render $0 acoustic piano/guide preview WAV
dogfood-vocals preview S01_amazing_grace --singer solomon --out-dir out/s01

# Audit a dry vocal stem with 3-staff Intended-vs-Performed sheet-music diff
vocal-critic sheet-diff --vocal dry.wav --score out/s01/S01_amazing_grace_solomon/score.json --out-dir out/audit

# Run 4-gate 5-ms white-box acoustic glitch & hiccup forensics (exit 0 PASS, exit 1 FAIL)
vocal-critic glitch-scan --vocal dry.wav --score out/s01/S01_amazing_grace_solomon/score.json
```

---

## 研究論文と法則I〜VIII

- **[モノグラフII — 確率的ノイズから人間の生体力学へ：ホワイトボックスフォレンジック、球面多様体ODEの衛生管理、およびオープンソースの歌声合成のための診断機器](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** *(2026年12月17日)* — 5つのエンジンを使用したオープンソースの比較テスト、12件の録音によるクリーンルームでの実験的な歌声形状アトラス、`float32`の中点 `RK2` + ティホノフ正則化 `CFG-Zero*` + ノルムを保存する球面ピッチ注入 + ゼロ位相の `sosfiltfilt` 動的傾き + `1.20x` 減衰谷の切り捨て、および検証可能な8つのSVS生成ルール（`14 → 0`ノイズの失敗、`98.2%`ピッチの一致、`10.3c`MAE、`0.0%`WER、`8.5/10`自然さ・`9.5/10`音程のブラインドテスト）。
- **[モノグラフI — 音声条件付き拡散歌声合成における半音以下の参照プロンプトピッチアトラクター](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** *(2026年12月16日)* — `M01–M03`と`S01–S04`にわたる700音の実験的ベンチマーク。3つの五線譜を使用した差分比較と、ゼロ位相ボコーダーの多相カイザー・シンクアトラクターのキャリブレーションを確立（`55.6% → 85.9%`五線譜のピッチの一致、`-48.4c → -2.1c`中央値のチューニング誤差）。

---

## セキュリティと脅威モデル

`dogfood-vocals`（`@dogfood-lab/dogfood-vocals`および`dogfood-vocals`）と`ScoreScope`は、**デフォルトでテレメトリーを使用せず**、**100%ローカルかつオフラインで実行**されます（`0`分析、`0`バックグラウンドネットワークからのデータ送信）。

- **アクセスされるデータ:** パッケージ化されたJSONカタログのメタデータ（`catalog/catalog.json`）、ユーザーが指定した入力オーディオ/楽譜ファイル（`--vocal`、`--backing`、`--mix`、`--score`）を読み取り、レンダリングされた楽譜、`--out-dir`/SVG/PNGシート、WAVプレビュー、およびJSONレポートを、明示的な`--out-json`または`ScoreScope`のパスにのみ書き込みます。`child_process.spawnSync`はオーディオをデコードし、`shell: false`はクライアント側のブラウザメモリ内で厳密に処理します。
- **アクセスされないデータ:** 認証情報、トークン、SSHキー、ブラウザのCookie、またはパッケージのルートと明示的なCLIフラグの外部にあるファイルシステムのパスは決して読み取りません。
- **権限とサブプロセスの安全性:** ユーザーが指定したパスに対するローカルファイルの読み取り/書き込み権限のみが必要です。NodeからPythonへのCLI委任では、シェルインジェクションを防ぐために、MusicXMLとMusicXMLの引数配列を使用します。脆弱性の報告とSigstoreのプロビナンス検証については、[SECURITY.md](SECURITY.md)を参照してください。

---

## テストと検証

```bash
# Node CLI & catalog parity tests
npm run verify

# ScoreScope 5-lens TypeScript engine tests & production Vite build
cd scorescope && npm run verify

# Python 41-test suite covering M01-M07, S01-S04, 3-staff MusicXML, and 4-gate glitch forensics
pytest -v
```

---

## ライセンス

MITライセンス — 詳細は[LICENSE](LICENSE)を参照してください。収録されているすべてのベンチマーク曲は、世界中で確認されたパブリックドメインのメロディーと、MITライセンスで公開されている`VocalScoreIR`で新たに作成された著作権保護前のテキストを使用しています。

---

<p align="center">
  Built by <a href="https://mcp-tool-shop.github.io/">MCP Tool Shop</a>
</p>
