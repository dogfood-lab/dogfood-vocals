<p align="center">
  <a href="README.ja.md">日本語</a> | <a href="README.zh.md">中文</a> | <a href="README.es.md">Español</a> | <a href="README.fr.md">Français</a> | <a href="README.hi.md">हिन्दी</a> | <a href="README.md">English</a> | <a href="README.pt-BR.md">Português (BR)</a>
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

Genere-indipendente, 100% open source: **Vocal Craft, Mechanics Drill e Standard Song Benchmark Lab**.

`dogfood-vocals` separa la **valutazione della sintesi vocale (SVS)** dalla composizione di canzoni specifica per genere, in modo che ogni modello vocale (`SemBridge`, `SoulX-Singer`, `DiffSinger`, `ACE-Step`, `Qwen3-TTS`, `VoxCPM2` o qualsiasi motore personalizzato) possa essere calibrato e verificato in modo oggettivo prima di essere utilizzato nelle produzioni musicali.

---

## Funzionalità principali

### 1. Esercizi di meccanica vocale e lirica in stile Bel Canto (`M01–M07`)

Sette esercizi di calibrazione a leva singola, ispirati alla pedagogia vocale classica (Vaccai 1832, Concone 1848), che isolano la stabilità dell'intonazione, i passaggi di intervallo, la purezza delle vocali, l'agilità ritmica e la dizione, senza elementi armonici di disturbo:

| Codice | ID | Leva isolata |
| :--- | :--- | :--- |
| `M01` | `M01_vowel_sustain` | Sostenimento puro delle 5 vocali italiane (`Ah / Eh / Ee / Oh / Oo`), piattezza spettrale, attacco con "scoop" e sviluppo del vibrato |
| `M02` | `M02_five_note_scales` | Regolazione graduale dell’intonazione della scala e blocco della modalità maggiore (`+400c`) rispetto a quella minore (`+300c`). |
| `M03` | `M03_interval_leap_ladder` | Scala controllata di salti (`2nd → Octave`) che mappa i salti esatti di semitono in `lever_matrix.json` |
| `M04` | `M04_duration_agility` | Limite inferiore per note brevi (`< 0.38 s`) rispetto al limite superiore per note prolungate |
| `M05` | `M05_diction_clarity` | Articolazione consonante-vocale G2P, tempistica del VOT (Voice Onset Time) per consonanti occlusive e tasso di errore fonetico, senza salti di intonazione bruschi |
| `M06` | `M06_register_sweep` | Passaggio dal registro di petto al *passaggio* e al registro di testa, per individuare il punto ottimale MIDI empirico per ogni cantante |
| `M07` | `M07_vaccai_cantabile` | Vocalizzo cantabile di 8 battute che integra anacrusi, note di passaggio, un singolo culmine e una cadenza perfetta |

### 2. Standard vocali di pubblico dominio a livello mondiale (`S01–S04`)

Quattro melodie e testi universalmente riconosciuti, antecedenti al 1900 e con diritti d'autore scaduti (oltre 70 anni), creati in formato simbolico `VocalScoreIR` (con licenza MIT, senza elementi MIDI di terze parti), trasposti direttamente nei punti ottimali verificati per ogni cantante (`solomon` baritono `D3–F4` MIDI `50–65`; `celeste` contralto caldo `F3–Ab4` MIDI `53–68`):

| Codice | ID | Metro | Test di resistenza ed espressività |
| :--- | :--- | :--- | :--- |
| `S01` | `S01_amazing_grace` | `3/4` Maggiore | Resistenza completa di 4 strofe, intonazione pentatonica maggiore, ritmo respiratorio abbinato di 8 battute |
| `S02` | `S02_house_of_the_rising_sun` | `6/8` Minore | Ritmo swing in metro composto e dinamiche narrative minori di 4 strofe |
| `S03` | `S03_danny_boy` | `4/4` Maggiore | Fraseggio legato prolungato su un ampio arco emotivo di 15 semitoni e culmine ritardato |
| `S04` | `S04_swing_low_sweet_chariot` | `4/4` Spirituale | Sincopazione e resistenza del ritornello in 5 sezioni, tipiche del gospel/soul |

### 3. Analisi a ciclo chiuso `vocal-critic` v4 e rilevamento di anomalie in meno di 50 ms

- **`vocal-critic preflight`** — Verifica preliminare della cantabilità simbolica, dello stress prosodico, del punto ottimale del registro e dei conflitti tra accordi e melodia.
- **`vocal-critic sheet-diff`** — Trascrive l'audio vocale grezzo (`Basic Pitch` ONNX + `torchfcpe` / YIN) e crea schede diagnostiche a 3 stavi in formato `Intended vs. Performed` MusicXML 4.0 + Verovio SVG/PNG.
- **`vocal-critic shape-atlas`** — Estrae 10 variabili del Profilo della Forma Vocale P-center (`Gate A` e `Gate B`) e le confronta con un Atlante Empirico Umano A Cappella di 12 registrazioni in ambiente controllato.
- **`vocal-critic glitch-scan`** — Quattro porte acustiche "white-box" a `5 ms` livelli (rivelatore esterno di "notch" V sulle vocali, con consapevolezza del VOT delle consonanti occlusive, rivelatore di "click" con punteggiatura omoscedastica LPC-12, rivelatore di "chirp" orfani pre-attacco e porta di "flicker" di voce inferiore a 30 ms) che rilevano difetti di SVS/SVC che corrispondono al flusso in meno di 50 ms, e che sfuggono ai macro `Audiobox MixPQ` e agli LLM audio multimodali con circa 32 token.
- **`vocal-critic audit`** — Report unificato sulle 5 aree della tecnica vocale, con controlli incrociati locali opzionali tramite `Apache-2.0` (udito/vista).

### 4. `ScoreScope` (`scorescope/`) — Strumento scientifico lato client con 5 lenti

Strumento live per browser (<https://dogfood-lab.github.io/dogfood-vocals/scorescope/>) basato su una precisa biezione tra il tempo rubato `< 1e-6 px` e lo staff (`5 ms` MPM pitch + `2048-pt` Hann FFT) su cinque lenti sincronizzate:
1. **Nastro di deviazione in centesimi e tacche di intonazione giusta**
2. **Anatomia sub-sillabica di vocali / coda / anomalie**
3. **Radar di consonanza armonica**
4. **Sovrapposizione multi-traccia**
5. **Sviluppo del vibrato e `RMS ↔ Spectral Tilt` ritratti di fase**

---

## Installazione e avvio rapido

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

### Suite Python per DSP, confronto di spartiti e scansione di anomalie (`Python >= 3.11`)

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

## Monografie e leggi I–VIII

- **[Monografia II — Dalle anomalie stocastiche alla biomeccanica umana: analisi "white-box", igiene della sfera-manifold e strumentazione diagnostica per la sintesi vocale open source](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** *(17 dicembre 2026)* — Confronto tra cinque motori open source, Atlante Empirico della Forma Vocale in ambiente controllato con 12 registrazioni, `float32` punto medio `RK2` + Tikhonov `CFG-Zero*` + iniezione sferica di intonazione che preserva la norma + inclinazione dinamica a fase zero `sosfiltfilt` + troncamento della valle di decadimento `1.20x` e 8 leggi di produzione SVS falsificabili (`14 → 0` anomalie, `98.2%` corrispondenza dell'intonazione, `10.3c` MAE, `0.0%` WER, `8.5/10` naturalezza · `9.5/10` intonazione alla cieca).
- **[Monografia I — Attrattori di intonazione di riferimento sub-semitone in sintesi vocale di diffusione condizionata dal parlato](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** *(16 dicembre 2026)* — Benchmark empirico su 700 note tra `M01–M03` e `S01–S04`, che stabilisce il confronto tra spartiti a 3 stavi e la calibrazione dell'attrattore con vocoder a fase zero (`55.6% → 85.9%` corrispondenza dell'intonazione dello spartito, `-48.4c → -2.1c` errore di intonazione mediano).

---

## Sicurezza e modello di minaccia

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` e `dogfood-vocals`) e `ScoreScope` vengono eseguiti **completamente in locale e offline** e **per impostazione predefinita non raccolgono dati di telemetria** (`0` analisi, `0` traffico di rete in background):

- **Dati elaborati:** Legge i metadati del catalogo JSON confezionato (`catalog/catalog.json`), i file audio/spartiti specificati dall'utente (`--vocal`, `--backing`, `--mix`, `--score`) e scrive spartiti renderizzati, fogli MusicXML/SVG/PNG, anteprime WAV e report JSON esclusivamente in percorsi espliciti `--out-dir` o `--out-json`. `ScoreScope` decodifica l'audio e MusicXML strettamente all'interno della memoria del browser lato client.
- **Dati NON elaborati:** Non legge mai credenziali, token, chiavi SSH, cookie del browser o percorsi di file al di fuori della directory del pacchetto e delle flag CLI esplicite.
- **Permessi e sicurezza dei sottoprocessi:** Richiede solo permessi di lettura/scrittura dei file locali per i percorsi specificati dall'utente. La delega CLI da Node a Python utilizza `child_process.spawnSync` con array di argomenti `shell: false` per prevenire l'iniezione di shell. Consultare [SECURITY.md](SECURITY.md) per la segnalazione di vulnerabilità e la verifica della provenienza Sigstore.

---

## Test e verifica

```bash
# Node CLI & catalog parity tests
npm run verify

# ScoreScope 5-lens TypeScript engine tests & production Vite build
cd scorescope && npm run verify

# Python 41-test suite covering M01-M07, S01-S04, 3-staff MusicXML, and 4-gate glitch forensics
pytest -v
```

---

## Licenza

MIT — consultare [LICENSE](LICENSE). Tutte le canzoni incluse nei test utilizzano melodie e testi di pubblico dominio, verificati a livello mondiale, e sono stati creati ex novo con licenza MIT in `VocalScoreIR`.

---

<p align="center">
  Built by <a href="https://mcp-tool-shop.github.io/">MCP Tool Shop</a>
</p>
