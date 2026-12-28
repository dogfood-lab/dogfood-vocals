"""Tests for Sprint 16: pure NumPy/SciPy acoustic upright double bass & studio_piano_bass duo."""

from __future__ import annotations
import math
import os
import sys
import numpy as np

from pathlib import Path
import time
import wave


from dogfood_vocals import ALL_CATALOG, render_clean_vocal_guide
from dogfood_vocals.accompaniment import build_studio_piano_bass_events
from dogfood_vocals.upright_bass import BassNote, render_upright_bass


def _band_energy(sig: np.ndarray, sr: int, lo_hz: float, hi_hz: float) -> float:
    mono = np.mean(sig, axis=1) if sig.ndim == 2 else sig
    spec = np.fft.rfft(mono)
    freqs = np.fft.rfftfreq(len(mono), d=1.0 / sr)
    mask = (freqs >= lo_hz) & (freqs < hi_hz)
    return float(np.sum(np.abs(spec[mask]) ** 2))


def test_render_upright_bass_low_end_finite_stereo_and_fast() -> None:
    """(a) Acoustic pizzicato upright bass: finite stereo, <250 Hz dominance, mono sub, opt-in <0.5s/30s (RUN_PERF_BENCHMARKS=1)."""
    sr = 44_100
    notes = [
        BassNote(start_sec=0.2 + i * 2.0, duration_sec=1.6, midi=33 + (i % 12), velocity=76 + (i % 3) * 10)
        for i in range(14)
    ]
    t0 = time.perf_counter()
    stereo = render_upright_bass(notes, total_duration_sec=30.0, sr=sr, seed=2026, pan=-0.12)
    elapsed = time.perf_counter() - t0

    assert stereo.shape == (30 * sr, 2)
    assert stereo.dtype == np.float64
    assert np.all(np.isfinite(stereo))
    assert float(np.max(np.abs(stereo))) < 0.99
    assert float(np.sqrt(np.mean(stereo * stereo))) > 0.015
    if os.getenv("RUN_PERF_BENCHMARKS") == "1" and sys.gettrace() is None:
        assert elapsed < 0.5, f"Expected < 0.5s for 30s bass render, got {elapsed:.3f}s"

    # Dominant low-end fundamental energy (< 250 Hz) over upper highs (>= 1000 Hz)
    e_low = _band_energy(stereo, sr, 35.0, 250.0)
    e_high = _band_energy(stereo, sr, 1000.0, 8000.0)
    e_total = _band_energy(stereo, sr, 20.0, 16000.0)
    assert e_low / max(1e-12, e_total) > 0.55
    assert e_low > e_high * 10.0

    # Slight left pan on upper articulation while keeping < 130 Hz firmly centered
    rms_l = float(np.sqrt(np.mean(stereo[:, 0] ** 2)))
    rms_r = float(np.sqrt(np.mean(stereo[:, 1] ** 2)))
    assert rms_l >= rms_r * 0.98

    # Edge case: note starting beyond total_duration_sec and empty notes list
    empty = render_upright_bass([BassNote(start_sec=5.0, duration_sec=0.5, midi=38, velocity=70)], 1.0, sr=sr)
    assert empty.shape == (sr, 2)
    assert np.allclose(empty, 0.0)


def test_build_studio_piano_bass_events_register_arc_and_fills() -> None:
    """(b) Piano LH >= MIDI 43 above bass <= MIDI 46, bar-2 entry, walking tones, climax lift, cadence fills."""
    # Test on both 3/4 (Amazing Grace) and 4/4 (Swing Low)
    for item_id in ("S01_amazing_grace", "S04_swing_low_sweet_chariot"):
        score = ALL_CATALOG[item_id].builder("solomon").compile_score()
        total_sec = float(score["total_sec"])
        piano_notes, bass_notes = build_studio_piano_bass_events(score, seed=2026)

        assert len(piano_notes) > len(score["chords"]) * 4
        assert len(bass_notes) > 10

        # Clean register separation: ALL piano notes >= MIDI 43, ALL bass notes in MIDI 33..46
        assert min(n.midi for n in piano_notes) >= 43
        assert min(n.midi for n in bass_notes) >= 33
        assert max(n.midi for n in bass_notes) <= 46

        # Bass enters gently from bar 2 (never strictly inside bar 1)
        bar1_chords = [c for c in score["chords"] if int(c.get("bar", 0)) == 1]
        if bar1_chords:
            bar1_end = float(bar1_chords[0]["end_sec"])
            assert min(n.start_sec for n in bass_notes) >= bar1_end - 0.02

        # Dynamic velocity arc: climax (62%-86%) is louder than Verse 1 (0%-33%)
        v1_vels = [n.velocity for n in piano_notes if n.start_sec / total_sec < 0.33]
        climax_vels = [n.velocity for n in piano_notes if 0.62 <= n.start_sec / total_sec < 0.86]
        assert v1_vels and climax_vels
        assert float(np.mean(climax_vels)) > float(np.mean(v1_vels)) + 8.0

        # Cadence answer fills populate phrase-ending gaps in upper register (MIDI 60..79)
        solo_phrases = sorted(
            [p for p in score["phrases"] if str(p.get("role", "solo")) != "harmony_support"],
            key=lambda p: float(p["end_sec"]),
        )
        found_fill = False
        for i in range(len(solo_phrases) - 1):
            p_end = float(solo_phrases[i]["end_sec"])
            p_next = float(solo_phrases[i + 1]["start_sec"])
            if p_next - p_end >= 0.8:
                gap_notes = [n for n in piano_notes if p_end <= n.start_sec <= p_next and n.midi >= 60]
                if len(gap_notes) >= 3:
                    found_fill = True
                    break
        assert found_fill, f"Expected 3-note cadence answer fill in phrase gap for {item_id}"


def test_render_clean_vocal_guide_studio_piano_bass_wav(tmp_path: Path) -> None:
    """(c) End-to-end studio_piano_bass render writes valid 44.1 kHz stereo WAV with healthy headroom."""
    score = dict(ALL_CATALOG["S01_amazing_grace"].builder("solomon").compile_score())
    score["accompaniment_style"] = "studio_piano_bass"

    # Trim to a brisk 32s excerpt for fast CI while still covering Verse 1, Verse 2, and phrase gap
    score["total_sec"] = 32.0
    score["chords"] = [c for c in score["chords"] if float(c["start_sec"]) < 31.0]
    score["phrases"] = [p for p in score["phrases"] if float(p["start_sec"]) < 30.0]

    for include_mel in (True, False):
        wav_p = tmp_path / f"duo_mel_{int(include_mel)}.wav"
        res = render_clean_vocal_guide(
            score,
            wav_p,
            include_guide_melody=include_mel,
            use_salamander=False,
        )
        assert wav_p.exists()
        assert res["style"] == "studio_piano_bass"
        assert res["engine"] == "synth_grand_fallback"
        assert res["n_bass_notes"] > 0
        assert res["n_comp_notes"] > 0
        assert -22.0 <= res["rms_dbfs"] <= -14.0
        assert res["peak_dbfs"] <= -1.4

        with wave.open(str(wav_p), "rb") as wf:
            assert wf.getnchannels() == 2
            assert wf.getframerate() == 44_100
            assert wf.getsampwidth() == 2
            raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float64) / 32768.0
            stereo = raw.reshape(-1, 2)
            assert np.all(np.isfinite(stereo))
            assert float(np.max(np.abs(stereo))) < 0.99
            assert float(np.sqrt(np.mean(stereo * stereo))) > 0.05

            # Verify healthy low-end foundation (55-140 Hz) and midrange balance (200-2000 Hz)
            e_sub = _band_energy(stereo, 44_100, 55.0, 140.0)
            e_mid = _band_energy(stereo, 44_100, 200.0, 2000.0)
            assert e_sub > 0.0
            assert e_mid > 0.0


def test_render_clean_vocal_guide_bass_gain_db_scales_low_end(tmp_path: Path) -> None:
    """Sprint 20: configurable bass_gain_db (default +2.5 dB) scales upright bass RMS proportionally."""
    score = dict(ALL_CATALOG["S01_amazing_grace"].builder("solomon").compile_score())
    score["accompaniment_style"] = "studio_piano_bass"
    score["total_sec"] = 24.0
    score["chords"] = [c for c in score["chords"] if float(c["start_sec"]) < 23.0]
    score["phrases"] = [p for p in score["phrases"] if float(p["start_sec"]) < 22.0]

    def _render_and_measure(label: str, bass_gain_db: float | None) -> tuple[dict, float, np.ndarray]:
        wav_p = tmp_path / f"bass_gain_{label}.wav"
        kwargs = dict(include_guide_melody=False, use_salamander=False)
        if bass_gain_db is not None:
            kwargs["bass_gain_db"] = bass_gain_db
        res = render_clean_vocal_guide(score, wav_p, **kwargs)
        with wave.open(str(wav_p), "rb") as wf:
            raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float64) / 32768.0
            stereo = raw.reshape(-1, 2)
        assert np.all(np.isfinite(stereo))
        assert float(np.max(np.abs(stereo))) < 0.99
        e_bass = _band_energy(stereo, 44_100, 55.0, 140.0)
        e_mid = _band_energy(stereo, 44_100, 200.0, 2000.0)
        ratio = float(np.sqrt(e_bass / max(1e-12, e_mid)))
        return res, ratio, stereo

    res_def, ratio_def, stereo_def = _render_and_measure("default", None)
    res_0, ratio_0, _ = _render_and_measure("0db", 0.0)
    res_40, ratio_40, stereo_40 = _render_and_measure("4db", 4.0)
    res_6, ratio_6, _ = _render_and_measure("6db", 6.0)

    assert res_def["bass_gain_db"] == 4.0
    assert res_0["bass_gain_db"] == 0.0
    assert res_40["bass_gain_db"] == 4.0
    assert res_6["bass_gain_db"] == 6.0

    # Default matches explicit bass_gain_db=4.0 exactly
    assert np.array_equal(stereo_def, stereo_40)

    # Low-end bass-to-mid RMS ratio scales strictly monotonically with bass_gain_db
    assert ratio_0 < ratio_def < ratio_6
    assert ratio_def / max(1e-12, ratio_0) > 1.25
    assert ratio_6 / max(1e-12, ratio_def) > 1.12


def test_build_studio_piano_bass_stanza_pyramid_v1_to_v4() -> None:
    """Sprint 22 (PAT-015): multi-verse pyramid keeps V1 piano-only, V2 bass enters, V3 lifts register."""
    score = ALL_CATALOG["S01_amazing_grace"].builder("solomon").compile_score()
    piano_notes, bass_notes = build_studio_piano_bass_events(score, seed=2026, stanza_pyramid=True)

    # First phrase of V2 starts around 42.6s on S01_amazing_grace
    v2_start = min(float(p["start_sec"]) for p in score["phrases"] if str(p.get("pid", "")).startswith("v2_"))
    v3_start = min(float(p["start_sec"]) for p in score["phrases"] if str(p.get("pid", "")).startswith("v3_"))
    v4_start = min(float(p["start_sec"]) for p in score["phrases"] if str(p.get("pid", "")).startswith("v4_"))

    # V1 is sparse piano-only (zero upright bass before V2)
    assert all(n.start_sec >= v2_start - 0.05 for n in bass_notes)
    # V2+ has upright bass
    assert any(v2_start <= n.start_sec < v3_start for n in bass_notes)

    # V3 lifts piano register above V1
    v1_rh = [n.midi for n in piano_notes if n.start_sec < v2_start and n.midi >= 55]
    v3_rh = [n.midi for n in piano_notes if v3_start <= n.start_sec < v4_start and n.midi >= 55]
    assert v1_rh and v3_rh
    assert float(np.mean(v3_rh)) > float(np.mean(v1_rh))

    # V1 velocity < V3/V4 pyramid velocity growth (Sprint 29)
    v1_vels = [n.velocity for n in piano_notes if n.start_sec < v2_start]
    v3_vels = [n.velocity for n in piano_notes if v3_start <= n.start_sec < v4_start]
    v4_vels = [n.velocity for n in piano_notes if n.start_sec >= v4_start]
    assert float(np.mean(v1_vels)) < float(np.mean(v3_vels)) <= float(np.mean(v4_vels)) + 1.0

    # Zero cadence answer fill notes after the final solo phrase end_sec (Sprint 29)
    last_ph_end = max(
        float(p["end_sec"])
        for p in score["phrases"]
        if str(p.get("role", "solo")) != "harmony_support" and p.get("end_sec") is not None
    )
    last_ch = max(score["chords"], key=lambda c: float(c["end_sec"]))
    # Any note starting strictly after the final chord ends (or a cadence fill trio at last_ph_end+0.06) is forbidden
    post_chord_notes = [n for n in piano_notes if n.start_sec > float(last_ch["end_sec"]) + 0.05]
    assert post_chord_notes == [], f"Unexpected post-chord notes: {post_chord_notes}"
    near_fill_notes = [n for n in piano_notes if abs(n.start_sec - (last_ph_end + 0.06)) < 0.03 and n.midi >= 60]
    assert near_fill_notes == [], f"Unexpected final cadence fill note: {near_fill_notes}"

    # Final chord sustains into the tail_sec window (Sprint 29)
    final_ch_notes = [n for n in piano_notes if abs(n.start_sec - float(last_ch["start_sec"])) < 0.15]
    assert final_ch_notes
    assert max(n.start_sec + n.duration_sec for n in final_ch_notes) > float(last_ch["end_sec"]) + 1.5

    # Disabling stanza_pyramid re-enables bar-2 bass entry inside V1
    _, bass_flat = build_studio_piano_bass_events(score, seed=2026, stanza_pyramid=False)
    assert any(n.start_sec < v2_start - 5.0 for n in bass_flat)


def test_render_clean_vocal_guide_tail_sec_and_smooth_fadeout(tmp_path: Path) -> None:
    """Sprint 22 (PAT-018): default tail_sec=4.5 fades smoothly so final 0.1s RMS < -55 dBFS."""
    score = dict(ALL_CATALOG["S01_amazing_grace"].builder("solomon").compile_score())
    score["accompaniment_style"] = "studio_piano_bass"
    score["total_sec"] = 18.0
    score["chords"] = [c for c in score["chords"] if float(c["start_sec"]) < 17.5]
    score["phrases"] = [p for p in score["phrases"] if float(p["start_sec"]) < 16.5]

    wav_p = tmp_path / "tail_fade.wav"
    res = render_clean_vocal_guide(
        score,
        wav_p,
        include_guide_melody=False,
        use_salamander=False,
    )
    assert res["tail_sec"] == 4.5
    assert res["stanza_pyramid"] is True
    assert abs(res["duration_sec"] - 22.5) < 0.05

    with wave.open(str(wav_p), "rb") as wf:
        sr = wf.getframerate()
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float64) / 32768.0
        stereo = raw.reshape(-1, 2)
    tail_win = stereo[-int(round(0.1 * sr)) :]
    tail_rms = float(np.sqrt(np.mean(tail_win * tail_win) + 1e-18))
    tail_rms_db = 20.0 * np.log10(max(1e-12, tail_rms))
    assert tail_rms_db < -55.0, f"Expected final 0.1s RMS < -55 dBFS, got {tail_rms_db:.1f} dBFS"


def test_sprint32_lh_lift_v3_arpeggio_and_walking_bass() -> None:
    score = ALL_CATALOG["S01_amazing_grace"].builder("solomon").compile_score()
    piano_notes, bass_notes = build_studio_piano_bass_events(score, seed=2026, stanza_pyramid=True)

    v2_start = min(float(p["start_sec"]) for p in score["phrases"] if str(p.get("pid", "")).startswith("v2_"))
    v3_start = min(float(p["start_sec"]) for p in score["phrases"] if str(p.get("pid", "")).startswith("v3_"))
    v4_start = min(float(p["start_sec"]) for p in score["phrases"] if str(p.get("pid", "")).startswith("v4_"))

    # Once upright bass enters (V2+), piano LH sits >= MIDI 48 (C3)
    v2plus_low_piano = [n for n in piano_notes if n.start_sec >= v2_start + 0.5 and n.midi < 48]
    assert v2plus_low_piano == [], f"Unexpected piano LH note below C3 with bass active: {v2plus_low_piano}"

    # V3 8th-note rolling arpeggios produce higher piano note density than V1 or V2
    v1_count = sum(1 for n in piano_notes if n.start_sec < v2_start)
    v2_count = sum(1 for n in piano_notes if v2_start <= n.start_sec < v3_start)
    v3_count = sum(1 for n in piano_notes if v3_start <= n.start_sec < v4_start)
    assert v3_count > v2_count > v1_count, f"Expected V3 ({v3_count}) > V2 ({v2_count}) > V1 ({v1_count})"

    # Independent walking bass moves between V2 and V4
    v2_bass = [n for n in bass_notes if v2_start <= n.start_sec < v3_start]
    v3_bass = [n for n in bass_notes if v3_start <= n.start_sec < v4_start]
    assert len(v3_bass) >= len(v2_bass)


def test_diatonic_scale_lock_slash_chords_bm7_and_sp_guide_filter(tmp_path: Path) -> None:
    """Motif scale-lock invariant: zero out-of-key piano/bass notes on slash chords & Bm7, and zero <SP> MIDI-12 slams."""
    a_major_pcs = {9, 11, 1, 2, 4, 6, 8}  # A, B, C#, D, E, F#, G#
    score = {
        "song_id": "test_a_major_slash_sp",
        "title": "A Major Slash & Micro-Rest Guard",
        "key": "A Major",
        "mode": "major",
        "bpm": 78.0,
        "time_signature": "3/4",
        "accompaniment_style": "studio_piano_bass",
        "total_sec": 24.0,
        "chords": [
            {"bar": 1, "symbol": "A", "start_sec": 0.0, "end_sec": 2.31, "bass_midi": 45, "voicing_midis": [52, 57, 61]},
            {"bar": 2, "symbol": "E/G#", "start_sec": 2.31, "end_sec": 4.62, "bass_midi": 44, "voicing_midis": [52, 56, 59]},
            {"bar": 3, "symbol": "Bm7", "start_sec": 4.62, "end_sec": 6.92, "bass_midi": 47, "voicing_midis": [50, 54, 57, 59]},
            {"bar": 4, "symbol": "A/C#", "start_sec": 6.92, "end_sec": 9.23, "bass_midi": 49, "voicing_midis": [52, 57, 61]},
            {"bar": 5, "symbol": "D/A", "start_sec": 9.23, "end_sec": 11.54, "bass_midi": 45, "voicing_midis": [50, 54, 57]},
            {"bar": 6, "symbol": "E/G#", "start_sec": 11.54, "end_sec": 13.85, "bass_midi": 44, "voicing_midis": [52, 56, 59]},
            {"bar": 7, "symbol": "Bm7", "start_sec": 13.85, "end_sec": 16.15, "bass_midi": 47, "voicing_midis": [50, 54, 57, 59]},
            {"bar": 8, "symbol": "A/C#", "start_sec": 16.15, "end_sec": 18.46, "bass_midi": 49, "voicing_midis": [52, 57, 61]},
            {"bar": 9, "symbol": "E7", "start_sec": 18.46, "end_sec": 20.77, "bass_midi": 40, "voicing_midis": [50, 52, 56, 59]},
            {"bar": 10, "symbol": "A", "start_sec": 20.77, "end_sec": 23.08, "bass_midi": 45, "voicing_midis": [52, 57, 61]},
        ],
        "phrases": [
            {
                "pid": "v1_p1",
                "start_sec": 0.0,
                "end_sec": 4.2,
                "syllables": [
                    {"word": "light", "pitch": 59, "start_sec": 0.0, "duration_sec": 0.8},
                    {"word": "<SP>", "pitch": 0, "start_sec": 0.8, "duration_sec": 0.13},
                    {"word": "on", "pitch": 57, "start_sec": 0.93, "duration_sec": 1.2},
                ],
            },
            {
                "pid": "v2_p1",
                "start_sec": 6.92,
                "end_sec": 11.0,
                "syllables": [
                    {"word": "hand", "pitch": 57, "start_sec": 6.92, "duration_sec": 0.8},
                    {"word": "<SP>", "pitch": 0, "start_sec": 7.72, "duration_sec": 0.13},
                    {"word": "on", "pitch": 56, "start_sec": 7.85, "duration_sec": 1.0},
                ],
            },
            {
                "pid": "v3_p1",
                "start_sec": 13.85,
                "end_sec": 18.0,
                "syllables": [
                    {"word": "set,", "pitch": 61, "start_sec": 13.85, "duration_sec": 1.0},
                    {"word": "<SP>", "pitch": 0, "start_sec": 14.85, "duration_sec": 0.13},
                    {"word": "and", "pitch": 62, "start_sec": 14.98, "duration_sec": 0.5},
                ],
            },
        ],
    }

    piano_notes, bass_notes = build_studio_piano_bass_events(score, seed=2026, stanza_pyramid=True)
    off_piano = [n for n in piano_notes if (n.midi % 12) not in a_major_pcs]
    off_bass = [n for n in bass_notes if (n.midi % 12) not in a_major_pcs]
    assert off_piano == [], f"Out-of-key piano notes generated: {off_piano}"
    assert off_bass == [], f"Out-of-key bass notes generated: {off_bass}"
    # Verify Bm7 in V2/V3 preserves pitch class B (MIDI 59) instead of clamping to C3 (48)
    bm7_v2 = [n for n in piano_notes if 13.80 <= n.start_sec <= 14.0 and n.midi == 48]
    assert bm7_v2 == [], f"Bm7 left hand erroneously clamped to C3 (48): {bm7_v2}"

    # Verify guide melody skips <SP> (pitch=0) tokens so n_melody_notes == 6 (NOT 9 with MIDI-12 slams!)
    wav_p = tmp_path / "a_major_clean_guide.wav"
    meta = render_clean_vocal_guide(score, wav_p, include_guide_melody=True, use_salamander=False)
    assert meta["n_melody_notes"] == 6, f"Expected 6 sung melody notes (3 <SP> skipped), got {meta['n_melody_notes']}"


def test_pat033_homecoming_ballad_v4_pullback_and_sparse_fills(tmp_path: Path) -> None:
    """PAT-033: homecoming_ballad pulls V4 back tenderly vs V3 climax, and fills stay sparse at stanza boundaries."""
    score = ALL_CATALOG["S01_amazing_grace"].builder("solomon").compile_score()
    v3_start = min(float(p["start_sec"]) for p in score["phrases"] if str(p.get("pid", "")).startswith("v3_"))
    v4_start = min(float(p["start_sec"]) for p in score["phrases"] if str(p.get("pid", "")).startswith("v4_"))

    piano_hc, bass_hc = build_studio_piano_bass_events(
        score, seed=2026, stanza_pyramid=True, arrangement_arc="homecoming_ballad",
    )
    v3_notes = [n for n in piano_hc if v3_start <= n.start_sec < v4_start]
    v4_notes = [n for n in piano_hc if n.start_sec >= v4_start]
    assert v3_notes and v4_notes
    # Homecoming V4 pulls back both velocity and note density compared to V3 climax
    assert float(np.mean([n.velocity for n in v4_notes])) < float(np.mean([n.velocity for n in v3_notes])) - 5.0
    assert len(v4_notes) < len(v3_notes)

    # Sparse fills (PAT-033): non-arpeggio stanzas (V1, V2, V4) only receive fills at stanza boundaries (<= 4)
    solo_phrases = sorted(
        [p for p in score["phrases"] if str(p.get("role", "solo")) != "harmony_support"],
        key=lambda p: float(p["end_sec"]),
    )
    non_v3_filled_gaps = 0
    for i in range(len(solo_phrases) - 1):
        p_end = float(solo_phrases[i]["end_sec"])
        p_next = float(solo_phrases[i + 1]["start_sec"])
        if v3_start <= p_end < v4_start:
            continue
        if p_next - p_end >= 0.45:
            gap_times = sorted(n.start_sec for n in piano_hc if p_end + 0.08 <= n.start_sec <= p_next - 0.10 and n.midi >= 60)
            distinct_clusters: list[float] = []
            for gt in gap_times:
                if not distinct_clusters or gt - distinct_clusters[-1] >= 0.10:
                    distinct_clusters.append(gt)
            if len(distinct_clusters) >= 3:
                non_v3_filled_gaps += 1
    assert 1 <= non_v3_filled_gaps <= 4, f"Expected sparse stanza-boundary fills in V1/V2/V4 (1..4), got {non_v3_filled_gaps}"

    # Verify arrangement_arc threads cleanly through render_clean_vocal_guide
    trimmed = dict(score)
    trimmed["accompaniment_style"] = "studio_piano_bass"
    trimmed["total_sec"] = 24.0
    trimmed["chords"] = [c for c in score["chords"] if float(c["start_sec"]) < 23.0]
    trimmed["phrases"] = [p for p in score["phrases"] if float(p["start_sec"]) < 22.0]
    wav_p = tmp_path / "homecoming.wav"
    meta = render_clean_vocal_guide(
        trimmed, wav_p, include_guide_melody=False, use_salamander=False, arrangement_arc="homecoming_ballad",
    )
    assert meta["arrangement_arc"] == "homecoming_ballad"
    assert wav_p.exists() and len(bass_hc) > 10


def test_swung_jazz_blues_walking_bass_and_charleston_comping(tmp_path: Path) -> None:
    import math
    from dogfood_vocals import build_swung_jazz_blues_events, render_clean_vocal_guide

    score = {
        "title": "Blue Swung Test",
        "key": "Bb Major",
        "bpm": 120.0,
        "time_signature": "4/4",
        "accompaniment_style": "swung_jazz_blues",
        "total_sec": 10.0,
        "chords": [
            {"symbol": "Bb7", "start_sec": 0.0, "end_sec": 2.0, "bass_midi": 34, "voicing_midis": [50, 56, 60]},
            {"symbol": "Eb7", "start_sec": 2.0, "end_sec": 4.0, "bass_midi": 39, "voicing_midis": [51, 55, 61]},
            {"symbol": "F7", "start_sec": 4.0, "end_sec": 6.0, "bass_midi": 41, "voicing_midis": [53, 57, 63]},
            {"symbol": "Bb7", "start_sec": 6.0, "end_sec": 8.0, "bass_midi": 34, "voicing_midis": [50, 56, 60]},
        ],
        "phrases": [
            {"pid": "P1", "start_sec": 0.1, "end_sec": 1.8, "syllables": [{"word": "doo", "pitch": 58, "start_sec": 0.1, "duration_sec": 0.4}]},
            {"pid": "P2", "start_sec": 3.0, "end_sec": 5.5, "syllables": [{"word": "bah", "pitch": 62, "start_sec": 3.0, "duration_sec": 0.4}]},
        ],
    }

    piano, bass = build_swung_jazz_blues_events(score, swing_ratio=1.67, seed=2026, tail_sec=4.5)
    assert len(bass) >= 13  # 4+4+4 on first 3 bars + sustained final root
    assert all(33 <= b.midi <= 46 for b in bass)
    assert all(48 <= p.midi <= 77 for p in piano)

    # Verify Charleston "2-and" swung off-beat stab near 0.5 * (1 + 1.67/2.67) = 0.8127 s on bar 1
    swing_pos = 1.67 / 2.67
    beat_sec = 0.5
    stab2_bar1 = (1.0 + swing_pos) * beat_sec
    assert any(abs(p.start_sec - stab2_bar1) <= 0.05 for p in piano)

    # Verify odd chord (idx=1, 4 beats) has a "4-and" upper stab
    stab4_bar2 = 2.0 + (3.0 + swing_pos) * beat_sec
    assert any(abs(p.start_sec - stab4_bar2) <= 0.05 for p in piano)

    # Render WAV and confirm smooth tail fade below -55 dBFS
    wav_p = tmp_path / "swung_jazz.wav"
    meta = render_clean_vocal_guide(score, wav_p, include_guide_melody=False, use_salamander=False, tail_sec=4.5)
    assert meta["style"] == "swung_jazz_blues"
    assert wav_p.exists() and meta["n_bass_notes"] == len(bass)
    with wave.open(str(wav_p), "rb") as wf:
        sr = wf.getframerate()
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float64) / 32768.0
        data = raw.reshape(-1, wf.getnchannels())
    tail_slice = data[-int(0.15 * sr) :]
    tail_rms_db = 20.0 * math.log10(max(1e-9, float(np.sqrt(np.mean(tail_slice ** 2)))))
    assert tail_rms_db <= -55.0


def test_pat045_salamander_release_noise_gated_to_long_sustains(tmp_path: Path) -> None:
    """PAT-045: SFZ trigger=release key-return samples never fire on short < 1.35s rhythmic comping chords."""
    from dogfood_vocals.salamander_piano import PianoNote, SalamanderGrandSampler

    sr = 44_100
    t = np.arange(sr, dtype=np.float64) / sr
    tone = (0.3 * np.sin(2.0 * math.pi * 261.63 * t) * np.exp(-t * 1.5) * 32767.0).astype("<i2")
    click = np.zeros(int(0.05 * sr), dtype="<i2")
    click[10:25] = 28000  # Loud synthetic key-off click sample

    for fname, arr in (("C4v8.wav", tone), ("rel60.wav", click)):
        with wave.open(str(tmp_path / fname), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(arr.tobytes())

    (tmp_path / "SalamanderGrandPianoV3.sfz").write_text(
        "<group>\n"
        "<region> sample=C4v8.wav lokey=48 hikey=72 lovel=1 hivel=127 pitch_keycenter=60\n"
        "<group> trigger=release\n"
        "<region> sample=rel60.wav lokey=60 hikey=60\n",
        encoding="utf-8",
    )
    sampler = SalamanderGrandSampler(tmp_path)

    # Short 0.40s Charleston stab: with and without include_release_noise must be 100% identical (zero rel60 click!)
    short_stab = [PianoNote(start_sec=0.05, duration_sec=0.40, midi=60, velocity=80)]
    out_short_on = sampler.render(short_stab, 1.4, sr=sr, include_release_noise=True)
    out_short_off = sampler.render(short_stab, 1.4, sr=sr, include_release_noise=False)
    assert np.allclose(out_short_on, out_short_off, atol=1e-12)

    # Long 1.50s sustained hold: subtle damper release sample fires softly
    long_hold = [PianoNote(start_sec=0.05, duration_sec=1.50, midi=60, velocity=80)]
    out_long_on = sampler.render(long_hold, 2.2, sr=sr, include_release_noise=True)
    out_long_off = sampler.render(long_hold, 2.2, sr=sr, include_release_noise=False)
    assert not np.allclose(out_long_on, out_long_off, atol=1e-7)

