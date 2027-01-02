"""5-Gate White-Box Acoustic Hiccup & Glitch Forensics (`vocal-critic glitch-scan`).

Detects and pinpoints stochastic neural singing synthesis & voice-conversion artifacts
to the exact millisecond and syllable before human audition:

  1. Gate 1 (`v_notch_hiccup`): Mid-note 120–3500 Hz sub-band log-energy symmetric V-notch
     (> 9.0 dB FAIL, > 6.5 dB WARN over 30–60 ms inside active vowel holds, excluding
     scheduled syllable/consonant transitions ±45 ms).
  2. Gate 2 (`lpc_click`): Vectorized order-12 Levinson-Durbin LPC prediction residual
     whitening (|e[n]| / sigma_MAD > 11.0 with |e[n]| > 0.015, or boundary jump |dy| > 0.08
     out of < -35 dBFS silence).
  3. Gate 3 (`orphan_chirp`): Pre-onset / post-offset orphan micro-islands (15–130 ms energy
     islands > -46 dBFS in inter-phrase silence, or voiced F0 pre-chirps > 35 ms ahead of
     voiceless phrase-initial consonants like /t, s, sh, th, h, p, k, f/).
  4. Gate 4 (`voicing_flicker` / `f0_accel_spike`): Unintended 1–3 frame (10–30 ms) voiced ->
     unvoiced -> voiced dropouts inside sustained notes (RMS > -34 dBFS) and 10 ms second-difference
     pitch spikes |Δ²F0| > 110 cents.
  5. Gate 5 (`cpps_over_periodic` / `cpps_periodicity_drop` / `octave_jump_glitch`): Wave 19
     pure NumPy/SciPy frame-synchronous CPPS periodicity checks on active voiced holds (> -34 dBFS,
     excluding ±45 ms around syllable edges) plus 10–50 ms octave-jump / sub-harmonic halving glitches.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, sosfiltfilt

from .physics import AudioFeatureBundle, extract_f0_10ms, extract_f0_yin_10ms, read_wav_mono

VOICELESS_ONSET_PREFIXES = ("through", "thous", "s", "sh", "ch", "h", "p", "k", "c", "f", "'t")


@dataclass
class GlitchEvent:
    kind: str  # "v_notch_hiccup" | "lpc_click" | "orphan_chirp" | "voicing_flicker" | "f0_accel_spike" | "cpps_over_periodic" | "cpps_periodicity_drop" | "octave_jump_glitch"
    severity: str  # "FAIL" | "WARN"
    time_sec: float
    duration_ms: float
    magnitude: float
    unit: str
    phrase_id: str | None = None
    syllable_text: str | None = None
    detail: str = ""


@dataclass
class GlitchForensicsReport:
    verdict: str  # "PASS" | "WARN" | "FAIL"
    clean_score_0_100: float
    counts: dict[str, int]
    events: list[GlitchEvent] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    cpps_median_db: float | None = None
    cpps_p95_db: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "vocal-critic-glitch-forensics/v1",
            "verdict": self.verdict,
            "clean_score_0_100": self.clean_score_0_100,
            "cpps_median_db": self.cpps_median_db,
            "cpps_p95_db": self.cpps_p95_db,
            "counts": self.counts,
            "flags": self.flags,
            "events": [asdict(e) for e in self.events],
        }


def _vectorized_lpc12_clicks(y: np.ndarray, sr: int) -> list[tuple[float, float, str]]:
    """Return (time_sec, ratio_or_jump, detail) for true waveform clicks / hard-paste splices."""
    out: list[tuple[float, float, str]] = []
    n = len(y)
    if n < 1024:
        return out

    # Check 2A: True 1-sample silence-to-step splice discontinuity (excludes continuous /s/ sibilant fricatives!)
    win10 = max(64, int(0.010 * sr))
    dy = np.abs(np.diff(y))
    cand_idx = np.where(dy > 0.080)[0]
    last_t = -1.0
    for idx in cand_idx:
        if idx < win10 or idx >= len(dy) - 16:
            continue
        t_s = idx / float(sr)
        if t_s - last_t < 0.050:
            continue
        pre_rms = float(np.sqrt(np.mean(y[idx - win10 : idx] ** 2) + 1e-16))
        post_rms = float(np.sqrt(np.mean(y[idx + 1 : min(n, idx + 1 + win10)] ** 2) + 1e-16))
        # At a true splice step, |dy[idx]| spikes >= 3.5x above both immediate pre- edge and immediate post- edge
        immediate_pre = float(np.max(dy[idx - 12 : idx])) + 1e-5
        immediate_post = float(np.max(dy[idx + 2 : idx + 14])) + 1e-5
        is_isolated_step = (float(dy[idx]) > 3.5 * min(immediate_pre, immediate_post)) and (min(immediate_pre, immediate_post) < 0.008)
        if is_isolated_step and min(pre_rms, post_rms) < 10.0 ** (-35.0 / 20.0):
            out.append((round(t_s, 4), round(float(dy[idx]), 4), f"Boundary step jump |dy|={dy[idx]:.3f} at silence edge"))
            last_t = t_s

    # Check 2B: Vectorized Order-12 Levinson-Durbin LPC prediction residual across 20 ms blocks
    # Pre-filter above 10.5 kHz so legitimate >12 kHz breath/air hiss does not mask 0.5-10 kHz impulse clicks/splices!
    nyq_c = 0.5 * sr
    y_lpc = sosfiltfilt(butter(2, min(10500.0, 0.44 * sr) / nyq_c, btype="lowpass", output="sos"), y) if sr >= 24000 else y
    order = 12
    blk = max(256, int(0.020 * sr))
    n_blk = (n - order) // blk
    if n_blk < 1:
        return out

    # Build [n_blk, blk + order] overlapping blocks so every sample has 12 valid past samples
    starts = np.arange(n_blk)[:, None] * blk
    offsets = np.arange(blk + order)[None, :]
    X = y_lpc[starts + offsets].astype(np.float64)  # (B, L)
    Xw = X[:, order:]  # (B, blk)
    blk_rms = np.sqrt(np.mean(Xw ** 2, axis=1))
    active_mask = blk_rms > 10.0 ** (-46.0 / 20.0)
    if not np.any(active_mask):
        return out

    act_ids = np.where(active_mask)[0]
    Xa = X[act_ids]  # (Ba, blk + order)
    L = Xa.shape[1]
    R = np.zeros((Xa.shape[0], order + 1), dtype=np.float64)
    for k in range(order + 1):
        R[:, k] = np.sum(Xa[:, : L - k] * Xa[:, k:], axis=1)
    R[:, 0] += 1e-8  # Diagonal ridge guard

    # Vectorized Levinson-Durbin recursion
    a = np.zeros((Xa.shape[0], order + 1), dtype=np.float64)
    a[:, 0] = 1.0
    err = R[:, 0].copy()
    for m in range(1, order + 1):
        acc = R[:, m].copy()
        for j in range(1, m):
            acc += a[:, j] * R[:, m - j]
        k_m = -acc / np.maximum(1e-9, err)
        k_m = np.clip(k_m, -0.999, 0.999)
        a_prev = a.copy()
        a[:, m] = k_m
        for j in range(1, m):
            a[:, j] = a_prev[:, j] + k_m * a_prev[:, m - j]
        err *= np.maximum(1e-9, 1.0 - k_m ** 2)

    # Compute residual e[n] = x[n] + sum_{j=1..12} a_j x[n - j]
    res = Xa[:, order:].copy()
    for j in range(1, order + 1):
        res += a[:, j : j + 1] * Xa[:, order - j : L - j]

    med = np.median(res, axis=1, keepdims=True)
    rms_res = np.sqrt(np.mean((res - med) ** 2, axis=1, keepdims=True))
    mad = np.maximum(1.4826 * np.median(np.abs(res - med), axis=1, keepdims=True), 0.45 * rms_res) + 1e-4
    z_click = np.abs(res - med) / mad

    # Verify true localized impulse spike against immediate ±1.5 ms punctured neighborhood (immune to note fade tails!)
    res_flat = np.zeros(n, dtype=np.float64)
    for bi, orig_blk in enumerate(act_ids.tolist()):
        base_i = orig_blk * blk + order
        res_flat[base_i : base_i + blk] = np.abs(res[bi])

    hit_b, hit_s = np.where((z_click > 6.5) & (np.abs(res) > 0.025))
    for bi, si in zip(hit_b.tolist(), hit_s.tolist()):
        orig_blk = int(act_ids[bi])
        samp_idx = orig_blk * blk + order + si
        if samp_idx < 460 or samp_idx >= n - 460:
            continue
        # Punctured ±441-sample (±10 ms = 2..4 pitch periods) neighborhood excluding impulse core [samp_idx-14 .. samp_idx+14]:
        # 98.5th percentile captures normal periodic glottal closure epochs (ratio ~ 1.0-1.2x) while isolating true one-off clicks (>= 2.8x)!
        neigh = np.concatenate([res_flat[samp_idx - 441 : samp_idx - 14], res_flat[samp_idx + 15 : samp_idx + 442]])
        local_scale = float(np.percentile(neigh, 98.5)) + 1e-4
        local_ratio = float(abs(res[bi, si])) / local_scale
        if local_ratio < 2.8:
            continue
        t_s = samp_idx / float(sr)
        if any(abs(t_s - prev_t) < 0.055 for prev_t, _, _ in out):
            continue
        out.append((round(t_s, 4), round(local_ratio, 2), f"LPC-12 impulse click ratio={local_ratio:.1f}x (|e|={abs(res[bi, si]):.3f})"))

    # Check 2C: Raw second-difference (|Δ²y|) punctured-neighborhood impulse/splice detector:
    # Even 23-harmonic vowels + >10 kHz breath air stay <= 1.35x their local ±10 ms p99.5, while 1-sample clicks & splices jump >= 1.75x!
    if n > 1000:
        d2 = np.abs(np.diff(y, n=2))
        cand_d2 = np.where(d2 > 0.42)[0]
        for idx in cand_d2.tolist():
            if idx < 450 or idx >= len(d2) - 450:
                continue
            t_s = (idx + 1) / float(sr)
            if any(abs(t_s - prev_t) < 0.055 for prev_t, _, _ in out):
                continue
            neigh_d2 = np.concatenate([d2[idx - 441 : idx - 6], d2[idx + 7 : idx + 442]])
            loc_p995 = float(np.percentile(neigh_d2, 99.5)) + 1e-4
            ratio_d2 = float(d2[idx]) / loc_p995
            if ratio_d2 >= 1.70:
                out.append((round(t_s, 4), round(ratio_d2, 2), f"Second-difference Δ²y click/splice spike ratio={ratio_d2:.2f}x (|Δ²y|={d2[idx]:.3f})"))

    out.sort(key=lambda item: item[0])
    return out



def _compute_cpps_10ms(y: np.ndarray, sr: int) -> np.ndarray:
    """Compute frame-synchronous CPPS (dB) on a 10 ms hop using pure NumPy/SciPy power cepstrum."""
    win_len = max(64, int(round(0.040 * sr)))
    hop_len = max(1, int(round(0.010 * sr)))
    if len(y) < win_len:
        return np.empty(0, dtype=np.float64)
    n_fft = 1 << (win_len - 1).bit_length()
    w = np.hamming(win_len)
    n_frames = (len(y) - win_len) // hop_len + 1
    q_min = max(1, int(sr / 1000.0))
    q_max = min(n_fft // 2 - 1, int(sr / 60.0))
    if q_max <= q_min:
        return np.empty(0, dtype=np.float64)

    q_idx = np.arange(q_min, q_max + 1, dtype=np.float64)
    cep_mat = np.empty((n_frames, len(q_idx)), dtype=np.float64)
    y_c = np.ascontiguousarray(y, dtype=np.float64)
    frame_view = np.lib.stride_tricks.as_strided(
        y_c,
        shape=(n_frames, win_len),
        strides=(hop_len * y_c.strides[0], y_c.strides[0]),
    )
    chunk_size = 1024
    for start in range(0, n_frames, chunk_size):
        end = min(n_frames, start + chunk_size)
        seg = frame_view[start:end] * w
        spec_pow = np.abs(np.fft.rfft(seg, n=n_fft, axis=1)) ** 2
        log_spec = np.log(spec_pow + 1e-12)
        cep_pow = np.abs(np.fft.rfft(log_spec, n=n_fft, axis=1)) ** 2
        cep_db = 10.0 * np.log10(cep_pow + 1e-12)
        cep_mat[start:end] = cep_db[:, q_min : q_max + 1]

    if n_frames >= 5:
        cep_mat = uniform_filter1d(cep_mat, size=5, axis=0, mode="nearest")
    q_smooth = min(len(q_idx), max(3, int(round(0.00034 * sr)) | 1))  # ~15 bins @ 44.1 kHz
    cep_mat = uniform_filter1d(cep_mat, size=q_smooth, axis=1, mode="nearest")

    qm = float(np.mean(q_idx))
    q_var = float(np.sum((q_idx - qm) ** 2)) + 1e-12
    cm = np.mean(cep_mat, axis=1, keepdims=True)
    slopes = np.sum((q_idx[None, :] - qm) * (cep_mat - cm), axis=1, keepdims=True) / q_var
    baseline = cm + slopes * (q_idx[None, :] - qm)
    cpps_raw = np.max(cep_mat - baseline, axis=1)

    # Align frame centers onto the 10 ms grid
    pad_left = max(0, int(round(0.5 * (win_len - hop_len) / hop_len)))
    out = np.full(pad_left + n_frames, np.nan, dtype=np.float64)
    out[pad_left : pad_left + n_frames] = cpps_raw
    return out


def _despike_yin_octave_flips(
    f0_10ms: np.ndarray,
    db_10ms: np.ndarray,
    cpps_10ms: np.ndarray | None = None,
    *,
    neighbor_tol_cents: float = 150.0,
    max_rms_step_db: float = 3.0,
    max_cpps_step_db: float = 2.5,
    multi_frame: bool = True,
    median_window_frames: int = 25,
    max_flip_run_frames: int = 6,
    octave_tol_cents: float = 180.0,
    max_rms_drop_db: float = 3.0,
    max_cpps_drop_db: float = 3.0,
) -> np.ndarray:
    """Replace isolated and short-run ~0.5x/~2.0x YIN octave flips.

    Pass 1 replaces isolated single-frame octave flips with the geometric neighbor mean
    when RMS and CPPS are continuous.
    Pass 2 (when ``multi_frame=True``) applies a local voiced-median octave-continuity
    guard (~250 ms = 25-frame window): short runs (<= 6 frames) within 1200 ± 180 cents
    of the local voiced median with no simultaneous >= 3.0 dB RMS drop or >= 3.0 dB CPPS
    drop are unwrapped by ±1200 cents.
    """
    out = np.asarray(f0_10ms, dtype=np.float64).copy()
    m_len = min(len(out), len(db_10ms))
    if m_len < 3:
        return out
    orig = out.copy()
    has_cpps = cpps_10ms is not None and len(cpps_10ms) >= m_len

    # Pass 1: isolated single-frame despiker
    for i in range(1, m_len - 1):
        f_prev = orig[i - 1]
        f_cur = orig[i]
        f_next = orig[i + 1]
        if f_prev <= 75.0 or f_next <= 75.0 or f_cur <= 30.0:
            continue
        # Neighbors must agree within ±150 cents
        if abs(1200.0 * math.log2(f_next / f_prev)) > neighbor_tol_cents:
            continue
        f_ref = math.sqrt(f_prev * f_next)
        dc = 1200.0 * math.log2(f_cur / f_ref)
        # Only despike isolated ~0.5x / ~2.0x octave flips
        if not (1050.0 <= abs(dc) <= 1350.0):
            continue
        # Require continuous RMS envelope (no click / transient discontinuity)
        rms_ref = 0.5 * (float(db_10ms[i - 1]) + float(db_10ms[i + 1]))
        if abs(float(db_10ms[i]) - rms_ref) > max_rms_step_db:
            continue
        # Require continuous CPPS periodicity (no true transient / phonation break)
        if has_cpps:
            c_prev = float(cpps_10ms[i - 1])
            c_cur = float(cpps_10ms[i])
            c_next = float(cpps_10ms[i + 1])
            if np.isfinite(c_prev) and np.isfinite(c_cur) and np.isfinite(c_next):
                if abs(c_cur - 0.5 * (c_prev + c_next)) > max_cpps_step_db:
                    continue
        out[i] = f_ref

    if not multi_frame:
        return out

    # Pass 2: local voiced-median octave-continuity guard (~250 ms = 25 frames)
    work = out.copy()
    half_w = max(1, median_window_frames // 2)
    f_med = np.zeros(m_len, dtype=np.float64)
    win_width = 2 * half_w + 1
    if m_len >= win_width:
        win_view = np.lib.stride_tricks.sliding_window_view(work, win_width)
        voiced_mask = win_view > 40.0
        counts = np.sum(voiced_mask, axis=1)
        valid_rows = np.where(counts >= 5)[0]
        if len(valid_rows) > 0:
            sub = np.where(voiced_mask[valid_rows], win_view[valid_rows], np.inf)
            sub.sort(axis=1)
            c = counts[valid_rows]
            r_idx = np.arange(len(valid_rows))
            f_med[half_w + valid_rows] = 0.5 * (sub[r_idx, (c - 1) // 2] + sub[r_idx, c // 2])
        edge_indices = list(range(0, half_w)) + list(range(m_len - half_w, m_len))
    else:
        edge_indices = list(range(m_len))
    for i in edge_indices:
        win = work[max(0, i - half_w) : min(m_len, i + half_w + 1)]
        voiced = win[win > 40.0]
        if len(voiced) >= 5:
            f_med[i] = float(np.median(voiced))

    lo_cents = 1200.0 - octave_tol_cents
    hi_cents = 1200.0 + octave_tol_cents
    i = 0
    while i < m_len:
        if work[i] <= 40.0 or f_med[i] <= 75.0:
            i += 1
            continue
        dc0 = 1200.0 * math.log2(work[i] / f_med[i])
        if not (lo_cents <= abs(dc0) <= hi_cents):
            i += 1
            continue
        sign0 = 1.0 if dc0 > 0.0 else -1.0
        j = i + 1
        while j < m_len and work[j] > 40.0 and f_med[j] > 75.0:
            dc_j = 1200.0 * math.log2(work[j] / f_med[j])
            if lo_cents <= abs(dc_j) <= hi_cents and (dc_j * sign0 > 0.0):
                j += 1
            else:
                break
        run_len = j - i
        if 2 <= run_len <= max_flip_run_frames:
            flank_idx: list[int] = []
            flank_idx.extend(range(max(0, i - 3), i))
            flank_idx.extend(range(j, min(m_len, j + 3)))
            if flank_idx:
                ref_db = float(np.median([float(db_10ms[k]) for k in flank_idx]))
                rms_delta = float(np.max(np.abs(db_10ms[i:j] - ref_db)))
            else:
                rms_delta = 0.0

            cpps_drop = 0.0
            if has_cpps and flank_idx:
                ref_c_vals = [float(cpps_10ms[k]) for k in flank_idx if np.isfinite(cpps_10ms[k])]
                run_c_vals = [float(cpps_10ms[k]) for k in range(i, j) if np.isfinite(cpps_10ms[k])]
                if ref_c_vals and run_c_vals:
                    cpps_drop = float(np.median(ref_c_vals)) - float(np.min(run_c_vals))

            if rms_delta < max_rms_drop_db and cpps_drop < max_cpps_drop_db:
                factor = 0.5 if sign0 > 0.0 else 2.0
                out[i:j] = work[i:j] * factor
        i = j

    return out


def _min_boundary_distance(t_arr: np.ndarray, bt_sorted: np.ndarray) -> np.ndarray:
    """Vectorized O(N log M) minimum distance from each frame timestamp to sorted boundary times."""
    n = len(t_arr)
    dist = np.full(n, np.inf, dtype=np.float64)
    m = len(bt_sorted)
    if n == 0 or m == 0:
        return dist
    pos = np.searchsorted(bt_sorted, t_arr)
    has_right = pos < m
    if np.any(has_right):
        dist[has_right] = np.abs(t_arr[has_right] - bt_sorted[pos[has_right]])
    has_left = pos > 0
    if np.any(has_left):
        dist[has_left] = np.minimum(
            dist[has_left],
            np.abs(t_arr[has_left] - bt_sorted[pos[has_left] - 1]),
        )
    return dist


def _map_frames_to_syllables(
    t_arr: np.ndarray,
    syllables: list[dict[str, Any]],
    pad_sec: float = 0.03,
) -> np.ndarray:
    """Vectorized O(N + M log N) first-matching syllable index per sorted frame timestamp."""
    syl_idx = np.full(len(t_arr), -1, dtype=np.int32)
    if len(t_arr) == 0 or not syllables:
        return syl_idx
    # Reverse iteration preserves exact first-match priority when padded syllable spans overlap.
    for idx in range(len(syllables) - 1, -1, -1):
        s = syllables[idx]
        lo = int(np.searchsorted(t_arr, float(s["start_sec"]) - pad_sec, side="left"))
        hi = int(np.searchsorted(t_arr, float(s["end_sec"]) + pad_sec, side="right"))
        if hi > lo:
            syl_idx[lo:hi] = idx
    return syl_idx


def _resolve_expected_f0_bounds(
    expected_f0_hz: tuple[float, float] | None,
) -> tuple[float, float] | None:
    """Validate and clamp optional score-guided ``(fmin, fmax)`` YIN bounds in Hz."""
    if expected_f0_hz is None:
        return None
    try:
        lo = float(expected_f0_hz[0])
        hi = float(expected_f0_hz[1])
    except (TypeError, ValueError, IndexError):
        return None
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return None
    if lo <= 0.0 or hi <= 0.0 or hi <= lo:
        return None
    fmin = max(40.0, min(1200.0, lo))
    fmax = max(fmin + 1.0, min(1400.0, hi))
    if fmax <= fmin or lo >= 1400.0:
        return None
    return (fmin, fmax)


def audit_vocal_glitches(
    vocal_wav: str | Path | np.ndarray,
    sr: int = 44_100,
    *,
    score: dict[str, Any] | None = None,
    f0_10ms: np.ndarray | None = None,
    use_fcpe: bool = False,
    exclude_known_breath_windows: list[tuple[float, float]] | None = None,
    expected_f0_hz: tuple[float, float] | None = None,
    max_rubato_lag_ms: float = 0.0,
    features: AudioFeatureBundle | None = None,
) -> GlitchForensicsReport:
    """Run all 5 white-box acoustic glitch & hiccup gates on a dry vocal waveform or WAV path."""
    lag_ms = float(max_rubato_lag_ms)
    if not math.isfinite(lag_ms) or lag_ms < 0.0 or lag_ms > 250.0:
        raise ValueError(f"max_rubato_lag_ms must be finite and in [0.0, 250.0], got {max_rubato_lag_ms!r}")
    max_s = lag_ms / 1000.0
    extra_edge_s = min(0.035, 0.5 * max_s) if max_s > 0.0 else 0.0
    pre_murmur_s = min(0.055, 0.85 * max_s) if max_s > 0.0 else 0.0
    if features is not None:
        y = np.asarray(features.audio, dtype=np.float64)
        sr = int(features.sr)
    elif isinstance(vocal_wav, (str, Path)):
        y, sr = read_wav_mono(vocal_wav)
    else:
        y = np.asarray(vocal_wav, dtype=np.float64)
        if y.ndim > 1:
            y = y.mean(axis=1)

    y = y.astype(np.float64)
    dur_sec = len(y) / float(max(1, sr))
    events: list[GlitchEvent] = []

    extracted_f0 = f0_10ms is None
    despike_multi_frame = False
    if extracted_f0:
        f0_bounds = _resolve_expected_f0_bounds(expected_f0_hz) if not use_fcpe else None
        if f0_bounds is not None:
            f0_10ms = extract_f0_yin_10ms(
                y.astype(np.float32),
                sr,
                fmin=f0_bounds[0],
                fmax=f0_bounds[1],
            )
            despike_multi_frame = True
        elif features is not None:
            f0_entry = features.get_f0_entry(use_fcpe=use_fcpe, archival_bandlimit=False)
            f0_10ms = f0_entry.f0_10ms.copy()
            despike_multi_frame = bool(
                f0_entry.is_raw_extracted and f0_entry.f0_source == "yin"
            )
        else:
            f0_10ms = extract_f0_10ms(y.astype(np.float32), sr, use_fcpe=use_fcpe)
            despike_multi_frame = True
    f0_10ms = np.asarray(f0_10ms, dtype=np.float64)

    hop_10ms = max(1, int(round(0.010 * sr)))
    n_10ms = len(y) // hop_10ms
    rms_10ms = np.sqrt(np.mean(y[: n_10ms * hop_10ms].reshape(n_10ms, hop_10ms) ** 2, axis=1) + 1e-16)
    db_10ms = 20.0 * np.log10(rms_10ms)
    cpps_10ms = features.get_cpps_10ms() if features is not None else _compute_cpps_10ms(y, sr)

    if not use_fcpe:
        f0_10ms = _despike_yin_octave_flips(
            f0_10ms, db_10ms, cpps_10ms, multi_frame=despike_multi_frame
        )

    # Index score syllables & phrase spans if provided
    syllables: list[dict[str, Any]] = []
    phrases: list[dict[str, Any]] = []
    boundary_times: list[float] = []
    if score and "phrases" in score:
        for ph in score["phrases"]:
            raw_syls = ph.get("syllables", [])
            p_syls = [
                s for s in raw_syls
                if isinstance(s, dict)
                and int(s.get("pitch", 1) or 0) > 0
                and str(s.get("word") or s.get("text") or s.get("syl_text") or "") != "<SP>"
            ]
            if not p_syls:
                continue
            p_st_raw = float(p_syls[0]["start_sec"])
            p_en_raw = float(p_syls[-1]["start_sec"]) + float(p_syls[-1]["duration_sec"])
            lag_sec = 0.0
            if max_s > 0.0:
                if ph.get("rubato_lag_ms") is not None:
                    lag_sec = max(-max_s, min(max_s, float(ph["rubato_lag_ms"]) / 1000.0))
                else:
                    scan_a = max(0, int(round(max(0.0, p_st_raw - 0.020) * 100.0)))
                    scan_b = min(
                        min(n_10ms, len(f0_10ms)),
                        int(round((p_st_raw + max_s + 0.040) * 100.0)) + 1,
                    )
                    for fi in range(scan_a, scan_b):
                        if float(f0_10ms[fi]) > 75.0 and float(db_10ms[fi]) > -38.0:
                            t_on = fi * 0.010
                            if t_on > p_st_raw:
                                lag_sec = min(max_s, max(0.0, t_on - p_st_raw))
                            break
            p_st = p_st_raw + lag_sec
            p_en = p_en_raw + lag_sec
            shifted_syls = [{**s, "start_sec": float(s["start_sec"]) + lag_sec} for s in p_syls]
            phrases.append({"pid": str(ph.get("pid", "")), "start_sec": p_st, "end_sec": p_en, "syllables": shifted_syls})
            for s in shifted_syls:
                st = float(s["start_sec"])
                en = st + float(s["duration_sec"])
                syllables.append({**s, "pid": str(ph.get("pid", "")), "end_sec": en})
                boundary_times.extend([st, en])

    bt_sorted = np.sort(np.asarray(boundary_times, dtype=np.float64)) if boundary_times else np.empty(0, dtype=np.float64)
    syl_meta: list[tuple[str | None, str]] = [
        (s.get("pid"), str(s.get("syl_text") or s.get("word") or "")) for s in syllables
    ]

    def _lookup_syl(t_s: float) -> tuple[str | None, str | None]:
        for s in syllables:
            if float(s["start_sec"]) - 0.03 <= t_s <= float(s["end_sec"]) + 0.03:
                return s.get("pid"), str(s.get("syl_text") or s.get("word") or "")
        return None, None

    # ------------------------------------------------------------------
    # GATE 1: Mid-Note 120–3500 Hz Sub-Band Log-Energy Symmetric V-Notch
    # ------------------------------------------------------------------
    nyq = 0.5 * sr
    hi_cut = min(3500.0, 0.45 * sr)
    y_sub = sosfiltfilt(butter(4, [120.0 / nyq, hi_cut / nyq], btype="bandpass", output="sos"), y)
    hop_5ms = max(1, int(round(0.005 * sr)))
    win_10ms = max(2, int(round(0.010 * sr)))
    hann = np.hanning(win_10ms)
    hann_norm = float(np.sum(hann ** 2)) / win_10ms
    n_5ms = max(0, (len(y_sub) - win_10ms) // hop_5ms)
    e_db = np.full(n_5ms, -100.0, dtype=np.float64)
    if n_5ms > 0:
        y_sub_c = np.ascontiguousarray(y_sub, dtype=np.float64)
        frames_5ms = np.lib.stride_tricks.as_strided(
            y_sub_c,
            shape=(n_5ms, win_10ms),
            strides=(hop_5ms * y_sub_c.strides[0], y_sub_c.strides[0]),
        )
        inv_hann_norm = 1.0 / max(1e-9, hann_norm)
        chunk_size = 2048
        for start in range(0, n_5ms, chunk_size):
            end = min(n_5ms, start + chunk_size)
            seg = frames_5ms[start:end] * hann
            msq = np.mean(seg * seg, axis=1) * inv_hann_norm
            e_db[start:end] = 10.0 * np.log10(msq + 1e-10)

    if n_5ms > 12:
        t_5ms = (np.arange(n_5ms, dtype=np.float64) * hop_5ms + 0.5 * win_10ms) / float(sr)
        dist_5ms = _min_boundary_distance(t_5ms, bt_sorted)
        syl_idx_5ms = _map_frames_to_syllables(t_5ms, syllables)
        inner_5ms = np.arange(6, n_5ms - 6)
        valid_5ms = dist_5ms[inner_5ms] > (0.050 + extra_edge_s)
        if syllables:
            valid_5ms &= syl_idx_5ms[inner_5ms] >= 0

        # Pre-filter to frames with a potential >= 6.5 dB V-notch before evaluating shoulder medians
        any_notch_cand = np.zeros(len(inner_5ms), dtype=bool)
        center_e = e_db[inner_5ms]
        for k in (3, 4, 5, 6):
            surr_k = np.minimum(e_db[inner_5ms - k], e_db[inner_5ms + k])
            any_notch_cand |= (surr_k > -36.0) & ((surr_k - center_e) >= 6.5)

        cand_frames_5ms = inner_5ms[valid_5ms & any_notch_cand]
        last_notch_t = -1.0
        for i in cand_frames_5ms.tolist():
            t_s = float(t_5ms[i])
            if t_s - last_notch_t < 0.090:
                continue
            s_idx = int(syl_idx_5ms[i])
            pid, syl_txt = syl_meta[s_idx] if s_idx >= 0 else (None, None)

            best_dip = 0.0
            best_surr = -100.0
            best_k = 4
            for k in (3, 4, 5, 6):
                # Require BOTH sides beyond the ±k notch shoulders to be sustained note energy (median > -38 dB),
                # preventing a 10-15 ms word-initial plosive burst + 20 ms Voice Onset Time (VOT) after stop silence
                # (e.g. '/b/' in 'brought' or '/g/' in 'grace') from masquerading as a mid-vowel hiccup!
                pre_a = max(0, i - k - 7)
                pre_b = max(pre_a + 1, i - k - 2)
                post_a = min(n_5ms - 1, i + k + 2)
                post_b = min(n_5ms, i + k + 7)
                if float(np.median(e_db[pre_a:pre_b])) <= -38.0 or float(np.median(e_db[post_a:post_b])) <= -38.0:
                    continue
                surr = min(float(e_db[i - k]), float(e_db[i + k]))
                dip = surr - float(e_db[i])
                if surr > -36.0 and dip > best_dip:
                    best_dip = dip
                    best_surr = surr
                    best_k = k

            if best_surr > -36.0 and best_dip >= 6.5:
                sev = "FAIL" if best_dip >= 9.0 else "WARN"
                events.append(
                    GlitchEvent(
                        kind="v_notch_hiccup",
                        severity=sev,
                        time_sec=round(t_s, 3),
                        duration_ms=round(2.0 * best_k * 5.0, 1),
                        magnitude=round(best_dip, 2),
                        unit="dB",
                        phrase_id=pid,
                        syllable_text=syl_txt,
                        detail=f"Mid-note 120-3500 Hz envelope V-notch ({best_dip:.1f} dB dip)",
                    )
                )
                last_notch_t = t_s

    # ------------------------------------------------------------------
    # GATE 2: Vectorized LPC-12 Normalized Click & Splice Discontinuity
    # ------------------------------------------------------------------
    for t_s, mag, det in _vectorized_lpc12_clicks(y, sr):
        pid, syl_txt = _lookup_syl(t_s)
        events.append(
            GlitchEvent(
                kind="lpc_click",
                severity="FAIL",
                time_sec=round(t_s, 3),
                duration_ms=5.0,
                magnitude=mag,
                unit="z_mad" if mag > 1.5 else "amplitude",
                phrase_id=pid,
                syllable_text=syl_txt,
                detail=det,
            )
        )

    # ------------------------------------------------------------------
    # GATE 3: Pre-Onset / Post-Offset Orphan Micro-Island & Voiced Pre-Chirp
    # ------------------------------------------------------------------
    if phrases:
        breath_wins = exclude_known_breath_windows or []
        for pi, ph in enumerate(phrases):
            p_st = ph["start_sec"]
            p_en = ph["end_sec"]
            prev_en = phrases[pi - 1]["end_sec"] + 0.12 if pi > 0 else 0.0
            first_txt = str(ph["syllables"][0].get("syl_text") or ph["syllables"][0].get("word") or "").strip().lower()
            is_voiceless_onset = first_txt.startswith(VOICELESS_ONSET_PREFIXES)
            # Scan [max(prev_en, p_st - 0.35) .. p_st - 0.035 (- pre_murmur_s for voiced onsets)]
            ia = max(0, int(round(max(prev_en, p_st - 0.35) * 100.0)))
            ib_cutoff = p_st - 0.035 - (0.0 if is_voiceless_onset else pre_murmur_s)
            ib = min(min(n_10ms, len(f0_10ms)), int(round(ib_cutoff * 100.0)))
            if ib > ia + 1:
                sub_f0 = f0_10ms[ia:ib]
                sub_db = db_10ms[ia:ib]
                voiced_pre = np.where((sub_f0 > 75.0) & (sub_db > -45.0))[0]
                # Pitched pre-chirp ("uh-That", "ee-The", "uh-'Tis"): voiced island in silence gap or >45ms before voiceless onset
                if len(voiced_pre) >= 2:
                    t_chirp = (ia + int(voiced_pre[0])) * 0.010
                    in_breath = any(ba <= t_chirp <= bb for ba, bb in breath_wins)
                    # Inspiratory breaths are unvoiced! Any pitched F0 > 75 Hz in pre-phrase silence is a voiced pre-chirp!
                    gap_after_chirp = (ib - (ia + int(voiced_pre[-1]))) * 0.010
                    if (not in_breath) and (is_voiceless_onset or gap_after_chirp >= 0.025):
                        events.append(
                            GlitchEvent(
                                kind="orphan_chirp",
                                severity="FAIL",
                                time_sec=round(t_chirp, 3),
                                duration_ms=round(len(voiced_pre) * 10.0, 1),
                                magnitude=round(float(np.max(sub_db[voiced_pre])), 1),
                                unit="dBFS",
                                phrase_id=ph["pid"],
                                syllable_text=first_txt,
                                detail=f"Voiced pre-onset chirp ({np.median(sub_f0[voiced_pre]):.0f} Hz) before '{first_txt}'",
                            )
                        )

    # ------------------------------------------------------------------
    # Pre-index 10 ms frame grid for Gates 4, 5A, and 5B (O(N log M))
    # ------------------------------------------------------------------
    m_len = min(n_10ms, len(f0_10ms))
    g5_len = min(n_10ms, len(cpps_10ms))
    max_10ms = max(m_len, g5_len)
    t_10ms = np.arange(max_10ms, dtype=np.float64) * 0.010
    dist_10ms = _min_boundary_distance(t_10ms, bt_sorted)
    syl_idx_10ms = _map_frames_to_syllables(t_10ms, syllables)
    in_syl_10ms = (syl_idx_10ms >= 0) if syllables else np.ones(max_10ms, dtype=bool)

    # ------------------------------------------------------------------
    # GATE 4: Mid-Note Voicing Flicker & |Δ²F0| > 110c Pitch Acceleration
    # ------------------------------------------------------------------
    if m_len > 6:
        idx4 = np.arange(2, m_len - 4)
        valid4 = (dist_10ms[idx4] > (0.055 + extra_edge_s)) & in_syl_10ms[idx4]
        cand4a = valid4 & (f0_10ms[idx4 - 1] > 75.0) & (f0_10ms[idx4] <= 20.0)
        voiced_tri = (
            valid4
            & (f0_10ms[idx4 - 1] > 75.0)
            & (f0_10ms[idx4] > 75.0)
            & (f0_10ms[idx4 + 1] > 75.0)
            & (db_10ms[idx4] > -35.0)
        )
        cand4b = np.zeros(len(idx4), dtype=bool)
        v4_pos = np.where(voiced_tri)[0]
        if len(v4_pos) > 0:
            v4_i = idx4[v4_pos]
            c_prev_v = 1200.0 * np.log2(f0_10ms[v4_i - 1] / 440.0)
            c_cur_v = 1200.0 * np.log2(f0_10ms[v4_i] / 440.0)
            c_nxt_v = 1200.0 * np.log2(f0_10ms[v4_i + 1] / 440.0)
            cand4b[v4_pos] = np.abs(c_nxt_v - 2.0 * c_cur_v + c_prev_v) > 114.9

        cand_frames4 = idx4[cand4a | cand4b]
        last_f0_t = -1.0
        for i in cand_frames4.tolist():
            t_s = i * 0.010
            if t_s - last_f0_t < 0.080:
                continue
            s_idx = int(syl_idx_10ms[i])
            pid, syl_txt = syl_meta[s_idx] if s_idx >= 0 else (None, None)

            # 4A: Voiced -> Unvoiced (1..3 frames = 10..30 ms) -> Voiced while RMS > -34 dBFS
            if f0_10ms[i - 1] > 75.0 and f0_10ms[i] <= 20.0:
                gap = 0
                while i + gap < m_len and f0_10ms[i + gap] <= 20.0 and gap <= 4:
                    gap += 1
                if 1 <= gap <= 3 and (i + gap < m_len and f0_10ms[i + gap] > 75.0):
                    if float(np.min(db_10ms[i : i + gap])) > -34.0:
                        events.append(
                            GlitchEvent(
                                kind="voicing_flicker",
                                severity="FAIL",
                                time_sec=round(t_s, 3),
                                duration_ms=round(gap * 10.0, 1),
                                magnitude=float(gap * 10),
                                unit="ms",
                                phrase_id=pid,
                                syllable_text=syl_txt,
                                detail=f"Mid-note {gap*10}ms voicing dropout while vowel energy > -34 dBFS",
                            )
                        )
                        last_f0_t = t_s
                        continue

            # 4B: Second-difference F0 spike |Δ²F0| > 115 cents per 10 ms inside continuous voiced note
            if f0_10ms[i - 1] > 75.0 and f0_10ms[i] > 75.0 and f0_10ms[i + 1] > 75.0 and db_10ms[i] > -35.0:
                c_prev = 1200.0 * math.log2(f0_10ms[i - 1] / 440.0)
                c_cur = 1200.0 * math.log2(f0_10ms[i] / 440.0)
                c_nxt = 1200.0 * math.log2(f0_10ms[i + 1] / 440.0)
                d2 = abs(c_nxt - 2.0 * c_cur + c_prev)
                if d2 > 115.0:
                    events.append(
                        GlitchEvent(
                            kind="f0_accel_spike",
                            severity="FAIL" if d2 > 150.0 else "WARN",
                            time_sec=round(t_s, 3),
                            duration_ms=10.0,
                            magnitude=round(d2, 1),
                            unit="cents/frame^2",
                            phrase_id=pid,
                            syllable_text=syl_txt,
                            detail=f"Sudden 10ms F0 acceleration spike |d2F0|={d2:.1f}c",
                        )
                    )
                    last_f0_t = t_s

    # ------------------------------------------------------------------
    # GATE 5 (Wave 19): CPPS Periodicity & Octave-Jump Glitch Detection
    # ------------------------------------------------------------------
    cpps_median_db: float | None = None
    cpps_p95_db: float | None = None

    if g5_len > 0:
        cpps_slice = cpps_10ms[:g5_len]
        is_active = (
            np.isfinite(cpps_slice)
            & (db_10ms[:g5_len] > -34.0)
            & (dist_10ms[:g5_len] > (0.045 + extra_edge_s))
            & in_syl_10ms[:g5_len]
        )

        def _emit_cpps_runs(mask: np.ndarray, kind: str, min_frames: int, detail_prefix: str) -> None:
            if not np.any(mask):
                return
            padded = np.empty(len(mask) + 2, dtype=np.int8)
            padded[0] = 0
            padded[-1] = 0
            padded[1:-1] = mask
            diff = np.diff(padded)
            starts = np.where(diff == 1)[0]
            ends = np.where(diff == -1)[0]
            for st_i, en_i in zip(starts.tolist(), ends.tolist()):
                run_len = en_i - st_i
                if run_len < min_frames:
                    continue
                vals = cpps_slice[st_i:en_i]
                t_start = st_i * 0.010
                s_idx = int(syl_idx_10ms[st_i])
                pid, syl_txt = syl_meta[s_idx] if s_idx >= 0 else (None, None)
                mag = float(np.max(vals)) if kind == "cpps_over_periodic" else float(np.min(vals))
                events.append(
                    GlitchEvent(
                        kind=kind,
                        severity="WARN",
                        time_sec=round(t_start, 3),
                        duration_ms=round(run_len * 10.0, 1),
                        magnitude=round(mag, 2),
                        unit="dB",
                        phrase_id=pid,
                        syllable_text=syl_txt,
                        detail=f"{detail_prefix} ({mag:.1f} dB over {run_len * 10} ms)",
                    )
                )

        _emit_cpps_runs(
            is_active & (cpps_slice > 16.5),
            "cpps_over_periodic",
            12,
            "Sustained metallic/robotic CPPS periodicity",
        )
        _emit_cpps_runs(
            is_active & (cpps_slice < 3.5),
            "cpps_periodicity_drop",
            10,
            "Active voiced CPPS periodicity drop",
        )

        active_arr = cpps_slice[is_active]
        if len(active_arr) > 0:
            cpps_median_db = round(float(np.median(active_arr)), 2)
            cpps_p95_db = round(float(np.percentile(active_arr, 95)), 2)

    # Gate 5B: 10–50 ms unintended octave-jump / sub-harmonic halving glitches returning within 60 ms
    if m_len > 3:
        idx5b = np.arange(1, m_len - 2)
        valid5b = (
            (dist_10ms[idx5b] > (0.045 + extra_edge_s))
            & in_syl_10ms[idx5b]
            & (f0_10ms[idx5b - 1] > 75.0)
            & (f0_10ms[idx5b] > 75.0)
            & (db_10ms[idx5b] > -34.0)
        )
        v5_pos = np.where(valid5b)[0]
        if len(v5_pos) > 0:
            v5_i = idx5b[v5_pos]
            dc0_abs = np.abs(1200.0 * np.log2(f0_10ms[v5_i] / f0_10ms[v5_i - 1]))
            cand_frames5b = v5_i[(dc0_abs >= 1049.9) & (dc0_abs <= 1350.1)]
            last_oct_t = -1.0
            for i in cand_frames5b.tolist():
                t_s = i * 0.010
                if t_s - last_oct_t < 0.080:
                    continue
                s_idx = int(syl_idx_10ms[i])
                pid, syl_txt = syl_meta[s_idx] if s_idx >= 0 else (None, None)
                f_base = f0_10ms[i - 1]
                dc0 = 1200.0 * math.log2(f0_10ms[i] / f_base)
                if not (1050.0 <= abs(dc0) <= 1350.0):
                    continue
                # Require 1..5 consecutive octave-shifted frames that return within 150c of f_base within 60 ms
                j = i
                peak_dc = dc0
                while j < m_len and (j - i) < 5 and f0_10ms[j] > 75.0:
                    dc_j = 1200.0 * math.log2(f0_10ms[j] / f_base)
                    if 1050.0 <= abs(dc_j) <= 1350.0 and (dc_j * dc0 > 0.0):
                        if abs(dc_j) > abs(peak_dc):
                            peak_dc = dc_j
                        j += 1
                    else:
                        break
                if 1 <= (j - i) <= 5 and j < m_len and (j - i) <= 6 and f0_10ms[j] > 75.0:
                    ret_dc = abs(1200.0 * math.log2(f0_10ms[j] / f_base))
                    if ret_dc <= 150.0:
                        events.append(
                            GlitchEvent(
                                kind="octave_jump_glitch",
                                severity="FAIL",
                                time_sec=round(t_s, 3),
                                duration_ms=round((j - i) * 10.0, 1),
                                magnitude=round(abs(peak_dc), 1),
                                unit="cents",
                                phrase_id=pid,
                                syllable_text=syl_txt,
                                detail=f"Transient octave-jump glitch ({peak_dc:+.0f}c for {(j - i) * 10} ms, returned to baseline)",
                            )
                        )
                        last_oct_t = t_s

    events.sort(key=lambda e: e.time_sec)
    counts = {
        "total": len(events),
        "fail_events": sum(1 for e in events if e.severity == "FAIL"),
        "warn_events": sum(1 for e in events if e.severity == "WARN"),
        "v_notch_hiccup": sum(1 for e in events if e.kind == "v_notch_hiccup"),
        "lpc_click": sum(1 for e in events if e.kind == "lpc_click"),
        "orphan_chirp": sum(1 for e in events if e.kind == "orphan_chirp"),
        "voicing_flicker": sum(1 for e in events if e.kind == "voicing_flicker"),
        "f0_accel_spike": sum(1 for e in events if e.kind == "f0_accel_spike"),
        "cpps_over_periodic": sum(1 for e in events if e.kind == "cpps_over_periodic"),
        "cpps_periodicity_drop": sum(1 for e in events if e.kind == "cpps_periodicity_drop"),
        "octave_jump_glitch": sum(1 for e in events if e.kind == "octave_jump_glitch"),
    }
    flags: list[str] = []
    if counts["v_notch_hiccup"] > 0:
        flags.append("MID_NOTE_ENVELOPE_HICCUP")
    if counts["lpc_click"] > 0:
        flags.append("WAVEFORM_CLICK_OR_SPLICE")
    if counts["orphan_chirp"] > 0:
        flags.append("PRE_ONSET_VOICED_CHIRP")
    if counts["voicing_flicker"] > 0:
        flags.append("MID_NOTE_VOICING_FLICKER")
    if counts["f0_accel_spike"] > 0:
        flags.append("F0_STEP_ACCELERATION_SPIKE")
    if counts["cpps_over_periodic"] > 0:
        flags.append("CPPS_OVER_PERIODIC_ROBOTIC")
    if counts["cpps_periodicity_drop"] > 0:
        flags.append("CPPS_PERIODICITY_DROP")
    if counts["octave_jump_glitch"] > 0:
        flags.append("OCTAVE_JUMP_GLITCH")

    penalty = counts["fail_events"] * 14.0 + counts["warn_events"] * 4.5
    clean_score = round(float(np.clip(100.0 - penalty, 0.0, 100.0)), 1)
    if counts["fail_events"] == 0 and counts["warn_events"] <= 1:
        verdict = "PASS"
    elif counts["fail_events"] == 0:
        verdict = "WARN"
    else:
        verdict = "FAIL"

    return GlitchForensicsReport(
        verdict=verdict,
        clean_score_0_100=clean_score,
        counts=counts,
        events=events,
        flags=flags,
        cpps_median_db=cpps_median_db,
        cpps_p95_db=cpps_p95_db,
    )
