"""vocal-critic: 5-Pillar Eyes + Ears Music Craft Critic for open-source vocal synthesis."""

from .calibration import (
    calibrate_vocal_sinc_varispeed,
    count_mid_note_step_breaks,
    detect_first_vowel_onset_sec,
    place_phrase_on_vowel_onset,
    sinc_varispeed_segment,
)
from .critic import CriticReport, audit_vocal_performance, score_five_pillars
from .ear_critic import run_clap_artifact_guard, run_ollama_vision_eye, run_qwen25_omni_ear
from .expression import (
    ExpressivenessReport,
    add_expressive_melodic_ornaments,
    audit_vocal_expressiveness,
    place_pre_phrase_breaths,
    shape_messa_di_voce_phrase,
    synthesize_natural_breath_intake,
)
from .glitch_forensics import GlitchEvent, GlitchForensicsReport, audit_vocal_glitches
from .lever_ledger import append_sheet_diff_to_ledger, summarize_lever_ledger
from .physics import (
    compute_backing_consonance_and_mode,
    compute_flow_and_timbre_tells,
    compute_uncorrected_pitch_truth,
    extract_f0_10ms,
    extract_f0_yin_10ms,
    read_wav_mono,
)
from .scorecard import (
    StudioVocalScorecard,
    audit_vocal_scorecard,
    render_scorecard_markdown,
)
from .preflight import (
    PreflightIssue,
    PreflightReport,
    SINGER_SWEET_SPOTS,
    audit_score_preflight,
    detect_key_mode_from_text,
    parse_chord_pitch_classes,
)
from .shape_atlas_viz import render_interactive_atlas_html, render_shape_atlas_svg
from .shape_profiler import (
    BreathEvent,
    NEW_BRITAIN_CANONICAL_STANZA,
    SyllableShapeRecord,
    VocalShapeProfile,
    extract_10_variable_frames,
    profile_vocal_recording,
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
from .vibrato import VibratoNoteMetric, VibratoReport, audit_vocal_vibrato
from .visual_sheet import render_visual_sheet_png, render_visual_sheet_svg

__all__ = [
    "BreathEvent",
    "CriticReport",
    "ExpressivenessReport",
    "GlitchEvent",
    "GlitchForensicsReport",
    "NEW_BRITAIN_CANONICAL_STANZA",
    "NoteDiffRecord",
    "PreflightIssue",
    "PreflightReport",
    "SINGER_SWEET_SPOTS",
    "SheetDiffReport",
    "StudioVocalScorecard",
    "SyllableShapeRecord",
    "TranscribedNote",
    "VibratoNoteMetric",
    "VibratoReport",
    "VocalShapeProfile",
    "add_expressive_melodic_ornaments",
    "align_and_score_diff",
    "append_sheet_diff_to_ledger",
    "audit_score_preflight",
    "audit_vocal_expressiveness",
    "audit_vocal_glitches",
    "audit_vocal_performance",
    "audit_vocal_scorecard",
    "audit_vocal_vibrato",
    "build_diff_musicxml",
    "calibrate_vocal_sinc_varispeed",
    "compute_backing_consonance_and_mode",
    "compute_flow_and_timbre_tells",
    "compute_uncorrected_pitch_truth",
    "count_mid_note_step_breaks",
    "detect_first_vowel_onset_sec",
    "detect_key_mode_from_text",
    "engrave_musicxml",
    "extract_10_variable_frames",
    "extract_f0_10ms",
    "extract_f0_yin_10ms",
    "merge_vibrato_fragments",
    "parse_chord_pitch_classes",
    "place_phrase_on_vowel_onset",
    "place_pre_phrase_breaths",
    "profile_vocal_recording",
    "read_wav_mono",
    "render_interactive_atlas_html",
    "render_scorecard_markdown",
    "render_shape_atlas_svg",
    "render_visual_sheet_png",
    "render_visual_sheet_svg",
    "run_clap_artifact_guard",
    "run_ollama_vision_eye",
    "run_qwen25_omni_ear",
    "run_sheet_diff_audit",
    "score_five_pillars",
    "shape_messa_di_voce_phrase",
    "sinc_varispeed_segment",
    "summarize_lever_ledger",
    "synthesize_natural_breath_intake",
    "transcribe_vocal_stem",
]
