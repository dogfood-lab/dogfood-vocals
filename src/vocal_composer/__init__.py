"""Notation-first vocal composition IR and $0 acoustic bare-melody preview renderer."""

from .score_ir import (
    ChordEventSpec,
    PhraseSpec,
    VocalNoteSpec,
    VocalScoreIR,
    render_bare_melody_preview,
    swing_beat_to_sec,
)
from .song_craft import (
    SVS_DICTION_HAZARDS,
    PhraseVibratoPlan,
    TessituraMatchReport,
    match_reference_tessitura,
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
    "match_reference_tessitura",
    "plan_progressive_vibrato_arc",
    "render_bare_melody_preview",
    "sanitize_svs_diction_hazards",
    "swing_beat_to_sec",
]
