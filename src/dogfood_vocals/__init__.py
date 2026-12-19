"""dogfood-vocals: Standardized Vocal Mechanics Drills, Worldwide PD Songs & Vocal Critic v3."""

from __future__ import annotations

import importlib
from typing import Any

from .originals import (
    OriginalSongSpec,
    compile_original_song_score,
    load_original_song_spec,
)

_LAZY_EXPORTS: dict[str, str] = {
    "build_swung_jazz_blues_events": ".accompaniment",
    "render_clean_vocal_guide": ".accompaniment",
    "DRILL_CATALOG": ".drills",
    "STANDARDS_CATALOG": ".standards",
}


def __getattr__(name: str) -> Any:
    if name == "ALL_CATALOG":
        from .drills import DRILL_CATALOG
        from .standards import STANDARDS_CATALOG

        val = {**DRILL_CATALOG, **STANDARDS_CATALOG}
        globals()[name] = val
        return val
    mod_name = _LAZY_EXPORTS.get(name)
    if mod_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod = importlib.import_module(mod_name, __name__)
    val = getattr(mod, name)
    globals()[name] = val
    return val


__all__ = [
    "ALL_CATALOG",
    "DRILL_CATALOG",
    "OriginalSongSpec",
    "STANDARDS_CATALOG",
    "build_swung_jazz_blues_events",
    "compile_original_song_score",
    "load_original_song_spec",
    "render_clean_vocal_guide",
]
