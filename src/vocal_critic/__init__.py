"""vocal-critic: 5-Pillar Eyes + Ears Music Craft Critic for open-source vocal synthesis."""

from .calibration import calibrate_vocal_sinc_varispeed, sinc_varispeed_segment
from .critic import CriticReport, audit_vocal_performance, score_five_pillars
from .ear_critic import run_clap_artifact_guard, run_ollama_vision_eye, run_qwen25_omni_ear
from .lever_ledger import append_sheet_diff_to_ledger, summarize_lever_ledger
from .physics import (
    compute_backing_consonance_and_mode,
    compute_flow_and_timbre_tells,
    compute_uncorrected_pitch_truth,
    extract_f0_10ms,
    extract_f0_yin_10ms,
    read_wav_mono,
)
from .preflight import (
    PreflightIssue,
    PreflightReport,
    SINGER_SWEET_SPOTS,
    audit_score_preflight,
    detect_key_mode_from_text,
    parse_chord_pitch_classes,
)
from .sheet_diff import (
    NoteDiffRecord,
    SheetDiffReport,
    TranscribedNote,
    align_and_score_diff,
    build_diff_musicxml,
    engrave_musicxml,
    merge_vibrato_fragments,
    run_sheet_diff_audit,
    transcribe_vocal_stem,
)
from .visual_sheet import render_visual_sheet_png, render_visual_sheet_svg

__all__ = [
    "CriticReport",
    "NoteDiffRecord",
    "PreflightIssue",
    "PreflightReport",
    "SINGER_SWEET_SPOTS",
    "SheetDiffReport",
    "TranscribedNote",
    "align_and_score_diff",
    "append_sheet_diff_to_ledger",
    "audit_score_preflight",
    "audit_vocal_performance",
    "build_diff_musicxml",
    "calibrate_vocal_sinc_varispeed",
    "compute_backing_consonance_and_mode",
    "compute_flow_and_timbre_tells",
    "compute_uncorrected_pitch_truth",
    "detect_key_mode_from_text",
    "engrave_musicxml",
    "parse_chord_pitch_classes",
    "extract_f0_10ms",
    "extract_f0_yin_10ms",
    "merge_vibrato_fragments",
    "read_wav_mono",
    "render_visual_sheet_png",
    "render_visual_sheet_svg",
    "run_clap_artifact_guard",
    "run_ollama_vision_eye",
    "run_qwen25_omni_ear",
    "run_sheet_diff_audit",
    "score_five_pillars",
    "sinc_varispeed_segment",
    "summarize_lever_ledger",
    "transcribe_vocal_stem",
]
