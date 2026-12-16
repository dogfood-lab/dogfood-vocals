"""dogfood-vocals: Standardized Vocal Mechanics Drills, Worldwide PD Songs & Vocal Critic v3."""

from .accompaniment import render_clean_vocal_guide
from .drills import DRILL_CATALOG
from .standards import STANDARDS_CATALOG

ALL_CATALOG = {**DRILL_CATALOG, **STANDARDS_CATALOG}

__all__ = [
    "ALL_CATALOG",
    "DRILL_CATALOG",
    "STANDARDS_CATALOG",
    "render_clean_vocal_guide",
]
