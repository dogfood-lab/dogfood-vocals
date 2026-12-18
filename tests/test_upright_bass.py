"""Sprint 22 tests: woody upright double bass <= 650 Hz excitation & 90 Hz body resonance (PAT-016)."""

from __future__ import annotations

import numpy as np

from dogfood_vocals.upright_bass import BassNote, render_upright_bass


def _band_energy(sig: np.ndarray, sr: int, lo_hz: float, hi_hz: float) -> float:
    mono = np.mean(sig, axis=1) if sig.ndim == 2 else sig
    spec = np.fft.rfft(mono)
    freqs = np.fft.rfftfreq(len(mono), d=1.0 / sr)
    mask = (freqs >= lo_hz) & (freqs < hi_hz)
    return float(np.sum(np.abs(spec[mask]) ** 2))


def _spectral_centroid_hz(sig: np.ndarray, sr: int) -> float:
    mono = np.mean(sig, axis=1) if sig.ndim == 2 else sig
    mag = np.abs(np.fft.rfft(mono))
    freqs = np.fft.rfftfreq(len(mono), d=1.0 / sr)
    return float(np.sum(freqs * mag) / max(1e-12, float(np.sum(mag))))


def test_woody_upright_bass_low_glare_and_body_resonance() -> None:
    sr = 44_100
    notes = [
        BassNote(start_sec=0.1, duration_sec=1.2, midi=33, velocity=105),
        BassNote(start_sec=1.5, duration_sec=1.2, midi=40, velocity=110),
        BassNote(start_sec=2.9, duration_sec=1.2, midi=45, velocity=115),
    ]
    stereo = render_upright_bass(notes, total_duration_sec=4.5, sr=sr, seed=2026)

    assert stereo.shape == (int(4.5 * sr), 2)
    assert np.all(np.isfinite(stereo))

    e_total = _band_energy(stereo, sr, 20.0, 16000.0)
    e_body = _band_energy(stereo, sr, 60.0, 140.0)
    e_glare = _band_energy(stereo, sr, 2000.0, 12000.0)

    # Strong woody body resonance around 90 Hz and strictly suppressed > 2 kHz metallic pluck glare
    assert e_body / max(1e-12, e_total) > 0.35
    assert e_glare / max(1e-12, e_total) < 0.002

    # Warm woody spectral centroid stays well below 450 Hz even at high pluck velocities
    centroid = _spectral_centroid_hz(stereo, sr)
    assert centroid < 450.0, f"Expected woody centroid < 450 Hz, got {centroid:.1f} Hz"


def test_upright_bass_fingerboard_presence_700_1150_hz() -> None:
    sr = 44_100
    notes = [
        BassNote(start_sec=0.1, duration_sec=0.9, midi=38, velocity=100),
        BassNote(start_sec=1.1, duration_sec=0.9, midi=43, velocity=108),
    ]
    stereo = render_upright_bass(notes, total_duration_sec=2.5, sr=sr, seed=2026)
    e_total = _band_energy(stereo, sr, 20.0, 16000.0)
    e_snap = _band_energy(stereo, sr, 700.0, 1150.0)
    e_glare = _band_energy(stereo, sr, 2000.0, 12000.0)
    assert e_snap / max(1e-12, e_total) > 0.002
    assert e_glare / max(1e-12, e_total) < 0.002
