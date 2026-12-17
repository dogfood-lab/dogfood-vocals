<p align="center">
  <a href="README.ja.md">日本語</a> | <a href="README.md">English</a> | <a href="README.es.md">Español</a> | <a href="README.fr.md">Français</a> | <a href="README.hi.md">हिन्दी</a> | <a href="README.it.md">Italiano</a> | <a href="README.pt-BR.md">Português (BR)</a>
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

一种不拘泥于特定流派的、100%开源的**人声创作、技巧训练和标准歌曲基准测试实验室**。

`dogfood-vocals` 将**歌唱语音合成（SVS）评估**与特定流派的歌曲创作分离，以便在进入制作环节之前，可以对每种人声模型（`SemBridge`、`SoulX-Singer`、`DiffSinger`、`ACE-Step`、`Qwen3-TTS`、`VoxCPM2`，或任何自定义引擎）进行客观的校准和审核。

---

## 核心功能

### 1. 贝尔坎托人声技巧和歌词训练（`M01–M07`）

七种单杠校准训练，灵感来自古典人声教学法（瓦卡伊 1832，孔科内 1848），旨在分离音高稳定性、音程跳跃、元音纯度、节奏灵活性和发音，同时避免谐波干扰：

| 代码 | ID | 隔离的杠杆 |
| :--- | :--- | :--- |
| `M01` | `M01_vowel_sustain` | 纯意大利语 5 个元音的持续发音（`Ah / Eh / Ee / Oh / Oo`）、频谱平坦度、起始音的滑音和颤音的绽放 |
| `M02` | `M02_five_note_scales` | 分步调整音阶的音调，以及大调（`+400c`）与小调（`+300c`）模式调谐锁定 |
| `M03` | `M03_interval_leap_ladder` | 受控的音阶跳跃（`2nd → Octave`），将精确的半音跳跃映射到`lever_matrix.json` |
| `M04` | `M04_duration_agility` | 短音吞咽的下限（`< 0.38 s`）与多秒保持的颤音上限 |
| `M05` | `M05_diction_clarity` | 辅音-元音 G2P 的发音、爆破音的起始时间，以及在没有剧烈音高跳跃情况下的音素错误率 |
| `M06` | `M06_register_sweep` | 从低胸腔到 *passaggio* 到头腔混合的音域扫动，以确定每位歌手的经验 MIDI 最佳音域 |
| `M07` | `M07_vaccai_cantabile` | 8 小节的康塔比莱人声练习，包含前奏、经过音、单一高潮和完全终止 |

### 2. 全球公共领域人声标准（`S01–S04`）

四首普遍认可的 1900 年之前的旋律和歌词，以符号 `VocalScoreIR` 形式全新创作（MIT 许可，零第三方 MIDI 素材），并直接转置到经过验证的歌手最佳音域（`solomon` 男中音 `D3–F4` MIDI `50–65`；`celeste` 温暖的女高音 `F3–Ab4` MIDI `53–68`）：

| 代码 | ID | 节拍 | 耐力和表现力压力测试 |
| :--- | :--- | :--- | :--- |
| `S01` | `S01_amazing_grace` | `3/4` 大调 | 完整的 4 节赞美诗耐力测试，大五声音阶的音高准确性，以及成对的 8 小节呼吸节奏 |
| `S02` | `S02_house_of_the_rising_sun` | `6/8` 小调 | 复拍的摇摆节奏和 4 节小调叙事动态 |
| `S03` | `S03_danny_boy` | `4/4` 大调 | 在宽广的 15 个半音的情感音域内进行长连音，并延迟高潮 |
| `S04` | `S04_swing_low_sweet_chariot` | `4/4` 灵歌 | 5 节福音/灵魂乐的呼应和重复，以及耐力测试 |

### 3. 闭环 `vocal-critic` v4 和小于 50 毫秒的故障检测

- **`vocal-critic preflight`** — GPU 之前的符号可唱性、韵律压力、音域最佳点和和弦-旋律冲突的验证。
- **`vocal-critic sheet-diff`** — 转录原始人声音频（`Basic Pitch` ONNX + `torchfcpe` / YIN），并绘制 3 谱 `Intended vs. Performed` MusicXML 4.0 + Verovio SVG/PNG 诊断表。
- **`vocal-critic shape-atlas`** — 提取 10 个变量的 P 中心人声形状剖面（`Gate A` 和 `Gate B`），并将其与 12 个录音的封闭式经验人声图谱进行基准测试。
- **`vocal-critic glitch-scan`** — 四个 `5 ms` 步的白盒声学门（外部翼的爆破音-起始时间感知的中元音 V 形缺口检测器、同方差的穿刺分位数 LPC-12 点击检测器、前起始孤立颤音检测器和小于 30 毫秒的颤音闪烁门），用于捕获小于 50 毫秒的流匹配 SVS/SVC 缺陷，这些缺陷是宏观 `Audiobox MixPQ` 和约 32 毫秒/令牌的多模态音频 LLM 无法检测到的。
- **`vocal-critic audit`** — 统一的 5 个支柱人声技巧报告，并可选择进行本地 `Apache-2.0` 耳/眼交叉检查。

### 4. `ScoreScope`（`scorescope/`）— 5 镜头客户端科学仪器

实时浏览器乐器（<https://dogfood-lab.github.io/dogfood-vocals/scorescope/>），基于精确的`< 1e-6 px`自由节奏时间与音符对应关系（`5 ms` MPM 音高 + `2048-pt` Hann FFT），跨越五个同步的音域：
1. **半音偏差带和纯律音阶标记**
2. **音节下半部分/尾声/故障分析**
3. **和声共鸣雷达**
4. **多音轨叠加**
5. **颤音绽放和`RMS ↔ Spectral Tilt`相位图**

---

## 安装和快速入门

### Node.js CLI 和 ESM SDK（`Node >= 22`）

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

### Python DSP、乐谱差异和故障扫描套件（`Python >= 3.11`）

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

## 研究专著和法则 I–VIII

- **[专著 II — 从随机故障到人体生物力学：白盒故障检测、球形流形常微分方程卫生和用于开源歌唱语音合成的诊断仪器](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** *(2026 年 12 月 17 日)* — 五引擎开源对决，12 个录音的封闭式经验人声形状图谱，`float32` 中点 `RK2` + 蒂霍诺夫 `CFG-Zero*` + 保持范数的球形音高注入 + 零相位 `sosfiltfilt` 动态倾斜 + `1.20x` 衰减谷截断，以及 8 个可证伪的 SVS 生产法则（`14 → 0` 故障，`98.2%` 音高匹配，`10.3c` MAE，`0.0%` WER，`8.5/10` 自然度 · `9.5/10` 音准盲测）。
- **[专著 I — 语音条件扩散歌唱语音合成中的亚半音参考提示音高吸引子](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** *(2026 年 12 月 16 日)* — 跨 `M01–M03` 和 `S01–S04` 的经验 700 个音符基准测试，确定 3 谱乐谱差异和零相位编码器多相凯泽-辛克吸引子校准（`55.6% → 85.9%` 乐谱音高匹配，`-48.4c → -2.1c` 中位数音高误差）。

---

## 安全性和威胁模型

`dogfood-vocals`（`@dogfood-lab/dogfood-vocals` 和 `dogfood-vocals`）和 `ScoreScope` **完全在本地和离线执行**，并且**默认情况下没有遥测数据**（`0` 分析，`0` 后台网络外发）：

- **涉及的数据：** 读取打包的 JSON 目录元数据（`catalog/catalog.json`）、用户指定的文件（音频/乐谱）（`--vocal`、`--backing`、`--mix`、`--score`），并将渲染后的乐谱、MusicXML/SVG/PNG 表格、WAV 预览和 JSON 报告写入到明确的 `--out-dir` 或 `--out-json` 路径。 `ScoreScope` 在客户端浏览器内存中严格解码音频和 MusicXML。
- **不涉及的数据：** 绝不会读取凭据、令牌、SSH 密钥、浏览器 Cookie 或软件包根目录和明确的 CLI 标志之外的文件系统路径。
- **权限和子进程安全性：** 仅需要对用户传递的路径进行本地文件读/写权限。 Node 到 Python CLI 委托使用 `child_process.spawnSync` 和 `shell: false` 参数数组，以防止 shell 注入。 请参阅 [SECURITY.md](SECURITY.md) 以获取漏洞报告和 Sigstore 来源验证。

---

## 测试和验证

```bash
# Node CLI & catalog parity tests
npm run verify

# ScoreScope 5-lens TypeScript engine tests & production Vite build
cd scorescope && npm run verify

# Python 41-test suite covering M01-M07, S01-S04, 3-staff MusicXML, and 4-gate glitch forensics
pytest -v
```

---

## 许可协议

麻省理工学院（MIT）——请参阅[LICENSE](LICENSE)。所有包含的基准歌曲均使用经过验证的、全球范围内的公共领域旋律，以及在麻省理工学院许可协议下全新创作的、版权之前的文本 `VocalScoreIR`。

---

<p align="center">
  Built by <a href="https://mcp-tool-shop.github.io/">MCP Tool Shop</a>
</p>
