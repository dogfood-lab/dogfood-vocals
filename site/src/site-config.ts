import type { SiteConfig } from '@mcptoolshop/site-theme';

export const config: SiteConfig = {
  title: 'dogfood-vocals — Vocal Craft Drills, Sheet-Music Diffing, Glitch Forensics & ScoreScope',
  description:
    'Open-source vocal craft benchmark lab: Bel Canto mechanics drills (M01-M07), public-domain standards (S01-S04), 3-staff sheet-music diffing, sub-50 ms SVS glitch forensics, and 5-lens ScoreScope.',
  logoBadge: 'DV',
  brandName: 'dogfood-vocals',
  handbookUrl: 'handbook/',
  handbookLabel: 'Handbook',
  repoUrl: 'https://github.com/dogfood-lab/dogfood-vocals',
  packageUrl: 'https://www.npmjs.com/package/@dogfood-lab/dogfood-vocals',
  packageLabel: 'npm',
  npmUrl: 'https://www.npmjs.com/package/@dogfood-lab/dogfood-vocals',
  nav: [
    { href: 'listen/', label: 'Listening Room' },
    { href: 'scorescope/', label: 'ScoreScope App' },
    { href: '#benchmarks', label: 'Drills & Standards' },
    { href: '#forensics', label: 'Critic & Glitch-Scan' },
    { href: '#usage', label: 'CLI & SDK' },
  ],
  footerText:
    'MIT Licensed — researched &amp; built by <a href="https://mcp-tool-shop.github.io/" style="color:var(--color-muted);text-decoration:underline">MCP Tool Shop</a>',

  hero: {
    badge: '&lt; Sing true. Measure first. /&gt; · 100% Open Source · Zero Cloud Egress',
    headline: 'Measure singing models',
    headlineAccent: 'with eyes, ears, and physics.',
    description:
      'Audition 5 open-licensed vocal showcases directly in the Listening Room, isolate every singing lever across 7 Bel Canto drills (<code>M01–M07</code>) and 4 worldwide public-domain standards (<code>S01–S04</code>), catch sub-50 ms flow-matching glitches, and inspect dry stems inside the 5-lens <code>ScoreScope</code> browser instrument.',
    primaryCta: { href: '#listen', label: 'Enter Listening Room' },
    secondaryCta: { href: 'scorescope/', label: 'Launch ScoreScope' },
    previews: [
      { label: 'Inspect Benchmark Catalog', code: 'npx @dogfood-lab/dogfood-vocals list' },
      {
        label: 'Render $0 Guide & Sheet',
        code: 'dogfood-vocals preview S01_amazing_grace --singer celeste --arrangement-arc homecoming_ballad --out-dir out/s01',
      },
      {
        label: '5-ms White-Box Glitch Gate',
        code: 'vocal-critic glitch-scan --vocal dry.wav --score out/s01/S01_amazing_grace_celeste/score.json',
      },
    ],
  },

  sections: [
    {
      kind: 'data-table',
      id: 'benchmarks',
      title: 'Standardized Drills (M01–M07) & Public-Domain Standards (S01–S04)',
      subtitle:
        'Every score is authored fresh in MIT-licensed VocalScoreIR and transposed directly into verified singer sweet spots (Solomon baritone D3–F4 MIDI 50–65; Celeste warm alto F3–Ab4 MIDI 53–68).',
      columns: ['ID', 'Surface', 'Title', 'Meter / Key Anchor', 'Measured Lever / Stress Test'],
      rows: [
        [
          'M01_vowel_sustain',
          'Bel Canto Drill',
          'Pure Vowel Sustain & Vibrato Bloom',
          '4/4 · 72 BPM (G3 / Bb3)',
          'Italian 5-vowel purity (Ah/Eh/Ee/Oh/Oo), spectral flatness, onset scoop, delayed vibrato bloom',
        ],
        [
          'M02_five_note_scales',
          'Bel Canto Drill',
          '5-Note Major & Minor Stepwise Scales',
          '4/4 · Solfege (Do–Sol–Do)',
          '1–2 semitone stepwise intonation and Major 3rd vs. Minor 3rd tuning lock',
        ],
        [
          'M03_interval_leap_ladder',
          'Bel Canto Drill',
          'Interval Leap Ladder (2nd → Octave)',
          '4/4 · Vaccai Lessons 2–6',
          'Maps exact semitone leap cliffs (2..12 st) into lever_matrix.json',
        ],
        [
          'M04_duration_agility',
          'Bel Canto Drill',
          'Duration & Rhythmic Agility Staircase',
          '4/4 · Whole → Eighth',
          'Short-note swallowing floor (<0.38 s) vs. multi-second hold warble ceiling',
        ],
        [
          'M05_diction_clarity',
          'Bel Canto Drill',
          'Consonant-Vowel Diction & Lyric Clarity',
          '4/4 · Stepwise Lyric Etude',
          'G2P pronunciation, plosive VOT timing, and Whisper PER without hard interval leaps',
        ],
        [
          'M06_register_sweep',
          'Bel Canto Drill',
          'Register Sweet-Spot Sweep',
          '4/4 · Low → Passaggio → High',
          'Locates empirical MIDI pitch-lock sweet spot before chest-drop or belt lock',
        ],
        [
          'M07_vaccai_cantabile',
          'Bel Canto Drill',
          'Vaccai-Style Cantabile Vocalise',
          '4/4 · 8-Bar Etude',
          'Anacrusis pickup, passing tones, single melodic climax, and Perfect Cadence taper',
        ],
        [
          'S01_amazing_grace',
          'PD Standard',
          'Amazing Grace (Full 4 Verses)',
          '3/4 Major · 82 BPM (A / Db)',
          'Universal ear check, 4-verse hymn endurance, paired 8-bar breath pacing, Major pentatonic truth',
        ],
        [
          'S02_house_of_the_rising_sun',
          'PD Standard',
          'The House of the Rising Sun (Full 4 Verses)',
          '6/8 Minor · Folk Ballad',
          '6/8 compound-meter pocket and 4-verse minor narrative dynamics',
        ],
        [
          'S03_danny_boy',
          'PD Standard',
          'Danny Boy / Londonderry Air (Full 2 Verses)',
          '4/4 Major · Legato Ballad',
          'Long legato phrases across a wide 15-semitone arch and delayed climax',
        ],
        [
          'S04_swing_low_sweet_chariot',
          'PD Standard',
          'Swing Low, Sweet Chariot (Full Chorus & Verses)',
          '4/4 Spiritual · 76 BPM',
          '5-section gospel/soul call-and-response syncopation and refrain endurance',
        ],
      ],
    },
    {
      kind: 'features',
      id: 'forensics',
      title: 'Closed-Loop Vocal Forensics & ScoreScope Instrumentation',
      subtitle:
        'Built from empirical white-box diagnostics across 5 open-source vocal architectures and 12 clean-room human a cappella recordings.',
      features: [
        {
          title: 'Pre-GPU Score Preflight & Original Compiler',
          desc: 'Blocks register mismatches, off-grid rhythms, chord-melody semitone clashes, function-word melismas, apostrophe G2P traps, >2.35 s holds, and PAT-024 overheld routine endings inside originals compile with Motif diatonic scale-lock.',
        },
        {
          title: '3-Staff Sheet-Music Diffing',
          desc: 'Transcribes isolated vocal renders and engraves Intended Lead, Performed Transcription, and Harmonic Backing onto synchronized MusicXML 4.0 and Verovio SVG/PNG sheets.',
        },
        {
          title: '5-Gate 5-ms Glitch-Scan & PAT-027/030 Auditors',
          desc: 'Detects mid-vowel V-notch hiccups, LPC-12 clicks, pre-onset chirps, voicing flicker, and Gate 5 CPPS/octave glitches alongside frame-wise cry-scan (PAT-027) and pocket-scan (PAT-030) mix separation.',
        },
        {
          title: 'SQLite FTS5 Pattern DB & Vocal Shape Atlas',
          desc: 'Ships 46 bundled empirical patterns (PAT-001..PAT-046) and 8 public-domain reference studies (REF-001..REF-008) searchable via zero-NumPy SQLite FTS5 alongside elastic syllable rubato (--elastic-rubato), homecoming_ballad V4 pullback, and archival-bandlimited scat-scan groove profiling.',
        },
        {
          title: '5-Lens ScoreScope Web App',
          desc: 'Client-side React 19 + WebAudio scientific instrument with < 1e-6 px rubato time-to-staff bijection across Cent Ribbon, Syllable/Glitch Anatomy, Consonance Radar, Stem Overlay, and Phase Portraits.',
        },
        {
          title: 'Eight Falsifiable SVS Laws',
          desc: 'Codifies float32 midpoint RK2 + Tikhonov CFG-Zero*, norm-preserving spherical pitch injection, 1.20x decay-valley truncation, and zero-phase sosfiltfilt spectral tilt.',
        },
      ],
    },
    {
      kind: 'code-cards',
      id: 'usage',
      title: 'Quick Start — Node CLI/SDK & Python DSP Suite',
      cards: [
        {
          title: 'Catalog, Patterns DB & Original Song Compiler (Zero-NumPy)',
          code: `# List drills, standards & 8 White-Box SVS Laws\nnpx @dogfood-lab/dogfood-vocals list\nnpx @dogfood-lab/dogfood-vocals laws\n\n# Search 46 bundled patterns (PAT-001..PAT-046) via SQLite FTS5\ndogfood-vocals patterns stats --json\ndogfood-vocals patterns search "vocal pocket" --json\n\n# Compile original score (Motif diatonic scale-lock + PAT-024 hold restraint)\ndogfood-vocals originals compile song.spec.json --out-score score.json --elastic-rubato`,
        },
        {
          title: 'Render Previews, Cry/Pocket Audits & Scorecard (Python >= 3.11)',
          code: `pip install "dogfood-vocals[audio,sheet]"\n\n# Compile score, preflight, engrave MusicXML/SVG & render $0 piano guide\ndogfood-vocals preview S01_amazing_grace --singer celeste --arrangement-arc homecoming_ballad --out-dir out/s01\n\n# 5-ms glitch gate, cry/sob warmth (PAT-027) & mix pocket (PAT-030)\nvocal-critic glitch-scan --vocal dry.wav --score out/s01/S01_amazing_grace_celeste/score.json\nvocal-critic cry-scan dry.wav --json\nvocal-critic pocket-scan --vocal dry.wav --backing backing.wav --json\n\n# Unified Studio Readiness Scorecard (with optional PAT-030 backing check)\nvocal-critic scorecard dry.wav --score out/s01/S01_amazing_grace_celeste/score.json --backing backing.wav --markdown\ndogfood-vocals scorecard dry.wav --backing backing.wav --json`,
        },
      ],
    },
    {
      kind: 'api',
      id: 'api',
      title: 'Programmatic ESM Exports (@dogfood-lab/dogfood-vocals)',
      apis: [
        {
          signature: 'listDrills(): DrillItem[] & listStandards(): StandardItem[]',
          description:
            'Returns parity-verified catalog metadata for Bel Canto mechanics drills M01–M07 and worldwide public-domain song standards S01–S04.',
        },
        {
          signature: 'getSinger(idOrAlias: string): SingerAnchor',
          description:
            'Resolves verified MIDI sweet-spot bounds, tonic anchors, and bass voicings for baritone (solomon, D3–F4) and warm alto (celeste, F3–Ab4).',
        },
        {
          signature: 'listLaws(): WhiteBoxSvsLaw[] & listMonographs(): MonographSummary[]',
          description:
            'Exposes Laws I–VIII and full research monograph metadata for automated SVS pipeline assertions and documentation tooling.',
        },
      ],
    },
  ],
};
