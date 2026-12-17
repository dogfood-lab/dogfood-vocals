<p align="center">
  <a href="README.ja.md">日本語</a> | <a href="README.zh.md">中文</a> | <a href="README.md">English</a> | <a href="README.fr.md">Français</a> | <a href="README.hi.md">हिन्दी</a> | <a href="README.it.md">Italiano</a> | <a href="README.pt-BR.md">Português (BR)</a>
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

Género-agnóstico, 100% de código abierto: **Vocal Craft, Mechanics Drill y Standard Song Benchmark Lab**.

`dogfood-vocals` separa la **evaluación de la síntesis de voz cantada (SVS)** de la composición de canciones específica de cada género, de modo que cada modelo vocal (`SemBridge`, `SoulX-Singer`, `DiffSinger`, `ACE-Step`, `Qwen3-TTS`, `VoxCPM2` o cualquier motor personalizado) pueda calibrarse y auditarse de forma objetiva antes de entrar en las mezclas de producción.

---

## Superficies principales

### 1. Mecánica vocal de Bel Canto y ejercicios de dicción (`M01–M07`)

Siete ejercicios de calibración de una sola palanca, inspirados en la pedagogía vocal clásica (Vaccai 1832, Concone 1848), que aíslan la estabilidad del tono, los cambios bruscos de intervalo, la pureza de las vocales, la agilidad rítmica y la dicción, sin factores armónicos que interfieran:

| Código | ID | Palanca aislada |
| :--- | :--- | :--- |
| `M01` | `M01_vowel_sustain` | Sostenimiento puro de las 5 vocales italianas (`Ah / Eh / Ee / Oh / Oo`), planitud espectral, inicio suave y florecimiento del vibrato |
| `M02` | `M02_five_note_scales` | Ajuste gradual de la entonación de la escala y bloqueo del ajuste modal en modo mayor (`+400c`) frente a modo menor (`+300c`). |
| `M03` | `M03_interval_leap_ladder` | Escalera de saltos controlada (`2nd → Octave`) que mapea los cambios bruscos de semitonos en `lever_matrix.json` |
| `M04` | `M04_duration_agility` | Umbral de notas cortas (`< 0.38 s`) frente a un techo de trinos de varios segundos |
| `M05` | `M05_diction_clarity` | Articulación de consonante-vocal G2P, sincronización del tiempo de inicio explosivo y tasa de error de fonemas sin saltos bruscos de tono |
| `M06` | `M06_register_sweep` | Barrido de voz baja del pecho → *passaggio* → voz de cabeza, que localiza el punto óptimo MIDI empírico de cada cantante |
| `M07` | `M07_vaccai_cantabile` | Vocalización cantabile de 8 compases que integra anacrusis, notas de paso, un clímax único y una cadencia perfecta |

### 2. Estándares vocales de dominio público mundial (`S01–S04`)

Cuatro melodías y letras universalmente reconocidas, anteriores a 1900 y con más de 70 años de antigüedad, creadas en `VocalScoreIR` simbólico (con licencia MIT, sin fragmentos MIDI de terceros), transpuestas directamente a los puntos óptimos verificados de cada cantante (`solomon` barítono `D3–F4` MIDI `50–65`; `celeste` contralto cálido `F3–Ab4` MIDI `53–68`):

| Código | ID | Compás | Prueba de resistencia y expresividad |
| :--- | :--- | :--- | :--- |
| `S01` | `S01_amazing_grace` | `3/4` Mayor | Resistencia completa de 4 estrofas del himno, verdad del tono pentatónico mayor y ritmo de respiración emparejado de 8 compases |
| `S02` | `S02_house_of_the_rising_sun` | `6/8` Menor | Compás de swing y dinámica narrativa menor de 4 estrofas |
| `S03` | `S03_danny_boy` | `4/4` Mayor | Frase legato prolongada a lo largo de un amplio arco emocional de 15 semitonos y clímax retrasado |
| `S04` | `S04_swing_low_sweet_chariot` | `4/4` Espiritual | Sincopación y resistencia del estribillo de 5 secciones del género gospel/soul |

### 3. `vocal-critic` v4 de bucle cerrado y análisis de fallos en menos de 50 ms

- **`vocal-critic preflight`** — Cantabilidad simbólica pre-GPU, estrés prosódico, punto óptimo del registro y verificación de la disonancia melódico-armónica.
- **`vocal-critic sheet-diff`** — Transcribe audio vocal en bruto (`Basic Pitch` ONNX + `torchfcpe` / YIN) y graba hojas de diagnóstico de 3 pentagramas `Intended vs. Performed` MusicXML 4.0 + Verovio SVG/PNG.
- **`vocal-critic shape-atlas`** — Extrae 10 variables del Perfil de forma vocal P-center (`Gate A` y `Gate B`) y las compara con un Atlas empírico de a capella humano de 12 grabaciones en un entorno aislado.
- **`vocal-critic glitch-scan`** — Cuatro puertas acústicas de caja blanca de `5 ms` saltos (detector de entonación de la oclusiva del ala exterior, detector de clics homoscedásticos con cuantiles truncados LPC-12, detector de chirridos huérfanos previos al inicio y puerta de parpadeo de voz de menos de 30 ms) que detectan defectos de SVS/SVC que coinciden con el flujo en menos de 50 ms, que se pasan por alto en los LLM de audio multimodales con ~32 tokens/macro `Audiobox MixPQ`.
- **`vocal-critic audit`** — Informe unificado de 5 pilares de la técnica vocal con comprobaciones locales opcionales de `Apache-2.0` oído/vista.

### 4. `ScoreScope` (`scorescope/`) — Instrumento científico del lado del cliente con 5 lentes

Instrumento en vivo para el navegador (<https://dogfood-lab.github.io/dogfood-vocals/scorescope/>) construido sobre una biyección exacta de tiempo de rubato `< 1e-6 px` a pentagrama (`5 ms` MPM pitch + `2048-pt` Hann FFT) en cinco lentes sincronizadas:
1. **Cinta de desviación de centavos y tiques de entonación justa**
2. **Anatomía subsilábica de vocales / coda / fallos**
3. **Radar de consonancia armónica**
4. **Superposición de múltiples pistas**
5. **Florecimiento del vibrato y `RMS ↔ Spectral Tilt` retratos de fase**

---

## Instalación y guía de inicio rápido

### CLI de Node.js y SDK ESM (`Node >= 22`)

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

### Suite de procesamiento de señales digitales (DSP) de Python, diferenciación de hojas y análisis de fallos (`Python >= 3.11`)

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

## Monografías e investigaciones I–VIII

- **[Monografía II — De las fluctuaciones estocásticas a la biomecánica humana: análisis forense de caja blanca, higiene de las ecuaciones diferenciales en la variedad esférica e instrumentación de diagnóstico para la síntesis de voz cantada de código abierto](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** *(17 de diciembre de 2026)* — Comparativa de cinco motores de código abierto, Atlas empírico de formas vocales obtenidas en 12 grabaciones en un entorno controlado, `float32` punto medio `RK2` + Tikhonov `CFG-Zero*` + inyección esférica de tono que preserva la norma + inclinación dinámica de fase cero `sosfiltfilt` + `1.20x` truncamiento del valle de decaimiento, y 8 leyes de producción de SVS (síntesis de voz cantada) que se pueden refutar (`14 → 0` fallos, `98.2%` coincidencia de tono, `10.3c` MAE, `0.0%` WER, `8.5/10` naturalidad · `9.5/10` entonación a ciegas).
- **[Monografía I — Atractores de tono de referencia subsemitonales en la síntesis de voz cantada por difusión condicionada por el habla](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** *(16 de diciembre de 2026)* — Evaluación empírica de 700 notas en `M01–M03` y `S01–S04`, que establece la comparación de partituras de 3 pentagramas y la calibración del atractor polifásico de Kaiser-sinc con vocoder de fase cero (`55.6% → 85.9%` coincidencia de tono en la partitura, `-48.4c → -2.1c` error medio de afinación).

---

## Seguridad y modelo de amenazas

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` y `dogfood-vocals`) y `ScoreScope` se ejecutan **100% de forma local y sin conexión** y **no tienen telemetría por defecto** (`0` análisis, `0` salida de red en segundo plano):

- **Datos accedidos:** Lee los metadatos del catálogo JSON empaquetado (`catalog/catalog.json`), los archivos de audio/partitura especificados por el usuario (`--vocal`, `--backing`, `--mix`, `--score`) y escribe las partituras renderizadas, las hojas MusicXML/SVG/PNG, las vistas previas WAV y los informes JSON exclusivamente en las rutas `--out-dir` o `--out-json` explícitas. `ScoreScope` decodifica el audio y MusicXML estrictamente en la memoria del navegador del lado del cliente.
- **Datos NO accedidos:** Nunca lee credenciales, tokens, claves SSH, cookies del navegador ni rutas del sistema de archivos fuera de la raíz del paquete y las marcas de línea de comandos explícitas.
- **Permisos y seguridad de los subprocesos:** Requiere solo permisos de lectura/escritura de archivos locales para las rutas especificadas por el usuario. La delegación de CLI de Node a Python utiliza `child_process.spawnSync` con matrices de argumentos `shell: false` para evitar la inyección de shell. Consulte [SECURITY.md](SECURITY.md) para obtener información sobre la notificación de vulnerabilidades y la verificación de la procedencia de Sigstore.

---

## Pruebas y verificación

```bash
# Node CLI & catalog parity tests
npm run verify

# ScoreScope 5-lens TypeScript engine tests & production Vite build
cd scorescope && npm run verify

# Python 41-test suite covering M01-M07, S01-S04, 3-staff MusicXML, and 4-gate glitch forensics
pytest -v
```

---

## Licencia

MIT: consulte [LICENSE](LICENSE). Todas las canciones incluidas en la prueba utilizan melodías verificadas de dominio público a nivel mundial y textos anteriores a la ley de derechos de autor, creados recientemente en `VocalScoreIR` con licencia MIT.

---

<p align="center">
  Built by <a href="https://mcp-tool-shop.github.io/">MCP Tool Shop</a>
</p>
