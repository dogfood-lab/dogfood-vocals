"""Visual Pitch-vs-Harmony Piano-Roll Autopsy Sheet generator (zero-dependency SVG + optional high-res PNG).

Produces the unmistakable Visual Tell chart that both human producers and local Vision LLMs
(e.g. qwen3-vl:8b-instruct) read at a glance:
  - Top panel: Yellow realized F0 contour overlaid directly on target melody boxes & harmonic pitch lines
  - Bottom panel: Uncorrected absolute cent-error stem plot vs A4=440 Hz piano
    (green band = ±25c in tune, yellow = ±25..50c, red stems > ±50c = sour out-of-tune wall!)
"""

from __future__ import annotations

import html
import math
from pathlib import Path
from typing import Any

import numpy as np

_NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def _midi_label(m: int) -> str:
    return f"{_NOTE_NAMES[m % 12]}{m // 12 - 1}"


def render_visual_sheet_svg(
    out_svg: Path,
    *,
    title: str,
    f0_10ms: np.ndarray,
    note_details: list[dict[str, Any]],
    summary_badge: str,
    t_start: float = 0.0,
) -> Path:
    """Write a crisp, self-contained dark-studio Visual Pitch-vs-Harmony SVG (zero external deps)."""
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    W, H = 1280, 680
    pad_l, pad_r, pad_t = 68, 28, 56
    top_h, gap_h, bot_h = 380, 42, 160
    plot_w = W - pad_l - pad_r
    bot_y0 = pad_t + top_h + gap_h

    n_fr = len(f0_10ms)
    dur = max(1.0, n_fr * 0.010)
    t_arr = t_start + np.arange(n_fr) * 0.010
    midi_real = np.where(f0_10ms > 65.0, 69.0 + 12.0 * np.log2(np.maximum(65.0, f0_10ms) / 440.0), np.nan)
    valid_m = midi_real[np.isfinite(midi_real)]

    tgt_m = [int(n["target_midi"]) for n in note_details] if note_details else []
    all_m = list(tgt_m) + ([int(np.percentile(valid_m, 5)), int(np.percentile(valid_m, 95))] if len(valid_m) else [50, 66])
    m_lo = max(36, min(all_m) - 2)
    m_hi = min(84, max(all_m) + 2)
    if m_hi <= m_lo + 4:
        m_hi = m_lo + 12

    def x_of(t: float) -> float:
        return pad_l + ((t - t_start) / dur) * plot_w

    def y_midi(m: float) -> float:
        return pad_t + top_h - ((m - m_lo) / (m_hi - m_lo)) * top_h

    def y_cent(c: float) -> float:
        cl = max(-150.0, min(150.0, c))
        return bot_y0 + bot_h * 0.5 - (cl / 150.0) * (bot_h * 0.48)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<rect width="100%" height="100%" fill="#0f1117"/>',
        f'<text x="{pad_l}" y="30" fill="#f8fafc" font-family="system-ui,Segoe UI,sans-serif" font-size="18" font-weight="700">{html.escape(title)}</text>',
        f'<text x="{pad_l}" y="48" fill="#94a3b8" font-family="ui-monospace,Consolas,monospace" font-size="12">{html.escape(summary_badge)}</text>',
        f'<rect x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{top_h}" fill="#131724" stroke="#283148" stroke-width="1"/>',
    ]

    # Pitch grid lines
    for m in range(m_lo, m_hi + 1):
        yy = y_midi(float(m))
        is_key = (m % 12 in (0, 5))
        parts.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{W - pad_r}" y2="{yy:.1f}" stroke="{"#36415c" if is_key else "#1e2538"}" stroke-width="{"1.0" if is_key else "0.6"}"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{yy + 3.5:.1f}" text-anchor="end" fill="#94a3b8" font-family="ui-monospace,Consolas,monospace" font-size="10">{_midi_label(m)}</text>')

    # Target note boxes
    for nd in note_details:
        tx = x_of(float(nd["time_sec"]))
        tw = max(3.0, (float(nd["dur_sec"]) / dur) * plot_w)
        ty = y_midi(float(nd["target_midi"]) + 0.35)
        th = max(4.0, y_midi(float(nd["target_midi"]) - 0.35) - ty)
        parts.append(f'<rect x="{tx:.1f}" y="{ty:.1f}" width="{tw:.1f}" height="{th:.1f}" fill="#38bdf8" fill-opacity="0.26" stroke="#38bdf8" stroke-width="1"/>')

    # Yellow realized F0 contour polyline segments (split on unvoiced gaps)
    seg_pts: list[str] = []
    stride = max(1, n_fr // 1800)
    for idx in range(0, n_fr, stride):
        mv = midi_real[idx]
        if math.isfinite(mv) and m_lo - 1 <= mv <= m_hi + 1:
            seg_pts.append(f"{x_of(float(t_arr[idx])):.1f},{y_midi(float(mv)):.1f}")
        else:
            if len(seg_pts) >= 2:
                parts.append(f'<polyline fill="none" stroke="#fde047" stroke-width="2.0" points="{" ".join(seg_pts)}"/>')
            seg_pts = []
    if len(seg_pts) >= 2:
        parts.append(f'<polyline fill="none" stroke="#fde047" stroke-width="2.0" points="{" ".join(seg_pts)}"/>')

    # Bottom panel: Uncorrected absolute cent-error stems
    parts.append(f'<rect x="{pad_l}" y="{bot_y0}" width="{plot_w}" height="{bot_h}" fill="#131724" stroke="#283148" stroke-width="1"/>')
    y_p25, y_m25 = y_cent(25.0), y_cent(-25.0)
    y_p50, y_m50 = y_cent(50.0), y_cent(-50.0)
    y0 = y_cent(0.0)
    parts.append(f'<rect x="{pad_l}" y="{y_p25:.1f}" width="{plot_w}" height="{y_m25 - y_p25:.1f}" fill="#22c55e" fill-opacity="0.16"/>')
    parts.append(f'<line x1="{pad_l}" y1="{y0:.1f}" x2="{W - pad_r}" y2="{y0:.1f}" stroke="#64748b" stroke-width="1"/>')
    parts.append(f'<line x1="{pad_l}" y1="{y_p50:.1f}" x2="{W - pad_r}" y2="{y_p50:.1f}" stroke="#ef4444" stroke-dasharray="5,4" stroke-width="0.9"/>')
    parts.append(f'<line x1="{pad_l}" y1="{y_m50:.1f}" x2="{W - pad_r}" y2="{y_m50:.1f}" stroke="#ef4444" stroke-dasharray="5,4" stroke-width="0.9"/>')
    for lbl, cv in (("+100c", 100.0), ("+50c", 50.0), ("0c", 0.0), ("-50c", -50.0), ("-100c", -100.0)):
        parts.append(f'<text x="{pad_l - 8}" y="{y_cent(cv) + 3.5:.1f}" text-anchor="end" fill="#94a3b8" font-family="ui-monospace,Consolas,monospace" font-size="10">{lbl}</text>')

    for nd in note_details:
        ce = float(nd["err_cents"])
        cx = x_of(float(nd["time_sec"]) + float(nd["dur_sec"]) * 0.5)
        cy = y_cent(ce)
        col = "#22c55e" if abs(ce) <= 25.0 else ("#eab308" if abs(ce) <= 50.0 else "#ef4444")
        parts.append(f'<line x1="{cx:.1f}" y1="{y0:.1f}" x2="{cx:.1f}" y2="{cy:.1f}" stroke="{col}" stroke-width="2.0"/>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.4" fill="{col}"/>')

    parts.append(f'<text x="{pad_l}" y="{bot_y0 - 10}" fill="#cbd5e1" font-family="system-ui,Segoe UI,sans-serif" font-size="12" font-weight="600">UNCORRECTED Absolute Pitch Error vs Piano (A4=440 Hz) — Green ≤±25c | Yellow ±25..50c | Red &gt;±50c Sour</text>')
    parts.append("</svg>")
    out_svg.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return out_svg


def render_visual_sheet_png(
    out_png: Path,
    *,
    title: str,
    f0_10ms: np.ndarray,
    note_details: list[dict[str, Any]],
    summary_badge: str,
    t_start: float = 0.0,
) -> Path | None:
    """Optional high-res PNG Visual Tell sheet via matplotlib (used by Vision Eye models like qwen3-vl:8b)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    out_png.parent.mkdir(parents=True, exist_ok=True)
    n_fr = len(f0_10ms)
    t_arr = t_start + np.arange(n_fr) * 0.010
    midi_real = np.where(f0_10ms > 65.0, 69.0 + 12.0 * np.log2(np.maximum(65.0, f0_10ms) / 440.0), np.nan)
    valid_m = midi_real[np.isfinite(midi_real)]
    tgt_m = [int(n["target_midi"]) for n in note_details] if note_details else []
    all_m = list(tgt_m) + ([int(np.percentile(valid_m, 5)), int(np.percentile(valid_m, 95))] if len(valid_m) else [50, 66])
    m_lo, m_hi = max(36, min(all_m) - 2), min(84, max(all_m) + 2)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 7.4), gridspec_kw={"height_ratios": [3.0, 1.3]}, sharex=True)
    fig.patch.set_facecolor("#0f1117")
    ax1.set_facecolor("#12151f")
    for m in range(m_lo, m_hi + 1):
        ax1.axhline(m, color="#3a4560" if m % 12 in (0, 5) else "#222838", lw=0.8 if m % 12 in (0, 5) else 0.4)
    for nd in note_details:
        ax1.add_patch(plt.Rectangle((float(nd["time_sec"]), float(nd["target_midi"]) - 0.32), float(nd["dur_sec"]), 0.64,
                                    facecolor="#38bdf8", alpha=0.28, edgecolor="#38bdf8", lw=0.9, zorder=2))
    ax1.plot(t_arr, midi_real, color="#fde047", lw=2.0, zorder=4)
    ax1.set_ylim(m_lo - 0.5, m_hi + 0.8)
    ax1.set_yticks(range(m_lo, m_hi + 1))
    ax1.set_yticklabels([_midi_label(m) for m in range(m_lo, m_hi + 1)], color="#cbd5e1", fontsize=8)
    ax1.set_title(title, color="#f8fafc", fontsize=12, fontweight="bold")

    ax2.set_facecolor("#12151f")
    ax2.axhspan(-25, 25, color="#22c55e", alpha=0.16)
    ax2.axhline(0, color="#94a3b8", lw=0.8)
    ax2.axhline(-50, color="#ef4444", lw=0.8, ls="--")
    ax2.axhline(50, color="#ef4444", lw=0.8, ls="--")
    if note_details:
        et = [float(nd["time_sec"]) + float(nd["dur_sec"]) * 0.5 for nd in note_details]
        ec = [float(nd["err_cents"]) for nd in note_details]
        cols = ["#22c55e" if abs(c) <= 25 else ("#eab308" if abs(c) <= 50 else "#ef4444") for c in ec]
        ax2.vlines(et, 0, ec, color=cols, lw=2.0)
        ax2.scatter(et, ec, c=cols, s=34, zorder=4)
    ax2.set_ylim(-160, 160)
    ax2.set_ylabel("Error vs Piano (c)", color="#cbd5e1", fontsize=9)
    ax2.set_xlabel("Time (s)", color="#cbd5e1", fontsize=9)
    ax2.tick_params(colors="#cbd5e1")
    ax2.set_title(summary_badge, color="#fde047", fontsize=10)
    plt.tight_layout()
    plt.savefig(out_png, dpi=120, facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_png
