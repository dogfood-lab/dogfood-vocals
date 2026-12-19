"""Notation-first vocal composition IR and $0 acoustic bare-melody preview renderer."""

from .score_ir import (
    ChordEventSpec,
    PhraseSpec,
    VocalNoteSpec,
    VocalScoreIR,
    render_bare_melody_preview,
    swing_beat_to_sec,
)
from .motif_bridge import (
    audit_accompaniment_diatonic,
    find_out_of_scale,
    invert_motif_in_key,
    is_in_scale,
    scale_pitch_classes,
    snap_to_scale,
    transpose_diatonic,
    transpose_motif_in_key,
)
from .song_craft import (
    SVS_DICTION_HAZARDS,
    PhraseVibratoPlan,
    TessituraMatchReport,
    apply_agogic_rubato_lag,
    apply_coda_safe_release_taper,
    insert_sibilant_vowel_micro_rests,
    match_reference_tessitura,
    passes_cadence_pitch_gate,
    plan_progressive_vibrato_arc,
    sanitize_svs_diction_hazards,
)

__all__ = [
    "ChordEventSpec",
    "PhraseSpec",
    "PhraseVibratoPlan",
    "SVS_DICTION_HAZARDS",
    "TessituraMatchReport",
    "VocalNoteSpec",
    "VocalScoreIR",
    "apply_agogic_rubato_lag",
    "apply_coda_safe_release_taper",
    "audit_accompaniment_diatonic",
    "find_out_of_scale",
    "insert_sibilant_vowel_micro_rests",
    "invert_motif_in_key",
    "is_in_scale",
    "match_reference_tessitura",
    "passes_cadence_pitch_gate",
    "plan_progressive_vibrato_arc",
    "render_bare_melody_preview",
    "sanitize_svs_diction_hazards",
    "scale_pitch_classes",
    "snap_to_scale",
    "swing_beat_to_sec",
    "transpose_diatonic",
    "transpose_motif_in_key",
]
