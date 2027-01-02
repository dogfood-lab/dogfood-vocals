"""Pre-GPU Melodic Singability, Composition Craft & Harmony Preflight Gate for vocal-critic v3.

Runs in <1 ms BEFORE spending a single second of GPU synthesis time, enforcing both empirical
SemBridge limits AND classical/jazz composition laws (Cameron 2021, McCormick 2021-22, M01, Perricone):
  - Syllable overcrowding (> 8.4 sung notes/phrase -> jagged EKG spikes)
  - Monotone rhythm (dur_cv < 0.45 or max/min < 3.5x) & Over-stretched drawls (> 40% notes >= 0.90 s)
  - Off-grid non-musical decimal rhythm & phrase start drift (when BPM present)
  - Text-stress alignment (primary stressed syllables on strong metric beats or tied syncopations)
  - Cameron Ch. 6 consecutive leaps (>= 2 same-direction leaps spanning >= 7 st or >= 3 leaps)
  - Broken-triad arpeggio melody (< 45% stepwise motion or > 55% leaps)
  - SemBridge wide-leap cliff (>= 8 st leaps empirically split/miss)
  - Awkward melodic intervals (minor augmented 2nd b6<->7, upward tritone +6 st, > octave sweep)
  - McCormick p. 10 passing-note law (never leap off a short non-chord passing note)
  - Cadence & single-climax arc (identical repeated mini-arches, weak 4->1 / 6->1 finals,
    minor-key cadences missing raised dominant leading tone unless modal)
  - Smart unessential-note exception on CHORD_MELODY_CLASH (allows short stepwise passing/neighbour
    notes & step-resolving appoggiaturas/suspensions while still blocking sustained unresolved rubs)
  - Piano/pad voicing internal semitone clashes colliding with active vocal register
  - Sub-250ms scoop splits, register sweet-spot bounds, tight breath crunches, vocal deserts, 2-part harmony rubs
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
import re
from typing import Any

_ROOT_TO_PC: dict[str, int] = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "Fb": 4,
    "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
    "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}
_PC_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
_CHORD_RE = re.compile(r"^\s*([A-G](?:[#b])?)(.*)$")


def parse_chord_pitch_classes(chord: dict[str, Any] | str) -> tuple[str, set[int]]:
    """Resolve a chord event dict (explicit `pitches`/`midi_pitches` or jazz symbol) to pitch classes 0..11."""
    if isinstance(chord, dict):
        name = str(chord.get("name") or chord.get("chord") or chord.get("symbol") or "")
        raw_p = chord.get("pitches") or chord.get("midi_pitches")
        if raw_p:
            return name or "custom", {int(p) % 12 for p in raw_p}
    else:
        name = str(chord)

    base = name.split("/")[0].strip()
    m = _CHORD_RE.match(base)
    if not m:
        return name, set()
    root_pc = _ROOT_TO_PC.get(m.group(1))
    if root_pc is None:
        return name, set()
    q = m.group(2).strip()
    ql = q.lower()

    ql_no_add = re.sub(r"add\s*(?:2|9|11|13)", "", ql)
    has_dom_ext = any(t in ql_no_add for t in ("7", "9", "11", "13"))
    if "dim7" in ql or "o7" in ql:
        ivs = {0, 3, 6, 9}
    elif "dim" in ql or "m7b5" in ql or "ø" in ql:
        ivs = {0, 3, 6, 10} if ("7" in ql or "ø" in ql) else {0, 3, 6}
    elif "sus4" in ql or "sus" in ql:
        ivs = {0, 5, 7}
        if has_dom_ext:
            ivs.add(10)
    elif "maj" in ql:
        ivs = {0, 4, 7, 11}
    elif ql.startswith("m") and not ql.startswith("maj"):
        ivs = {0, 3, 7}
        if "6" in ql:
            ivs.add(9)
        if has_dom_ext:
            ivs.add(10)
    else:
        ivs = {0, 4, 7}
        if "6" in ql and "13" not in ql:
            ivs.add(9)
        if has_dom_ext:
            ivs.add(10)

    has_nat13 = ("13" in ql) and ("b13" not in ql)
    has_nat11 = ("11" in ql) and ("#11" not in ql)
    has_nat9 = ("9" in ql) and ("b9" not in ql) and ("#9" not in ql)
    if "b9" in ql:
        ivs.add(1)
    elif "#9" in ql:
        ivs.add(3)
    elif has_nat9 or has_nat11 or has_nat13:
        ivs.add(2)
    if "#11" in ql:
        ivs.add(6)
    elif has_nat11:
        ivs.add(5)
    if "b13" in ql or "#5" in ql:
        ivs.add(8)
    elif has_nat13:
        ivs.add(9)
    if "b5" in ql:
        ivs.discard(7)
        ivs.add(6)

    if "/" in name:
        bass_txt = name.split("/", 1)[1].strip()
        if bass_txt in _ROOT_TO_PC:
            ivs.add((_ROOT_TO_PC[bass_txt] - root_pc) % 12)

    return name, {(root_pc + iv) % 12 for iv in ivs}


# Verified SemBridge sweet-spot MIDI ranges (zero pitch-shifter lock zones)
SINGER_SWEET_SPOTS: dict[str, tuple[int, int]] = {
    "solomon": (50, 65),   # D3-F4 (warm baritone)
    "baritone": (50, 65),
    "bass": (48, 62),
    "tenor": (53, 68),
    "celeste": (53, 68),   # F3-Ab4 (warm jazz alto)
    "alto": (53, 68),
    "mezzo": (55, 70),
    "soprano": (57, 74),
}

# Closed-class unstressed English function words that must NEVER receive pitch-changing melismas
_WEAK_FUNCTION_WORDS: frozenset[str] = frozenset({
    "a", "an", "the", "was", "were", "is", "am", "are", "been",
    "that", "did", "hath", "doth", "had", "have", "has", "less",
    "to", "of", "in", "for", "on", "with", "as", "at", "by", "from",
    "but", "and", "or", "than", "will", "would", "should", "could",
})

# Stripped-apostrophe tokens that poison subword SVS tokenizers (e.g. "wed" -> /wEd/ marriage vs "we'd" /wi:d/)
_STRIPPED_CONTRACTIONS: dict[str, str] = {
    "wed": "we'd",
    "weve": "we've",
    "ill": "i'll",
    "im": "i'm",
    "ive": "i've",
    "its": "it's",
    "theyre": "they're",
    "theyd": "they'd",
    "youre": "you're",
    "youd": "you'd",
    "youll": "you'll",
    "cant": "can't",
    "wont": "won't",
    "dont": "don't",
    "didnt": "didn't",
}


def _estimate_english_syllables(word: str) -> int:
    """Fast deterministic English syllable estimator for SVS multi-note token span guards."""
    w = re.sub(r"[^a-z]", "", (word or "").lower())
    if not w:
        return 1
    if len(w) <= 3:
        return 1
    groups = re.findall(r"[aeiouy]+", w)
    cnt = len(groups)
    # Add hiatus syllables (go-ing, ru-in, char-i-ot, glor-i-ous, cre-ate)
    cnt += len(re.findall(r"(?:[aeou]ing|i[oaue]|u[iaeo]|e[ao])", w))
    if w.endswith("e") and not w.endswith(("le", "ee", "ie", "ye")) and cnt > 1:
        cnt -= 1
    if w.endswith("ed") and not w.endswith(("ted", "ded")) and cnt > 1:
        cnt -= 1
    if w.endswith("es") and not w.endswith(("ses", "zes", "ches", "shes", "xes", "ges", "leys", "neys")) and cnt > 1:
        cnt -= 1
    return max(1, cnt)


@dataclass
class PreflightIssue:
    code: str
    severity: str  # "FAIL" | "WARN"
    message: str
    prescription: str
    phrase_id: str | None = None


@dataclass
class PreflightReport:
    schema_version: str = "vocal-critic-preflight/v3"
    title: str = ""
    key_mode: str = "minor_blues"  # "major" | "minor_blues"
    verdict: str = "PASS"          # "PASS" | "WARN" | "FAIL"
    score_0_100: float = 100.0
    metrics: dict[str, Any] = field(default_factory=dict)
    issues: list[PreflightIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def detect_key_mode_from_text(key_text: str) -> str:
    """Detect whether a score's harmonic center is bright Major (strict ±25c tuning) or Minor/Blues."""
    low = (key_text or "").lower()
    first_chunk = low.split("->")[0].split("/")[0].strip()
    if any(tok in first_chunk for tok in ("minor", "dorian", "blues", "m9", "m7", "min", "aeolian")):
        return "minor_blues"
    if any(tok in first_chunk for tok in ("major", "maj9", "maj7", "ionian", "lydian")):
        return "major"
    if any(tok in low for tok in ("major", "maj9", "maj7")) and not any(tok in low for tok in ("m9", "minor", "blues")):
        return "major"
    return "minor_blues"


def _detect_tonic_pc(key_text: str) -> int | None:
    first = (key_text or "").split("->")[0].split("/")[0].split("(")[0].strip()
    tok = first.split()[0] if first else ""
    m = _CHORD_RE.match(tok)
    if not m:
        return None
    return _ROOT_TO_PC.get(m.group(1))


def _dist_to_beat_grid(beat_val: float, swing_ratio: float = 1.50) -> float:
    """Shortest distance in beats to a standard musical subdivision (1/2, 1/3, 1/4, or swung eighth)."""
    frac = beat_val % 1.0
    swung = swing_ratio / (swing_ratio + 1.0)
    grid_pts = (0.0, 0.25, 1.0 / 3.0, 0.5, swung, 2.0 / 3.0, 0.75, 1.0)
    return min(abs(frac - g) for g in grid_pts)


def audit_score_preflight(score: dict[str, Any]) -> PreflightReport:
    """Inspect a drafted vocal score JSON before GPU synthesis and emit concrete prescriptions."""
    phrases = score.get("phrases", [])
    title = str(score.get("title", "Untitled Vocal Score"))
    key_text = str(score.get("key", ""))
    key_mode = detect_key_mode_from_text(key_text)
    tonic_pc = _detect_tonic_pc(key_text)
    is_modal = bool(score.get("is_modal", False)) or ("dorian" in key_text.lower()) or ("modal" in key_text.lower())
    is_drill = bool(score.get("is_drill", False))
    bpm = float(score.get("bpm", 0.0) or 0.0)
    ts = str(score.get("time_signature", "4/4"))
    beats_per_bar = int(ts.split("/")[0]) if "/" in ts else 4
    beat_type = int(ts.split("/")[1]) if "/" in ts else 4
    beat_sec = ((60.0 / bpm) * (4.0 / max(1, beat_type))) if bpm > 20.0 else 0.0
    t0_sec = float(score.get("t0_sec", 0.50))
    swing_ratio = float(score.get("swing_ratio", 1.50))
    issues: list[PreflightIssue] = []

    if not phrases:
        issues.append(PreflightIssue(
            code="EMPTY_SCORE", severity="FAIL",
            message="Score contains zero vocal phrases.",
            prescription="Provide at least one phrase with timed notes (`pitch`, `duration`, `text`).",
        ))
        return PreflightReport(title=title, key_mode=key_mode, verdict="FAIL", score_0_100=0.0, issues=issues)

    all_durs: list[float] = []
    syl_counts: list[int] = []
    pitches_by_singer: dict[str, list[int]] = {}
    active_intervals: list[tuple[float, float]] = []
    harmony_by_lead: dict[str, dict[str, Any]] = {}
    lead_by_pid: dict[str, dict[str, Any]] = {}

    tiny_melismas: list[str] = []
    function_word_melismas: list[str] = []
    apostrophe_poisons: list[str] = []
    overlong_word_spans: list[str] = []
    overcrowded_pids: list[str] = []
    range_violations: list[str] = []

    # v3 textbook melodic-craft accumulators
    all_ivs: list[int] = []
    long_holds = 0
    total_sung = 0
    bad_leap_run_pids: list[str] = []
    wide_leap_events: list[str] = []
    awkward_iv_events: list[str] = []
    passing_leap_events: list[str] = []
    arch_phrase_count = 0
    lead_phrase_count = 0
    phrase_peaks: list[int] = []
    on_grid_notes = 0
    grid_checked_notes = 0
    off_grid_phrase_starts = 0
    primary_stress_total = 0
    primary_stress_bad: list[str] = []
    last_lead_pitches: list[int] = []
    solo_phrase_endings: list[tuple[str, bool, float]] = []

    # Parse chord events up front so passing-note & voicing checks can reference them
    chord_events: list[tuple[float, float, str, set[int], list[int]]] = []
    for ch in score.get("chords") or []:
        if not isinstance(ch, dict):
            continue
        c_st = float(ch.get("start_sec", 0.0))
        c_en = float(ch.get("end_sec", c_st + float(ch.get("duration_sec", 0.0))))
        cname, cpcs = parse_chord_pitch_classes(ch)
        voicings = list(ch.get("voicing_midis") or [])
        if not voicings:
            raw_p = [int(x) for x in (ch.get("pitches") or ch.get("midi_pitches") or [])]
            if len(raw_p) >= 2:
                # Upper voices excluding bass root
                s_p = sorted(raw_p)
                voicings = s_p[1:]
        if cpcs and c_en > c_st:
            chord_events.append((c_st, c_en, cname, cpcs, voicings))

    def _active_chord_at(ts_sec: float) -> tuple[str, set[int], list[int]] | None:
        for c_st, c_en, cname, cpcs, voicings in chord_events:
            if c_st <= ts_sec < c_en:
                return cname, cpcs, voicings
        return None

    chord_clashes: list[str] = []
    severe_chord_clashes: list[str] = []
    voicing_clashes: list[str] = []
    seen_voicing_keys: set[str] = set()

    for ph in phrases:
        pid = str(ph.get("pid", f"p{len(syl_counts)+1}"))
        singer = str(ph.get("singer", score.get("voice", "lead"))).lower()
        role = str(ph.get("role", "solo"))
        notes = ph.get("sembridge_notes") or ph.get("notes") or ph.get("syllables") or []
        syl_meta = [
            s for s in (ph.get("syllables") or [])
            if isinstance(s, dict)
            and int(s.get("pitch", 1) or 0) > 0
            and str(s.get("word") or s.get("text") or s.get("syl_text") or "") != "<SP>"
        ]

        # Build timed sung note list AND breath-delimited clause sub-lists for this phrase
        cur_t = float(ph.get("start_sec", 0.0))
        timed_sung: list[dict[str, Any]] = []
        clauses_sung: list[list[dict[str, Any]]] = [[]]
        s_idx = 0
        is_rubato = bool(score.get("rubato_warped", False))
        for n in notes:
            d = float(n.get("duration", n.get("duration_sec", 0.0)))
            p = int(n.get("pitch", 0))
            tok_raw = str(n.get("text") or n.get("word") or n.get("syl_text") or "").strip()
            if p <= 0 or d <= 0.0 or tok_raw == "<SP>":
                cur_t += max(0.0, d)
                if d >= 0.20 and clauses_sung[-1]:
                    clauses_sung.append([])
                continue
            sm = syl_meta[s_idx] if s_idx < len(syl_meta) else {}
            s_idx += 1
            st = float(n["start_sec"]) if "start_sec" in n else (float(sm["start_sec"]) if "start_sec" in sm else cur_t)
            cur_t = st + d
            item = {
                "pitch": p,
                "dur": d,
                "start_sec": st,
                "note_type": int(n.get("note_type", 2)),
                "text": str(n.get("text") or n.get("word") or sm.get("word") or "").strip(),
                "syl_text": str(
                    sm.get("syl_text")
                    if sm.get("syl_text") is not None
                    else (n.get("syl_text") or n.get("text") or n.get("word") or "")
                ).strip(),
                "stress": str(n.get("stress") or sm.get("stress") or ""),
                "note_role": str(n.get("role") or sm.get("role") or ""),
                "beat": n.get("beat", sm.get("beat")),
                "duration_beats": n.get("duration_beats", sm.get("duration_beats")),
            }
            timed_sung.append(item)
            clauses_sung[-1].append(item)
        clauses_sung = [c for c in clauses_sung if c]

        if role != "harmony_support":
            lead_phrase_count += max(1, len(clauses_sung))
            for ci_sub, cl in enumerate(clauses_sung or [[]]):
                syl_counts.append(len(cl))
                if len(cl) > 9:
                    tag = pid if len(clauses_sung) == 1 else f"{pid}_c{ci_sub+1}"
                    overcrowded_pids.append(f"{tag}({len(cl)})")
            if "start_sec" in ph and "end_sec" in ph:
                active_intervals.append((float(ph["start_sec"]), float(ph["end_sec"])))
            lead_by_pid[pid] = ph
            if timed_sung:
                last_lead_pitches = [x["pitch"] for x in timed_sung]
                solo_phrase_endings.append((pid, bool(ph.get("cadence", False)), float(timed_sung[-1]["dur"])))
        else:
            harm_of = ph.get("harmony_of")
            if harm_of:
                harmony_by_lead[str(harm_of)] = ph

        prev_text = None
        # Group contiguous note_type=2 + note_type=3... spans to audit function-word melismas & overlong word tokens
        word_spans: list[list[dict[str, Any]]] = []
        for idx, tn in enumerate(timed_sung):
            p = tn["pitch"]
            d = tn["dur"]
            nt = tn["note_type"]
            txt = tn["text"].lower()
            syl_txt = tn["syl_text"]
            all_durs.append(d)
            total_sung += 1
            if beats_per_bar == 3 and beat_sec > 0.0:
                hold_thresh_sec = max(1.10, 2.15 * beat_sec)
            else:
                hold_thresh_sec = max(0.90, 1.08 * beat_sec) if beat_sec > 0.0 else 0.90
            if d >= hold_thresh_sec:
                long_holds += 1
            pitches_by_singer.setdefault(singer, []).append(p)
            if nt == 3 and prev_text == txt and d < 0.250:
                tiny_melismas.append(f"{pid}:{txt}({d:.3f}s)")
            if nt == 3 and word_spans:
                word_spans[-1].append(tn)
            else:
                word_spans.append([tn])
            if not is_drill:
                if txt in _STRIPPED_CONTRACTIONS and ("'" in syl_txt or txt in ("wed", "weve", "ill", "im", "theyre", "theyd", "cant", "wont", "dont")):
                    apostrophe_poisons.append(f"{pid}:'{txt}'->{_STRIPPED_CONTRACTIONS[txt]}")
                elif "'" in syl_txt and not syl_txt.lstrip().startswith("'") and "'" not in txt and txt.endswith("s") and len(txt) >= 3:
                    apostrophe_poisons.append(f"{pid}:'{txt}'(syl='{syl_txt}')")
            prev_text = txt

            # Beat-grid & lexical-stress check (lead voice when BPM present)
            if role != "harmony_support" and beat_sec > 0.0:
                grid_checked_notes += 1
                if is_rubato and tn["beat"] is not None:
                    g_beat = float(tn["beat"]) - 1.0
                else:
                    g_beat = (tn["start_sec"] - t0_sec) / beat_sec
                if _dist_to_beat_grid(g_beat, swing_ratio=swing_ratio) <= 0.09:
                    on_grid_notes += 1
                if idx == 0:
                    frac0 = g_beat % 1.0
                    # Broken non-pickup start (between 0.14 and 0.44 beats past Beat 1 without being an anacrusis)
                    if 0.14 < frac0 < 0.44:
                        off_grid_phrase_starts += 1
                if tn["stress"] == "primary":
                    primary_stress_total += 1
                    b_in_bar = float(tn["beat"]) if tn.get("beat") is not None else ((g_beat % beats_per_bar) + 1.0)
                    if b_in_bar >= beats_per_bar + 0.98:
                        b_in_bar -= beats_per_bar
                    strong_beats = (1.0, 3.0) if beats_per_bar == 4 else ((1.0, 4.0) if beats_per_bar == 6 else (1.0,))
                    def _cdist(a: float, b: float) -> float:
                        dd = abs(a - b) % float(beats_per_bar)
                        return min(dd, float(beats_per_bar) - dd)
                    # Allow strong beats (±0.18) OR tied jazz anticipation (0.5 beat before a strong beat held >= 0.75 beat)
                    dur_b = float(tn["duration_beats"]) if tn.get("duration_beats") is not None else (d / beat_sec)
                    on_strong = any(_cdist(b_in_bar, sb) <= 0.18 for sb in strong_beats)
                    on_anticipation = dur_b >= 0.75 and any(
                        _cdist(((b_in_bar - 1.0 + 0.5) % beats_per_bar) + 1.0, sb) <= 0.20 for sb in strong_beats
                    )
                    if not (on_strong or on_anticipation):
                        primary_stress_bad.append(f"{pid}:'{tn['text']}'@b{b_in_bar:.2f}")

            # Chord-melody clash (with smart unessential-note exception!) & piano voicing clash
            if chord_events:
                mpc = p % 12
                prev_p = timed_sung[idx - 1]["pitch"] if idx > 0 else None
                next_p = timed_sung[idx + 1]["pitch"] if idx + 1 < len(timed_sung) else None
                is_step_passing = (
                    d <= 0.48
                    and prev_p is not None and next_p is not None
                    and 1 <= abs(p - prev_p) <= 2 and 1 <= abs(next_p - p) <= 2
                )
                is_resolving_ornament = (
                    tn["note_role"] in ("passing", "auxiliary", "appoggiatura", "suspension", "blue_note")
                    and next_p is not None and 1 <= abs(next_p - p) <= 2
                )
                seen_ch: set[str] = set()
                for frac in (0.15, 0.50, 0.85):
                    ts_pt = tn["start_sec"] + frac * d
                    ch_hit = _active_chord_at(ts_pt)
                    if ch_hit is None:
                        continue
                    cname, cpcs, voicings = ch_hit
                    if cname in seen_ch:
                        continue
                    seen_ch.add(cname)
                    # Check internal piano voicing semitone rub overlapping vocal pitch!
                    if len(voicings) >= 2:
                        sv = sorted(voicings)
                        for vi in range(len(sv) - 1):
                            if sv[vi + 1] - sv[vi] == 1 and (abs(p - sv[vi]) <= 1 or abs(p - sv[vi + 1]) <= 1):
                                vk = f"{pid}:{cname}[{sv[vi]},{sv[vi + 1]}]vs{p}"
                                if vk not in seen_voicing_keys:
                                    seen_voicing_keys.add(vk)
                                    voicing_clashes.append(vk)
                    if mpc not in cpcs and not (is_step_passing or is_resolving_ornament):
                        rubs = [cp for cp in cpcs if min((mpc - cp) % 12, (cp - mpc) % 12) == 1]
                        if rubs:
                            rub_str = "/".join(_PC_NAMES[r] for r in sorted(rubs))
                            desc = f"{pid}:'{tn['text'] or '?'}'({_PC_NAMES[mpc]},{d:.2f}s)vs{cname}[{rub_str}]"
                            chord_clashes.append(desc)
                            if d >= 0.45:
                                severe_chord_clashes.append(desc)

        if not is_drill:
            for sp in word_spans:
                w0 = sp[0]["text"].lower()
                if len(sp) >= 2:
                    sp_pitches = [x["pitch"] for x in sp]
                    sp_dur = sum(float(x["dur"]) for x in sp)
                    has_empty_syl = any(x["syl_text"] == "" for x in sp[1:])
                    est_syls = _estimate_english_syllables(w0)
                    if w0 in _WEAK_FUNCTION_WORDS and (len(set(sp_pitches)) >= 2 or has_empty_syl):
                        function_word_melismas.append(f"{pid}:'{w0}'({len(sp)}n/{sp_dur:.2f}s)")
                    elif est_syls >= 2 and (sp_dur > 3.10 or len(sp) > est_syls or has_empty_syl):
                        overlong_word_spans.append(f"{pid}:'{w0}'({len(sp)}n/{est_syls}syl/{sp_dur:.2f}s)")

        # Clause-level melodic contour, leap laws, passing notes & arch check (lead voice)
        if role != "harmony_support" and clauses_sung:
            for ci_sub, cl_notes in enumerate(clauses_sung):
                cl_tag = pid if len(clauses_sung) == 1 else f"{pid}_c{ci_sub+1}"
                ps = [x["pitch"] for x in cl_notes]
                phrase_peaks.append(max(ps))
                ivs = [ps[i + 1] - ps[i] for i in range(len(ps) - 1)]
                all_ivs.extend(abs(iv) for iv in ivs)

                # Cameron Ch. 6: consecutive leaps in one direction & > octave single-direction sweep
                # Exempt classical tonic/chord-triad anacrusis openings (e.g. 5_ -> 1 -> 3 pickup in New Britain / Londonderry Air)
                has_triad_anacrusis = False
                if (
                    (float(ph.get("anacrusis_beats", 0.0) or 0.0) > 0.0 or ci_sub > 0)
                    and len(ps) >= 3
                    and (ps[1] - ps[0]) >= 3
                    and (ps[2] - ps[1]) >= 3
                    and (ps[2] - ps[0]) <= 9
                    and (len(ps) < 4 or (ps[3] - ps[2]) <= 2)
                ):
                    tri_pcs = {ps[0] % 12, ps[1] % 12, ps[2] % 12}
                    ch1 = _active_chord_at(cl_notes[1]["start_sec"] + 0.5 * cl_notes[1]["dur"]) if chord_events else None
                    if ch1 is not None and tri_pcs <= ch1[1]:
                        has_triad_anacrusis = True
                    elif tonic_pc is not None and tri_pcs <= {tonic_pc, (tonic_pc + 4) % 12, (tonic_pc + 3) % 12, (tonic_pc + 7) % 12}:
                        has_triad_anacrusis = True

                start_iv_idx = 2 if has_triad_anacrusis else 0
                run_span = run_leaps = cur_dir = max_span = max_leaps = max_sweep = 0
                for idx_iv, iv in enumerate(ivs):
                    if abs(iv) >= 8 and abs(iv) != 12:
                        wide_leap_events.append(f"{cl_tag}@{idx_iv}({iv:+d}st)")
                    if iv == 6:  # Upward tritone leap
                        awkward_iv_events.append(f"{cl_tag}@{idx_iv}(+6st tritone)")
                    if key_mode == "minor_blues" and tonic_pc is not None and abs(iv) == 3:
                        a_deg = (ps[idx_iv] - tonic_pc) % 12
                        b_deg = (ps[idx_iv + 1] - tonic_pc) % 12
                        if {a_deg, b_deg} == {8, 11}:  # Augmented 2nd b6 <-> raised 7
                            awkward_iv_events.append(f"{cl_tag}@{idx_iv}(aug2 b6<->7)")
                    if idx_iv < start_iv_idx:
                        continue
                    d_sign = 1 if iv > 0 else (-1 if iv < 0 else 0)
                    if d_sign != 0 and d_sign == cur_dir:
                        run_span += abs(iv)
                        if abs(iv) >= 3:
                            run_leaps += 1
                    else:
                        cur_dir = d_sign
                        run_span = abs(iv)
                        run_leaps = 1 if abs(iv) >= 3 else 0
                    max_span = max(max_span, run_span)
                    max_leaps = max(max_leaps, run_leaps)
                    max_sweep = max(max_sweep, run_span)
                if (max_leaps >= 2 and max_span >= 7) or max_leaps >= 3:
                    bad_leap_run_pids.append(f"{cl_tag}({max_leaps}L/{max_span}st)")
                if max_sweep > 12:
                    awkward_iv_events.append(f"{cl_tag}(1dir_sweep={max_sweep}st>12)")

                # McCormick p. 10: never leap off a short non-chord passing note
                for idx in range(1, len(cl_notes) - 1):
                    tn = cl_notes[idx]
                    dur_b = (tn["dur"] / beat_sec) if beat_sec > 0.0 else (tn["dur"] / 0.73)
                    in_step = 1 <= abs(ps[idx] - ps[idx - 1]) <= 2
                    out_leap = abs(ps[idx + 1] - ps[idx]) >= 3
                    if dur_b <= 0.58 and in_step and out_leap:
                        is_passing = (tn["note_role"] == "passing")
                        if not is_passing and chord_events:
                            ch_hit = _active_chord_at(tn["start_sec"] + 0.5 * tn["dur"])
                            if ch_hit is not None and (ps[idx] % 12) not in ch_hit[1]:
                                is_passing = True
                        if is_passing:
                            passing_leap_events.append(f"{cl_tag}:'{tn['text']}'")

                # Check simple up-then-down mini-arch
                if len(ps) >= 5:
                    pk_i = max(range(len(ps)), key=ps.__getitem__)
                    if 1 <= pk_i <= len(ps) - 2 and ps[0] < ps[pk_i] and ps[-1] < ps[pk_i]:
                        arch_phrase_count += 1

        lo_hi = SINGER_SWEET_SPOTS.get(singer)
        if lo_hi and timed_sung:
            lo, hi = lo_hi
            ph_ps = [x["pitch"] for x in timed_sung]
            if min(ph_ps) < lo or max(ph_ps) > hi:
                range_violations.append(f"{pid}({singer}:{min(ph_ps)}..{max(ph_ps)} vs {lo}..{hi})")

    mean_syl = (sum(syl_counts) / len(syl_counts)) if syl_counts else 0.0
    max_syl = max(syl_counts) if syl_counts else 0
    if all_durs:
        mean_dur = sum(all_durs) / len(all_durs)
        var_dur = sum((d - mean_dur) ** 2 for d in all_durs) / len(all_durs)
        dur_cv = math.sqrt(var_dur) / max(1e-6, mean_dur)
    else:
        dur_cv = 0.0
    dur_ratio = float(max(all_durs) / max(1e-6, min(all_durs))) if all_durs else 1.0
    stepwise_pct = (100.0 * sum(1 for iv in all_ivs if iv <= 2) / max(1, len(all_ivs))) if all_ivs else 100.0
    leap_pct = (100.0 * sum(1 for iv in all_ivs if iv >= 3) / max(1, len(all_ivs))) if all_ivs else 0.0
    long_hold_pct = (100.0 * long_holds / max(1, total_sung)) if total_sung else 0.0
    on_grid_pct = (100.0 * on_grid_notes / max(1, grid_checked_notes)) if grid_checked_notes else 100.0
    bad_leap_run_pct = (100.0 * len(bad_leap_run_pids) / max(1, lead_phrase_count)) if lead_phrase_count else 0.0

    # Duty cycle & breath gaps
    active_intervals.sort()
    merged: list[list[float]] = []
    for a, b in active_intervals:
        if not merged or a > merged[-1][1]:
            merged.append([a, b])
        else:
            merged[-1][1] = max(merged[-1][1], b)
    total_sec = float(score.get("total_sec", 0.0))
    if total_sec <= 0.0 and merged:
        total_sec = merged[-1][1] + 2.0
    pickup_dur = float((score.get("spoken_pickup") or {}).get("duration_sec", 0.0))
    vocal_sec = sum(b - a for a, b in merged) + pickup_dur
    duty_pct = 100.0 * vocal_sec / max(1.0, total_sec)
    gaps = [merged[i + 1][0] - merged[i][1] for i in range(len(merged) - 1)]
    min_gap = min(gaps) if gaps else 1.0
    max_gap = max(gaps) if gaps else 0.0

    # 2-part harmony interval clashes
    harmony_clashes: list[str] = []
    for lead_pid, harm_ph in harmony_by_lead.items():
        lead_ph = lead_by_pid.get(lead_pid)
        if not lead_ph:
            continue
        ln = [int(n["pitch"]) for n in (lead_ph.get("sembridge_notes") or []) if int(n.get("pitch", 0)) > 0]
        hn = [int(n["pitch"]) for n in (harm_ph.get("sembridge_notes") or []) if int(n.get("pitch", 0)) > 0]
        for idx in range(min(len(ln), len(hn))):
            iv = abs(ln[idx] - hn[idx]) % 12
            if iv in (1, 6, 11):
                harmony_clashes.append(f"{lead_pid}@{idx}(iv={iv}st)")

    # Cadence & Climax checks (Cameron Pt. II Ch. 4-5, Ch. 12-13; McCormick pp. 5-6)
    climax_flat_arches = (
        lead_phrase_count >= 4
        and (arch_phrase_count / max(1, lead_phrase_count)) >= 0.85
        and phrase_peaks
        and phrase_peaks.count(max(phrase_peaks)) >= max(3, int(0.50 * lead_phrase_count))
    )
    weak_final_approach = False
    if tonic_pc is not None and len(last_lead_pitches) >= 2:
        fin_deg = (last_lead_pitches[-1] - tonic_pc) % 12
        pen_deg = (last_lead_pitches[-2] - tonic_pc) % 12
        if fin_deg == 0 and pen_deg in (5, 8, 9):  # fa->do (5->0) or la->do (8/9->0)
            weak_final_approach = True

    missing_minor_leading_tone = False
    if key_mode == "minor_blues" and not is_modal and tonic_pc is not None and len(chord_events) >= 4:
        leading_pc = (tonic_pc + 11) % 12
        has_leading = any(leading_pc in cpcs for _, _, _, cpcs, _ in chord_events)
        # Flag if final cadence ends on minor v -> i with zero leading tone anywhere in progression
        dom_pc = (tonic_pc + 7) % 12
        has_minor_v = any((dom_pc in cpcs and ((dom_pc + 3) % 12) in cpcs) for _, _, _, cpcs, _ in chord_events)
        if has_minor_v and not has_leading:
            missing_minor_leading_tone = True

    # --- Issue scoring ---
    penalty = 0.0
    if not is_drill and mean_syl > 8.4:
        penalty += 24.0
        issues.append(PreflightIssue(
            code="CRAMPED_SYLLABLE_DENSITY", severity="FAIL",
            message=f"Mean {mean_syl:.1f} sung notes/phrase (max {max_syl}); cramped lines >8.2 cause jagged EKG spikes and choppy karaoke.",
            prescription="Trim lyrics to 6-8 open-vowel syllables per 2-bar phrase so emotional anchors get 0.90-1.65 s to bloom vibrato.",
        ))
    elif not is_drill and (mean_syl > 7.8 or overcrowded_pids):
        penalty += 10.0
        issues.append(PreflightIssue(
            code="DENSE_PHRASES", severity="WARN",
            message=f"Dense phrases detected ({', '.join(overcrowded_pids[:5]) or f'mean {mean_syl:.1f}'}); approaching karaoke crowding.",
            prescription="Give crowded phrases more breathing space or split them across 4 bars.",
        ))

    min_cv = 0.35 if beats_per_bar == 3 else 0.45
    min_ratio = 2.5 if beats_per_bar == 3 else 3.5
    if not is_drill and (dur_cv < min_cv or dur_ratio < min_ratio):
        penalty += 18.0
        issues.append(PreflightIssue(
            code="MONOTONE_RHYTHM", severity="FAIL",
            message=f"Rhythmic contrast too flat (dur_cv={dur_cv:.2f}, max/min={dur_ratio:.1f}x; need dur_cv >= {min_cv:.2f} and max/min >= {min_ratio:.1f}x).",
            prescription="Use bimodal phrasing: quick pickups leading into sustained downbeat emotional anchors.",
        ))

    if not is_drill and total_sung >= 16 and lead_phrase_count >= 3 and long_hold_pct > 40.0:
        penalty += 18.0
        issues.append(PreflightIssue(
            code="OVER_STRETCHED_DRAWL", severity="FAIL",
            message=f"{long_hold_pct:.1f}% of notes ({long_holds}/{total_sung}) are slow-motion >=0.90 s holds (>40% limit).",
            prescription="Keep sustained anchors to ~20-34% of syllables with crisp conversational eighth/quarter motion between them.",
        ))

    if grid_checked_notes >= 8 and (on_grid_pct < 70.0 or (lead_phrase_count >= 4 and off_grid_phrase_starts / lead_phrase_count >= 0.50)):
        penalty += 20.0
        issues.append(PreflightIssue(
            code="OFF_GRID_RHYTHM", severity="FAIL",
            message=(
                f"Melody drifts off musical beat grid (on_grid={on_grid_pct:.1f}%, "
                f"{off_grid_phrase_starts}/{lead_phrase_count} phrases start off-beat at arbitrary decimal fractions)."
            ),
            prescription="Author scores strictly in beats/bars (VocalScoreIR) with consistent anacrusis pickups and real rhythmic subdivisions.",
        ))
    elif grid_checked_notes >= 8 and on_grid_pct < 85.0:
        penalty += 5.0
        issues.append(PreflightIssue(
            code="LOOSE_BEAT_GRID", severity="WARN",
            message=f"Only {on_grid_pct:.1f}% of notes align cleanly to standard 1/2, 1/3, or 1/4 beat subdivisions.",
            prescription="Quantize durations to musical beat fractions with KTH swing rather than hand-typed millisecond values.",
        ))

    if primary_stress_total >= 4 and (len(primary_stress_bad) / primary_stress_total) > 0.25:
        penalty += 16.0
        issues.append(PreflightIssue(
            code="TEXT_STRESS_MISMATCH", severity="FAIL",
            message=f"{len(primary_stress_bad)}/{primary_stress_total} primary stressed syllables fall off strong beats: {', '.join(primary_stress_bad[:5])}.",
            prescription="Place barlines before emphasised words (McCormick p. 27) and move unstressed leading words into anacrusis pickups.",
        ))

    all_mel_pcs = {p % 12 for plist in pitches_by_singer.values() for p in plist}
    is_anhemitonic_pentatonic = (
        3 <= len(all_mel_pcs) <= 5
        and all(((pc + 1) % 12) not in all_mel_pcs for pc in all_mel_pcs)
    )
    conjunct_thresh_ivs = 4 if is_anhemitonic_pentatonic else 2
    conjunct_pct = (100.0 * sum(1 for iv in all_ivs if iv <= conjunct_thresh_ivs) / len(all_ivs)) if all_ivs else 100.0
    min_step_floor = 38.0 if (is_anhemitonic_pentatonic and conjunct_pct >= 75.0) else 45.0
    max_leap_ceil = 62.0 if (is_anhemitonic_pentatonic and conjunct_pct >= 75.0) else 55.0

    if not is_drill and total_sung >= 16 and lead_phrase_count >= 3 and len(all_ivs) >= 12 and (stepwise_pct < min_step_floor or leap_pct > max_leap_ceil):
        penalty += 24.0
        issues.append(PreflightIssue(
            code="ARPEGGIO_MELODY", severity="FAIL",
            message=f"Melody is broken-chord arpeggios (stepwise={stepwise_pct:.1f}% < 45%, leaps={leap_pct:.1f}% > 55%).",
            prescription="Build a >=58% stepwise conversational spine using passing & auxiliary notes (Cameron Ch. 10), saving leaps for expressive peaks.",
        ))

    if not is_drill and len(bad_leap_run_pids) >= 2 and bad_leap_run_pct > 25.0:
        penalty += 22.0
        issues.append(PreflightIssue(
            code="CONSECUTIVE_LEAPS_SPAN", severity="FAIL",
            message=(
                f"{len(bad_leap_run_pids)}/{lead_phrase_count} phrases violate Cameron Ch. 6 "
                f"(>=2 same-direction leaps spanning >=7 st): {', '.join(bad_leap_run_pids[:5])}."
            ),
            prescription="Limit same-direction leaps to <=1-2 totaling <=6 st, then reverse direction by step (Schellenberg gap-fill).",
        ))

    if not is_drill and len(wide_leap_events) >= 3:
        penalty += 16.0
        issues.append(PreflightIssue(
            code="WIDE_LEAP_SEMBRIDGE_RISK", severity="FAIL",
            message=f"Found {len(wide_leap_events)} wide leaps >=8 st ({', '.join(wide_leap_events[:4])}), which empirically cause 300ms+ scoops & pitch misses.",
            prescription="Keep vocal leaps within 3-7 st (major 3rd to perfect 5th); step into high chorus peaks via anacrusis or stepwise build.",
        ))
    elif not is_drill and wide_leap_events:
        penalty += 4.0
        issues.append(PreflightIssue(
            code="WIDE_LEAP_SEMBRIDGE_RISK", severity="WARN",
            message=f"Found {len(wide_leap_events)} wide leap(s) >=8 st ({', '.join(wide_leap_events[:3])}); verify clean pitch lock on dry stem.",
            prescription="Prefer <=7 st leaps unless backed by a clear breath rest before the high target.",
        ))

    if not is_drill and awkward_iv_events:
        penalty += 18.0
        issues.append(PreflightIssue(
            code="AWKWARD_MELODIC_INTERVAL", severity="FAIL",
            message=f"Unsingable melodic intervals detected (Cameron Ch. 6/13): {', '.join(awkward_iv_events[:4])}.",
            prescription="Avoid minor augmented 2nds (b6<->7), upward tritones (+6 st), and single-direction sweeps exceeding an octave.",
        ))

    if len(passing_leap_events) >= 3:
        penalty += 14.0
        issues.append(PreflightIssue(
            code="LEAP_OFF_PASSING_NOTE", severity="FAIL",
            message=f"Leaped off {len(passing_leap_events)} short non-chord passing notes (McCormick p. 10): {', '.join(passing_leap_events[:4])}.",
            prescription="Always step off a passing note into an adjacent chord tone rather than leaping away.",
        ))
    elif passing_leap_events:
        penalty += 4.0
        issues.append(PreflightIssue(
            code="LEAP_OFF_PASSING_NOTE", severity="WARN",
            message=f"Leaped off {len(passing_leap_events)} short non-chord passing note(s): {', '.join(passing_leap_events[:3])}.",
            prescription="Continue by step off passing notes for smoother vocal flow.",
        ))

    if climax_flat_arches:
        penalty += 16.0
        issues.append(PreflightIssue(
            code="REPETITIVE_NO_CLIMAX_ARC", severity="FAIL",
            message=f"{arch_phrase_count}/{lead_phrase_count} phrases repeat identical up-down arches hitting peak MIDI {max(phrase_peaks)} repeatedly.",
            prescription="Vary phrase shapes (A A1 B A2) and reserve the single highest climax pitch for one dedicated peak in the second half.",
        ))

    if missing_minor_leading_tone:
        penalty += 10.0
        issues.append(PreflightIssue(
            code="MISSING_MINOR_LEADING_TONE", severity="WARN",
            message="Minor-key progression uses natural-minor v without any raised leading-tone dominant V/V7 (Cameron Ch. 12-13).",
            prescription="Use dominant V7 (e.g. A7/A7b9 -> Dm9) at phrase turnarounds/final cadence, or mark `is_modal: true` if intentionally Dorian.",
        ))

    if weak_final_approach:
        penalty += 6.0
        issues.append(PreflightIssue(
            code="WEAK_FINAL_CADENCE_APPROACH", severity="WARN",
            message="Final tonic note is approached from scale degree 4 (fa) or 6 (la) (McCormick p. 12).",
            prescription="Approach the final tonic by step from degree 2 (re) or 7 (ti), or a strong dominant 5->1 drop.",
        ))

    if tiny_melismas:
        penalty += 15.0
        issues.append(PreflightIssue(
            code="SUB_PATCH_SCOOP_SPLIT", severity="FAIL",
            message=f"Found {len(tiny_melismas)} sub-250ms note_type=3 splits ({', '.join(tiny_melismas[:4])}), which trigger SemBridge pitch glitches.",
            prescription="Remove <0.25 s scoop splits; reserve note_type=3 for multi-syllable words or sustained >=0.45 s gospel melismas.",
        ))

    if function_word_melismas:
        penalty += 18.0
        issues.append(PreflightIssue(
            code="FUNCTION_WORD_MELISMA", severity="FAIL",
            message=f"Pitch-changing melismas placed on {len(function_word_melismas)} weak function word(s): {', '.join(function_word_melismas[:5])}.",
            prescription="Sing closed-class function words ('was', 'that', 'did', 'hath', 'been', 'less', 'a', 'the') on a single clean pitch; reserve melismas for stressed content words.",
        ))

    if apostrophe_poisons:
        penalty += 18.0
        issues.append(PreflightIssue(
            code="APOSTROPHE_CONTRACTION_POISON", severity="FAIL",
            message=f"Stripped-apostrophe contraction token(s) poison subword G2P/tokenization: {', '.join(apostrophe_poisons[:5])}.",
            prescription="Preserve real English apostrophes in `word` tokens ('we\\'d', 'we\\'ve', 'I\\'ll', 'I\\'m', 'it\\'s', 'God\\'s') so 'we\\'d' is never read as 'wed' (/wEd/).",
        ))

    if overlong_word_spans:
        penalty += 18.0
        issues.append(PreflightIssue(
            code="OVERLONG_WORD_TOKEN_SPAN", severity="FAIL",
            message=f"Multi-syllable word token(s) over-stretched or given excess note_type=3 sub-notes: {', '.join(overlong_word_spans[:5])}.",
            prescription="Never assign more notes than syllables (no empty '' filler notes on multi-syllable words), and split cross-bar >2.35s multi-syllable words into syllable-anchored note_type=2 tokens.",
        ))

    if range_violations:
        penalty += 16.0
        issues.append(PreflightIssue(
            code="REGISTER_OUT_OF_SWEET_SPOT", severity="FAIL",
            message=f"Notes outside verified singer pitch-lock zone: {', '.join(range_violations[:4])}.",
            prescription="Transpose key or re-voice melody inside Solomon MIDI 50-65 (D3-F4) / Celeste MIDI 53-68 (F3-Ab4); NEVER use rubberband.",
        ))

    if min_gap < 0.45:
        penalty += 12.0
        issues.append(PreflightIssue(
            code="TIGHT_BREATH_CRUNCH", severity="FAIL",
            message=f"Minimum gap between phrases is {min_gap:.2f} s (< 0.45 s), risking abrupt tail truncation.",
            prescription="Leave >= 0.65 s of natural breath pocket between consecutive phrases.",
        ))

    if max_gap > 25.0:
        penalty += 14.0
        issues.append(PreflightIssue(
            code="VOCAL_DESERT", severity="FAIL",
            message=f"Longest instrumental gap is {max_gap:.1f} s (> 25 s vocal desert).",
            prescription="Cap instrumental solo breaks to 12-24 s (4-8 bars) so vocals anchor the song.",
        ))

    if harmony_clashes:
        penalty += 20.0
        issues.append(PreflightIssue(
            code="HARMONY_INTERVAL_CLASH", severity="FAIL",
            message=f"Dissonant minor-2nd/tritone/major-7th intervals in 2-part harmony: {', '.join(harmony_clashes[:5])}.",
            prescription="Re-voice harmony notes strictly in parallel/contrary 3rds, 6ths, or open 4ths/5ths on chord tones.",
        ))

    if voicing_clashes:
        penalty += 16.0
        issues.append(PreflightIssue(
            code="VOICING_SEMITONE_CLASH", severity="FAIL",
            message=f"Internal semitone rub in piano/pad voicing collides directly with vocal register: {', '.join(voicing_clashes[:4])}.",
            prescription="Spread chord voicings by N.P.N. (Cameron Ch. 1/11) so no internal 1-semitone cluster collides with the active vocal pitch.",
        ))

    if severe_chord_clashes or len(chord_clashes) >= 3:
        penalty += 22.0
        sample_list = severe_chord_clashes[:5] if severe_chord_clashes else chord_clashes[:5]
        issues.append(PreflightIssue(
            code="CHORD_MELODY_CLASH", severity="FAIL",
            message=(
                f"Found {len(chord_clashes)} unresolved minor-2nd melody-vs-chord clashes "
                f"({len(severe_chord_clashes)} sustained >=0.45s): {', '.join(sample_list)}."
            ),
            prescription="Move sustained clashing anchors onto chord/guide tones, or resolve brief dissonances cleanly by step (passing/appoggiatura).",
        ))
    elif chord_clashes:
        penalty += 6.0
        issues.append(PreflightIssue(
            code="CHORD_MELODY_CLASH", severity="WARN",
            message=f"Found {len(chord_clashes)} brief unresolved minor-2nd rub(s) against chords: {', '.join(chord_clashes[:3])}.",
            prescription="Ensure brief non-chord notes step cleanly into an adjacent chord tone.",
        ))

    if key_mode == "major":
        issues.append(PreflightIssue(
            code="MAJOR_KEY_STRICT_TUNING_NOTE", severity="WARN",
            message="Bright Major key detected: listeners tolerate <= ±25c pitch deviation (unlike minor/blues where -45c bends read as blue notes).",
            prescription="Enforce strict |abs_median_c| <= 22c during seed selection and prefer call-and-response over dense simultaneous 2-part harmony unless envelope lock >= 0.72.",
        ))

    # PAT-024: Cadence Hold Restraint gate (pure stdlib, bpm > 0 and >= 2 solo phrases)
    routine_ending_beats: list[float] = []
    overheld_routine_endings: list[str] = []
    long_ending_count = 0
    n_solo_endings = len(solo_phrase_endings)
    if bpm > 0.0 and n_solo_endings >= 2:
        for idx_s, (s_pid, s_cad, s_last_dur) in enumerate(solo_phrase_endings):
            end_beats = s_last_dur * bpm / 60.0
            if end_beats >= 2.75:
                long_ending_count += 1
            is_final = idx_s == (n_solo_endings - 1)
            if not s_cad and not is_final:
                routine_ending_beats.append(end_beats)
                if end_beats > 2.25:
                    overheld_routine_endings.append(f"{s_pid}({end_beats:.2f}b)")
    routine_ending_mean_beats = (
        sum(routine_ending_beats) / len(routine_ending_beats) if routine_ending_beats else 0.0
    )
    long_ending_fraction = (
        (long_ending_count / n_solo_endings) if (bpm > 0.0 and n_solo_endings >= 2) else 0.0
    )
    if len(overheld_routine_endings) >= 2:
        penalty += 8.0
        issues.append(PreflightIssue(
            code="OVERHELD_ROUTINE_ENDING", severity="WARN",
            message=(
                f"{len(overheld_routine_endings)} non-cadence phrase endings exceed 2.25 beats "
                f"({', '.join(overheld_routine_endings[:5])}; mean {routine_ending_mean_beats:.2f}b)."
            ),
            prescription="Keep routine conversational line endings around 1.5-2.0 beats and save 2.5-3.0 beat holds for climaxes or final cadences (PAT-024).",
        ))
    if n_solo_endings >= 4 and bpm > 0.0 and long_ending_fraction >= 0.75:
        penalty += 8.0
        issues.append(PreflightIssue(
            code="EXCESSIVE_ALL_LINE_HOLDS", severity="WARN",
            message=(
                f"{long_ending_count}/{n_solo_endings} solo phrases ({long_ending_fraction:.0%}) hold "
                f"their final note >= 2.75 beats."
            ),
            prescription="Contrast section pacing (A-A-B-A) so sustained holds land only on peak or final Amen cadences (PAT-024).",
        ))

    score_val = round(max(0.0, min(100.0, 100.0 - penalty)), 1)
    has_fail = any(i.severity == "FAIL" for i in issues)
    verdict = "FAIL" if (has_fail or score_val < 70.0) else ("WARN" if issues else "PASS")

    return PreflightReport(
        title=title,
        key_mode=key_mode,
        verdict=verdict,
        score_0_100=score_val,
        metrics={
            "n_phrases": len(phrases),
            "mean_syl_per_phrase": round(mean_syl, 2),
            "max_syl_per_phrase": max_syl,
            "dur_cv": round(dur_cv, 3),
            "dur_max_min_ratio": round(dur_ratio, 2),
            "stepwise_pct": round(stepwise_pct, 1),
            "leap_pct": round(leap_pct, 1),
            "long_hold_pct": round(long_hold_pct, 1),
            "on_grid_pct": round(on_grid_pct, 1),
            "off_grid_phrase_starts": off_grid_phrase_starts,
            "routine_ending_mean_beats": round(routine_ending_mean_beats, 2),
            "overheld_routine_endings": len(overheld_routine_endings),
            "long_ending_fraction": round(long_ending_fraction, 3),
            "bad_leap_run_phrases": len(bad_leap_run_pids),
            "wide_leaps_ge8st": len(wide_leap_events),
            "awkward_intervals": len(awkward_iv_events),
            "passing_note_leaps": len(passing_leap_events),
            "primary_stress_mismatches": len(primary_stress_bad),
            "function_word_melismas": len(function_word_melismas),
            "apostrophe_poisons": len(apostrophe_poisons),
            "overlong_word_spans": len(overlong_word_spans),
            "arch_phrase_count": arch_phrase_count,
            "vocal_duty_pct": round(duty_pct, 1),
            "min_breath_gap_sec": round(min_gap, 2),
            "longest_inst_gap_sec": round(max_gap, 2),
            "harmony_pairs": len(harmony_by_lead),
            "harmony_clashes": len(harmony_clashes),
            "voicing_clashes": len(voicing_clashes),
            "chord_clashes": len(chord_clashes),
            "severe_chord_clashes": len(severe_chord_clashes),
            "chord_clash_examples": (severe_chord_clashes or chord_clashes)[:8],
            "pitch_ranges_by_singer": {k: [min(v), max(v)] for k, v in pitches_by_singer.items() if v},
        },
        issues=issues,
    )
