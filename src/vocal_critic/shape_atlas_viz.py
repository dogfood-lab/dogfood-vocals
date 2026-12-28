"""Two-View Empirical Vocal Shape Atlas Visualizer (Publication SVG + Interactive HTML Dashboard).

Renders the AI Studio-validated Two-View Diagnostic Layout comparing real human unaccompanied
singers (Tier-1 Full-Physics + Tier-2 Pitch/Rubato) against synthetic SVS renders:
  - Left Panel (Synchronized 5-Track Score-Phase Ribbon, phi in [0, 48] beats across New Britain):
      Track 1: Delta-F0 Micro-Contour (cents vs local tonic + Just-Intonation -14c/-16c reference ticks)
      Track 2: Demodulated Vibrato Bloom Envelope (+A_vib in cents)
      Track 3: Coupled Subglottal Dynamics (Vowel RMS dB) & Spectral Tilt (alpha-ratio dB)
      Track 4: Articulation & Aerodynamics (CPPS dB, Coda CVR dots, & Inspiratory Breath boxes)
      Track 5: Agogic Rubato Beat-Stretch Curve (r_k around 1.0x)
  - Right Panel (3 Cross-Variable Coupling Phase Portraits):
      Portrait 1: Vowel RMS (dB) vs Spectral Tilt (alpha-ratio dB) Covariance Scatter
      Portrait 2: Normalized Note Elapsed % (0-100%) vs Vibrato Extent Arch (Delayed Bloom vs Top-Hat LFO)
      Portrait 3: Coda Consonant-to-Vowel Ratio (CVR dB) & Two-Gate Human Invariant Scorecard
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .shape_profiler import NEW_BRITAIN_CANONICAL_STANZA, VocalShapeProfile

PALETTE = (
    "#2563eb",  # Royal Blue (Human Reference 1)
    "#059669",  # Emerald Green (Human Reference 2)
    "#7c3aed",  # Violet (Human Reference 3)
    "#0891b2",  # Cyan (Human Calibration 4)
    "#dc2626",  # Crimson Red (Synthetic SVS Baseline / Comparison 1)
    "#d97706",  # Amber Gold (Synthetic SVS Upgraded Master)
)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _json_for_html_script(value: Any) -> str:
    """Serialize JSON safely for embedding inside an HTML <script> tag."""
    return (
        json.dumps(value)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _polyline(xs: list[float], ys: list[float], x0: float, x1: float, y0: float, y1: float, vmin: float, vmax: float) -> str:
    if not xs or not ys or len(xs) != len(ys):
        return ""
    pts = []
    span_x = max(1e-6, xs[-1] - xs[0])
    span_v = max(1e-6, vmax - vmin)
    for x, v in zip(xs, ys):
        px = x0 + ((x - xs[0]) / span_x) * (x1 - x0)
        py = y1 - ((_clamp(v, vmin, vmax) - vmin) / span_v) * (y1 - y0)
        pts.append(f"{px:.1f},{py:.1f}")
    return " ".join(pts)


def render_shape_atlas_svg(
    profiles: list[VocalShapeProfile],
    *,
    title: str = "Empirical Vocal Shape Atlas — Real Human A Cappella vs. Open-Source SVS (Amazing Grace / New Britain)",
) -> str:
    """Render a self-contained 1800x1140 publication-grade Two-View Diagnostic SVG."""
    W, H = 1800, 1140
    LX0, LX1 = 110.0, 1170.0
    RX0, RX1 = 1245.0, 1765.0

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" style="background:#0f172a;font-family:Segoe UI,Inter,Arial,sans-serif">',
        f'<rect width="{W}" height="{H}" fill="#0f172a"/>',
        f'<text x="36" y="38" fill="#f8fafc" font-size="21" font-weight="700">{html.escape(title)}</text>',
        '<text x="36" y="61" fill="#94a3b8" font-size="13">Left: P-Center Score-Phase Ribbons (phi = 0..48 beats across 4 Phrases of New Britain)   |   Right: Cross-Variable Biomechanical Coupling Phase Portraits</text>',
    ]

    # Legend bar
    leg_x = 36.0
    for idx, prof in enumerate(profiles[:6]):
        col = PALETTE[idx % len(PALETTE)]
        dash = 'stroke-dasharray="6,4"' if prof.tier == "synthetic_render" else ""
        parts.append(f'<line x1="{leg_x:.0f}" y1="80" x2="{leg_x + 26:.0f}" y2="80" stroke="{col}" stroke-width="3.2" {dash}/>')
        lbl = f"{prof.title[:34]} ({prof.overall_human_score_0_100:.0f}/100)"
        parts.append(f'<text x="{leg_x + 32:.0f}" y="84" fill="#e2e8f0" font-size="12" font-weight="600">{html.escape(lbl)}</text>')
        leg_x += min(295.0, 44.0 + len(lbl) * 6.5)

    # 5 Left-panel synchronized tracks
    tracks = [
        ("1. Micro-Pitch Delta-F0 (cents)", "delta_f0_cents", -95.0, 95.0, 0.0, 112.0, 268.0),
        ("2. Vibrato Extent A_vib (cents)", "vib_extent_cents", 0.0, 68.0, 20.0, 294.0, 442.0),
        ("3. Vowel Dynamics RMS (rel dB)", "rms_vowel_rel_db", -34.0, 4.0, -6.0, 468.0, 616.0),
        ("4. Spectral Tilt alpha (dB) & Breaths", "alpha_tilt_db", -34.0, 4.0, -16.0, 642.0, 790.0),
        ("5. Agogic Rubato Beat-Stretch (r_k)", "rubato_ratio", 0.40, 1.95, 1.0, 816.0, 964.0),
    ]

    for t_title, key, vmin, vmax, ref_v, y0, y1 in tracks:
        parts.append(f'<rect x="{LX0}" y="{y0}" width="{LX1 - LX0}" height="{y1 - y0}" rx="6" fill="#1e293b" stroke="#334155" stroke-width="1"/>')
        parts.append(f'<text x="{LX0 + 10}" y="{y0 + 18}" fill="#cbd5e1" font-size="12.5" font-weight="700">{html.escape(t_title)}</text>')
        # Y ticks
        for tv in (vmin, ref_v, vmax):
            py = y1 - ((tv - vmin) / (vmax - vmin)) * (y1 - y0)
            parts.append(f'<line x1="{LX0}" y1="{py:.1f}" x2="{LX1}" y2="{py:.1f}" stroke="#475569" stroke-width="0.8" stroke-dasharray="3,3"/>')
            parts.append(f'<text x="{LX0 - 8}" y="{py + 4:.1f}" fill="#94a3b8" font-size="11" text-anchor="end">{tv:g}</text>')

        # Phrase dividers at phi = 12, 24, 36
        for ph_b, ph_lbl in ((0.0, "P1: Amazing grace..."), (12.0, "P2: That saved a wretch..."), (24.0, "P3: I once was lost [CLIMAX]"), (36.0, "P4: Was blind, but now...")):
            px = LX0 + (ph_b / 48.0) * (LX1 - LX0)
            if ph_b > 0:
                parts.append(f'<line x1="{px:.1f}" y1="{y0}" x2="{px:.1f}" y2="{y1}" stroke="#64748b" stroke-width="1.2" stroke-dasharray="5,4"/>')
            if key == "delta_f0_cents":
                parts.append(f'<text x="{px + 6:.1f}" y="{y0 - 6:.1f}" fill="#38bdf8" font-size="11.5" font-weight="600">{ph_lbl}</text>')

        # Plot each profile curve
        for idx, prof in enumerate(profiles[:6]):
            if prof.tier == "tier2_pitch_rubato" and key == "alpha_tilt_db":
                continue  # Tier-2 archival recordings excluded from spectral tilt per clean-room protocol
            col = PALETTE[idx % len(PALETTE)]
            dash = 'stroke-dasharray="6,4"' if prof.tier == "synthetic_render" else ""
            sw = "2.5" if prof.tier == "synthetic_render" else "2.1"
            ys = prof.grid_curves.get(key, [])
            if prof.phi_grid and ys:
                poly = _polyline(prof.phi_grid, ys, LX0, LX1, y0 + 22.0, y1 - 6.0, vmin, vmax)
                parts.append(f'<polyline fill="none" stroke="{col}" stroke-width="{sw}" stroke-opacity="0.92" {dash} points="{poly}"/>')

            # Draw shaded breath boxes on Track 4
            if key == "alpha_tilt_db" and prof.breaths:
                for br in prof.breaths:
                    ph_anchor = {2: 12.0, 3: 24.0, 4: 36.0}.get(br.before_phrase_idx, 12.0)
                    bw = max(6.0, min(28.0, (br.duration_ms / 1000.0 / max(0.3, prof.median_beat_sec)) * ((LX1 - LX0) / 48.0)))
                    bx = LX0 + (ph_anchor / 48.0) * (LX1 - LX0) - bw - 3.0
                    parts.append(f'<rect x="{bx:.1f}" y="{y1 - 24:.1f}" width="{bw:.1f}" height="18" rx="3" fill="{col}" fill-opacity="0.32" stroke="{col}" stroke-width="1"/>')

    # Canonical 28-syllable lyric strip along bottom of Left Panel
    ly_y = 990.0
    parts.append(f'<rect x="{LX0}" y="{ly_y - 16}" width="{LX1 - LX0}" height="34" rx="4" fill="#1e293b"/>')
    for lbl, b_k, db_k, _, is_hold, _ in NEW_BRITAIN_CANONICAL_STANZA:
        px = LX0 + ((b_k + 0.35 * db_k) / 48.0) * (LX1 - LX0)
        fc = "#f8fafc" if is_hold else "#94a3b8"
        fw = "700" if is_hold else "400"
        clean_l = lbl.rstrip("2")
        parts.append(f'<text x="{px:.1f}" y="{ly_y + 5:.1f}" fill="{fc}" font-size="10.5" font-weight="{fw}" text-anchor="middle">{html.escape(clean_l)}</text>')

    # Right Panel 1: Vowel RMS (dB) vs Spectral Tilt (alpha-ratio dB) Covariance Scatter
    p1_y0, p1_y1 = 112.0, 382.0
    parts.append(f'<rect x="{RX0}" y="{p1_y0}" width="{RX1 - RX0}" height="{p1_y1 - p1_y0}" rx="6" fill="#1e293b" stroke="#334155"/>')
    parts.append(f'<text x="{RX0 + 12}" y="{p1_y0 + 20}" fill="#f8fafc" font-size="13" font-weight="700">Portrait A: Loudness (RMS) vs. Spectral Tilt Coupling</text>')
    parts.append(f'<text x="{RX0 + 12}" y="{p1_y0 + 37}" fill="#94a3b8" font-size="11">Humans trace a diagonal (+r: louder=brighter); vocoders flatten</text>')
    for idx, prof in enumerate(profiles[:6]):
        if prof.tier == "tier2_pitch_rubato":
            continue
        col = PALETTE[idx % len(PALETTE)]
        pts = prof.phase_portraits.get("rms_vs_alpha_scatter", [])
        for rv, al in pts:
            sx = RX0 + 24.0 + ((_clamp(rv, -26.0, 2.0) - (-26.0)) / 28.0) * (RX1 - RX0 - 44.0)
            sy = p1_y1 - 22.0 - ((_clamp(al, -32.0, 2.0) - (-32.0)) / 34.0) * (p1_y1 - p1_y0 - 70.0)
            parts.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="3.1" fill="{col}" fill-opacity="0.72"/>')

    # Right Panel 2: Normalized Note Elapsed % (0..100%) vs Vibrato Extent Arch
    p2_y0, p2_y1 = 410.0, 680.0
    parts.append(f'<rect x="{RX0}" y="{p2_y0}" width="{RX1 - RX0}" height="{p2_y1 - p2_y0}" rx="6" fill="#1e293b" stroke="#334155"/>')
    parts.append(f'<text x="{RX0 + 12}" y="{p2_y0 + 20}" fill="#f8fafc" font-size="13" font-weight="700">Portrait B: Note Elapsed % vs. Vibrato Bloom Arch</text>')
    parts.append(f'<text x="{RX0 + 12}" y="{p2_y0 + 37}" fill="#94a3b8" font-size="11">Humans delay straight-tone then bloom; LFOs trace a flat box</text>')
    u_xs = [i * 5.0 for i in range(21)]
    for idx, prof in enumerate(profiles[:6]):
        col = PALETTE[idx % len(PALETTE)]
        dash = 'stroke-dasharray="6,4"' if prof.tier == "synthetic_render" else ""
        arch = prof.phase_portraits.get("vibrato_bloom_arch_pct", [])
        if len(arch) == 21:
            poly = _polyline(u_xs, arch, RX0 + 24.0, RX1 - 20.0, p2_y0 + 50.0, p2_y1 - 22.0, 0.0, 82.0)
            parts.append(f'<polyline fill="none" stroke="{col}" stroke-width="2.6" {dash} points="{poly}"/>')

    # Right Panel 3: Two-Gate Biomechanical Scorecard Table
    p3_y0, p3_y1 = 708.0, 1008.0
    parts.append(f'<rect x="{RX0}" y="{p3_y0}" width="{RX1 - RX0}" height="{p3_y1 - p3_y0}" rx="6" fill="#1e293b" stroke="#334155"/>')
    parts.append(f'<text x="{RX0 + 12}" y="{p3_y0 + 22}" fill="#f8fafc" font-size="13" font-weight="700">Portrait C: Two-Gate Human Invariant Scorecard</text>')
    for hx, hlbl in ((RX0 + 12, "Singer / Render"), (RX0 + 226, "GateA"), (RX0 + 278, "r(RMS,a)"), (RX0 + 346, "Vib(c)"), (RX0 + 402, "Rubato"), (RX0 + 458, "Score")):
        parts.append(f'<text x="{hx:.0f}" y="{p3_y0 + 43}" fill="#94a3b8" font-size="10.8" font-weight="600">{hlbl}</text>')
    row_y = p3_y0 + 66.0
    for idx, prof in enumerate(profiles[:6]):
        col = PALETTE[idx % len(PALETTE)]
        m = prof.summary_metrics
        ga_col = "#22c55e" if prof.gate_a_verdict == "PASS" else ("#f59e0b" if prof.gate_a_verdict == "WARN" else "#ef4444")
        corr_s = "N/A(T2)" if prof.tier == "tier2_pitch_rubato" else f"{m.get('rms_alpha_corr', 0.0):+.2f}"
        parts.append(f'<circle cx="{RX0 + 16}" cy="{row_y - 4:.1f}" r="4.5" fill="{col}"/>')
        parts.append(f'<text x="{RX0 + 26}" y="{row_y:.1f}" fill="#e2e8f0" font-size="11.2" font-weight="600">{html.escape(prof.title[:26])}</text>')
        parts.append(f'<text x="{RX0 + 226}" y="{row_y:.1f}" fill="{ga_col}" font-size="11.2" font-weight="700">{html.escape(prof.gate_a_verdict)}</text>')
        parts.append(f'<text x="{RX0 + 282}" y="{row_y:.1f}" fill="#cbd5e1" font-size="11.2">{corr_s}</text>')
        parts.append(f'<text x="{RX0 + 346}" y="{row_y:.1f}" fill="#cbd5e1" font-size="11.2">{m.get("mean_vib_extent_holds_c", 0.0):.1f}c</text>')
        parts.append(f'<text x="{RX0 + 404}" y="{row_y:.1f}" fill="#cbd5e1" font-size="11.2">{m.get("cadence_rubato_stretch", 1.0):.2f}x</text>')
        parts.append(f'<text x="{RX0 + 464}" y="{row_y:.1f}" fill="#38bdf8" font-size="11.5" font-weight="700">{prof.overall_human_score_0_100:.0f}</text>')
        if prof.flags:
            parts.append(f'<text x="{RX0 + 26}" y="{row_y + 14:.1f}" fill="#fca5a5" font-size="9.8">{html.escape(", ".join(prof.flags[:2]))}</text>')
        row_y += 40.0

    parts.append("</svg>\n")
    return "\n".join(parts)


def render_interactive_atlas_html(
    profiles: list[VocalShapeProfile],
    svg_str: str,
    audio_rel_paths: dict[str, str] | None = None,
) -> str:
    """Build a standalone interactive HTML Vocal Shape Atlas with audio playback & downloadable JSON telemetry."""
    audio_map = audio_rel_paths or {}
    cards = []
    for idx, p in enumerate(profiles):
        col = PALETTE[idx % len(PALETTE)]
        m = p.summary_metrics
        ap = audio_map.get(p.recording_id, "")
        aud_tag = f'<audio controls preload="none" src="{html.escape(ap)}" style="width:100%;height:34px;margin-top:8px"></audio>' if ap else ""
        cards.append(
            f"""<div style="background:#1e293b;border-left:4px solid {col};border-radius:8px;padding:12px 14px">
              <div style="font-weight:700;color:#f8fafc;font-size:14px">{html.escape(p.title)}</div>
              <div style="color:#94a3b8;font-size:11.5px;margin-top:2px">Tier: <code>{html.escape(p.tier)}</code> · License: {html.escape(p.license)}</div>
              <div style="color:#cbd5e1;font-size:12px;margin-top:6px">
                Gate A: <b>{html.escape(p.gate_a_verdict)}</b> · Score: <b>{p.overall_human_score_0_100:.1f}/100</b> ·
                Drift σ: <b>{m.get('intra_note_pitch_std_c')}c</b> · Hold Vib: <b>{m.get('mean_vib_extent_holds_c')}c</b> ·
                r(RMS,α): <b>{m.get('rms_alpha_corr')}</b> · P3 Swell: <b>{m.get('phrase3_swell_db'):+.1f} dB</b> ·
                Cadence Rubato: <b>{m.get('cadence_rubato_stretch')}x</b> · Breaths: <b>{m.get('breath_count')}</b>
              </div>
              {aud_tag}
            </div>"""
        )
    data_json = _json_for_html_script([p.to_dict() for p in profiles])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Empirical Vocal Shape Atlas — dogfood-vocals</title>
<style>
  body {{ margin:0; padding:24px; background:#0b1120; color:#f8fafc; font-family:Segoe UI,Inter,system-ui,sans-serif; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(340px,1fr)); gap:12px; margin-bottom:20px; }}
  .svg-wrap {{ background:#0f172a; border:1px solid #334155; border-radius:10px; padding:12px; overflow-x:auto; }}
  code {{ background:#0f172a; padding:2px 5px; border-radius:4px; color:#38bdf8; }}
</style>
</head>
<body>
  <h1 style="margin:0 0 6px;font-size:22px">Empirical Vocal Shape Atlas — 10-Variable Coupled Singing Physics</h1>
  <p style="margin:0 0 16px;color:#94a3b8;font-size:13.5px">
    Clean-room Public Domain (Library of Congress AFC) &amp; CC BY 4.0 (VocalSet Studio Condenser) human vocal contours
    mapped onto the canonical 16-bar <i>New Britain</i> (<i>Amazing Grace</i>) P-center phase grid vs. synthetic SVS renders.
  </p>
  <div class="grid">{''.join(cards)}</div>
  <div class="svg-wrap">{svg_str}</div>
  <script id="vocal-shape-telemetry" type="application/json">{data_json}</script>
</body>
</html>
"""
