"""10-Variable Empirical Vocal Shape Profiler & Two-Gate Biomechanical Corridor for vocal-critic.

Implements the AI Studio-validated vocology extraction architecture:
  1. Pre-Ingestion 4-Gate Quality Classifier (f995 bandwidth, segmented SNR, dryness dip, wow/flutter)
  2. Local-Tonic-Adaptive 5 ms (200 Hz) Acoustic Frame Extractor across all 10 coupled variables:
       V1. Delta-F0 micro-contour (cents vs local tonic & canonical New Britain scale degrees)
       V2. Demodulated Vibrato envelope (Hilbert 4.2-8.2 Hz extent A_vib in cents, rate f_vib in Hz, onset delay ms)
       V3. Subglottal Dynamic Swell (300-3000 Hz vowel-band RMS dB relative to verse 95th-pct peak)
       V4. P-Center Agogic Rubato r_k, Pre-Beat Consonant Lead-In (ms), & Diphthong Hold Ratio u_glide
       V5. Formant-Corrected Voice Source H1*-H2* (Iseli-Alwan) & Spectral Tilt alpha-ratio (1-5k vs 50-1k Hz)
       V6. Aerodynamics: Smoothed Cepstral Peak Prominence (CPPS dB) & Inter-Phrase Inspiratory Breath Events
       V7. Consonant-to-Vowel Intensity Ratio (CVR dB) & 4-12 kHz Fricative/Burst Energy
       V8. Vowel Formant Trajectories F1(t), F2(t) via 11 kHz LPC root tracking
       V9. Split Singer's Ring (2.4-3.4 kHz) vs Metallic Vocoder Glare (3.6-6.0 kHz) + Vibrato-Coupled Shimmer
       V10. Phonation Onset Rise Time (-20 dB -> -3 dB, ms) & Post-Breath Glottal Closure Gap (ms)
  3. P-Center Piecewise-Linear Projection onto Canonical 16-Bar 3/4 Score Phase phi in [0, 48] beats
  4. Two-Gate Biomechanical Scoring:
       Gate A: Universal Human Invariants (RMS-vs-Tilt covariance, micro-pitch drift, CVR floor, glare ceiling)
       Gate B: Style-Archetype Trajectory Fit ('folk_hymn' | 'gospel_soul' | 'lyric_classical')
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, hilbert, resample_poly, savgol_filter, sosfilt, sosfiltfilt

from .physics import AudioFeatureBundle, extract_f0_10ms, extract_f0_yin_10ms, read_wav_mono

HOP_SEC = 0.005  # 5 ms = 200 Hz frame rate

# Canonical 16-bar 3/4 'New Britain' (Amazing Grace) 28-syllable stanza template:
# (syllable_label, canonical_beat_in_0_48, canonical_dur_beats, scale_degree_semitones_from_tonic, is_content_hold, has_coda_consonant)
NEW_BRITAIN_CANONICAL_STANZA: tuple[tuple[str, float, float, int, bool, bool], ...] = (
    # Phrase 1: "A - ma - zing grace, how sweet the sound" (pickup at beat -1.0 -> mapped to phi=0..12)
    ("A-",    0.0,  1.0, -5, False, False),
    ("-ma-",  1.0,  2.0,  0, True,  False),
    ("-zing", 3.0,  1.0,  4, False, True),
    ("grace", 4.0,  2.0,  4, True,  True),
    ("how",   6.0,  1.0,  2, False, False),
    ("sweet", 7.0,  2.0,  0, True,  True),
    ("the",   9.0,  1.0, -3, False, False),
    ("sound", 10.0, 2.0, -5, True,  True),
    # Phrase 2: "That saved a wretch like me" (phi=12..24)
    ("That",   12.0, 1.0, -5, False, True),
    ("saved",  13.0, 2.0,  0, True,  True),
    ("a",      15.0, 1.0,  4, False, False),
    ("wretch", 16.0, 2.0,  4, True,  True),
    ("like",   18.0, 1.0,  2, False, True),
    ("me",     19.0, 5.0,  7, True,  False),
    # Phrase 3: "I once was lost, but now am found" (phi=24..36)
    ("I",     24.0, 1.0,  4, False, False),
    ("once",  25.0, 2.0,  7, True,  True),
    ("was",   27.0, 1.0,  4, False, True),
    ("lost",  28.0, 2.0,  0, True,  True),
    ("but",   30.0, 1.0, -5, False, True),
    ("now",   31.0, 2.0, -3, True,  False),
    ("am",    33.0, 1.0,  0, False, True),
    ("found", 34.0, 2.0, -5, True,  True),
    # Phrase 4: "Was blind, but now I see" (phi=36..48)
    ("Was",   36.0, 1.0, -5, False, True),
    ("blind", 37.0, 2.0,  0, True,  True),
    ("but2",  39.0, 1.0,  4, False, True),
    ("now2",  40.0, 2.0,  4, True,  False),
    ("I2",    42.0, 1.0,  2, False, False),
    ("see",   43.0, 5.0,  0, True,  False),
)

STYLE_ARCHETYPES: dict[str, dict[str, tuple[float, float]]] = {
    "folk_hymn": {
        "mean_vib_extent_holds_c": (3.0, 24.0),
        "phrase3_swell_db": (1.2, 6.5),
        "cadence_rubato_stretch": (1.05, 1.55),
        "rms_alpha_corr": (0.32, 0.95),
    },
    "gospel_soul": {
        "mean_vib_extent_holds_c": (14.0, 48.0),
        "phrase3_swell_db": (2.2, 9.5),
        "cadence_rubato_stretch": (1.12, 1.85),
        "rms_alpha_corr": (0.38, 0.96),
    },
    "lyric_classical": {
        "mean_vib_extent_holds_c": (20.0, 60.0),
        "phrase3_swell_db": (1.8, 8.5),
        "cadence_rubato_stretch": (1.08, 1.65),
        "rms_alpha_corr": (0.35, 0.96),
    },
}


@dataclass
class BreathEvent:
    before_phrase_idx: int
    start_sec: float
    end_sec: float
    duration_ms: float
    level_rel_vowel_db: float
    closure_gap_ms: float
    centroid_hz: float


@dataclass
class SyllableShapeRecord:
    index: int
    label: str
    phi_start: float
    phi_end: float
    is_content_hold: bool
    t_c_on_sec: float
    t_v_on_sec: float
    t_end_sec: float
    pre_beat_consonant_ms: float
    realized_dur_sec: float
    rubato_ratio: float
    target_deg_st: int
    scoop_cents: float
    steady_offset_cents: float
    tail_sigh_cents: float
    vib_delay_ms: float
    vib_mean_extent_c: float
    vib_mean_rate_hz: float
    rms_peak_rel_db: float
    cvr_onset_db: float
    cvr_coda_db: float | None
    diphthong_hold_frac: float
    onset_rise_ms: float


@dataclass
class VocalShapeProfile:
    schema_version: str = "vocal-shape-profile/v1"
    recording_id: str = ""
    title: str = ""
    tier: str = "tier1_full_physics"  # "tier1_full_physics" | "tier2_pitch_rubato" | "synthetic_render"
    style_archetype: str = "gospel_soul"
    license: str = "Public Domain"
    duration_sec: float = 0.0
    estimated_tonic_midi: float = 60.0
    median_beat_sec: float = 0.75
    gate_a_verdict: str = "PASS"
    gate_b_verdict: str = "PASS"
    overall_human_score_0_100: float = 85.0
    flags: list[str] = field(default_factory=list)
    summary_metrics: dict[str, Any] = field(default_factory=dict)
    # 240-point (0.20 beat resolution across phi in [0, 48]) normalized curves for direct multi-singer overlay
    phi_grid: list[float] = field(default_factory=list)
    grid_curves: dict[str, list[float]] = field(default_factory=dict)
    phase_portraits: dict[str, Any] = field(default_factory=dict)
    syllables: list[SyllableShapeRecord] = field(default_factory=list)
    breaths: list[BreathEvent] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _iseli_alwan_harmonic_correction_db(f_hz: float, f1_hz: float, f2_hz: float, sr: float = 44100.0) -> float:
    """Iseli & Alwan (2004) vocal-tract formant correction for H1* - H2* voice-source estimation."""
    if f_hz <= 20.0:
        return 0.0
    corr = 0.0
    for fk, bk in ((f1_hz, max(60.0, 0.06 * f1_hz + 40.0)), (f2_hz, max(80.0, 0.06 * f2_hz + 50.0))):
        if fk <= 50.0 or fk >= sr * 0.48:
            continue
        r = math.exp(-math.pi * bk / sr)
        w = 2.0 * math.pi * f_hz / sr
        wk = 2.0 * math.pi * fk / sr
        num = 1.0 - 2.0 * r * math.cos(wk) + r * r
        den1 = max(1e-9, 1.0 - 2.0 * r * math.cos(w - wk) + r * r)
        den2 = max(1e-9, 1.0 - 2.0 * r * math.cos(w + wk) + r * r)
        mag_sq = (num * num) / (den1 * den2)
        corr += 10.0 * math.log10(max(1e-9, mag_sq))
    return corr


def _estimate_lpc_f1_f2(seg_11k: np.ndarray, sr_11k: float = 11025.0) -> tuple[float, float]:
    """Pure-NumPy autocorrelation + Levinson-Durbin LPC (order=12) F1/F2 formant estimator."""
    if len(seg_11k) < 128:
        return 500.0, 1500.0
    pre = np.append(seg_11k[0], seg_11k[1:] - 0.97 * seg_11k[:-1]) * np.hamming(len(seg_11k))
    if float(np.sum(pre * pre)) < 1e-12:
        return 500.0, 1500.0
    order = 12
    r = np.correlate(pre, pre, mode="full")[len(pre) - 1 : len(pre) + order]
    if r[0] <= 1e-12:
        return 500.0, 1500.0
    a = np.zeros(order + 1, dtype=np.float64)
    a[0] = 1.0
    e = float(r[0])
    for k in range(1, order + 1):
        lam = -float(np.dot(a[:k], r[k:0:-1])) / max(1e-12, e)
        a_new = a.copy()
        for j in range(1, k):
            a_new[j] = a[j] + lam * a[k - j]
        a_new[k] = lam
        a = a_new
        e *= max(1e-9, 1.0 - lam * lam)
    roots = np.roots(a)
    roots = roots[np.imag(roots) >= 0.01]
    angs = np.arctan2(np.imag(roots), np.real(roots))
    freqs = angs * (sr_11k / (2.0 * math.pi))
    bws = -0.5 * (sr_11k / (2.0 * math.pi)) * np.log(np.maximum(1e-6, np.abs(roots)))
    cands = sorted(float(f) for f, bw in zip(freqs, bws) if 220.0 <= f <= 3600.0 and bw <= 480.0)
    f1 = cands[0] if len(cands) >= 1 else 520.0
    f2_pool = [f for f in cands[1:] if f >= f1 + 220.0]
    f2 = f2_pool[0] if f2_pool else min(3200.0, f1 + 950.0)
    return round(f1, 1), round(f2, 1)


def _frame_cpps_db(mag_db: np.ndarray, sr: int, n_fft: int) -> float:
    """Power-cepstrum prominence (CPPS dB) over 65-420 Hz fundamental quefrency band."""
    cep = np.fft.irfft(mag_db)
    q_lo = max(2, int(math.floor(sr / 420.0)))
    q_hi = min(len(cep) // 2 - 2, int(math.ceil(sr / 65.0)))
    if q_hi <= q_lo + 4:
        return 0.0
    q_idx = np.arange(q_lo, q_hi + 1, dtype=np.float64)
    c_seg = 20.0 * np.log10(np.abs(cep[q_lo : q_hi + 1]) + 1e-9)
    pk_i = int(np.argmax(c_seg))
    # Linear regression baseline across quefrency window
    slope, intercept = np.polyfit(q_idx, c_seg, 1)
    reg_at_pk = slope * q_idx[pk_i] + intercept
    return round(float(c_seg[pk_i] - reg_at_pk), 2)


def extract_10_variable_frames(
    mono: np.ndarray,
    sr: int,
    *,
    use_fcpe: bool = True,
) -> dict[str, np.ndarray]:
    """Extract all 10 coupled acoustic variables on a uniform 5 ms (200 Hz) frame grid."""
    dur_s = len(mono) / float(sr)
    n_fr = max(4, int(math.floor(dur_s / HOP_SEC)))
    t_5ms = np.arange(n_fr, dtype=np.float64) * HOP_SEC

    # 1. F0 at 10 ms -> interpolated onto 5 ms grid
    f0_10 = extract_f0_10ms(mono, sr, use_fcpe=use_fcpe)
    t_10 = np.arange(len(f0_10), dtype=np.float64) * 0.010
    f0_5 = np.zeros(n_fr, dtype=np.float64)
    if len(f0_10) >= 2:
        # Interpolate only across contiguous voiced segments
        v10 = f0_10 > 62.0
        f0_interp = np.interp(t_5ms, t_10, np.where(v10, f0_10, 0.0))
        v5 = np.interp(t_5ms, t_10, v10.astype(np.float64)) >= 0.55
        f0_5 = np.where(v5 & (f0_interp > 62.0), f0_interp, 0.0)

    # 2. Band-filtered envelopes: Vowel (300-3000 Hz), Ring (2.4-3.4 kHz), Glare (3.6-6.0 kHz), Fricative (4-12 kHz)
    nyq = sr * 0.5
    x64 = mono.astype(np.float64)
    v_sig = sosfiltfilt(butter(3, [300.0 / nyq, min(0.95, 3000.0 / nyq)], btype="bandpass", output="sos"), x64)
    ring_sig = sosfiltfilt(butter(3, [2400.0 / nyq, min(0.95, 3400.0 / nyq)], btype="bandpass", output="sos"), x64)
    glare_hi = min(nyq * 0.94, 6000.0)
    if glare_hi > 3700.0:
        glare_sig = sosfiltfilt(butter(3, [3600.0 / nyq, glare_hi / nyq], btype="bandpass", output="sos"), x64)
    else:
        glare_sig = np.zeros_like(x64)
    fric_hi = min(nyq * 0.95, 12000.0)
    if fric_hi > 4200.0:
        fric_sig = sosfiltfilt(butter(3, [4000.0 / nyq, fric_hi / nyq], btype="bandpass", output="sos"), x64)
    else:
        fric_sig = np.zeros_like(x64)

    # Downsampled 11.025 kHz signal for fast LPC F1/F2 tracking
    g11 = math.gcd(11025, sr)
    x11 = resample_poly(x64, 11025 // g11, sr // g11)

    hop_s = max(1, int(round(HOP_SEC * sr)))
    win_s = max(64, int(round(0.025 * sr)))
    n_fft = 2048 if sr <= 48000 else 4096
    hann = np.hanning(n_fft)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    low_mask = (freqs >= 55.0) & (freqs <= 1000.0)
    hi_mask = (freqs > 1000.0) & (freqs <= min(5000.0, nyq - 100.0))

    rms_vowel_db = np.full(n_fr, -80.0, dtype=np.float64)
    rms_broad_db = np.full(n_fr, -80.0, dtype=np.float64)
    ring_db = np.full(n_fr, -80.0, dtype=np.float64)
    glare_db = np.full(n_fr, -80.0, dtype=np.float64)
    fric_db = np.full(n_fr, -80.0, dtype=np.float64)
    alpha_db = np.full(n_fr, -25.0, dtype=np.float64)
    cpps_db = np.zeros(n_fr, dtype=np.float64)
    h1_h2_star = np.zeros(n_fr, dtype=np.float64)
    f1_arr = np.full(n_fr, 500.0, dtype=np.float64)
    f2_arr = np.full(n_fr, 1500.0, dtype=np.float64)
    centroid_hz = np.zeros(n_fr, dtype=np.float64)

    # Compute heavy spectral/LPC/CPPS at 15 ms stride (every 3rd 5ms frame) and linearly interpolate onto 5 ms
    for i in range(n_fr):
        c = i * hop_s
        a0 = max(0, c - win_s // 2)
        a1 = min(len(x64), a0 + win_s)
        if a1 <= a0 + 8:
            continue
        rms_broad_db[i] = 20.0 * math.log10(math.sqrt(float(np.mean(x64[a0:a1] ** 2)) + 1e-16))
        rms_vowel_db[i] = 20.0 * math.log10(math.sqrt(float(np.mean(v_sig[a0:a1] ** 2)) + 1e-16))
        ring_db[i] = 20.0 * math.log10(math.sqrt(float(np.mean(ring_sig[a0:a1] ** 2)) + 1e-16))
        glare_db[i] = 20.0 * math.log10(math.sqrt(float(np.mean(glare_sig[a0:a1] ** 2)) + 1e-16))
        fric_db[i] = 20.0 * math.log10(math.sqrt(float(np.mean(fric_sig[a0:a1] ** 2)) + 1e-16))

        if i % 3 == 0:
            s0 = max(0, c - n_fft // 2)
            seg = x64[s0 : s0 + n_fft]
            if len(seg) < n_fft:
                seg = np.pad(seg, (0, n_fft - len(seg)))
            spec = np.abs(np.fft.rfft(seg * hann)) + 1e-12
            p_spec = spec * spec
            mag_db = 20.0 * np.log10(spec)
            e_lo = 10.0 * math.log10(float(np.mean(p_spec[low_mask])) + 1e-18)
            e_hi = 10.0 * math.log10(float(np.mean(p_spec[hi_mask])) + 1e-18) if np.any(hi_mask) else -80.0
            alpha_db[i] = e_hi - e_lo
            centroid_hz[i] = float(np.sum(freqs * spec) / np.sum(spec))
            cpps_db[i] = _frame_cpps_db(mag_db, sr, n_fft)

            c11 = int(round(t_5ms[i] * 11025.0))
            w11 = x11[max(0, c11 - 160) : min(len(x11), c11 + 160)]
            f1_v, f2_v = _estimate_lpc_f1_f2(w11)
            f1_arr[i], f2_arr[i] = f1_v, f2_v

            f0_v = f0_5[i]
            if f0_v > 65.0 and 2.0 * f0_v < nyq - 100.0:
                df = sr / float(n_fft)
                b1 = int(round(f0_v / df))
                b2 = int(round(2.0 * f0_v / df))
                h1_raw = float(np.max(mag_db[max(1, b1 - 2) : min(len(mag_db), b1 + 3)]))
                h2_raw = float(np.max(mag_db[max(1, b2 - 2) : min(len(mag_db), b2 + 3)]))
                h1_s = h1_raw - _iseli_alwan_harmonic_correction_db(f0_v, f1_v, f2_v, sr)
                h2_s = h2_raw - _iseli_alwan_harmonic_correction_db(2.0 * f0_v, f1_v, f2_v, sr)
                h1_h2_star[i] = round(h1_s - h2_s, 2)

    # Interpolate 15ms-strided features smoothly across intermediate 5ms frames
    key_idx = np.arange(0, n_fr, 3)
    all_idx = np.arange(n_fr)
    for arr in (alpha_db, cpps_db, h1_h2_star, f1_arr, f2_arr, centroid_hz):
        if len(key_idx) >= 2:
            arr[:] = np.interp(all_idx, key_idx, arr[key_idx])

    # Normalize vowel RMS relative to 95th-percentile voiced vowel peak (= 0 dB reference)
    voiced_mask = f0_5 > 62.0
    ref_db = float(np.percentile(rms_vowel_db[voiced_mask], 95)) if np.any(voiced_mask) else float(np.max(rms_vowel_db))
    rms_rel_db = rms_vowel_db - ref_db
    broad_rel_db = rms_broad_db - ref_db

    # 3. Demodulate Vibrato (4.2-8.2 Hz) vs Macro F0 Trend (250 ms Savitzky-Golay)
    midi_cont = np.where(voiced_mask, 69.0 + 12.0 * np.log2(np.maximum(62.0, f0_5) / 440.0), np.nan)
    # Fill brief unvoiced consonant gaps linearly ONLY for continuous filter conditioning
    valid_i = np.where(voiced_mask)[0]
    vib_ext_c = np.zeros(n_fr, dtype=np.float64)
    vib_rate_hz = np.zeros(n_fr, dtype=np.float64)
    macro_midi = np.full(n_fr, np.nan, dtype=np.float64)
    shimmer_am_db = np.zeros(n_fr, dtype=np.float64)

    if len(valid_i) >= 60:
        filled_m = np.interp(all_idx, valid_i, midi_cont[valid_i])
        sg_win = min(51, (n_fr // 2) * 2 - 1)
        if sg_win >= 11:
            trend_m = savgol_filter(filled_m, window_length=sg_win, polyorder=2)
        else:
            trend_m = filled_m.copy()
        macro_midi = np.where(voiced_mask, trend_m, np.nan)
        resid_c = (filled_m - trend_m) * 100.0
        # Zero-phase 4.2-8.2 Hz bandpass at fs = 200 Hz
        sos_vib = butter(3, [4.2 / 100.0, 8.2 / 100.0], btype="bandpass", output="sos")
        vib_band = sosfiltfilt(sos_vib, resid_c)
        analytic = hilbert(vib_band)
        ext = np.abs(analytic)
        phase = np.unwrap(np.angle(analytic))
        inst_f = np.gradient(phase, HOP_SEC) / (2.0 * math.pi)
        vib_ext_c = np.where(voiced_mask, np.clip(ext, 0.0, 120.0), 0.0)
        vib_rate_hz = np.where(voiced_mask & (ext >= 6.0), np.clip(inst_f, 3.8, 9.0), 0.0)

        # Vibrato-coupled harmonic shimmer in Singer's Ring band (4.2-8.2 Hz AM depth of ring_db)
        ring_filled = np.interp(all_idx, valid_i, ring_db[valid_i])
        shimmer_band = sosfiltfilt(sos_vib, ring_filled)
        shimmer_am_db = np.where(voiced_mask, np.abs(hilbert(shimmer_band)), 0.0)

    return {
        "t_sec": t_5ms,
        "f0_hz": f0_5,
        "midi_raw": midi_cont,
        "macro_midi": macro_midi,
        "vib_extent_c": vib_ext_c,
        "vib_rate_hz": vib_rate_hz,
        "rms_vowel_rel_db": rms_rel_db,
        "rms_broad_rel_db": broad_rel_db,
        "ring_db": ring_db - ref_db,
        "glare_db": glare_db - ref_db,
        "ring_minus_glare_db": ring_db - glare_db,
        "fric_rel_db": fric_db - ref_db,
        "alpha_tilt_db": alpha_db,
        "h1_h2_star_db": h1_h2_star,
        "cpps_db": cpps_db,
        "f1_hz": f1_arr,
        "f2_hz": f2_arr,
        "shimmer_am_db": shimmer_am_db,
        "centroid_hz": centroid_hz,
    }


def _estimate_unaccompanied_tonic_midi(midi_raw: np.ndarray) -> float:
    """Estimate fractional concert tonic MIDI for an unaccompanied Major-Pentatonic New Britain stanza."""
    v = midi_raw[np.isfinite(midi_raw)]
    if len(v) < 20:
        return 60.0
    # Test candidate tonics across [48.0 .. 66.0] in 0.10-semitone steps against New Britain pentatonic {0, 2, 4, 7, 9}
    pent_pcs = np.array([0.0, 2.0, 4.0, 7.0, 9.0])
    # Weight tonic (0), mediant (4), and dominant (7 / -5) heavily since New Britain spends >75% of time on {0, 4, 7}
    best_t = float(np.median(v))
    best_loss = 1e18
    lo_t = float(np.percentile(v, 15))
    hi_t = float(np.percentile(v, 75))
    for cand in np.arange(lo_t - 1.0, hi_t + 1.0, 0.10):
        rel = (v - cand) % 12.0
        dists = np.min(np.abs(rel[:, None] - pent_pcs[None, :]), axis=1)
        dists = np.minimum(dists, 12.0 - np.max(np.abs(rel[:, None] - pent_pcs[None, :]), axis=1))
        # Also check that range relative to tonic sits near New Britain [-5.5 .. +7.8]
        span_pen = float(np.mean(np.maximum(0.0, (cand - 6.2) - v) + np.maximum(0.0, v - (cand + 8.4))))
        loss = float(np.median(dists)) + 0.5 * float(np.mean(dists)) + 1.8 * span_pen
        if loss < best_loss:
            best_loss = loss
            best_t = float(cand)
    return round(best_t, 3)


def _find_best_new_britain_stanza_window(frames: dict[str, np.ndarray]) -> tuple[float, float, float]:
    """Scan a up-to-120s archival/field recording to find the cleanest ~24-52s sung New Britain stanza window (t0, t1, tonic_midi).

    Prevents spoken field-collector introductions (e.g. 'Sung by Seymour Mayo, Allen KY...') from skewing Verse 1 alignment.
    """
    t_arr = frames["t_sec"]
    rms_v = frames["rms_vowel_rel_db"]
    f0 = frames["f0_hz"]
    midi_raw = frames["midi_raw"]
    total_t = float(t_arr[-1]) if len(t_arr) else 0.0
    act_idx = np.where((rms_v > -28.0) & (f0 > 62.0))[0]
    if len(act_idx) < 80 or total_t <= 26.0:
        t0 = float(t_arr[act_idx[0]]) if len(act_idx) else 0.2
        t1 = float(t_arr[act_idx[-1]]) if len(act_idx) else max(2.0, total_t - 0.2)
        i0 = max(0, int(round(t0 / HOP_SEC)))
        i1 = min(len(midi_raw), int(round(t1 / HOP_SEC)))
        return t0, max(t0 + 4.0, t1), _estimate_unaccompanied_tonic_midi(midi_raw[i0:i1])

    # Candidate phrase-onset times following >= 0.35s silence (plus first voiced frame)
    cand_starts = [float(t_arr[act_idx[0]])]
    sil_run = 0
    for ii in range(act_idx[0], act_idx[-1]):
        if rms_v[ii] < -26.5 or f0[ii] < 50.0:
            sil_run += 1
        else:
            if sil_run >= 70:  # >= 350 ms silence gap
                ts = float(t_arr[ii])
                if ts - cand_starts[-1] >= 4.0 and ts + 22.0 <= total_t:
                    cand_starts.append(ts)
            sil_run = 0

    canon_phi = np.array([row[1] + 0.5 * row[2] for row in NEW_BRITAIN_CANONICAL_STANZA], dtype=np.float64) / 48.0
    canon_deg = np.array([float(row[3]) for row in NEW_BRITAIN_CANONICAL_STANZA], dtype=np.float64)

    best_win = (cand_starts[0], min(total_t, cand_starts[0] + 40.0), 60.0)
    best_score = -1e18
    for ts in cand_starts[:10]:
        for dur_cand in (26.0, 32.0, 38.0, 45.0, 52.0):
            te = min(float(t_arr[act_idx[-1]]), ts + dur_cand)
            if te - ts < 20.0:
                continue
            # Snap te to nearest silence pause within ±3.5s
            ja = max(0, int(round((te - 3.5) / HOP_SEC)))
            jb = min(len(rms_v), int(round((te + 3.5) / HOP_SEC)))
            if jb > ja + 20:
                # look for lowest 300ms RMS window
                win_k = 60
                if jb - ja > win_k:
                    csum = np.cumsum(rms_v[ja:jb])
                    wmeans = (csum[win_k:] - csum[:-win_k]) / float(win_k)
                    best_off = int(np.argmin(wmeans))
                    if wmeans[best_off] < -24.0:
                        te = float(t_arr[ja + best_off + 5])
            if te - ts < 18.0:
                continue
            i0 = max(0, int(round(ts / HOP_SEC)))
            i1 = min(len(midi_raw), int(round(te / HOP_SEC)))
            seg_m = midi_raw[i0:i1]
            voiced_frac = float(np.mean(np.isfinite(seg_m)))
            if voiced_frac < 0.38:
                continue
            ton = _estimate_unaccompanied_tonic_midi(seg_m)
            # Sample observed pitch at the 28 normalized phrase centers and measure contour correlation + MAE
            obs_pts = []
            valid_cnt = 0
            for u, deg in zip(canon_phi, canon_deg):
                ic = int(round((ts + u * (te - ts)) / HOP_SEC))
                sl = midi_raw[max(i0, ic - 25) : min(i1, ic + 25)]
                vsl = sl[np.isfinite(sl)]
                if len(vsl) >= 4:
                    obs_pts.append(float(np.median(vsl)) - ton)
                    valid_cnt += 1
                else:
                    obs_pts.append(deg)
            if valid_cnt < 18:
                continue
            obs_arr = np.array(obs_pts, dtype=np.float64)
            corr = float(np.corrcoef(obs_arr, canon_deg)[0, 1]) if np.std(obs_arr) > 0.4 else 0.0
            mae_st = float(np.median(np.abs(obs_arr - canon_deg)))
            sc = corr * 4.0 - mae_st * 1.3 + voiced_frac * 1.2
            if sc > best_score:
                best_score = sc
                best_win = (ts, te, ton)
    return best_win


def _locate_stanza_p_centers(
    frames: dict[str, np.ndarray],
    score: dict[str, Any] | None = None,
    melody_template: str = "new_britain",
) -> tuple[list[tuple[float, float, float]], float, list[int]]:
    """Return list of 28 (t_c_on, t_v_on, t_end) syllable spans + estimated tonic MIDI + target scale degrees."""
    t_arr = frames["t_sec"]
    rms_v = frames["rms_vowel_rel_db"]
    fric = frames["fric_rel_db"]
    f0 = frames["f0_hz"]
    midi_raw = frames["midi_raw"]
    default_degs = [row[3] for row in NEW_BRITAIN_CANONICAL_STANZA]

    # Derivative of smoothed vowel-band dB envelope = P-center onset detector
    sm_rms = savgol_filter(rms_v, 11, 2) if len(rms_v) >= 15 else rms_v
    d_rms = np.gradient(sm_rms, HOP_SEC)

    if melody_template == "calibration_notes":
        # Non-Amazing-Grace Tier-1 studio calibration clip (e.g. VocalSet vibrato / messa_di_voce):
        # Partition active span into 28 equal phase cells and set each cell's target semitone to its local quantized note!
        act_idx = np.where((rms_v > -30.0) & (f0 > 62.0))[0]
        t0 = float(t_arr[act_idx[0]]) if len(act_idx) >= 20 else 0.10
        t1 = float(t_arr[act_idx[-1]]) if len(act_idx) >= 20 else max(1.5, float(t_arr[-1]) - 0.10)
        i0 = max(0, int(round(t0 / HOP_SEC)))
        i1 = min(len(midi_raw), int(round(t1 / HOP_SEC)))
        vm_all = midi_raw[i0:i1][np.isfinite(midi_raw[i0:i1])]
        tonic_m = round(float(np.round(np.median(vm_all))), 3) if len(vm_all) >= 10 else 60.0
        M = len(NEW_BRITAIN_CANONICAL_STANZA)
        edges = np.linspace(t0, max(t0 + 1.4, t1), M + 1)
        spans_cal: list[tuple[float, float, float]] = []
        degs_cal: list[int] = []
        for k in range(M):
            st, en = float(edges[k]), float(edges[k + 1])
            ja = max(0, int(round(st / HOP_SEC)))
            jb = min(len(midi_raw), int(round(en / HOP_SEC)))
            vseg = midi_raw[ja:jb][np.isfinite(midi_raw[ja:jb])]
            deg_k = int(round(float(np.median(vseg)) - tonic_m)) if len(vseg) >= 3 else 0
            degs_cal.append(deg_k)
            ic0 = max(0, ja - 8)
            pre_act = np.where((fric[ic0:ja] > -34.0) | (frames["rms_broad_rel_db"][ic0:ja] > -32.0))[0]
            tc = float(t_arr[ic0 + int(pre_act[0])]) if len(pre_act) > 0 else max(0.0, st - 0.025)
            spans_cal.append((round(min(tc, st), 4), round(st, 4), round(max(st + 0.05, en), 4)))
        return spans_cal, tonic_m, degs_cal

    if score is not None and score.get("phrases"):
        # Use score Verse 1 syllable windows, their exact target scale degrees, and snap each syllable's P-center!
        syls = [s for ph in score["phrases"][:4] for s in ph.get("syllables", [])][:28]
        tonic_m = float(syls[1]["pitch"]) if len(syls) >= 2 else _estimate_unaccompanied_tonic_midi(midi_raw)
        spans: list[tuple[float, float, float]] = []
        score_degs: list[int] = []
        for idx, s in enumerate(syls):
            st = float(s["start_sec"])
            dur = float(s["duration_sec"])
            en = st + dur
            score_degs.append(int(round(float(s["pitch"]) - tonic_m)))
            # Search P-center vowel rise in [st - 0.14, st + 0.22]
            ia = max(0, int(round((st - 0.14) / HOP_SEC)))
            ib = min(len(t_arr) - 1, int(round((st + min(0.24, 0.45 * dur)) / HOP_SEC)))
            if ib > ia + 2:
                pk = ia + int(np.argmax(d_rms[ia:ib]))
                t_von = float(t_arr[pk]) if d_rms[pk] > 12.0 else st
            else:
                t_von = st
            ic0 = max(0, int(round((t_von - 0.130) / HOP_SEC)))
            iv0 = max(ic0, int(round(t_von / HOP_SEC)))
            pre_act = np.where((fric[ic0:iv0] > -34.0) | (frames["rms_broad_rel_db"][ic0:iv0] > -32.0))[0]
            t_con = float(t_arr[ic0 + int(pre_act[0])]) if len(pre_act) > 0 else max(0.0, t_von - 0.035)
            spans.append((round(min(t_con, t_von), 4), round(t_von, 4), round(en, 4)))
        while len(score_degs) < 28:
            idx_pad = len(score_degs)
            score_degs.append(default_degs[idx_pad])
            last_e = spans[-1][2] if spans else 0.5
            spans.append((last_e, last_e + 0.02, last_e + 0.25))
        return spans, round(tonic_m, 3), score_degs

    # Unaccompanied free-tempo human recording: find best 16-bar sung stanza window & align 28 New Britain P-centers!
    t0, t1, tonic_m = _find_best_new_britain_stanza_window(frames)

    # Monotonic dynamic-programming alignment of 28 canonical New Britain syllables onto [t0, t1]
    # combining pitch distance to (tonic_m + deg_st) AND P-center onset slope d_rms!
    M = len(NEW_BRITAIN_CANONICAL_STANZA)
    span_dur = max(6.0, t1 - t0)
    beat_est = span_dur / 48.0
    spans_out: list[tuple[float, float, float]] = []
    v_onsets: list[float] = []
    prev_t = t0
    for k, (_, b_k, db_k, deg_st, _, _) in enumerate(NEW_BRITAIN_CANONICAL_STANZA):
        nom_t = t0 + b_k * beat_est
        # Allow generous ±28% agogic rubato search window while keeping strict monotonicity
        lo_t = max(prev_t + (0.14 if k > 0 else 0.0), nom_t - 2.6 * beat_est)
        hi_t = min(t1 - (M - k) * 0.14, nom_t + 2.8 * beat_est)
        if hi_t <= lo_t + 0.04:
            v_on = max(prev_t + 0.12, nom_t)
        else:
            ja = max(0, int(round(lo_t / HOP_SEC)))
            jb = min(len(t_arr) - 1, int(round(hi_t / HOP_SEC)))
            best_j = ja
            best_sc = -1e9
            tgt_m = tonic_m + float(deg_st)
            hold_f = max(6, int(round(0.55 * db_k * beat_est / HOP_SEC)))
            for j in range(ja, jb + 1, 2):
                seg_m = midi_raw[j : min(len(midi_raw), j + hold_f)]
                vm = seg_m[np.isfinite(seg_m)]
                p_err = abs(float(np.median(vm)) - tgt_m) if len(vm) >= 3 else 3.5
                onset_bonus = float(np.clip(d_rms[j] / 45.0, -0.5, 2.2))
                time_pen = abs(float(t_arr[j]) - nom_t) / max(0.4, 2.2 * beat_est)
                sc = onset_bonus - 0.85 * p_err - 0.55 * time_pen
                if sc > best_sc:
                    best_sc = sc
                    best_j = j
            v_on = float(t_arr[best_j])
        v_onsets.append(v_on)
        prev_t = v_on

    for k in range(M):
        t_von = v_onsets[k]
        if k in (7, 13, 21):  # Phrase-ending cadence notes ("sound", "me", "found") stop at breath silence before pickup!
            next_v = v_onsets[k + 1]
            ia = int(round((t_von + 0.25) / HOP_SEC))
            ib = int(round(max(t_von + 0.30, next_v - 0.08) / HOP_SEC))
            sil = np.where(rms_v[ia:ib] < -25.0)[0]
            t_end = float(t_arr[ia + int(sil[0])]) if len(sil) > 0 else max(t_von + 0.35, next_v - 0.30)
        elif k + 1 < M:
            t_end = max(t_von + 0.10, v_onsets[k + 1] - 0.02)
        else:
            t_end = t1
        ic0 = max(0, int(round((t_von - 0.120) / HOP_SEC)))
        iv0 = max(ic0, int(round(t_von / HOP_SEC)))
        pre_act = np.where((fric[ic0:iv0] > -32.0) | (frames["rms_broad_rel_db"][ic0:iv0] > -30.0))[0]
        t_con = float(t_arr[ic0 + int(pre_act[0])]) if len(pre_act) > 0 else max(0.0, t_von - 0.040)
        spans_out.append((round(min(t_con, t_von), 4), round(t_von, 4), round(max(t_von + 0.08, t_end), 4)))

    # Allow traditional Beat-3 passing variants (1->2->3 vs 1->3->3 on '-zing', 'a', 'but2')
    free_degs = list(default_degs)
    for k_var in (2, 10, 24):
        _, tv, te = spans_out[k_var]
        ja = max(0, int(round(tv / HOP_SEC)))
        jb = min(len(midi_raw), int(round(te / HOP_SEC)))
        vm = midi_raw[ja:jb][np.isfinite(midi_raw[ja:jb])]
        if len(vm) >= 3:
            obs_rel = float(np.median(vm)) - tonic_m
            free_degs[k_var] = 2 if abs(obs_rel - 2.0) < abs(obs_rel - 4.0) else 4

    return spans_out, round(tonic_m, 3), free_degs


def profile_vocal_recording(
    wav_path: Path | str,
    *,
    recording_id: str = "sample",
    title: str = "",
    tier: str = "tier1_full_physics",
    style_archetype: str = "gospel_soul",
    license_tag: str = "Public Domain",
    score: dict[str, Any] | None = None,
    melody_template: str = "new_britain",
    use_fcpe: bool = True,
) -> VocalShapeProfile:
    """Run full 10-variable P-center Vocal Shape Profiling & Two-Gate Biomechanical Corridor Scoring."""
    wp = Path(wav_path)
    mono, sr = read_wav_mono(wp)
    dur_sec = round(len(mono) / float(sr), 2)
    frames = extract_10_variable_frames(mono, sr, use_fcpe=use_fcpe)
    spans, tonic_m, target_degs = _locate_stanza_p_centers(frames, score=score, melody_template=melody_template)

    t_arr = frames["t_sec"]
    midi_raw = frames["midi_raw"]
    vib_ext = frames["vib_extent_c"]
    vib_rate = frames["vib_rate_hz"]
    rms_v = frames["rms_vowel_rel_db"]
    rms_b = frames["rms_broad_rel_db"]
    alpha = frames["alpha_tilt_db"]
    ring_glare = frames["ring_minus_glare_db"]
    glare = frames["glare_db"]
    cpps = frames["cpps_db"]
    f1_a, f2_a = frames["f1_hz"], frames["f2_hz"]
    h1h2 = frames["h1_h2_star_db"]
    shimmer = frames["shimmer_am_db"]
    centroid = frames["centroid_hz"]

    # Median seconds-per-beat across non-cadence syllables
    beat_samples = []
    for k, (_, _, db_k, _, _, _) in enumerate(NEW_BRITAIN_CANONICAL_STANZA):
        if k not in (7, 13, 21, 27) and k + 1 < len(spans):
            dt = spans[k + 1][1] - spans[k][1]
            if dt > 0.08:
                beat_samples.append(dt / max(0.5, db_k))
    med_beat_sec = round(float(np.median(beat_samples)), 4) if beat_samples else 0.75

    # Per-syllable records
    syl_records: list[SyllableShapeRecord] = []
    for k, (lbl, b_k, db_k, _canon_deg_st, is_hold, has_coda) in enumerate(NEW_BRITAIN_CANONICAL_STANZA):
        deg_st = target_degs[k]
        tc, tv, te = spans[k]
        pre_ms = round(max(0.0, (tv - tc) * 1000.0), 1)
        rdur = round(max(0.05, te - tv), 4)
        if k + 1 < len(spans):
            inter_v = max(rdur, spans[k + 1][1] - tv)
            nom_beats = db_k
        else:
            inter_v = rdur
            nom_beats = 2.75
        rk = round(inter_v / max(0.15, nom_beats * med_beat_sec), 3)

        ia = max(0, int(round(tv / HOP_SEC)))
        ib = min(len(t_arr), int(round(te / HOP_SEC)))
        n_f = max(1, ib - ia)
        tgt_m = tonic_m + float(deg_st)

        seg_m = midi_raw[ia:ib]
        vm = seg_m[np.isfinite(seg_m)]
        if len(vm) >= 4:
            k20 = max(1, len(vm) // 5)
            steady_c = round((float(np.median(vm[k20 : max(k20 + 1, len(vm) - k20)])) - tgt_m) * 100.0, 1)
            scoop_c = round((float(vm[0]) - float(np.median(vm[k20 : max(k20 + 1, len(vm) - k20)]))) * 100.0, 1)
            sigh_c = round((float(vm[-1]) - float(np.median(vm[k20 : max(k20 + 1, len(vm) - k20)]))) * 100.0, 1)
        else:
            steady_c, scoop_c, sigh_c = 0.0, 0.0, 0.0

        seg_ve = vib_ext[ia:ib]
        seg_vr = vib_rate[ia:ib]
        bloom_idx = np.where(seg_ve >= 12.0)[0]
        v_delay_ms = round(float(bloom_idx[0]) * HOP_SEC * 1000.0, 1) if len(bloom_idx) > 0 else round(rdur * 1000.0, 1)
        v_ext_mean = round(float(np.mean(seg_ve)), 1) if len(seg_ve) else 0.0
        vr_pos = seg_vr[seg_vr > 3.5]
        v_rate_mean = round(float(np.median(vr_pos)), 2) if len(vr_pos) else 0.0

        v_pk = float(np.max(rms_v[ia:ib])) if ib > ia else -40.0
        ic0 = max(0, int(round(tc / HOP_SEC)))
        c_rms = float(np.mean(rms_b[ic0 : max(ic0 + 1, ia)])) if ia > ic0 else (v_pk - 12.0)
        cvr_on = round(c_rms - v_pk, 2)
        cvr_coda = None
        if has_coda and n_f >= 10:
            # Locate actual acoustic vowel-release boundary within [ia + n_f//3 .. ib] so trailing bar rest doesn't mask coda
            rel_candidates = np.where(rms_v[ia + n_f // 3 : ib] < (v_pk - 15.0))[0]
            rel_i = (ia + n_f // 3 + int(rel_candidates[0])) if len(rel_candidates) > 0 else ib
            coda_slice = frames["fric_rel_db"][max(ia, rel_i - 10) : min(len(rms_b), rel_i + 8)]
            broad_slice = rms_b[max(ia, rel_i - 8) : min(len(rms_b), rel_i + 6)]
            if len(coda_slice) > 0 and len(broad_slice) > 0:
                coda_e = max(float(np.max(coda_slice)) + 4.0, float(np.percentile(broad_slice, 75)))
                cvr_coda = round(coda_e - v_pk, 2)

        # Diphthong nucleus hold ratio: fraction of note before F1+F2 moves > 22% from steady nucleus
        f1_s = f1_a[ia:ib]
        f2_s = f2_a[ia:ib]
        if len(f1_s) >= 8:
            f1_ref = float(np.median(f1_s[1 : max(2, len(f1_s) // 2)]))
            f2_ref = float(np.median(f2_s[1 : max(2, len(f2_s) // 2)]))
            shift_mask = np.where(
                (np.abs(f1_s - f1_ref) / max(200.0, f1_ref) + np.abs(f2_s - f2_ref) / max(600.0, f2_ref)) > 0.28
            )[0]
            late_shifts = [int(x) for x in shift_mask if x >= len(f1_s) // 3]
            diph_frac = round(late_shifts[0] / float(len(f1_s)), 3) if late_shifts else 0.90
        else:
            diph_frac = 0.88

        # Onset rise time (-20 dB -> -3 dB relative to syllable peak)
        seg_rv = rms_v[max(0, ia - 6) : min(len(rms_v), ia + 25)]
        if len(seg_rv) >= 4:
            lo_i = np.where(seg_rv >= v_pk - 20.0)[0]
            hi_i = np.where(seg_rv >= v_pk - 3.0)[0]
            if len(lo_i) and len(hi_i) and hi_i[0] >= lo_i[0]:
                rise_ms = round(float(hi_i[0] - lo_i[0]) * HOP_SEC * 1000.0, 1)
            else:
                rise_ms = 25.0
        else:
            rise_ms = 25.0

        syl_records.append(SyllableShapeRecord(
            index=k, label=lbl, phi_start=b_k, phi_end=b_k + db_k, is_content_hold=is_hold,
            t_c_on_sec=tc, t_v_on_sec=tv, t_end_sec=te,
            pre_beat_consonant_ms=pre_ms, realized_dur_sec=rdur, rubato_ratio=rk,
            target_deg_st=deg_st, scoop_cents=scoop_c, steady_offset_cents=steady_c, tail_sigh_cents=sigh_c,
            vib_delay_ms=v_delay_ms, vib_mean_extent_c=v_ext_mean, vib_mean_rate_hz=v_rate_mean,
            rms_peak_rel_db=round(v_pk, 2), cvr_onset_db=cvr_on, cvr_coda_db=cvr_coda,
            diphthong_hold_frac=diph_frac, onset_rise_ms=rise_ms,
        ))

    # Inter-phrase inspiratory breath detection before Phrases 2, 3, 4 (syllable indices 8, 14, 22)
    breaths: list[BreathEvent] = []
    for ph_i, syl_idx in ((2, 8), (3, 14), (4, 22)):
        prev_end = spans[syl_idx - 1][2]
        next_con = spans[syl_idx][0]
        win_lo = max(0.0, min(prev_end, next_con - 0.65))
        win_hi = max(win_lo + 0.05, next_con)
        ia = max(0, int(round(win_lo / HOP_SEC)))
        ib = min(len(t_arr), int(round(win_hi / HOP_SEC)))
        if ib > ia + 8:
            # Breath frames: unvoiced, broadband level between -44 and -15 dB rel vowel peak, centroid > 1100 Hz
            b_mask = (frames["f0_hz"][ia:ib] < 1.0) & (rms_b[ia:ib] >= -44.0) & (rms_b[ia:ib] <= -14.0) & (centroid[ia:ib] >= 950.0)
            b_idx = np.where(b_mask)[0]
            if len(b_idx) >= 8:  # >= 40 ms audible inspiration
                b0, b1 = ia + int(b_idx[0]), ia + int(b_idx[-1])
                bs, be = float(t_arr[b0]), float(t_arr[b1])
                breaths.append(BreathEvent(
                    before_phrase_idx=ph_i,
                    start_sec=round(bs, 3),
                    end_sec=round(be, 3),
                    duration_ms=round((be - bs) * 1000.0, 1),
                    level_rel_vowel_db=round(float(np.percentile(rms_b[b0 : b1 + 1], 80)), 2),
                    closure_gap_ms=round(max(0.0, (next_con - be) * 1000.0), 1),
                    centroid_hz=round(float(np.mean(centroid[b0 : b1 + 1])), 1),
                ))

    # Project continuous curves onto canonical 240-point Score-Phase grid phi in [0, 48] (step = 0.20 beat)
    phi_grid = np.round(np.linspace(0.0, 48.0, 241), 3)
    anchor_phi = [0.0] + [sr_rec.phi_start for sr_rec in syl_records[1:]] + [48.0]
    anchor_t = [syl_records[0].t_v_on_sec] + [sr_rec.t_v_on_sec for sr_rec in syl_records[1:]] + [syl_records[-1].t_end_sec]
    # Enforce monotonic non-decreasing anchor_t
    for i in range(1, len(anchor_t)):
        if anchor_t[i] <= anchor_t[i - 1]:
            anchor_t[i] = anchor_t[i - 1] + 0.02
    warped_t = np.interp(phi_grid, anchor_phi, anchor_t)

    # Canonical New Britain target MIDI at each phi point
    canon_deg = np.zeros_like(phi_grid)
    rubato_grid = np.ones_like(phi_grid)
    for sr_rec in syl_records:
        mask = (phi_grid >= sr_rec.phi_start) & (phi_grid <= sr_rec.phi_end)
        canon_deg[mask] = float(sr_rec.target_deg_st)
        rubato_grid[mask] = sr_rec.rubato_ratio

    def _sample_at_warped(arr: np.ndarray, fill_nan: float = 0.0) -> list[float]:
        clean = np.where(np.isfinite(arr), arr, fill_nan)
        vals = np.interp(warped_t, t_arr, clean)
        return [round(float(v), 3) for v in vals]

    # Delta-F0 in cents relative to local tonic + canonical scale degree (NaN->0 on rests)
    voiced_f = np.isfinite(midi_raw)
    v_idx = np.where(voiced_f)[0]
    midi_filled = np.interp(t_arr, t_arr[v_idx], midi_raw[v_idx]) if len(v_idx) >= 2 else np.full_like(t_arr, tonic_m)
    midi_interp = np.interp(warped_t, t_arr, midi_filled)
    v_prob = np.interp(warped_t, t_arr, voiced_f.astype(np.float64))
    delta_f0_grid = [
        round(float((midi_interp[i] - (tonic_m + canon_deg[i])) * 100.0), 2) if v_prob[i] >= 0.5 else 0.0
        for i in range(len(phi_grid))
    ]

    grid_curves = {
        "delta_f0_cents": delta_f0_grid,
        "vib_extent_cents": _sample_at_warped(vib_ext),
        "vib_rate_hz": _sample_at_warped(vib_rate),
        "rms_vowel_rel_db": _sample_at_warped(rms_v, -50.0),
        "alpha_tilt_db": _sample_at_warped(alpha, -25.0),
        "ring_minus_glare_db": _sample_at_warped(ring_glare, 0.0),
        "h1_h2_star_db": _sample_at_warped(h1h2, 0.0),
        "cpps_db": _sample_at_warped(cpps, 0.0),
        "shimmer_am_db": _sample_at_warped(shimmer, 0.0),
        "rubato_ratio": [round(float(v), 3) for v in rubato_grid],
    }

    # Phase Portrait 1: Voiced Vowel RMS vs Spectral Tilt alpha-ratio covariance
    s_i0 = max(0, int(round(syl_records[0].t_v_on_sec / HOP_SEC)))
    s_i1 = min(len(t_arr), int(round(syl_records[-1].t_end_sec / HOP_SEC)))
    vmask = (frames["f0_hz"][s_i0:s_i1] > 62.0) & (rms_v[s_i0:s_i1] > -24.0)
    if int(np.sum(vmask)) >= 20:
        rv_sub = rms_v[s_i0:s_i1][vmask]
        al_sub = alpha[s_i0:s_i1][vmask]
        rms_alpha_corr = round(float(np.corrcoef(rv_sub, al_sub)[0, 1]), 3) if np.std(rv_sub) > 0.2 and np.std(al_sub) > 0.2 else 0.0
        # Subsample 80 points for scatter phase portrait
        step_p = max(1, len(rv_sub) // 80)
        scatter_rms_tilt = [[round(float(rv_sub[i]), 2), round(float(al_sub[i]), 2)] for i in range(0, len(rv_sub), step_p)]
    else:
        rms_alpha_corr = 0.0
        scatter_rms_tilt = []

    # Phase Portrait 2: Normalized Elapsed Note % (0..100%) vs Mean Vibrato Extent on Content Holds
    hold_arch = np.zeros(21, dtype=np.float64)
    hold_cnt = 0
    intra_stds: list[float] = []
    if melody_template == "calibration_notes":
        # Segment contiguous voiced holds (>= 0.45s where frame-to-frame pitch steps < 1.2 st) directly from midi_raw!
        v_runs: list[tuple[int, int]] = []
        run_s = None
        for idx_f in range(s_i0, s_i1):
            if np.isfinite(midi_raw[idx_f]) and rms_v[idx_f] > -28.0:
                if run_s is None:
                    run_s = idx_f
                elif abs(float(midi_raw[idx_f]) - float(midi_raw[idx_f - 1])) > 1.15:
                    if idx_f - run_s >= 90:  # >= 0.45s
                        v_runs.append((run_s, idx_f))
                    run_s = idx_f
            else:
                if run_s is not None and idx_f - run_s >= 90:
                    v_runs.append((run_s, idx_f))
                run_s = None
        if run_s is not None and s_i1 - run_s >= 90:
            v_runs.append((run_s, s_i1))
        for ha, hb in v_runs:
            u_src = np.linspace(0.0, 1.0, hb - ha)
            hold_arch += np.interp(np.linspace(0.0, 1.0, 21), u_src, vib_ext[ha:hb])
            hold_cnt += 1
            svm = midi_raw[ha:hb][np.isfinite(midi_raw[ha:hb])]
            if len(svm) >= 15:
                trim = max(1, int(round(0.12 * len(svm))))
                core_vm = svm[trim : len(svm) - trim]
                if len(core_vm) >= 15:
                    # Detrend slow stepwise scale movement (>350ms) so std measures true vibrato + micro-drift
                    win_sg = min(71, (len(core_vm) // 2) * 2 - 1)
                    if win_sg >= 11:
                        core_vm = core_vm - savgol_filter(core_vm, win_sg, 1)
                    q75, q25 = np.percentile(core_vm, [75, 25])
                    intra_stds.append(float(q75 - q25) * 74.13)
    else:
        for sr_rec in syl_records:
            if sr_rec.is_content_hold and sr_rec.realized_dur_sec >= 0.55:
                ha = max(0, int(round(sr_rec.t_v_on_sec / HOP_SEC)))
                hb = min(len(vib_ext), int(round(sr_rec.t_end_sec / HOP_SEC)))
                if hb - ha >= 12:
                    u_src = np.linspace(0.0, 1.0, hb - ha)
                    hold_arch += np.interp(np.linspace(0.0, 1.0, 21), u_src, vib_ext[ha:hb])
                    hold_cnt += 1
                    sm = midi_raw[ha:hb]
                    svm = sm[np.isfinite(sm)]
                    if len(svm) >= 10:
                        trim = max(1, int(round(0.16 * len(svm))))
                        core_vm = svm[trim : len(svm) - trim]
                        if len(core_vm) >= 6:
                            if tier == "tier2_pitch_rubato" and len(core_vm) >= 15:
                                # Remove intentional slow folk melisma slope so std reflects vibrato/micro-drift
                                core_vm = core_vm - savgol_filter(core_vm, min(15, (len(core_vm) // 2) * 2 - 1), 1)
                            q75, q25 = np.percentile(core_vm, [75, 25])
                            intra_stds.append(float(q75 - q25) * 74.13)
    vib_bloom_curve = [round(float(x / max(1, hold_cnt)), 2) for x in hold_arch]
    intra_note_std_c = round(float(np.median(intra_stds)), 2) if intra_stds else 0.0

    # Macro Phrase-3 Swell (Phrase 3 peak RMS minus Phrase 1/4 mean peak RMS)
    p1_rms = float(np.mean([s.rms_peak_rel_db for s in syl_records[0:8] if s.is_content_hold]))
    p3_rms = float(np.max([s.rms_peak_rel_db for s in syl_records[14:22] if s.is_content_hold]))
    p4_rms = float(np.mean([s.rms_peak_rel_db for s in syl_records[22:28] if s.is_content_hold]))
    phrase3_swell_db = round(p3_rms - 0.5 * (p1_rms + p4_rms), 2)

    cad_stretch = round(float(np.mean([syl_records[i].rubato_ratio for i in (7, 13, 21, 27)])), 3)
    hold_vib_mean_c = round(float(np.mean([s.vib_mean_extent_c for s in syl_records if s.is_content_hold])), 2)
    coda_cvrs = [s.cvr_coda_db for s in syl_records if s.cvr_coda_db is not None]
    cvr_p10_db = round(float(np.percentile(coda_cvrs, 10)), 2) if coda_cvrs else -15.0
    mean_ring_minus_glare = round(float(np.mean(ring_glare[s_i0:s_i1][vmask])), 2) if int(np.sum(vmask)) >= 10 else 0.0
    mean_glare_rel = round(float(np.mean(glare[s_i0:s_i1][vmask])), 2) if int(np.sum(vmask)) >= 10 else -30.0
    mean_shimmer_db = round(float(np.mean(shimmer[s_i0:s_i1][vmask])), 3) if int(np.sum(vmask)) >= 10 else 0.0

    # Two-Gate Biomechanical Evaluation
    flags: list[str] = []
    is_tier2 = (tier == "tier2_pitch_rubato")
    if not is_tier2 and rms_alpha_corr < 0.25:
        flags.append("UNCOUPLED_STATIC_TIMBRE_TILT")
    if intra_note_std_c < 3.2:
        flags.append("ROBOTIC_DEAD_FLAT_PITCH")
    elif not is_tier2 and intra_note_std_c > 48.0:
        flags.append("UNSTABLE_PITCH_WOBBLE")
    if not is_tier2 and cvr_p10_db < -27.5:
        flags.append("DROPPED_CODA_CONSONANTS")
    if not is_tier2 and mean_glare_rel > -28.0 and mean_ring_minus_glare < -4.5:
        flags.append("METALLIC_VOCODER_GLARE_DOMINANCE")
    if hold_cnt >= 3 and vib_bloom_curve[1] > 0.85 * max(1.0, max(vib_bloom_curve)) and hold_vib_mean_c > 12.0:
        flags.append("SYNTHETIC_TOPHAT_LFO_VIBRATO")

    gate_a = "FAIL" if any(f in flags for f in ("ROBOTIC_DEAD_FLAT_PITCH", "UNSTABLE_PITCH_WOBBLE", "DROPPED_CODA_CONSONANTS", "METALLIC_VOCODER_GLARE_DOMINANCE")) else ("WARN" if flags else "PASS")

    arch = STYLE_ARCHETYPES.get(style_archetype, STYLE_ARCHETYPES["gospel_soul"])
    arch_misses = 0
    for m_key, m_val in (
        ("mean_vib_extent_holds_c", hold_vib_mean_c),
        ("phrase3_swell_db", phrase3_swell_db),
        ("cadence_rubato_stretch", cad_stretch),
    ):
        lo_b, hi_b = arch[m_key]
        if m_val < lo_b or m_val > hi_b:
            arch_misses += 1
    gate_b = "PASS" if arch_misses == 0 else ("WARN" if arch_misses == 1 else "FAIL")

    human_score = round(
        max(
            0.0,
            min(
                100.0,
                88.0
                + min(8.0, max(-14.0, (rms_alpha_corr - 0.30) * 18.0))
                + (4.0 if len(breaths) >= 1 else -4.0)
                - (24.0 if "ROBOTIC_DEAD_FLAT_PITCH" in flags else 0.0)
                - (18.0 if "DROPPED_CODA_CONSONANTS" in flags else 0.0)
                - (16.0 if "METALLIC_VOCODER_GLARE_DOMINANCE" in flags else 0.0)
                - (12.0 if "UNCOUPLED_STATIC_TIMBRE_TILT" in flags else 0.0)
                - (10.0 if "SYNTHETIC_TOPHAT_LFO_VIBRATO" in flags else 0.0)
                - arch_misses * 6.0,
            ),
        ),
        1,
    )

    return VocalShapeProfile(
        recording_id=recording_id,
        title=title or wp.stem,
        tier=tier,
        style_archetype=style_archetype,
        license=license_tag,
        duration_sec=dur_sec,
        estimated_tonic_midi=tonic_m,
        median_beat_sec=med_beat_sec,
        gate_a_verdict=gate_a,
        gate_b_verdict=gate_b,
        overall_human_score_0_100=human_score,
        flags=flags,
        summary_metrics={
            "intra_note_pitch_std_c": intra_note_std_c,
            "mean_vib_extent_holds_c": hold_vib_mean_c,
            "rms_alpha_corr": rms_alpha_corr,
            "phrase3_swell_db": phrase3_swell_db,
            "cadence_rubato_stretch": cad_stretch,
            "cvr_coda_p10_db": cvr_p10_db,
            "mean_ring_minus_glare_db": mean_ring_minus_glare,
            "mean_glare_rel_vowel_db": mean_glare_rel,
            "mean_shimmer_am_db": mean_shimmer_db,
            "breath_count": len(breaths),
            "mean_pre_beat_consonant_ms": round(float(np.mean([s.pre_beat_consonant_ms for s in syl_records])), 1),
            "mean_diphthong_hold_frac": round(float(np.mean([s.diphthong_hold_frac for s in syl_records if s.is_content_hold])), 3),
        },
        phi_grid=[float(x) for x in phi_grid],
        grid_curves=grid_curves,
        phase_portraits={
            "rms_vs_alpha_scatter": scatter_rms_tilt,
            "vibrato_bloom_arch_pct": vib_bloom_curve,
            "coda_cvr_values_db": coda_cvrs,
        },
        syllables=syl_records,
        breaths=breaths,
    )


def _empty_scat_shape_report(*, archival_bandlimit: bool = True) -> dict[str, Any]:
    return {
        "schema_version": "vocal-critic-scat-shape/v1",
        "archival_bandlimit": bool(archival_bandlimit),
        "onset_count": 0,
        "syllable_rate_hz": 0.0,
        "median_ioi_sec": 0.0,
        "swing_bounce_ratio": 1.0,
        "percussive_crest_db": 0.0,
        "staccato_pocket_ratio": 0.0,
        "blue_scoop_count": 0,
        "median_blue_scoop_cents": 0.0,
        "falloff_count": 0,
        "median_falloff_cents": 0.0,
        "catch_breath_count": 0,
        "median_catch_breath_sec": 0.0,
        "voiced_pitch_lock_ratio": 0.0,
        "verdict": "SILENT_OR_TOO_SHORT",
    }


def profile_acapella_scat_shape(
    vocal_wav: str | Path | np.ndarray,
    sr: int = 44100,
    *,
    f0_10ms: np.ndarray | None = None,
    use_fcpe: bool = False,
    archival_bandlimit: bool = True,
    features: AudioFeatureBundle | None = None,
) -> dict[str, Any]:
    """Profile a cappella & scat groove/inflection shape at 10 ms frame resolution."""
    if features is not None:
        sr_eff = int(features.sr)
        x = np.asarray(features.audio, dtype=np.float64).reshape(-1)
    elif isinstance(vocal_wav, (str, Path)):
        mono, sr_loaded = read_wav_mono(vocal_wav)
        sr_eff = int(sr_loaded)
        x = np.asarray(mono, dtype=np.float64).reshape(-1)
    else:
        sr_eff = int(sr)
        arr = np.asarray(vocal_wav, dtype=np.float64)
        if arr.ndim == 0:
            return _empty_scat_shape_report(archival_bandlimit=archival_bandlimit)
        if arr.ndim == 2:
            x = np.mean(arr, axis=1) if arr.shape[1] <= 8 else np.mean(arr, axis=0)
        else:
            x = arr.reshape(-1)

    if sr_eff <= 0 or x.size < max(1, int(0.15 * sr_eff)):
        return _empty_scat_shape_report(archival_bandlimit=archival_bandlimit)
    if float(np.max(np.abs(x))) < 1e-4:
        return _empty_scat_shape_report(archival_bandlimit=archival_bandlimit)

    bandlimited = bool(archival_bandlimit and sr_eff >= 8000)
    if bandlimited:
        nyq = 0.5 * float(sr_eff)
        sos_bp = butter(3, [110.0 / nyq, min(0.94, 3000.0 / nyq)], btype="bandpass", output="sos")
        x_eval = np.asarray(sosfiltfilt(sos_bp, x), dtype=np.float64)
        if float(np.max(np.abs(x_eval))) < 1e-4:
            return _empty_scat_shape_report(archival_bandlimit=archival_bandlimit)
    else:
        x_eval = x

    hop = max(1, int(round(sr_eff * 0.010)))
    win = max(hop, int(round(sr_eff * 0.025)))
    n_frames = max(0, (x_eval.size - hop) // hop + 1)
    if n_frames < 15:
        return _empty_scat_shape_report(archival_bandlimit=archival_bandlimit)

    db_10ms = np.empty(n_frames, dtype=np.float64)
    for i in range(n_frames):
        i0 = i * hop
        i1 = min(x_eval.size, i0 + win)
        seg = x_eval[i0:i1]
        rms = math.sqrt(float(np.mean(seg * seg)) + 1e-12)
        db_10ms[i] = 20.0 * math.log10(max(rms, 1e-6))

    active_mask = db_10ms > -55.0
    if int(np.sum(active_mask)) < 3:
        return _empty_scat_shape_report(archival_bandlimit=archival_bandlimit)

    active_p50_db = float(np.percentile(db_10ms[active_mask], 50))
    active_voiced_mask = db_10ms > (active_p50_db - 8.0)

    if f0_10ms is not None:
        raw_f0 = np.asarray(f0_10ms, dtype=np.float64).reshape(-1)
    elif features is not None:
        raw_f0 = np.asarray(
            features.get_f0_10ms(
                use_fcpe=use_fcpe,
                archival_bandlimit=archival_bandlimit,
                bandlimited_audio=x_eval if bandlimited else None,
            ),
            dtype=np.float64,
        ).reshape(-1)
    elif not use_fcpe:
        raw_f0 = np.asarray(extract_f0_yin_10ms(x_eval, sr_eff), dtype=np.float64).reshape(-1)
    else:
        raw_f0 = np.asarray(extract_f0_10ms(x_eval, sr_eff, use_fcpe=True), dtype=np.float64).reshape(-1)

    f0_arr = np.zeros(n_frames, dtype=np.float64)
    copy_n = min(n_frames, raw_f0.size)
    if copy_n > 0:
        f0_arr[:copy_n] = np.nan_to_num(raw_f0[:copy_n], nan=0.0, posinf=0.0, neginf=0.0)

    active_denom = int(np.sum(active_voiced_mask))
    if active_denom > 0:
        voiced_pitch_lock_ratio = float(
            np.sum(active_voiced_mask & (f0_arr > 75.0)) / float(active_denom)
        )
    else:
        voiced_pitch_lock_ratio = 0.0

    # Smoothed 10 ms positive log-energy novelty onset detection
    kernel = np.array([0.25, 0.5, 0.25], dtype=np.float64)
    padded = np.pad(db_10ms, (1, 1), mode="edge")
    smooth_db = np.convolve(padded, kernel, mode="valid")
    novelty = np.maximum(0.0, np.diff(smooth_db))

    peak_thresh_db = max(-42.0, active_p50_db - 10.0)
    nov_max = float(np.max(novelty)) if novelty.size > 0 else 0.0
    nov_thresh = max(1.8, 0.25 * nov_max)

    candidates: list[tuple[float, int]] = []
    for i in range(1, max(1, novelty.size - 1)):
        nv = float(novelty[i])
        if nv < nov_thresh:
            continue
        if nv < float(novelty[i - 1]) or nv < float(novelty[i + 1]):
            continue
        w_end = min(n_frames, i + 8)
        if float(np.max(db_10ms[i:w_end])) <= peak_thresh_db:
            continue
        candidates.append((nv, i))

    # Also consider index 0 if signal starts abruptly active
    if novelty.size > 0 and float(db_10ms[0]) > peak_thresh_db and float(novelty[0]) < nov_thresh:
        candidates.append((nov_thresh, 0))

    # Greedy NMS enforcing >= 110 ms (11 frames) minimum inter-onset distance
    candidates.sort(key=lambda item: (-item[0], item[1]))
    chosen: list[int] = []
    for _, idx in candidates:
        if all(abs(idx - prev) >= 11 for prev in chosen):
            chosen.append(idx)
    onsets = sorted(chosen)
    onset_count = len(onsets)

    if onset_count >= 2:
        active_span_sec = max(0.01, (onsets[-1] - onsets[0] + 10) * 0.010)
    else:
        active_span_sec = max(0.01, x.size / float(sr_eff))
    syllable_rate_hz = float(onset_count) / active_span_sec

    iois = np.diff(onsets) * 0.010 if onset_count >= 2 else np.zeros(0, dtype=np.float64)
    median_ioi_sec = float(np.median(iois)) if iois.size > 0 else 0.0

    swing_ratios: list[float] = []
    for i in range(max(0, iois.size - 1)):
        a, b = float(iois[i]), float(iois[i + 1])
        if a < 0.90 and b < 0.90:
            swing_ratios.append(max(a, b) / max(0.05, min(a, b)))
    swing_bounce_ratio = float(np.median(swing_ratios)) if swing_ratios else 1.0

    crests: list[float] = []
    pocket_hits = 0
    pocket_total = 0
    for idx, o in enumerate(onsets):
        next_o = onsets[idx + 1] if idx + 1 < onset_count else n_frames
        win_end = min(next_o, o + 28, n_frames)
        if win_end - o >= 2:
            seg_db = db_10ms[o:win_end]
            crests.append(float(np.max(seg_db) - np.mean(seg_db)))
        if idx + 1 < onset_count:
            ioi_s = (next_o - o) * 0.010
            if ioi_s < 0.90 and (next_o - o) >= 4:
                seg_ioi = db_10ms[o:next_o]
                atk_end = min(seg_ioi.size, 10)
                tail_start = max(1, seg_ioi.size // 3)
                atk_peak = float(np.max(seg_ioi[:atk_end]))
                tail_min = float(np.min(seg_ioi[tail_start:]))
                pocket_total += 1
                if (atk_peak - tail_min) >= 4.5:
                    pocket_hits += 1

    percussive_crest_db = float(np.median(crests)) if crests else 0.0
    staccato_pocket_ratio = float(pocket_hits) / float(pocket_total) if pocket_total > 0 else 0.0

    # Blue-note upward pitch scoops (+35..+160 cents within 30..110 ms after voiced onset)
    scoops: list[float] = []
    for o in onsets:
        search_end = min(n_frames, o + 8)
        voiced_rel = np.where(f0_arr[o:search_end] > 75.0)[0]
        if voiced_rel.size == 0:
            continue
        v0 = o + int(voiced_rel[0])
        t0 = v0 + 3
        t1 = min(n_frames, v0 + 12)
        if t1 <= t0:
            continue
        f_start = float(f0_arr[v0])
        f_post = f0_arr[t0:t1]
        f_post_v = f_post[f_post > 75.0]
        if f_post_v.size == 0 or f_start <= 75.0:
            continue
        f_target = float(np.median(f_post_v))
        rise_cents = 1200.0 * math.log2(f_target / f_start)
        if 35.0 <= rise_cents <= 160.0:
            scoops.append(rise_cents)

    blue_scoop_count = len(scoops)
    median_blue_scoop_cents = float(np.median(scoops)) if scoops else 0.0

    # Phrase/note-tail downward jazz fall-offs (80..450 cents over final 80..240 ms before unvoiced gap)
    falloffs: list[float] = []
    in_run = False
    run_start = 0
    for i in range(n_frames + 1):
        is_v = i < n_frames and f0_arr[i] > 75.0
        if is_v and not in_run:
            in_run = True
            run_start = i
        elif not is_v and in_run:
            in_run = False
            run_end = i
            run_len = run_end - run_start
            # Must precede an unvoiced gap of >= 3 frames (or end of clip)
            gap_ok = (run_end >= n_frames - 2) or (
                run_end + 3 <= n_frames and bool(np.all(f0_arr[run_end : run_end + 3] <= 75.0))
            )
            if run_len >= 10 and gap_ok:
                tail_start = max(run_start, run_end - 24)
                base_end = max(tail_start + 2, run_end - 8)
                end_start = max(run_start, run_end - 3)
                base_vals = f0_arr[tail_start:base_end]
                base_vals = base_vals[base_vals > 75.0]
                end_vals = f0_arr[end_start:run_end]
                end_vals = end_vals[end_vals > 75.0]
                if base_vals.size > 0 and end_vals.size > 0:
                    f_base = float(np.median(base_vals))
                    f_end = float(np.min(end_vals))
                    if f_end > 75.0 and f_base > f_end:
                        drop_cents = 1200.0 * math.log2(f_base / f_end)
                        if 80.0 <= drop_cents <= 450.0:
                            falloffs.append(drop_cents)

    falloff_count = len(falloffs)
    median_falloff_cents = float(np.median(falloffs)) if falloffs else 0.0

    # Quick rhythmic inter-phrase catch-breaths in [0.12, 0.42] s where energy dips >= 14 dB below active p50
    dip_thresh_db = active_p50_db - 14.0
    is_dip = db_10ms <= dip_thresh_db
    catch_breaths: list[float] = []
    i = 0
    while i < n_frames:
        if is_dip[i]:
            j = i
            while j < n_frames and is_dip[j]:
                j += 1
            if i > 0 and j < n_frames:
                dur_sec = (j - i) * 0.010
                if 0.12 <= dur_sec <= 0.42:
                    catch_breaths.append(dur_sec)
            i = j
        else:
            i += 1

    catch_breath_count = len(catch_breaths)
    median_catch_breath_sec = float(np.median(catch_breaths)) if catch_breaths else 0.0

    if onset_count >= 6 and voiced_pitch_lock_ratio >= 0.45 and (
        swing_bounce_ratio >= 1.22 or staccato_pocket_ratio >= 0.25 or blue_scoop_count >= 2
    ):
        verdict = "SWING_SCAT_GROOVE"
    elif onset_count >= 4 and voiced_pitch_lock_ratio >= 0.45:
        verdict = "LYRIC_A_CAPPELLA"
    elif onset_count >= 6 and voiced_pitch_lock_ratio < 0.45:
        verdict = "UNPITCHED_SPEECH_PATTER"
    else:
        verdict = "SILENT_OR_TOO_SHORT"

    return {
        "schema_version": "vocal-critic-scat-shape/v1",
        "archival_bandlimit": bool(archival_bandlimit),
        "onset_count": int(onset_count),
        "syllable_rate_hz": round(syllable_rate_hz, 3),
        "median_ioi_sec": round(median_ioi_sec, 3),
        "swing_bounce_ratio": round(swing_bounce_ratio, 3),
        "percussive_crest_db": round(percussive_crest_db, 2),
        "staccato_pocket_ratio": round(staccato_pocket_ratio, 3),
        "blue_scoop_count": int(blue_scoop_count),
        "median_blue_scoop_cents": round(median_blue_scoop_cents, 1),
        "falloff_count": int(falloff_count),
        "median_falloff_cents": round(median_falloff_cents, 1),
        "catch_breath_count": int(catch_breath_count),
        "median_catch_breath_sec": round(median_catch_breath_sec, 3),
        "voiced_pitch_lock_ratio": round(voiced_pitch_lock_ratio, 3),
        "verdict": verdict,
    }
