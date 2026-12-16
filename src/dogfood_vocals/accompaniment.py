"""Genre-agnostic $0 acoustic accompaniment & bare-melody preview renderer for dogfood-vocals.

Supports three clean pedagogical & concert styles (zero jazz drums/swing unless requested):
  - `piano_ballad`: Acoustic Salamander Concert Grand (or pure-NumPy grand fallback) + warm bass root
  - `arpeggio_68`: Rolling 6/8 broken-chord acoustic accompaniment (ideal for House of the Rising Sun, etc.)
  - `drone_and_guide`: Sustained warm cello/organ tonic drone + gentle piano guide (Bel Canto drills M01-M06)
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any
import wave

import numpy as np
from scipy.signal import butter, sosfilt

from .salamander_piano import PianoNote, SalamanderGrandSampler, default_salamander_dir

SAMPLE_RATE = 44_100
_SALAMANDER_SINGLETON: SalamanderGrandSampler | None = None


def _get_salamander() -> SalamanderGrandSampler:
    global _SALAMANDER_SINGLETON
    if _SALAMANDER_SINGLETON is None:
        _SALAMANDER_SINGLETON = SalamanderGrandSampler()
    return _SALAMANDER_SINGLETON


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _render_synth_piano(notes: list[PianoNote], total_sec: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Pure-NumPy harmonic acoustic piano fallback (zero external samples required, great for CI)."""
    n_tot = int(round(total_sec * sr))
    out = np.zeros((n_tot, 2), dtype=np.float64)
    for note in notes:
        ia = max(0, int(round(note.start_sec * sr)))
        dur = max(0.08, note.duration_sec + note.sustain_tail_sec)
        ib = min(n_tot, ia + int(round(dur * sr)))
        if ib <= ia:
            continue
        t = np.arange(ib - ia, dtype=np.float64) / sr
        f0 = _midi_to_hz(note.midi)
        vel_g = (max(1, min(127, note.velocity)) / 127.0) ** 1.35
        sig = np.zeros_like(t)
        # Mild string inharmonicity + velocity-dependent brightness
        b_inharm = 0.00018
        max_h = min(14, int((sr * 0.42) / max(30.0, f0)))
        for k in range(1, max_h + 1):
            fk = k * f0 * math.sqrt(1.0 + b_inharm * k * k)
            decay = max(0.18, (2.2 / (k ** 0.72)) * (60.0 / max(36.0, float(note.midi))))
            amp = (1.0 / (k ** (1.35 - 0.30 * vel_g))) * np.exp(-t / decay)
            sig += amp * np.sin(2.0 * math.pi * fk * t + 0.17 * k)
        # Fast hammer attack + smooth damper release after duration_sec
        att = np.minimum(1.0, t / 0.007)
        rel = np.where(t <= note.duration_sec, 1.0, np.exp(-(t - note.duration_sec) / 0.14))
        sig = sig * att * rel * vel_g * 0.28
        # Gentle stereo keyboard image (low left -> high right)
        pan = max(-0.45, min(0.45, (note.midi - 60.0) / 36.0))
        gl = math.sqrt(0.5 * (1.0 - pan))
        gr = math.sqrt(0.5 * (1.0 + pan))
        out[ia:ib, 0] += sig * gl
        out[ia:ib, 1] += sig * gr
    return out


def _render_cello_drone(
    chords: list[dict[str, Any]],
    total_sec: float,
    sr: int = SAMPLE_RATE,
    gain: float = 0.24,
) -> np.ndarray:
    """Warm bowed cello/organ harmonic drone for pure-pitch vocal drills & ballads."""
    n_tot = int(round(total_sec * sr))
    out = np.zeros((n_tot, 2), dtype=np.float64)
    for ch in chords:
        st = float(ch.get("start_sec", 0.0))
        en = float(ch.get("end_sec", st + 2.0))
        bm = int(ch.get("bass_midi", min(ch.get("pitches", [45]))))
        # Place drone gently in cello register (MIDI 40..55)
        while bm < 40:
            bm += 12
        while bm > 55:
            bm -= 12
        ia = max(0, int(round(st * sr)))
        ib = min(n_tot, int(round(en * sr)))
        if ib <= ia:
            continue
        t = np.arange(ib - ia, dtype=np.float64) / sr
        fade_in = np.minimum(1.0, t / 0.18)
        fade_out = np.minimum(1.0, (t[-1] - t + 1e-6) / 0.22)
        env = fade_in * fade_out
        sig = np.zeros_like(t)
        # Root + soft open 5th cello harmonic bed
        for pitch_m, wt in ((bm, 1.0), (bm + 7, 0.34)):
            f0 = _midi_to_hz(pitch_m)
            for k in range(1, 7):
                if k * f0 > 2400.0:
                    break
                sig += (wt / (k ** 1.45)) * np.sin(2.0 * math.pi * k * f0 * t + 0.3 * k)
        sig *= env * gain * 0.30
        out[ia:ib, 0] += sig * 0.72
        out[ia:ib, 1] += sig * 0.72
    sos = butter(2, 1600.0 / (0.5 * sr), btype="low", output="sos")
    out[:, 0] = sosfilt(sos, out[:, 0])
    out[:, 1] = sosfilt(sos, out[:, 1])
    return out


def _apply_hall_reverb(stereo: np.ndarray, sr: int = SAMPLE_RATE, mix: float = 0.18) -> np.ndarray:
    """Clean studio concert-hall early reflections + warm low-passed tail."""
    n = stereo.shape[0]
    if n == 0 or mix <= 0.0:
        return stereo
    wet = np.zeros_like(stereo)
    taps_ms = ((19.0, 0.34), (37.0, 0.26), (61.0, 0.21), (89.0, 0.16), (131.0, 0.12), (181.0, 0.09))
    for i, (ms, g) in enumerate(taps_ms):
        d = int(round(ms * sr / 1000.0))
        if d < n:
            if i % 2 == 0:
                wet[d:, 0] += stereo[:-d, 0] * g
                wet[d:, 1] += stereo[:-d, 1] * (g * 0.85)
            else:
                wet[d:, 0] += stereo[:-d, 1] * (g * 0.85)
                wet[d:, 1] += stereo[:-d, 0] * g
    sos = butter(2, 3200.0 / (0.5 * sr), btype="low", output="sos")
    wet[:, 0] = sosfilt(sos, wet[:, 0])
    wet[:, 1] = sosfilt(sos, wet[:, 1])
    return (1.0 - mix) * stereo + mix * wet


def _write_wav_stereo(path: Path, stereo: np.ndarray, sr: int = SAMPLE_RATE) -> None:
    clipped = np.clip(stereo, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_clean_vocal_guide(
    score: dict[str, Any],
    out_wav: Path | str,
    *,
    melody_octave_shift: int = 12,
    include_guide_melody: bool = True,
    sr: int = SAMPLE_RATE,
    use_salamander: bool = True,
) -> dict[str, Any]:
    """Render a $0 genre-agnostic acoustic piano/drone bare-melody guide (or backing-only track).

    Set `include_guide_melody=False` to produce a clean studio backing WAV for sung vocals.
    """
    out_p = Path(out_wav)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    bpm = float(score.get("bpm", 78.0))
    ts = str(score.get("time_signature", "4/4"))
    beats_num, beat_type = (int(ts.split("/")[0]), int(ts.split("/")[1])) if "/" in ts else (4, 4)
    beat_sec = (60.0 / bpm) * (4.0 / beat_type)
    total_sec = float(score.get("total_sec", 30.0))
    style = str(score.get("accompaniment_style", "piano_ballad")).lower()

    melody_notes: list[PianoNote] = []
    comp_notes: list[PianoNote] = []

    all_syls = [
        s
        for ph in score.get("phrases", [])
        if str(ph.get("role", "solo")) != "harmony_support"
        for s in (ph.get("syllables") or [])
    ]
    p_min = min((int(s["pitch"]) for s in all_syls), default=52)
    p_max = max((int(s["pitch"]) for s in all_syls), default=64)
    p_span = max(1, p_max - p_min)

    if include_guide_melody:
        for s in all_syls:
            p = int(s["pitch"]) + melody_octave_shift
            st = float(s["start_sec"])
            dur = float(s["duration_sec"])
            norm = (int(s["pitch"]) - p_min) / p_span
            stress_b = 7 if s.get("stress") == "primary" else (2 if s.get("stress") == "secondary" else -4)
            vel = int(max(56, min(92, round(68 + 15 * norm + stress_b))))
            melody_notes.append(PianoNote(st, max(0.08, dur * 0.95), p, vel))

    chords = score.get("chords") or []
    for ch in chords:
        st = float(ch["start_sec"])
        en = float(ch["end_sec"])
        dur = max(0.25, en - st)
        bm = int(ch.get("bass_midi", min(ch.get("pitches", [43]))))
        voicings = sorted(int(m) for m in (ch.get("voicing_midis") or [m for m in ch.get("pitches", []) if m != bm]))
        if not voicings:
            voicings = [bm + 12, bm + 16, bm + 19]

        if style == "arpeggio_68" and beat_type == 8:
            # Classic rolling 6/8 acoustic arpeggio: bass -> chord up -> chord down across the 6 eighths
            arp_seq = [bm] + voicings[:3]
            if len(arp_seq) < 4:
                arp_seq.append(voicings[-1] + 12 if voicings else bm + 12)
            pattern = [arp_seq[0], arp_seq[1], arp_seq[2], arp_seq[3], arp_seq[2], arp_seq[1]]
            n_steps = max(1, int(round(dur / beat_sec)))
            for step_i in range(n_steps):
                t_step = st + step_i * beat_sec
                if t_step >= en - 0.02:
                    break
                pitch_s = pattern[step_i % len(pattern)]
                vel_s = 56 if (step_i % 6 == 0) else (48 if (step_i % 6 == 3) else 42)
                comp_notes.append(PianoNote(t_step, min(en - t_step, beat_sec * 1.9), pitch_s, vel_s))
        elif style == "drone_and_guide":
            # Soft piano harmonic anchor on Beat 1 alongside sustained cello drone
            comp_notes.append(PianoNote(st, min(dur * 0.92, 2.2), bm, 46))
            for im, vm in enumerate(voicings):
                comp_notes.append(PianoNote(st + 0.018 * im, min(dur * 0.88, 2.0), vm, 38))
        else:
            # Clean concert piano ballad: warm bass on beat 1 + gently rolled upper triad
            comp_notes.append(PianoNote(st, dur * 0.94, bm, 54))
            for im, vm in enumerate(voicings):
                comp_notes.append(PianoNote(st + 0.020 * im, dur * 0.92, vm, 46))
            # Gentle inner-voice pulse on mid-bar for long 4-beat or 3-beat chords
            if beats_num >= 3 and dur >= 2.8 * beat_sec:
                mid_t = st + (2.0 if beats_num == 4 else 1.0) * beat_sec
                for vm in voicings[:2]:
                    comp_notes.append(PianoNote(mid_t, max(0.3, en - mid_t - 0.05), vm, 36))

    salamander_ok = use_salamander and (default_salamander_dir() / "SalamanderGrandPianoV3.sfz").exists()
    engine_name = "salamander_grand" if salamander_ok else "synth_grand_fallback"
    if salamander_ok:
        sampler = _get_salamander()
        mel_44k = sampler.render(melody_notes, total_sec, sr=sr) if melody_notes else np.zeros((int(round(total_sec * sr)), 2))
        comp_44k = sampler.render(comp_notes, total_sec, sr=sr) if comp_notes else np.zeros((int(round(total_sec * sr)), 2))
    else:
        mel_44k = _render_synth_piano(melody_notes, total_sec, sr=sr) if melody_notes else np.zeros((int(round(total_sec * sr)), 2))
        comp_44k = _render_synth_piano(comp_notes, total_sec, sr=sr) if comp_notes else np.zeros((int(round(total_sec * sr)), 2))

    # Align shapes & mix cleanly
    n_tot = max(len(mel_44k), len(comp_44k), int(round(total_sec * sr)))
    mix = np.zeros((n_tot, 2), dtype=np.float64)
    mix[: len(mel_44k)] += mel_44k * 1.15
    mix[: len(comp_44k)] += comp_44k * (0.62 if include_guide_melody else 0.92)
    if style == "drone_and_guide" and chords:
        drone = _render_cello_drone(chords, total_sec, sr=sr, gain=0.22)
        mix[: len(drone)] += drone

    mix = _apply_hall_reverb(mix, sr=sr, mix=0.18)

    # Normalize cleanly to ~ -16.5 dB RMS (with -1.5 dBFS peak ceiling)
    rms = float(np.sqrt(np.mean(mix * mix) + 1e-12))
    target_rms = 10.0 ** (-16.5 / 20.0)
    gain_scale = target_rms / max(1e-6, rms)
    mix *= gain_scale
    peak = float(np.max(np.abs(mix)))
    ceiling = 10.0 ** (-1.5 / 20.0)
    if peak > ceiling:
        mix *= ceiling / peak
        peak = ceiling

    _write_wav_stereo(out_p, mix, sr=sr)
    final_rms_db = round(20.0 * math.log10(max(1e-9, float(np.sqrt(np.mean(mix * mix))))), 2)
    final_peak_db = round(20.0 * math.log10(max(1e-9, float(np.max(np.abs(mix))))), 2)
    return {
        "wav_path": str(out_p),
        "engine": engine_name,
        "style": style,
        "duration_sec": round(len(mix) / sr, 3),
        "rms_dbfs": final_rms_db,
        "peak_dbfs": final_peak_db,
        "n_melody_notes": len(melody_notes),
        "n_comp_notes": len(comp_notes),
        "n_chords": len(chords),
    }
