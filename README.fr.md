<p align="center">
  <a href="README.ja.md">日本語</a> | <a href="README.zh.md">中文</a> | <a href="README.es.md">Español</a> | <a href="README.md">English</a> | <a href="README.hi.md">हिन्दी</a> | <a href="README.it.md">Italiano</a> | <a href="README.pt-BR.md">Português (BR)</a>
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

Genre-agnostique, 100 % open source : **Vocal Craft, Mechanics Drill et Standard Song Benchmark Lab**.

`dogfood-vocals` sépare l’**évaluation de la synthèse vocale (SVS)** de la composition de chansons spécifique à un genre, de sorte que chaque modèle vocal (`SemBridge`, `SoulX-Singer`, `DiffSinger`, `ACE-Step`, `Qwen3-TTS`, `VoxCPM2`, ou tout moteur personnalisé) puisse être calibré et audité de manière objective avant d’être intégré dans des mixes de production.

---

## Surfaces principales

### 1. Mécanique vocale du bel canto et exercices de diction (`M01–M07`)

Sept exercices de calibration à levier unique, inspirés de la pédagogie vocale classique (Vaccai 1832, Concone 1848), qui isolent la stabilité de la hauteur, les intervalles abrupts, la pureté des voyelles, l’agilité rythmique et la diction, sans facteurs de confusion harmonique :

| Code | ID | Levier isolé |
| :--- | :--- | :--- |
| `M01` | `M01_vowel_sustain` | Soutien pur des 5 voyelles italiennes (`Ah / Eh / Ee / Oh / Oo`), plat spectral, attaque avec glissement et épanouissement du vibrato |
| `M02` | `M02_five_note_scales` | Réglage progressif de l’intonation de la gamme et verrouillage du mode majeur (`+400c`) par rapport au mode mineur (`+300c`). |
| `M03` | `M03_interval_leap_ladder` | Escalier de sauts contrôlés (`2nd → Octave`) qui associent les sauts exacts en demi-tons à `lever_matrix.json` |
| `M04` | `M04_duration_agility` | Seuil de notes courtes (`< 0.38 s`) par rapport à un plafond de trilles de plusieurs secondes |
| `M05` | `M05_diction_clarity` | Articulation des consonnes-voyelles G2P, synchronisation du VOT des occlusives et taux d’erreur phonémique sans sauts de hauteur importants |
| `M06` | `M06_register_sweep` | Balayage de la voix grave vers le *passaggio* puis vers la voix de tête, permettant de localiser le point idéal MIDI empirique de chaque chanteur |
| `M07` | `M07_vaccai_cantabile` | Vocalise cantabile de 8 mesures intégrant une anacrouse, des notes de passage, un seul point culminant et une cadence parfaite |

### 2. Standards vocaux du domaine public mondial (`S01–S04`)

Quatre mélodies et paroles universellement reconnues, antérieures à 1900 et expirées depuis plus de 70 ans, créées à partir de zéro en `VocalScoreIR` symbolique (licence MIT, aucun échantillon MIDI tiers), transposées directement dans les tessitures vérifiées des chanteurs (`solomon` baryton `D3–F4` MIDI `50–65` ; `celeste` alto chaleureux `F3–Ab4` MIDI `53–68`) :

| Code | ID | Mesure | Test d’endurance et d’expressivité |
| :--- | :--- | :--- | :--- |
| `S01` | `S01_amazing_grace` | `3/4` majeur | Endurance complète de 4 couplets, justesse pentatonique majeure et rythme respiratoire par paire de 8 mesures |
| `S02` | `S02_house_of_the_rising_sun` | `6/8` mineur | Rythme swing en mesure composée et dynamique narrative mineure en 4 couplets |
| `S03` | `S03_danny_boy` | `4/4` majeur | Longue phrase legato sur une large étendue émotionnelle de 15 demi-tons et point culminant retardé |
| `S04` | `S04_swing_low_sweet_chariot` | `4/4` spirituel | Syncopation et endurance du refrain en 5 sections, dans le style gospel/soul |

### 3. `vocal-critic` v4 en boucle fermée et analyse des défauts en moins de 50 ms

- **`vocal-critic preflight`** — Vérification préalable à l’utilisation du GPU de la capacité de chant symbolique, de l’accent prosodique, du point idéal du registre et des conflits entre accords et mélodie.
- **`vocal-critic sheet-diff`** — Transcrit l’audio vocal brut (`Basic Pitch` ONNX + `torchfcpe` / YIN) et grave des feuilles de diagnostic à 3 portées en `Intended vs. Performed` MusicXML 4.0 + Verovio SVG/PNG.
- **`vocal-critic shape-atlas`** — Extrait 10 variables du profil de forme vocale P-center (`Gate A` et `Gate B`) et les compare à un atlas empirique de 12 enregistrements de chant a cappella dans un environnement contrôlé.
- **`vocal-critic glitch-scan`** — Quatre portes acoustiques à boîte blanche à `5 ms` sauts (détecteur de voyelles et d’occlusives en bordure, détecteur de clics ponctuel homoscédastique LPC-12, détecteur de chirps orphelins avant l’attaque et porte de voix en moins de 30 ms) qui détectent les défauts de SVS/SVC qui correspondent au flux en moins de 50 ms, et qui sont manqués par les LLM audio multimodaux macro `Audiobox MixPQ` et de ~32 ms/jeton.
- **`vocal-critic audit`** — Rapport unifié sur les 5 piliers de la technique vocale, avec des vérifications croisées locales optionnelles avec l’oreille et l’œil (`Apache-2.0`).

### 4. `ScoreScope` (`scorescope/`) — Instrument scientifique côté client à 5 lentilles

Instrument de navigateur interactif (<https://dogfood-lab.github.io/dogfood-vocals/scorescope/>) basé sur une bijection précise `< 1e-6 px` entre le temps et la portée, avec un tempo rubato (`5 ms` MPM, hauteur + `2048-pt` transformée de Fourier de Hann), et comprenant cinq lentilles synchronisées :
1. **Ruban de déviation en demi-tons et indicateurs d’intonation juste**
2. **Analyse des voyelles, des codas et des glitchs au niveau des syllabes**
3. **Radar de consonance harmonique**
4. **Superposition de plusieurs pistes**
5. **Épanouissement du vibrato et `RMS ↔ Spectral Tilt` représentations de phase**

---

## Installation et démarrage rapide

### CLI Node.js et SDK ESM (`Node >= 22`)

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

### Suite DSP, de comparaison de partitions et d’analyse des défauts en Python (`Python >= 3.11`)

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

## Monographies et lois I à VIII

- **[Monographie II — Des défauts stochastiques à la biomécanique humaine : analyse en boîte blanche, hygiène des ODE sur une variété sphérique et instrumentation de diagnostic pour la synthèse vocale open source](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** *(17 décembre 2026)* — Test comparatif de cinq moteurs open source, atlas empirique de la forme vocale dans un environnement contrôlé avec 12 enregistrements, `float32` point médian `RK2` + Tikhonov `CFG-Zero*` + injection de hauteur sphérique préservant la norme + inclinaison dynamique à phase nulle `sosfiltfilt` + `1.20x` troncature de la vallée de décroissance, et 8 lois de production SVS falsifiables (`14 → 0` défauts, `98.2%` correspondance de hauteur, `10.3c` MAE, `0.0%` WER, `8.5/10` Naturalité · `9.5/10` Intonation aveugle).
- **[Monographie I — Attracteurs de hauteur de référence en demi-ton dans la synthèse vocale par diffusion conditionnée par la parole](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** *(16 décembre 2026)* — Analyse comparative empirique sur 700 notes dans `M01–M03` et `S01–S04`, établissant la comparaison de partitions à 3 portées et la calibration de l’attracteur de vocodeur à phase nulle (`55.6% → 85.9%` correspondance de hauteur de la partition, `-48.4c → -2.1c` erreur de réglage médiane).

---

## Sécurité et modèle de menace

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` et `dogfood-vocals`) et `ScoreScope` s’exécutent **100 % localement et hors ligne** avec **aucune télémétrie par défaut** (`0` analyses, `0` trafic réseau en arrière-plan) :

- **Données traitées :** Lit les métadonnées du catalogue JSON empaqueté (`catalog/catalog.json`), les fichiers audio/partitions spécifiés par l’utilisateur (`--vocal`, `--backing`, `--mix`, `--score`) et écrit les partitions rendues, les feuilles MusicXML/SVG/PNG, les aperçus WAV et les rapports JSON exclusivement dans des chemins explicites `--out-dir` ou `--out-json`. `ScoreScope` décode l’audio et MusicXML strictement dans la mémoire du navigateur côté client.
- **Données NON traitées :** Ne lit jamais les informations d’identification, les jetons, les clés SSH, les cookies du navigateur ou les chemins du système de fichiers en dehors du répertoire du package et des indicateurs CLI explicites.
- **Permissions et sécurité des sous-processus :** Nécessite uniquement les permissions de lecture/écriture de fichiers locaux pour les chemins spécifiés par l’utilisateur. La délégation CLI de Node vers Python utilise `child_process.spawnSync` avec des tableaux d’arguments `shell: false` pour empêcher l’injection de code. Voir [SECURITY.md](SECURITY.md) pour le signalement des vulnérabilités et la vérification de la provenance Sigstore.

---

## Tests et vérification

```bash
# Node CLI & catalog parity tests
npm run verify

# ScoreScope 5-lens TypeScript engine tests & production Vite build
cd scorescope && npm run verify

# Python 41-test suite covering M01-M07, S01-S04, 3-staff MusicXML, and 4-gate glitch forensics
pytest -v
```

---

## Licence

MIT — voir [LICENSE](LICENSE). Toutes les chansons de référence incluses utilisent des mélodies et des textes pré-copyright vérifiés, qui sont du domaine public dans le monde entier et qui ont été créés à partir de zéro dans le cadre de la licence MIT `VocalScoreIR`.

---

<p align="center">
  Built by <a href="https://mcp-tool-shop.github.io/">MCP Tool Shop</a>
</p>
