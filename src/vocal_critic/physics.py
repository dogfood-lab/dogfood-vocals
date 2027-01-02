"""Layer 1 Acoustic, Harmonic & Visual-Flow Truth Engine for vocal-critic.

ZERO bias-subtraction cheating! Measures every vocal performance directly against A4=440 Hz
and against the actual acoustic backing track:
  1. Uncorrected Absolute Pitch Truth vs Score (when score provided):
       abs_median_c, abs_mae_c, abs_arpa_25c, abs_arpa_40c, abs_sour_gt55c, interval_corr
  2. Score-Free Acoustic Backing Consonance (works even with NO score JSON!):
       36-bin/octave CQT (33.3 cent resolution) folded chroma comparing every 10 ms sung F0
       directly against active backing harmonics -> consonance_score, rub_mean, clash_frame_pct,
       and automatic Krumhansl-Schmuckler major/minor mode detection!
  3. Anti-EKG / Anti-Monotone Visual Flow Tell:
       plateau_frac (Goldilocks 0.61-0.84 horizontal ribbons), ekg_spike_rate, vibrato_ribbon_std_c
  4. Timbre & Phase-Vocoder / Metallic Artifact Tell:
       sfm_2_7k (high-mid spectral flatness), phase_disp_1p5_7p5k, air_db (10-16 kHz), crest_db
  5. Pure numpy/scipy YIN pitch extractor fallback so CI and CPU-only systems run with zero GPU!
     Automatically upgrades to torchfcpe on CUDA when available.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Any
import wave

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.fft import next_fast_len
from scipy.signal import butter, resample_poly, sosfiltfilt, stft

SR_DEFAULT = 44_100

# Krumhansl-Schmuckler major & minor key-profile templates (C = index 0)
_KS_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88], dtype=np.float64)
_KS_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17], dtype=np.float64)


def read_wav_mono(path: Path | str) -> tuple[np.ndarray, int]:
    """Read PCM16/PCM24/float WAV into float64 mono [-1, 1] without requiring soundfile."""
    p = Path(path)
    try:
        import soundfile as sf
        data, sr = sf.read(str(p), dtype="float64")
        mono = data if data.ndim == 1 else data.mean(axis=1)
        return mono.astype(np.float64), int(sr)
    except ImportError:
        with wave.open(str(p), "rb") as wf:
            sr = wf.getframerate()
            n_ch = wf.getnchannels()
            sw = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
        elif sw == 4:
            arr = np.frombuffer(raw, dtype=np.int32).astype(np.float64) / 2147483648.0
        else:
            raise ValueError(f"Unsupported WAV sample width {sw} bytes in {p} (install soundfile for float/24-bit WAVs)")
        if n_ch > 1:
            arr = arr.reshape(-1, n_ch).mean(axis=1)
        return arr, int(sr)


def extract_f0_yin_10ms(mono: np.ndarray, sr: int, fmin: float = 65.0, fmax: float = 750.0) -> np.ndarray:
    """Fast pure-NumPy FFT-accelerated YIN pitch extractor at exact 10 ms frame hop (zero GPU needed)."""
    if sr != 16_000:
        g = math.gcd(sr, 16_000)
        x = resample_poly(mono, 16_000 // g, sr // g).astype(np.float64)
        sr_w = 16_000
    else:
        x = mono.astype(np.float64)
        sr_w = sr

    hop = int(sr_w * 0.010)  # 160 samples = 10 ms
    frame_len = 1024
    tau_min = max(2, int(sr_w / fmax))
    tau_max = min(frame_len // 2, int(sr_w / fmin))
    n_frames = max(0, (len(x) - frame_len) // hop + 1)
    if n_frames == 0:
        return np.zeros(0, dtype=np.float64)

    f0 = np.zeros(n_frames, dtype=np.float64)
    n_fft = 2048
    half = frame_len // 2
    chunk_size = 512
    frames_view = sliding_window_view(x, frame_len)[::hop]

    # Energy gate relative to active peak (-34 dB)
    rms_all = np.empty(n_frames, dtype=np.float64)
    for start in range(0, n_frames, chunk_size):
        end = min(start + chunk_size, n_frames)
        batch = frames_view[start:end]
        rms_all[start:end] = np.sqrt(np.mean(batch * batch, axis=1) + 1e-12)
    rms_floor = max(1e-4, float(np.max(rms_all)) * (10.0 ** (-34.0 / 20.0)))

    active_idx = np.flatnonzero(rms_all >= rms_floor)
    if active_idx.size == 0:
        return f0

    lags = np.arange(1, tau_max + 1, dtype=np.float64)
    sub_len = tau_max - tau_min + 1
    col_idx = np.arange(sub_len)

    for c_start in range(0, active_idx.size, chunk_size):
        idx_chunk = active_idx[c_start : c_start + chunk_size]
        b_size = idx_chunk.size

        frames = frames_view[idx_chunk]
        frames -= np.mean(frames, axis=1, keepdims=True)

        # Difference function d(tau) via 2D FFT autocorrelation
        w = frames[:, :half]
        e0 = (w[:, None, :] @ w[:, :, None])[:, :, 0]
        csum = np.empty((b_size, frame_len + 1), dtype=np.float64)
        csum[:, 0] = 0.0
        np.cumsum(frames * frames, axis=1, out=csum[:, 1:])
        e_shift = csum[:, half : half + tau_max + 1] - csum[:, 0 : tau_max + 1]
        del csum

        F1 = np.fft.rfft(w, n=n_fft, axis=1)
        F2 = np.fft.rfft(frames, n=n_fft, axis=1)
        del frames, w
        np.conj(F1, out=F1)
        F1 *= F2
        del F2
        corr = np.fft.irfft(F1, n=n_fft, axis=1)[:, : tau_max + 1]
        del F1

        d = np.maximum(0.0, e0 + e_shift - 2.0 * corr)
        cmnd = np.ones_like(d)
        run = np.cumsum(d[:, 1:], axis=1)
        denom = np.where(run > 1e-12, run, 1e-12)
        cmnd[:, 1:] = d[:, 1:] * lags[None, :] / denom

        sub = cmnd[:, tau_min : tau_max + 1]
        below_mask = sub < 0.18
        has_below = np.any(below_mask, axis=1)
        first_below = np.argmax(below_mask, axis=1)

        valley_stop = np.ones((b_size, sub_len), dtype=bool)
        if sub_len > 1:
            valley_stop[:, :-1] = sub[:, 1:] >= sub[:, :-1]
        valid_stop = valley_stop & (col_idx[None, :] >= first_below[:, None])
        valley_rel = np.argmax(valid_stop, axis=1)

        min_rel = np.argmin(sub, axis=1)
        min_val = sub[np.arange(b_size), min_rel]
        voiced_mask = has_below | (min_val <= 0.30)
        if not np.any(voiced_mask):
            continue

        best_rel = np.where(has_below, valley_rel, min_rel)
        v_rows = np.flatnonzero(voiced_mask)
        v_tau = tau_min + best_rel[v_rows]
        v_idx = idx_chunk[v_rows]

        # Parabolic interpolation around tau
        tau_f = v_tau.astype(np.float64)
        can_interp = (v_tau >= 1) & (v_tau < cmnd.shape[1] - 1)
        if np.any(can_interp):
            ir = v_rows[can_interp]
            it = v_tau[can_interp]
            s0 = cmnd[ir, it - 1]
            s1 = cmnd[ir, it]
            s2 = cmnd[ir, it + 1]
            den = 2.0 * (2.0 * s1 - s2 - s0)
            valid_den = np.abs(den) > 1e-9
            safe_den = np.where(valid_den, den, 1.0)
            shift = np.where(valid_den, (s2 - s0) / safe_den, 0.0)
            tau_f[can_interp] = it + np.clip(shift, -0.5, 0.5)

        f0[v_idx] = sr_w / np.maximum(1.0, tau_f)
    return f0


def _extract_f0_10ms_with_source(
    mono: np.ndarray, sr: int, use_fcpe: bool = True
) -> tuple[np.ndarray, str]:
    """Extract 10 ms F0 contour and return (f0_10ms, source) where source is 'fcpe' or 'yin'."""
    if use_fcpe:
        try:
            import torch
            import torchfcpe
            if torch.cuda.is_available():
                if sr != 16_000:
                    g = math.gcd(sr, 16_000)
                    x16 = resample_poly(mono, 16_000 // g, sr // g).astype(np.float32)
                else:
                    x16 = mono.astype(np.float32)
                model = torchfcpe.spawn_bundled_infer_model(device="cuda")
                wt = torch.from_numpy(x16).float().unsqueeze(0).unsqueeze(-1).cuda()
                with torch.inference_mode():
                    f0 = model.infer(
                        wt, sr=16_000, decoder_mode="local_argmax",
                        threshold=0.006, f0_min=65.0, f0_max=900.0, interp_uv=False,
                    )
                return f0.squeeze().detach().cpu().numpy().astype(np.float64), "fcpe"
        except Exception:
            pass
    return extract_f0_yin_10ms(mono, sr), "yin"


def extract_f0_10ms(mono: np.ndarray, sr: int, use_fcpe: bool = True) -> np.ndarray:
    """Extract 10 ms F0 contour (prefers CUDA torchfcpe when installed, falls back cleanly to pure-NumPy YIN)."""
    f0, _ = _extract_f0_10ms_with_source(mono, sr, use_fcpe=use_fcpe)
    return f0


def compute_welch_psd(
    mono: np.ndarray,
    sr: int,
    *,
    nperseg: int = 8192,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute a bounded-memory, fast-FFT Hann-windowed power spectrum ``(freqs, spec_pow)``.

    For clips with ``len(mono) <= nperseg``, computes a single Hann-windowed ``rfft``
    zero-padded to ``scipy.fft.next_fast_len(n, real=True)`` to avoid Bluestein
    fallbacks on prime lengths. For longer clips, averages 50%-overlapped Hann
    segments of length ``nperseg`` in bounded chunks (O(1) peak memory).
    """
    y = np.asarray(mono, dtype=np.float64)
    if y.ndim > 1:
        y = np.mean(y, axis=-1) if y.shape[-1] <= 8 else np.mean(y, axis=0)
    y = np.nan_to_num(y.reshape(-1), nan=0.0, posinf=0.0, neginf=0.0)
    n_samples = len(y)
    sr_int = int(sr)
    if n_samples == 0 or sr_int <= 0:
        return np.zeros(0, dtype=np.float64), np.zeros(0, dtype=np.float64)

    seg_cap = max(int(nperseg), 64)
    if n_samples <= seg_cap:
        win = np.hanning(n_samples) if n_samples > 1 else np.ones(1, dtype=np.float64)
        n_fft = int(next_fast_len(n_samples, real=True))
        spec = np.fft.rfft(y * win, n=n_fft)
        spec_pow = spec.real * spec.real + spec.imag * spec.imag
        freqs = np.fft.rfftfreq(n_fft, d=1.0 / float(sr_int))
        return freqs, spec_pow

    seg_len = seg_cap
    n_fft = int(next_fast_len(seg_len, real=True))
    hop = max(seg_len // 2, 1)
    win = np.hanning(seg_len)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / float(sr_int))

    frames_view = sliding_window_view(y, seg_len)[::hop]
    n_frames = frames_view.shape[0]
    acc = np.zeros(freqs.shape[0], dtype=np.float64)
    chunk_frames = 128
    for start in range(0, n_frames, chunk_frames):
        batch = frames_view[start : start + chunk_frames] * win
        spec = np.fft.rfft(batch, n=n_fft, axis=1)
        acc += np.sum(spec.real * spec.real + spec.imag * spec.imag, axis=0)

    total_frames = n_frames
    last_end = (n_frames - 1) * hop + seg_len
    if last_end < n_samples:
        tail = y[n_samples - seg_len :] * win
        spec_t = np.fft.rfft(tail, n=n_fft)
        acc += spec_t.real * spec_t.real + spec_t.imag * spec_t.imag
        total_frames += 1

    spec_pow = acc / float(total_frames)
    return freqs, spec_pow


@dataclass(frozen=True)
class F0FeatureEntry:
    """Cached 10 ms F0 contour with extraction provenance."""

    f0_10ms: np.ndarray
    f0_source: str  # "yin" | "fcpe"
    bandlimited: bool
    is_raw_extracted: bool = True


@dataclass
class AudioFeatureBundle:
    """Per-call shared mono audio and lazy DSP feature cache for scorecard sub-auditors."""

    audio: np.ndarray
    sr: int
    cpps_10ms: np.ndarray | None = None
    psd_cache: tuple[np.ndarray, np.ndarray] | None = None
    f0_entries: dict[tuple[bool, bool], F0FeatureEntry] = field(default_factory=dict)

    def __post_init__(self) -> None:
        arr = np.asarray(self.audio, dtype=np.float64)
        if arr.ndim > 1:
            arr = arr.mean(axis=1)
        self.audio = arr.reshape(-1).copy()
        self.sr = int(self.sr)
        if self.cpps_10ms is not None:
            self.cpps_10ms = np.asarray(self.cpps_10ms, dtype=np.float64).copy()

    def get_psd(self) -> tuple[np.ndarray, np.ndarray]:
        """Return copies of ``(freqs, spec_pow)`` from the cached Welch/fast-FFT PSD."""
        if self.psd_cache is None:
            self.psd_cache = compute_welch_psd(self.audio, self.sr)
        freqs, spec_pow = self.psd_cache
        return freqs.copy(), spec_pow.copy()

    def get_cpps_10ms(self) -> np.ndarray:
        """Return a copy of the 10 ms CPPS contour, computing it at most once."""
        if self.cpps_10ms is None:
            from . import glitch_forensics

            self.cpps_10ms = np.asarray(
                glitch_forensics._compute_cpps_10ms(self.audio, self.sr),
                dtype=np.float64,
            )
        return self.cpps_10ms.copy()

    def get_f0_entry(
        self,
        *,
        use_fcpe: bool = False,
        archival_bandlimit: bool = False,
        bandlimited_audio: np.ndarray | None = None,
    ) -> F0FeatureEntry:
        """Return a cached 10 ms F0 entry (with a copied array) for the requested DSP settings."""
        req_fcpe = bool(use_fcpe)
        bandlimited = bool(archival_bandlimit and self.sr >= 8000)
        key = (req_fcpe, bandlimited)
        cached = self.f0_entries.get(key)
        if cached is not None:
            return F0FeatureEntry(
                f0_10ms=cached.f0_10ms.copy(),
                f0_source=cached.f0_source,
                bandlimited=cached.bandlimited,
                is_raw_extracted=cached.is_raw_extracted,
            )

        if bandlimited:
            if bandlimited_audio is not None:
                sig = np.asarray(bandlimited_audio, dtype=np.float64).reshape(-1)
            else:
                nyq = 0.5 * float(self.sr)
                sos_bp = butter(
                    3,
                    [110.0 / nyq, min(0.94, 3000.0 / nyq)],
                    btype="bandpass",
                    output="sos",
                )
                sig = np.asarray(sosfiltfilt(sos_bp, self.audio), dtype=np.float64)
        else:
            sig = self.audio

        if req_fcpe:
            f0_raw, source = _extract_f0_10ms_with_source(sig, self.sr, use_fcpe=True)
        else:
            f0_raw = extract_f0_yin_10ms(sig, self.sr)
            source = "yin"

        entry = F0FeatureEntry(
            f0_10ms=np.asarray(f0_raw, dtype=np.float64).reshape(-1).copy(),
            f0_source=source,
            bandlimited=bandlimited,
            is_raw_extracted=True,
        )
        self.f0_entries[key] = entry
        if req_fcpe and source == "yin" and (False, bandlimited) not in self.f0_entries:
            self.f0_entries[(False, bandlimited)] = entry
        return F0FeatureEntry(
            f0_10ms=entry.f0_10ms.copy(),
            f0_source=entry.f0_source,
            bandlimited=entry.bandlimited,
            is_raw_extracted=entry.is_raw_extracted,
        )

    def get_f0_10ms(
        self,
        *,
        use_fcpe: bool = False,
        archival_bandlimit: bool = False,
        bandlimited_audio: np.ndarray | None = None,
    ) -> np.ndarray:
        """Return a copy of the cached 10 ms F0 contour for the requested DSP settings."""
        return self.get_f0_entry(
            use_fcpe=use_fcpe,
            archival_bandlimit=archival_bandlimit,
            bandlimited_audio=bandlimited_audio,
        ).f0_10ms


def _dtw_sakoe_chiba(real_c: np.ndarray, ref_c: np.ndarray, band_frames: int = 16) -> tuple[np.ndarray, float]:
    n_r, n_s = len(real_c), len(ref_c)
    if n_r < 4 or n_s < 4:
        return np.zeros(max(1, n_s), dtype=np.int32), 250.0
    scale = n_r / float(n_s)
    INF = 1e12
    dp = np.full((n_s + 1, n_r + 1), INF, dtype=np.float64)
    ptr = np.zeros((n_s + 1, n_r + 1), dtype=np.int8)
    dp[0, 0] = 0.0
    for j in range(1, n_s + 1):
        center = int(round(j * scale))
        i_lo = max(1, center - band_frames)
        i_hi = min(n_r, center + band_frames)
        sc = ref_c[j - 1]
        for i in range(i_lo, i_hi + 1):
            rc = real_c[i - 1]
            if sc <= 0.0 and rc <= 0.0:
                cost = 0.0
            elif sc <= 0.0 or rc <= 0.0:
                cost = 95.0
            else:
                cost = min(300.0, abs(rc - sc))
            a = dp[j - 1, i - 1]
            b = dp[j - 1, i] + 15.0
            c = dp[j, i - 1] + 15.0
            if a <= b and a <= c:
                dp[j, i] = a + cost; ptr[j, i] = 0
            elif b <= c:
                dp[j, i] = b + cost; ptr[j, i] = 1
            else:
                dp[j, i] = c + cost; ptr[j, i] = 2
    j, i = n_s, n_r
    if not math.isfinite(dp[j, i]):
        fin = np.where(np.isfinite(dp[n_s, 1:]))[0]
        if len(fin) == 0:
            return np.clip(np.round(np.arange(n_s) * scale).astype(np.int32), 0, n_r - 1), 220.0
        i = int(fin[np.argmin(dp[n_s, fin + 1])]) + 1
    mapping = np.zeros(n_s, dtype=np.int32)
    warps = []
    while j > 0 and i > 0:
        mapping[j - 1] = i - 1
        warps.append(((i - 1) - (j - 1) * scale) * 10.0)
        p = ptr[j, i]
        if p == 0:
            j -= 1; i -= 1
        elif p == 1:
            j -= 1
        else:
            i -= 1
    return mapping, round(float(np.sqrt(np.mean(np.square(warps)))) if warps else 200.0, 1)


def compute_uncorrected_pitch_truth(
    f0_10ms: np.ndarray,
    phrases: list[dict[str, Any]],
    t_offset: float = 0.0,
) -> dict[str, Any]:
    """ZERO BIAS-SUBTRACTION absolute pitch truth vs target score (A4 = 440 Hz)."""
    abs_errs: list[float] = []
    signed_errs: list[float] = []
    durs_all: list[float] = []
    per_ph_r: list[float] = []
    syl_counts: list[int] = []
    note_details: list[dict[str, Any]] = []
    worst_ph_mae = 0.0
    worst_ph_sour = 0.0
    worst_ph_corr = 1.0
    broken_phrases: list[str] = []

    for ph in phrases:
        if ph.get("role") == "harmony_support":
            continue
        notes = ph.get("sembridge_notes") or ph.get("notes") or []
        st_s = float(ph.get("start_sec", 0.0)) - t_offset
        en_s = float(ph.get("end_sec", len(f0_10ms) * 0.010)) - t_offset
        if en_s <= 0.1 or st_s >= len(f0_10ms) * 0.010 - 0.1:
            continue
        f_a = max(0, int(round((st_s - 0.10) * 100)))
        f_b = min(len(f0_10ms), int(round((en_s + 0.35) * 100)))
        ph_f0 = f0_10ms[f_a:f_b]
        real_c = np.where(ph_f0 > 65.0, 1200.0 * np.log2(np.maximum(65.0, ph_f0) / 440.0) + 6900.0, 0.0)

        ref_list, note_spans = [], []
        cur_f = 0
        n_sung = 0
        clause_counts: list[int] = [0]
        for n in notes:
            dur = float(n.get("duration", n.get("duration_sec", 0.0)))
            nf = max(1, int(round(dur / 0.010)))
            p = int(n.get("pitch", 0))
            ref_list.extend([float(p * 100.0) if p > 0 else 0.0] * nf)
            if p > 0:
                n_sung += 1
                clause_counts[-1] += 1
                note_spans.append((cur_f, cur_f + nf, float(p * 100.0), dur, str(n.get("text", "")), st_s + cur_f * 0.010))
            elif dur >= 0.20 and clause_counts[-1] > 0:
                clause_counts.append(0)
            cur_f += nf
        if n_sung == 0:
            continue
        for cc in clause_counts:
            if cc > 0:
                syl_counts.append(cc)
        mapping, _ = _dtw_sakoe_chiba(real_c, np.array(ref_list, dtype=np.float64), band_frames=16)

        obs = []
        ph_abs: list[float] = []
        ph_durs: list[float] = []
        for fs0, fs1, sc_c, dur, wtxt, note_t in note_spans:
            if dur < 0.15:
                continue
            r0 = int(mapping[min(len(mapping) - 1, fs0)])
            r1 = int(mapping[min(len(mapping) - 1, max(fs0, fs1 - 1))]) + 1
            if r1 <= r0 + 2:
                continue
            seg_len = r1 - r0
            tl = min(13, int(round(0.25 * seg_len)))
            tr = int(round(0.15 * seg_len))
            core = real_c[r0 + tl : max(r0 + tl + 1, r1 - tr)]
            voiced = core[core > 0.0]
            if len(voiced) < 3:
                continue
            med_c = float(np.median(voiced))
            err = med_c - sc_c  # UNCORRECTED ABSOLUTE CENT ERROR!
            signed_errs.append(err)
            abs_errs.append(abs(err))
            durs_all.append(dur)
            ph_abs.append(abs(err))
            ph_durs.append(dur)
            obs.append((sc_c, med_c))
            note_details.append({
                "pid": str(ph.get("pid", "")),
                "word": wtxt,
                "time_sec": round(note_t + t_offset, 2),
                "target_midi": int(round(sc_c / 100.0)),
                "err_cents": round(err, 1),
                "dur_sec": round(dur, 3),
            })

        ph_r_val: float | None = None
        if len(obs) >= 3:
            si = np.diff([a for a, _ in obs])
            ri = np.diff([b for _, b in obs])
            if np.std(si) > 1e-6 and np.std(ri) > 1e-6:
                ph_r_val = float(np.corrcoef(si, ri)[0, 1])
                per_ph_r.append(ph_r_val)

        if len(ph_durs) >= 3:
            ph_tot = sum(ph_durs)
            ph_mae = sum(e * d for e, d in zip(ph_abs, ph_durs)) / ph_tot
            ph_sour = 100.0 * sum(d for e, d in zip(ph_abs, ph_durs) if e > 55.0) / ph_tot
            worst_ph_mae = max(worst_ph_mae, ph_mae)
            worst_ph_sour = max(worst_ph_sour, ph_sour)
            if ph_r_val is not None:
                worst_ph_corr = min(worst_ph_corr, ph_r_val)
            if (ph_r_val is not None and ph_r_val < 0.70) or (ph_mae > 80.0 and ph_sour >= 25.0):
                pid_lbl = str(ph.get("pid", "p"))
                r_txt = f"{ph_r_val:.2f}" if ph_r_val is not None else "n/a"
                broken_phrases.append(f"{pid_lbl}(mae={ph_mae:.0f}c,r={r_txt},sour={ph_sour:.0f}%)")

    if not durs_all:
        return {
            "abs_median_c": 0.0, "abs_mae_c": 999.0, "abs_arpa_25c": 0.0,
            "abs_arpa_40c": 0.0, "abs_sour_gt55c": 100.0, "interval_corr": 0.0,
            "mean_syl_per_phrase": 0.0, "worst_phrase_mae_c": 0.0,
            "worst_phrase_sour_pct": 0.0, "worst_phrase_corr": 0.0,
            "broken_phrase_count": 0, "broken_phrases": [],
            "worst_notes": [], "note_details": [],
        }

    tot_d = sum(durs_all)
    worst = sorted(note_details, key=lambda x: abs(x["err_cents"]), reverse=True)[:8]
    return {
        "abs_median_c": round(float(np.median(signed_errs)), 1),
        "abs_mae_c": round(float(sum(e * d for e, d in zip(abs_errs, durs_all)) / tot_d), 1),
        "abs_arpa_25c": round(100.0 * sum(d for e, d in zip(abs_errs, durs_all) if e <= 25.0) / tot_d, 1),
        "abs_arpa_40c": round(100.0 * sum(d for e, d in zip(abs_errs, durs_all) if e <= 40.0) / tot_d, 1),
        "abs_sour_gt55c": round(100.0 * sum(d for e, d in zip(abs_errs, durs_all) if e > 55.0) / tot_d, 1),
        "interval_corr": round(float(np.mean(per_ph_r)), 3) if per_ph_r else 0.0,
        "mean_syl_per_phrase": round(float(np.mean(syl_counts)), 2) if syl_counts else 0.0,
        "worst_phrase_mae_c": round(worst_ph_mae, 1),
        "worst_phrase_sour_pct": round(worst_ph_sour, 1),
        "worst_phrase_corr": round(worst_ph_corr, 3) if per_ph_r else 0.0,
        "broken_phrase_count": len(broken_phrases),
        "broken_phrases": broken_phrases[:8],
        "worst_notes": worst,
        "note_details": note_details,
    }


def compute_backing_consonance_and_mode(f0_10ms: np.ndarray, inst_mono: np.ndarray, sr: int) -> dict[str, Any]:
    """Score-free 36-bin/octave harmonic filterbank consonance + automatic Major/Minor mode detection."""
    hop = max(1, int(round(sr * 0.010)))
    n_fft = 8192
    f_bins, _, Z = stft(inst_mono.astype(np.float64), fs=sr, nperseg=n_fft, noverlap=n_fft - hop, padded=True)
    mag = np.abs(Z)
    # Project FFT bins (C2=65.4Hz .. C6=1046.5Hz) into 36 pitch-class microbins (33.3 cents each)
    valid = (f_bins >= 62.0) & (f_bins <= 1100.0)
    fv = f_bins[valid]
    mv = mag[valid, :]
    midi_bins = 69.0 + 12.0 * np.log2(fv / 440.0)
    pc36_idx = np.round((midi_bins % 12.0) * 3.0).astype(np.int32) % 36

    chroma36 = np.zeros((36, mv.shape[1]), dtype=np.float64)
    for b_i in range(len(pc36_idx)):
        chroma36[pc36_idx[b_i]] += mv[b_i]
    chroma12 = chroma36.reshape(12, 3, -1).sum(axis=1)
    # Krumhansl-Schmuckler automatic major vs minor mode correlation on backing!
    mean_c12 = chroma12.mean(axis=1)
    best_maj, best_min = -1.0, -1.0
    for shift in range(12):
        rot = np.roll(mean_c12, -shift)
        if np.std(rot) > 1e-9:
            best_maj = max(best_maj, float(np.corrcoef(rot, _KS_MAJOR)[0, 1]))
            best_min = max(best_min, float(np.corrcoef(rot, _KS_MINOR)[0, 1]))
    detected_mode = "major" if best_maj > best_min + 0.06 else "minor_blues"

    chroma36_norm = chroma36 / (np.max(chroma36, axis=0, keepdims=True) + 1e-8)
    n_fr = min(len(f0_10ms), chroma36_norm.shape[1])
    support_vals, rub_vals = [], []
    rough_frames, voiced_frames = 0, 0
    for i in range(n_fr):
        hz = float(f0_10ms[i])
        if hz <= 65.0:
            continue
        voiced_frames += 1
        midi_f = 69.0 + 12.0 * math.log2(hz / 440.0)
        pc36 = int(round((midi_f % 12.0) * 3.0)) % 36
        col = chroma36_norm[:, i]
        unison = float(col[pc36])
        consonant = max(
            unison,
            0.75 * float(col[(pc36 - 9) % 36]),
            0.75 * float(col[(pc36 - 12) % 36]),
            0.80 * float(col[(pc36 - 21) % 36]),
            0.70 * float(col[(pc36 + 15) % 36]),
        )
        adj_rub = max(
            float(col[(pc36 - 1) % 36]), float(col[(pc36 + 1) % 36]),
            float(col[(pc36 - 2) % 36]), float(col[(pc36 + 2) % 36]),
            0.90 * float(col[(pc36 - 3) % 36]), 0.90 * float(col[(pc36 + 3) % 36]),
        )
        clash = max(0.0, adj_rub - unison * 1.15)
        support_vals.append(consonant)
        rub_vals.append(clash)
        if clash > 0.22:
            rough_frames += 1

    if voiced_frames < 15:
        return {
            "consonance_score": 0.0, "rub_mean": 1.0, "clash_frame_pct": 100.0,
            "detected_backing_mode": detected_mode,
        }
    return {
        "consonance_score": round(float(np.mean(support_vals)), 3),
        "rub_mean": round(float(np.mean(rub_vals)), 3),
        "clash_frame_pct": round(100.0 * rough_frames / voiced_frames, 1),
        "detected_backing_mode": detected_mode,
    }


def compute_flow_and_timbre_tells(f0_10ms: np.ndarray, voc_mono: np.ndarray, sr: int) -> dict[str, float]:
    """Quantify the Visual Tell (horizontal vibrato ribbons vs EKG spikes) + 44.1 kHz air + metallic SFM."""
    voiced = f0_10ms > 65.0
    n_v = int(np.sum(voiced))
    if n_v < 20:
        return {
            "plateau_frac": 0.0, "ekg_spike_rate": 10.0, "vibrato_ribbon_std_c": 0.0,
            "sfm_2_7k": 1.0, "phase_disp_1p5_7p5k": 1.0, "air_db": -90.0, "crest_db": 0.0,
        }

    midi_arr = np.where(voiced, 69.0 + 12.0 * np.log2(np.maximum(65.0, f0_10ms) / 440.0), np.nan)
    midi_med = np.full_like(midi_arr, np.nan)
    for i in range(len(midi_arr)):
        if not voiced[i]:
            continue
        win = midi_arr[max(0, i - 4) : min(len(midi_arr), i + 5)]
        wv = win[np.isfinite(win)]
        if len(wv) >= 3:
            midi_med[i] = float(np.median(wv))

    # Horizontal vibrato ribbon plateaus (>= 220 ms within ±0.70 st)
    plateau_mask = np.zeros(len(midi_med), dtype=bool)
    ribbon_stds: list[float] = []
    i = 0
    while i < len(midi_med):
        if not np.isfinite(midi_med[i]):
            i += 1
            continue
        j = i
        anchor = midi_med[i]
        while j < len(midi_med) and np.isfinite(midi_med[j]) and abs(midi_med[j] - anchor) <= 0.70:
            if (j - i) % 5 == 4:
                anchor = float(np.median(midi_med[i : j + 1]))
            j += 1
        if (j - i) >= 22:
            plateau_mask[i:j] = True
            raw_seg = midi_arr[i:j]
            raw_seg = raw_seg[np.isfinite(raw_seg)]
            if len(raw_seg) >= 18:
                t_idx = np.arange(len(raw_seg), dtype=np.float64)
                sl, ic = np.polyfit(t_idx, raw_seg * 100.0, 1)
                ribbon_stds.append(float(np.std(raw_seg * 100.0 - (sl * t_idx + ic))))
        i = max(i + 1, j)

    plateau_frac = float(np.sum(plateau_mask)) / max(1, n_v)

    ekg_spikes = 0
    for k in range(0, len(midi_med) - 25, 12):
        seg = midi_med[k : k + 25]
        sv = seg[np.isfinite(seg)]
        if len(sv) >= 12 and (float(np.max(sv)) - float(np.min(sv))) >= 3.5:
            ekg_spikes += 1
    ekg_rate = ekg_spikes / max(0.5, n_v * 0.010)

    # Active vocal spectral flatness (2-7 kHz metallic guard), phase dispersion (1.5-7.5 kHz), 10-16 kHz Air & crest
    hop_e = max(1, int(sr * 0.020))
    n_e = len(voc_mono) // hop_e
    if n_e >= 4:
        rms_e = np.sqrt(np.mean(voc_mono[: n_e * hop_e].reshape(n_e, hop_e) ** 2, axis=1) + 1e-12)
        db_e = 20.0 * np.log10(rms_e)
        pk_db = float(np.max(db_e))
        act_chunks = [voc_mono[idx * hop_e : (idx + 1) * hop_e] for idx in range(n_e) if db_e[idx] > pk_db - 32.0]
        act_w = np.concatenate(act_chunks) if act_chunks else voc_mono
        voiced_db = db_e[db_e > pk_db - 32.0]
        crest = float(np.percentile(voiced_db, 90) - np.percentile(voiced_db, 15)) if len(voiced_db) >= 6 else 0.0
    else:
        act_w, crest = voc_mono, 0.0

    n_fft = 2048
    f_st, _, Z = stft(act_w.astype(np.float64), fs=sr, nperseg=n_fft, noverlap=n_fft - 512)
    mag = np.abs(Z)
    phase = np.angle(Z)
    band_ph = (f_st >= 1500.0) & (f_st <= 7500.0)
    if mag.shape[1] >= 3 and np.any(band_ph):
        d2_ph = np.angle(np.exp(1j * (phase[band_ph, 2:] - 2.0 * phase[band_ph, 1:-1] + phase[band_ph, :-2])))
        wm = mag[band_ph, 1:-1]
        phase_disp = float(np.sum(np.abs(d2_ph) * wm) / (np.sum(wm) + 1e-9))
    else:
        phase_disp = 0.0

    band_sfm = (f_st >= 2000.0) & (f_st <= 7000.0)
    if np.any(band_sfm):
        p_b = (mag[band_sfm] ** 2) + 1e-18
        sfm_2_7k = float(np.median(np.exp(np.mean(np.log(p_b), axis=0)) / (np.mean(p_b, axis=0) + 1e-18)))
    else:
        sfm_2_7k = 0.0

    pwr = np.mean(mag ** 2, axis=1) + 1e-18
    mid_b = (f_st >= 1000.0) & (f_st <= 4000.0)
    air_b = (f_st >= 10000.0) & (f_st <= min(16000.0, sr * 0.49))
    if np.any(air_b) and np.any(mid_b):
        air_db = float(10.0 * math.log10(float(np.mean(pwr[air_b]))) - 10.0 * math.log10(float(np.mean(pwr[mid_b]))))
    else:
        air_db = -90.0

    return {
        "plateau_frac": round(plateau_frac, 3),
        "ekg_spike_rate": round(ekg_rate, 2),
        "vibrato_ribbon_std_c": round(float(np.median(ribbon_stds)), 1) if ribbon_stds else 0.0,
        "sfm_2_7k": round(sfm_2_7k, 4),
        "phase_disp_1p5_7p5k": round(phase_disp, 4),
        "air_db": round(air_db, 1),
        "crest_db": round(crest, 2),
    }


def evaluate_phrase_pitch_with_rests(
    f0_10ms: np.ndarray,
    notes: list[dict[str, Any]],
    *,
    vowel_onset_sec: float = 0.0,
    max_shift_down_cents: float = 65.0,
    max_shift_up_cents: float = 35.0,
) -> dict[str, Any]:
    """Evaluate per-note pitch accuracy on a 10 ms F0 contour while preserving rests.

    Walks ``cur_t`` sequentially across all items in ``notes``. Rest entries
    (``pitch <= 0`` or text/word == ``"<SP>"``) advance ``cur_t`` and accumulate
    ``rest_sec_preserved`` without recording pitch error.
    """
    f0 = np.asarray(f0_10ms, dtype=np.float64).reshape(-1)
    n_frames = f0.size
    cur_t = float(vowel_onset_sec)
    rest_sec_preserved = 0.0
    voiced_errs: list[float] = []
    unvoiced_count = 0
    last_pitched_err: float | None = None

    for note in notes:
        pitch = int(note.get("pitch", 0) or 0)
        dur = float(note.get("duration", note.get("duration_sec", 0.0)) or 0.0)
        label = str(note.get("text") or note.get("word") or "")
        if dur < 0.0:
            dur = 0.0

        if pitch <= 0 or label == "<SP>":
            rest_sec_preserved += dur
            cur_t += dur
            continue

        if dur <= 0.0:
            continue

        t0 = cur_t + 0.14 * dur
        t1 = cur_t + 0.86 * dur
        i0 = max(0, min(n_frames, int(round(t0 * 100.0))))
        i1 = max(i0, min(n_frames, int(round(t1 * 100.0))))
        seg = f0[i0:i1]
        v = seg[seg > 70.0]

        if v.size >= 3:
            median_midi = 69.0 + 12.0 * float(np.log2(float(np.median(v)) / 440.0))
            err_c = (median_midi - float(pitch)) * 100.0
            voiced_errs.append(err_c)
            last_pitched_err = err_c
        else:
            unvoiced_count += 1
            last_pitched_err = None

        cur_t += dur

    if voiced_errs:
        arr_errs = np.asarray(voiced_errs, dtype=np.float64)
        raw_bias_cents = float(np.median(arr_errs))
        recommended_shift_cents = float(
            -np.clip(raw_bias_cents, -float(max_shift_down_cents), float(max_shift_up_cents))
        )
        calibrated_mae_cents = float(np.mean(np.abs(arr_errs + recommended_shift_cents)))
    else:
        raw_bias_cents = 0.0
        recommended_shift_cents = 0.0
        calibrated_mae_cents = 999.0

    if last_pitched_err is not None:
        final_hold_mae_cents = float(abs(last_pitched_err + recommended_shift_cents))
    else:
        final_hold_mae_cents = 999.0

    return {
        "raw_bias_cents": round(raw_bias_cents, 3),
        "recommended_shift_cents": round(recommended_shift_cents, 3),
        "calibrated_mae_cents": round(calibrated_mae_cents, 3),
        "final_hold_mae_cents": round(final_hold_mae_cents, 3),
        "voiced_note_count": len(voiced_errs),
        "unvoiced_note_count": unvoiced_count,
        "rest_sec_preserved": round(rest_sec_preserved, 4),
    }
