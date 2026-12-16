"""Notation-first vocal composition IR and $0 acoustic bare-melody preview renderer."""

from .score_ir import (
    ChordEventSpec,
    PhraseSpec,
    VocalNoteSpec,
    VocalScoreIR,
    render_bare_melody_preview,
    swing_beat_to_sec,
)

__all__ = [
    "ChordEventSpec",
    "PhraseSpec",
    "VocalNoteSpec",
    "VocalScoreIR",
    "render_bare_melody_preview",
    "swing_beat_to_sec",
]
