<p align="center">
  <a href="README.ja.md">日本語</a> | <a href="README.zh.md">中文</a> | <a href="README.es.md">Español</a> | <a href="README.fr.md">Français</a> | <a href="README.hi.md">हिन्दी</a> | <a href="README.it.md">Italiano</a> | <a href="README.md">English</a>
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

Gênero-agnóstico, 100% de código aberto: **Vocal Craft, Mechanics Drill e Standard Song Benchmark Lab**.

`dogfood-vocals` separa a **avaliação da síntese de voz cantada (SVS)** da composição de músicas específica de gênero, para que cada modelo vocal (`SemBridge`, `SoulX-Singer`, `DiffSinger`, `ACE-Step`, `Qwen3-TTS`, `VoxCPM2` ou qualquer motor personalizado) possa ser calibrado e auditado objetivamente antes de ser usado em mixagens de produção.

---

## Superfícies Principais

### 1. Mecânica Vocal de Bel Canto e Exercícios de Lírica (`M01–M07`)

Sete exercícios de calibração de alavanca única, inspirados na pedagogia vocal clássica (Vaccai 1832, Concone 1848), que isolam a estabilidade da afinação, os limites de intervalo, a pureza das vogais, a agilidade rítmica e a dicção, sem fatores de confusão harmônicos:

| Código | ID | Alavanca Isolada |
| :--- | :--- | :--- |
| `M01` | `M01_vowel_sustain` | Sustentação pura de 5 vogais italianas (`Ah / Eh / Ee / Oh / Oo`), planicidade espectral, início com "scoop" e desenvolvimento do vibrato. |
| `M02` | `M02_five_note_scales` | Ajuste gradual da entonação da escala e bloqueio do ajuste modal em Modo Maior (`+400c`) versus Modo Menor (`+300c`). |
| `M03` | `M03_interval_leap_ladder` | Escada de saltos controlada (`2nd → Octave`) que mapeia os limites exatos de saltos de semitons para `lever_matrix.json`. |
| `M04` | `M04_duration_agility` | Limite de notas curtas (`< 0.38 s`) em oposição ao limite de notas longas com "warble" de vários segundos. |
| `M05` | `M05_diction_clarity` | Articulação de consoante-vogal G2P, tempo de início explosivo (VOT) e taxa de erro de fonema, sem saltos de afinação acentuados. |
| `M06` | `M06_register_sweep` | Variação do registro vocal, do peito para o *passaggio* e para a região mista da cabeça, localizando o ponto ideal de MIDI empírico de cada cantor. |
| `M07` | `M07_vaccai_cantabile` | Vocalise cantabile de 8 compassos, integrando anacruse, notas de passagem, um único clímax e cadência perfeita. |

### 2. Padrões Vocais de Domínio Público Mundial (`S01–S04`)

Quatro melodias e letras universalmente reconhecidas, anteriores a 1900/com 70 anos de direitos autorais expirados, criadas em `VocalScoreIR` simbólico (licença MIT, sem trechos MIDI de terceiros), transpostas diretamente para os pontos ideais verificados de cada cantor (`solomon` barítono `D3–F4` MIDI `50–65`; `celeste` contralto `F3–Ab4` MIDI `53–68`):

| Código | ID | Métrica | Teste de Resistência e Expressividade |
| :--- | :--- | :--- | :--- |
| `S01` | `S01_amazing_grace` | `3/4` Maior | Resistência completa de 4 estrofes do hino, verdade da afinação pentatônica maior e ritmo respiratório pareado de 8 compassos. |
| `S02` | `S02_house_of_the_rising_sun` | `6/8` Menor | Ritmo de "swing" em compasso composto e dinâmica narrativa menor de 4 estrofes. |
| `S03` | `S03_danny_boy` | `4/4` Maior | Fraseado legato longo em um amplo arco emocional de 15 semitons e clímax atrasado. |
| `S04` | `S04_swing_low_sweet_chariot` | `4/4` Espiritual | Sincopação e resistência do refrão em 5 seções do estilo gospel/soul. |

### 3. `vocal-critic` v4 de Loop Fechado e Detecção de Falhas em Menos de 50 ms

- **`vocal-critic preflight`** — Verificação pré-GPU da capacidade de ser cantada simbolicamente, ênfase prosódica, ponto ideal do registro e verificação de conflitos melódico-harmônicos.
- **`vocal-critic sheet-diff`** — Transcreve áudio vocal bruto (`Basic Pitch` ONNX + `torchfcpe` / YIN) e grava 3 partituras em `Intended vs. Performed` MusicXML 4.0 + folhas de diagnóstico SVG/PNG Verovio.
- **`vocal-critic shape-atlas`** — Extrai 10 variáveis de Perfis de Forma Vocal P-center (`Gate A` e `Gate B`) e os compara com um Atlas Empírico Humano A Cappella de 12 gravações em um ambiente controlado.
- **`vocal-critic glitch-scan`** — Quatro portas acústicas de "caixa branca" de `5 ms` saltos (detector de "notch" V na vogal média, detector de cliques pontilhados homoscedásticos LPC-12, detector de "chirps" órfãos pré-início e porta de "flicker" de voz abaixo de 30 ms) que detectam defeitos de SVS/SVC que correspondem ao fluxo em menos de 50 ms, que são ignorados por LLMs de áudio multimodais com macro `Audiobox MixPQ` e ~32 ms/token.
- **`vocal-critic audit`** — Relatório unificado de 5 pilares da técnica vocal, com verificações opcionais locais de `Apache-2.0` (audição/visão).

### 4. `ScoreScope` (`scorescope/`) — Instrumento Científico do Lado do Cliente com 5 Lentes

Instrumento de navegador ao vivo (<https://dogfood-lab.github.io/dogfood-vocals/scorescope/>) construído sobre uma bijectiva exata de tempo "rubato" para partitura `< 1e-6 px` (`5 ms` MPM pitch + `2048-pt` Hann FFT) em cinco lentes sincronizadas:
1. **Fita de Desvio de Centavos e Tiques de Afinação Justa**
2. **Anatomia Sub-Sílaba da Vogal / Coda / Falha**
3. **Radar de Consonância Harmônica**
4. **Sobreposição Multicamada**
5. **Desenvolvimento do Vibrato e `RMS ↔ Spectral Tilt` Retratos de Fase**

---

## Instalação e Início Rápido

### CLI Node.js e SDK ESM (`Node >= 22`)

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

### Suíte de DSP, Diferenciação de Partituras e Digitalização de Falhas em Python (`Python >= 3.11`)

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

## Monografias e Leis de Pesquisa I–VIII

- **[Monografia II — De Falhas Estocásticas à Biomecânica Humana: Forense de Caixa Branca, Higiene de ODE em Variedade Esférica e Instrumentação de Diagnóstico para Síntese de Voz Cantada de Código Aberto](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** *(17 de dezembro de 2026)* — Teste de cinco motores de código aberto, Atlas Empírico de Forma Vocal em um ambiente controlado com 12 gravações, `float32` ponto médio `RK2` + Tikhonov `CFG-Zero*` + injeção de afinação esférica que preserva a norma + inclinação dinâmica de fase zero `sosfiltfilt` + truncamento do vale de decaimento `1.20x` e 8 leis de produção de SVS falseáveis (`14 → 0` falhas, `98.2%` correspondência de afinação, `10.3c` MAE, `0.0%` WER, `8.5/10` Naturalidade · `9.5/10` Intonação cega).
- **[Monografia I — Atratores de Afinação de Referência Sub-Semitônicos em Síntese de Voz Cantada de Difusão Condicionada por Fala](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** *(16 de dezembro de 2026)* — Benchmark empírico de 700 notas em `M01–M03` e `S01–S04`, estabelecendo a diferenciação de partituras de 3 estrofes e a calibração do atrator de vocoder de fase zero (`55.6% → 85.9%` correspondência de afinação da partitura, `-48.4c → -2.1c` erro de afinação mediano).

---

## Segurança e Modelo de Ameaças

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` e `dogfood-vocals`) e `ScoreScope` são executados **100% localmente e offline**, com **nenhuma telemetria por padrão** (`0` análises, `0` saída de rede em segundo plano):

- **Dados acessados:** Lê metadados de catálogo JSON em pacote (`catalog/catalog.json`), arquivos de áudio/partitura de entrada especificados pelo usuário (`--vocal`, `--backing`, `--mix`, `--score`) e grava partituras renderizadas, folhas MusicXML/SVG/PNG, prévias WAV e relatórios JSON exclusivamente em caminhos explícitos `--out-dir` ou `--out-json`. `ScoreScope` decodifica áudio e MusicXML estritamente na memória do navegador do lado do cliente.
- **Dados NÃO acessados:** Nunca lê credenciais, tokens, chaves SSH, cookies do navegador ou caminhos do sistema de arquivos fora da raiz do pacote e das opções da CLI.
- **Permissões e segurança de subprocessos:** Requer apenas permissões de leitura/gravação de arquivos locais para caminhos fornecidos pelo usuário. A delegação da CLI de Node para Python usa `child_process.spawnSync` com matrizes de argumentos `shell: false` para evitar injeção de shell. Consulte [SECURITY.md](SECURITY.md) para relatórios de vulnerabilidades e verificação de procedência Sigstore.

---

## Testes e Verificação

```bash
# Node CLI & catalog parity tests
npm run verify

# ScoreScope 5-lens TypeScript engine tests & production Vite build
cd scorescope && npm run verify

# Python 41-test suite covering M01-M07, S01-S04, 3-staff MusicXML, and 4-gate glitch forensics
pytest -v
```

---

## Licença

MIT — consulte [LICENSE](LICENSE). Todas as músicas de referência incluídas utilizam melodias verificadas de domínio público mundial e textos anteriores à aplicação de direitos autorais, criados especificamente em `VocalScoreIR` com licença MIT.

---

<p align="center">
  Built by <a href="https://mcp-tool-shop.github.io/">MCP Tool Shop</a>
</p>
