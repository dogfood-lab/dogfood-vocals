<p align="center">
  <a href="README.ja.md">日本語</a> | <a href="README.zh.md">中文</a> | <a href="README.es.md">Español</a> | <a href="README.fr.md">Français</a> | <a href="README.md">English</a> | <a href="README.it.md">Italiano</a> | <a href="README.pt-BR.md">Português (BR)</a>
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

शैली-अज्ञेय, 100% ओपन-सोर्स **वोकल क्राफ्ट, मैकेनिक्स ड्रिल और स्टैंडर्ड सॉन्ग बेंचमार्क लैब**।

`dogfood-vocals`, शैली-विशिष्ट गीत लेखन से **गायन आवाज संश्लेषण (एसवीएस) मूल्यांकन** को अलग करता है, ताकि प्रत्येक वोकल मॉडल (`SemBridge`, `SoulX-Singer`, `DiffSinger`, `ACE-Step`, `Qwen3-TTS`, `VoxCPM2`, या कोई भी कस्टम इंजन) को उत्पादन मिश्रण में प्रवेश करने से पहले वस्तुनिष्ठ रूप से कैलिब्रेट और ऑडिट किया जा सके।

---

## मुख्य विशेषताएं

### 1. बेल कांटो वोकल मैकेनिक्स और गीत ड्रिल (`M01–M07`)

शास्त्रीय वोकल शिक्षा (वैक्काई 1832, कॉन्कोन 1848) से प्रेरित सात एकल-लीवर कैलिब्रेशन ड्रिल जो पिच स्थिरता, अंतराल की कठिनाइयों, स्वर शुद्धता, लयबद्ध चपलता और उच्चारण को सामंजस्यपूर्ण कारकों के बिना अलग करते हैं:

| कोड | ID | अलग लीवर |
| :--- | :--- | :--- |
| `M01` | `M01_vowel_sustain` | शुद्ध इतालवी 5-स्वर का निरंतर उच्चारण (`Ah / Eh / Ee / Oh / Oo`), स्पेक्ट्रल सपाटता, शुरुआत का उभार और वाइब्रेटो का विस्तार |
| `M02` | `M02_five_note_scales` | क्रमिक पैमाने पर स्वर-शैली और मेजर (`+400c`) बनाम माइनर (`+300c`) मोड ट्यूनिंग लॉक। |
| `M03` | `M03_interval_leap_ladder` | नियंत्रित छलांग सीढ़ी (`2nd → Octave`) जो सटीक अर्ध-स्वर छलांग कठिनाइयों को `lever_matrix.json` में मैप करती है |
| `M04` | `M04_duration_agility` | संक्षिप्त-स्वर निगलने की सीमा (`< 0.38 s`) बनाम बहु-सेकंड होल्ड वारबल की सीमा |
| `M05` | `M05_diction_clarity` | व्यंजन-स्वर G2P उच्चारण, प्लोसिव VOT समय और बिना कठोर पिच छलांगों के ध्वनि त्रुटि दर |
| `M06` | `M06_register_sweep` | कम छाती → *पासगियो* → हेड-मिक्स स्वीप, जो प्रत्येक गायक के अनुभवजन्य MIDI स्वीट स्पॉट का पता लगाता है |
| `M07` | `M07_vaccai_cantabile` | 8-बार कैंटैबिल वोकलाइज, जिसमें एनाक्रुसिस, गुजरते हुए स्वर, एकल चरमोत्कर्ष और परफेक्ट कैडेंस शामिल हैं |

### 2. विश्वव्यापी सार्वजनिक डोमेन वोकल मानक (`S01–S04`)

चार सार्वभौमिक रूप से मान्यता प्राप्त 1900 से पहले / जीवन+70-समाप्त धुनें और गीत, जिन्हें प्रतीकात्मक `VocalScoreIR` में ताज़ा रूप से लिखा गया है (एमआईटी-लाइसेंस प्राप्त, कोई तृतीय-पक्ष MIDI नहीं), और सीधे सत्यापित गायक स्वीट स्पॉट (`solomon` बैरिटोन `D3–F4` MIDI `50–65`; `celeste` गर्म अल्टो `F3–Ab4` MIDI `53–68`) में स्थानांतरित किया गया:

| कोड | ID | मीटर | सहनशक्ति और अभिव्यक्ति तनाव परीक्षण |
| :--- | :--- | :--- | :--- |
| `S01` | `S01_amazing_grace` | `3/4` मेजर | पूर्ण 4-श्लोक भजन सहनशक्ति, मेजर पेंटाटोनिक पिच सत्य, युग्मित 8-बार सांस की गति |
| `S02` | `S02_house_of_the_rising_sun` | `6/8` माइनर | कंपाउंड-मीटर स्विंग पॉकेट और 4-श्लोक माइनर कथागत गतिशीलता |
| `S03` | `S03_danny_boy` | `4/4` मेजर | एक विस्तृत 15-अर्ध-स्वर भावनात्मक चाप और विलंबित चरमोत्कर्ष में लंबी लेगाटो वाक्यांश |
| `S04` | `S04_swing_low_sweet_chariot` | `4/4` आध्यात्मिक | 5-खंड सुसमाचार/सोल कॉल-एंड-रिस्पांस सिंकोपेशन और पुनरावृत्ति सहनशक्ति |

### 3. क्लोज्ड-लूप `vocal-critic` v4 और सब-50 एमएस ग्लिच फोरेंसिक्स

- **`vocal-critic preflight`** — प्री-जीपीयू प्रतीकात्मक गायन क्षमता, लयबद्ध तनाव, रजिस्टर स्वीट-स्पॉट और कॉर्ड-मेलोडी टकराव सत्यापन।
- **`vocal-critic sheet-diff`** — सूखे वोकल ऑडियो (`Basic Pitch` ONNX + `torchfcpe` / YIN) को ट्रांसक्राइब करता है और 3-स्टाफ `Intended vs. Performed` MusicXML 4.0 + वेरोवियो SVG/PNG नैदानिक शीट को उकेरता है।
- **`vocal-critic shape-atlas`** — 10-चर P-केंद्र वोकल शेप प्रोफाइल (`Gate A` और `Gate B`) को 12-रिकॉर्डिंग क्लीन-रूम अनुभवजन्य मानव अ कैपेल एटलस के खिलाफ बेंचमार्क करता है।
- **`vocal-critic glitch-scan`** — चार `5 ms`-हॉप व्हाइट-बॉक्स ध्वनिक गेट (बाहरी-पंख प्लोसिव-वीओटी-जागरूक मध्य-स्वर वी-नॉच डिटेक्टर, होमोजेडेस्टिक पंचर-क्वांटाइल LPC-12 क्लिक डिटेक्टर, प्री-ऑनसेट अनाथ-चिरप डिटेक्टर और सब-30 एमएस वोइसिंग-फ्लिकर गेट) जो मैक्रो `Audiobox MixPQ` और ~32 एमएस/टोकन मल्टीमॉडल ऑडियो एलएलएम द्वारा छूट जाने वाली सब-50 एमएस फ्लो-मैचिंग एसवीएस/एसवीसी दोषों को पकड़ते हैं।
- **`vocal-critic audit`** — एकीकृत 5-स्तंभ वोकल क्राफ्ट रिपोर्ट, जिसमें वैकल्पिक स्थानीय `Apache-2.0` कान/आंख क्रॉस-चेक शामिल हैं।

### 4. `ScoreScope` (`scorescope/`) — 5-लेंस क्लाइंट-साइड वैज्ञानिक उपकरण

लाइव ब्राउज़र उपकरण (<https://dogfood-lab.github.io/dogfood-vocals/scorescope/>) जो सटीक `< 1e-6 px` रुबाटो टाइम-टू-स्टाफ बाइजेक्शन (`5 ms` एमपीएम पिच + `2048-pt` हान एफएफटी) पर आधारित है, जो पाँच सिंक्रनाइज़ लेंस में फैला हुआ है:
1. **सेंट-डेविएशन रिबन और जस्ट इंटोनेशन टिक**
2. **सब-सिलेबिक स्वर / कोडा / ग्लिच एनाटॉमी**
3. **सामंजस्यपूर्ण कंसोनेंस रडार**
4. **मल्टी-स्टेम ओवरले**
5. **वाइब्रेटो विस्तार और `RMS ↔ Spectral Tilt` फेज पोर्ट्रेट**

---

## स्थापना और त्वरित शुरुआत

### नोड.जेएस सीएलआई और ईएसएम एसडीके (`Node >= 22`)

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

### पायथन डीएसपी, शीट-डिफ और ग्लिच-स्कैन सूट (`Python >= 3.11`)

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

## अनुसंधान मोनोग्राफ और कानून I-VIII

- **[मोनोग्राफ II — स्टोकास्टिक ग्लिच से लेकर मानव बायोमैकेनिक्स तक: व्हाइट-बॉक्स फोरेंसिक्स, गोलाकार-मैनिफोल्ड ओडीई स्वच्छता और ओपन-सोर्स सिंगिंग वॉयस सिंथेसिस के लिए नैदानिक उपकरण](papers/2026-12-17-whitebox-flow-matching-svs-forensics-vocal-shape-atlas-and-scorescope.md)** *(17 दिसंबर, 2026)* — पाँच-इंजन ओपन-सोर्स मुकाबला, 12-रिकॉर्डिंग क्लीन-रूम अनुभवजन्य वोकल शेप एटलस, `float32` मध्यबिंदु `RK2` + टिखोनोव `CFG-Zero*` + नॉर्म-संरक्षण गोलाकार पिच इंजेक्शन + शून्य-फेज `sosfiltfilt` गतिशील झुकाव + `1.20x` क्षय-घाटी ट्रंकेशन, और 8 झूठा साबित करने योग्य एसवीएस उत्पादन कानून (`14 → 0` ग्लिच विफल, `98.2%` पिच मिलान, `10.3c` एमएई, `0.0%` डब्ल्यूईआर, `8.5/10` प्राकृतिकता · `9.5/10` इंटोनेशन ब्लाइंड)।
- **[मोनोग्राफ I — भाषण-सशर्त डिफ्यूजन सिंगिंग वॉयस सिंथेसिस में सब-सेमिटोन संदर्भ-प्रॉम्प्ट पिच अट्रैक्टर](papers/2026-12-16-sub-semitone-pitch-attractors-in-speech-conditioned-svs.md)** *(16 दिसंबर, 2026)* — `M01–M03` और `S01–S04` में 700-नोट अनुभवजन्य बेंचमार्क, 3-स्टाफ शीट-म्यूजिक अंतर और शून्य-फेज-वोकोडर पॉलीफेज कैसर-सिंक अट्रैक्टर कैलिब्रेशन (`55.6% → 85.9%` शीट पिच मिलान, `-48.4c → -2.1c` माध्य ट्यूनिंग त्रुटि) स्थापित करना।

---

## सुरक्षा और खतरे का मॉडल

`dogfood-vocals` (`@dogfood-lab/dogfood-vocals` और `dogfood-vocals`) और `ScoreScope` **100% स्थानीय रूप से और ऑफ़लाइन** निष्पादित होते हैं, जिसमें **डिफ़ॉल्ट रूप से कोई टेलीमेट्री नहीं** होती है (`0` विश्लेषिकी, `0` पृष्ठभूमि नेटवर्क आउटपुट):

- **स्पर्श किया गया डेटा:** पैकेज किए गए JSON कैटलॉग मेटाडेटा (`catalog/catalog.json`), उपयोगकर्ता-निर्दिष्ट इनपुट ऑडियो/स्कोर फ़ाइलें (`--vocal`, `--backing`, `--mix`, `--score`) पढ़ता है, और प्रस्तुत स्कोर, MusicXML/एसवीजी/पीएनजी शीट, डब्ल्यूएवी पूर्वावलोकन और JSON रिपोर्ट को विशेष रूप से स्पष्ट `--out-dir` या `--out-json` पथों में लिखता है। `ScoreScope` ऑडियो को डिकोड करता है और MusicXML को सख्ती से क्लाइंट-साइड ब्राउज़र मेमोरी के अंदर रखता है।
- **स्पर्श नहीं किया गया डेटा:** क्रेडेंशियल, टोकन, एसएसएच कुंजियाँ, ब्राउज़र कुकीज़ या पैकेज रूट और स्पष्ट सीएलआई झंडों के बाहर फ़ाइल सिस्टम पथ कभी नहीं पढ़ता है।
- **अनुमतियाँ और सबप्रोसेस सुरक्षा:** उपयोगकर्ता द्वारा पारित पथों के लिए केवल स्थानीय फ़ाइल पढ़ने/लिखने की अनुमति की आवश्यकता होती है। नोड-टू-पायथन सीएलआई प्रतिनिधिमंडल `child_process.spawnSync` का उपयोग करता है जिसमें `shell: false` तर्क सरणियाँ होती हैं ताकि शेल इंजेक्शन को रोका जा सके। भेद्यता रिपोर्टिंग और सिगस्टोर उत्पत्ति सत्यापन के लिए [SECURITY.md](SECURITY.md) देखें।

---

## परीक्षण और सत्यापन

```bash
# Node CLI & catalog parity tests
npm run verify

# ScoreScope 5-lens TypeScript engine tests & production Vite build
cd scorescope && npm run verify

# Python 41-test suite covering M01-M07, S01-S04, 3-staff MusicXML, and 4-gate glitch forensics
pytest -v
```

---

## लाइसेंस

एमआईटी — [लाइसेंस](LICENSE) देखें। इसमें शामिल सभी बेंचमार्क गीतों में विश्व स्तर पर सत्यापित सार्वजनिक डोमेन धुनों और एमआईटी-लाइसेंस प्राप्त `VocalScoreIR` में ताज़ा लिखे गए पूर्व-कॉपीराइट ग्रंथों का उपयोग किया गया है।

---

<p align="center">
  Built by <a href="https://mcp-tool-shop.github.io/">MCP Tool Shop</a>
</p>
