"""dogfood-vocals: Standardized Vocal Mechanics Drills, Worldwide PD Songs & Vocal Critic v3."""

from .accompaniment import render_clean_vocal_guide
from .drills import DRILL_CATALOG
from .originals import OriginalSongSpec, compile_original_song_score
from .standards import STANDARDS_CATALOG

ALL_CATALOG = {**DRILL_CATALOG, **STANDARDS_CATALOG}

__all__ = [
    "ALL_CATALOG",
    "DRILL_CATALOG",
    "OriginalSongSpec",
    "STANDARDS_CATALOG",
    "compile_original_song_score",
    "render_clean_vocal_guide",
]
