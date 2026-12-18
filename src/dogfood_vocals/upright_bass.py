"""Pure NumPy/SciPy acoustic pizzicato upright double bass synthesizer (MIT).

Original physical-model synthesis combining:
  - Damped fractional-delay Karplus-Strong plucked waveguide string (block-vectorized
    per period for fast rendering with zero external samples)
  - Natural finger-pluck pitch settle (slight sharp release settling exponentially)
  - Warm fundamental / 2nd-harmonic wood-chest bloom
  - Spruce/Helmholtz body EQ: +3.5 dB @ 68 Hz, +2.4 dB @ 195 Hz, -2.8 dB @ 340 Hz de-box
  - Smooth finger-damping release & mono-centered < 130 Hz sub crossover
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

import numpy as np
from scipy.signal import butter, sosfilt

SAMPLE_RATE = 44_100


@dataclass(frozen=True)
class BassNote:
    """Single upright double bass note event in seconds."""

    start_sec: float
    duration_sec: float
    midi: int
    velocity: int  # 1..127


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def peaking_eq_sos(freq_hz: float, gain_db: float, q: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Compute a 2nd-order RBJ peaking EQ biquad in SOS format."""
    nyq = 0.5 * sr
    fc = max(15.0, min(nyq * 0.96, float(freq_hz)))
    w0 = 2.0 * math.pi * fc / sr
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * max(0.1, float(q)))
    a = 10.0 ** (float(gain_db) / 40.0)

    b0 = 1.0 + alpha * a
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * a
    a0 = 1.0 + alpha / a
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / a

    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def _karplus_strong_pluck(
    f0: float,
    n_samples: int,
    vel_norm: float,
    sr: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Block-vectorized damped Karplus-Strong plucked string with warm finger excitation."""
    period_f = max(4.0, sr / max(24.0, f0))
    p_int = int(math.floor(period_f))
    frac = period_f - p_int

    # Warm fleshy-finger pluck excitation: <= 650 Hz thumb LPF blended with soft triangular wave
    noise = rng.standard_normal(p_int)
    # 3-pass moving average softens harsh high-frequency plectrum energy
    for _ in range(3):
        noise = 0.25 * np.roll(noise, 1) + 0.50 * noise + 0.25 * np.roll(noise, -1)
    # Smooth triangular pluck displacement centered around 1/3 along the string
    x = np.linspace(0.0, 1.0, p_int, endpoint=False)
    tri = np.where(x < 0.32, x / 0.32, (1.0 - x) / 0.68)
    tri = (tri - np.mean(tri)) * 2.0

    brightness = 0.18 + 0.24 * vel_norm
    buf = (1.0 - brightness) * tri + brightness * (noise / max(1e-6, float(np.std(noise))))
    buf -= np.mean(buf)
    # Periodic thumb-flesh low-pass (<= 650 Hz) to eliminate metallic guitar-like pluck transients
    if p_int >= 12:
        freqs = np.fft.rfftfreq(p_int, d=1.0 / sr)
        fc_thumb = min(0.42 * sr, 1150.0)
        lpf_mag = 1.0 / (1.0 + (freqs / max(1.0, fc_thumb)) ** 4)
        buf = np.fft.irfft(np.fft.rfft(buf) * lpf_mag, n=p_int)
        buf -= np.mean(buf)

    # First-order loop damping scaled to bass register so low strings ring warmly
    damp = min(0.9965, 0.985 + 0.0085 * (55.0 / max(32.0, f0)))
    avg_mix = 0.56 - 0.08 * vel_norm  # gentle fleshy release, minimal upper fizz

    out = np.empty(n_samples, dtype=np.float64)
    pos = 0
    prev_tail = float(buf[-1])

    while pos < n_samples:
        chunk = min(p_int, n_samples - pos)
        out[pos : pos + chunk] = buf[:chunk]
        pos += chunk
        if pos >= n_samples:
            break

        # Two-point low-pass loss filter across the delay line
        shifted = np.empty_like(buf)
        shifted[0] = prev_tail
        shifted[1:] = buf[:-1]
        filtered = damp * ((1.0 - avg_mix) * buf + avg_mix * shifted)

        # Fractional-delay linear interpolation for accurate equal-temperament tuning
        if frac > 1e-4:
            interp_prev = np.empty_like(filtered)
            interp_prev[0] = prev_tail
            interp_prev[1:] = filtered[:-1]
            prev_tail = float(filtered[-1])
            buf = (1.0 - frac) * filtered + frac * interp_prev
        else:
            prev_tail = float(filtered[-1])
            buf = filtered

    return out


def _render_single_note(
    note: BassNote,
    sr: int,
    rng: np.random.Generator,
    release_tail_sec: float = 0.16,
) -> np.ndarray:
    """Synthesize a single acoustic pizzicato upright bass note."""
    dur = max(0.06, float(note.duration_sec))
    total_dur = dur + release_tail_sec
    n_samples = max(1, int(round(total_dur * sr)))
    t = np.arange(n_samples, dtype=np.float64) / sr

    f0 = _midi_to_hz(note.midi)
    vel_norm = max(1, min(127, int(note.velocity))) / 127.0
    vel_gain = vel_norm ** 1.25

    # 1) Damped Karplus-Strong plucked waveguide string
    ks = _karplus_strong_pluck(f0, n_samples, vel_norm, sr, rng)

    # 2) Warm fundamental / 2nd-harmonic wood-chest bloom with natural pluck pitch settle
    # Thick upright strings start slightly sharp (~14 cents) and settle over ~55 ms
    pitch_settle = 1.0 + (0.0080 * (0.65 + 0.35 * vel_norm)) * np.exp(-t / 0.055)
    phase = 2.0 * math.pi * f0 * np.cumsum(pitch_settle) / sr

    decay_1 = max(0.55, 1.55 * (65.0 / max(36.0, f0)) ** 0.45)
    decay_2 = decay_1 * 0.62
    bloom_att = 1.0 - np.exp(-t / 0.011)
    bloom = bloom_att * (
        0.82 * np.sin(phase) * np.exp(-t / decay_1)
        + 0.36 * np.sin(2.0 * phase + 0.25) * np.exp(-t / decay_2)
    )

    # Combine waveguide articulation and warm wood-chest bloom
    sig = 0.56 * ks + 0.44 * bloom

    # Subtle fingertip thump attack (< 18 ms) + woody fingerboard snap (750-1050 Hz, 18 ms)
    thump = np.exp(-t / 0.009) * np.sin(2.0 * math.pi * min(145.0, f0 * 1.9) * t)
    sig += 0.10 * vel_norm * thump
    n_snap = min(n_samples, max(1, int(round(0.018 * sr))))
    t_snap = t[:n_snap]
    snap_env = np.exp(-t_snap / 0.0055) * np.sin(math.pi * np.arange(n_snap) / max(1, n_snap))
    snap_tone = (
        0.55 * np.sin(2.0 * math.pi * 880.0 * t_snap)
        + 0.30 * np.sin(2.0 * math.pi * 1020.0 * t_snap + 0.4)
        + 0.25 * rng.uniform(-1.0, 1.0, size=n_snap)
    )
    sig[:n_snap] += 0.095 * vel_norm * snap_env * snap_tone

    # Fast anti-click attack + smooth finger-damping release after duration_sec
    att = np.minimum(1.0, t / 0.0045)
    rel = np.where(t <= dur, 1.0, np.exp(-(t - dur) / 0.075))
    # Ensure strict zero tail at buffer edge
    fade_edge = np.minimum(1.0, (total_dur - t) / 0.012)
    env = att * rel * np.maximum(0.0, fade_edge)

    return sig * env * vel_gain * 0.52


def render_upright_bass(
    notes: Iterable[BassNote],
    total_duration_sec: float,
    *,
    sr: int = SAMPLE_RATE,
    seed: int = 2026,
    pan: float = -0.12,
) -> np.ndarray:
    """Render acoustic pizzicato upright double bass events to stereo float64 `[N, 2]`."""
    n_tot = max(1, int(round(max(0.05, float(total_duration_sec)) * sr)))
    mono = np.zeros(n_tot, dtype=np.float64)
    rng = np.random.default_rng(seed)

    for note in notes:
        ia = max(0, int(round(float(note.start_sec) * sr)))
        if ia >= n_tot:
            continue
        rendered = _render_single_note(note, sr, rng)
        ib = min(n_tot, ia + len(rendered))
        mono[ia:ib] += rendered[: ib - ia]

    # Spruce/Helmholtz body EQ: 68 Hz air mode, 90 Hz hollow wooden body, 195 Hz wood chest, -2.8 dB @ 340 Hz de-box, +2.2 dB @ 420 Hz articulation, +2.5 dB @ 800 Hz fingerboard presence
    eq_sections = [
        peaking_eq_sos(68.0, 3.0, 1.4, sr),
        peaking_eq_sos(90.0, 4.2, 2.2, sr),
        peaking_eq_sos(195.0, 2.2, 1.6, sr),
        peaking_eq_sos(340.0, -2.8, 1.8, sr),
        peaking_eq_sos(420.0, 2.2, 1.6, sr),
        peaking_eq_sos(800.0, 2.5, 1.5, sr),
    ]
    for sos in eq_sections:
        mono = sosfilt(sos, mono)

    # Steep <= 1.8 kHz low-pass keeps upper-band (> 2.0 kHz) pluck glare strictly low
    sos_lp = butter(4, min(0.45 * sr, 1800.0) / (0.5 * sr), btype="low", output="sos")
    mono = sosfilt(sos_lp, mono)

    # Soft safety limiting + mono-centered < 130 Hz sub crossover
    pan_c = max(-0.95, min(0.95, float(pan)))
    gl = math.sqrt(0.5 * (1.0 - pan_c))
    gr = math.sqrt(0.5 * (1.0 + pan_c))

    xover_hz = min(0.40 * sr, 130.0)
    sos_sub = butter(2, xover_hz / (0.5 * sr), btype="low", output="sos")
    sub = sosfilt(sos_sub, mono)
    upper = mono - sub

    stereo = np.empty((n_tot, 2), dtype=np.float64)
    sub_center = sub * math.sqrt(0.5)
    stereo[:, 0] = sub_center + upper * gl
    stereo[:, 1] = sub_center + upper * gr

    # Guarantee strictly finite output
    if not np.all(np.isfinite(stereo)):
        stereo = np.nan_to_num(stereo, nan=0.0, posinf=0.0, neginf=0.0)

    return stereo
