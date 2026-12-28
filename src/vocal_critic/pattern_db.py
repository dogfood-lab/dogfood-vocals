"""Stdlib SQLite FTS5 pattern knowledge base and critique ledger for vocal-critic.

Zero external dependencies (Python stdlib ``sqlite3`` + ``json`` + ``dataclasses``).
Stores empirical vocal craft patterns (``PROVEN``, ``FALSIFIED``, ``CANDIDATE``)
and timestamped song critiques so every original song, reference analysis, and
blind ear audit feeds back into future songwriting briefs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import importlib.resources
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Any


VALID_STATUSES = frozenset({"PROVEN", "FALSIFIED", "CANDIDATE"})
VALID_SONG_KINDS = frozenset({"original", "reference", "standard"})
VALID_REVIEWERS = frozenset({"director", "ai_studio", "gemini_agent", "white_box"})

_FTS_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


def default_patterns_seed_path() -> Path:
    """Return the path to the bundled ``patterns.json`` seed catalog."""
    try:
        resource = importlib.resources.files("vocal_critic").joinpath("data", "patterns.json")
        if resource.is_file():
            if isinstance(resource, os.PathLike):
                return Path(os.fspath(resource))
            return Path(str(resource))
    except (FileNotFoundError, ModuleNotFoundError, OSError, TypeError):
        pass
    return Path(__file__).resolve().parents[2] / "catalog" / "patterns.json"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _safe_fts_query(raw: str) -> str:
    """Convert arbitrary user text into a safe FTS5 MATCH query string."""
    tokens = _FTS_TOKEN_RE.findall(raw)
    if not tokens:
        return ""
    return " AND ".join(f'"{tok}"*' for tok in tokens)


@dataclass
class PatternRecord:
    """A single empirical vocal craft pattern (proven lever, falsified trap, or candidate)."""

    pattern_id: str
    title: str
    domain: str
    status: str
    summary: str
    actionable_rule: str
    evidence: str = ""
    wave: str = ""
    tags: list[str] = field(default_factory=list)
    applies_to_original_songs: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CritiqueRecord:
    """A structured critique entry linked to a song and zero or more empirical pattern IDs."""

    critique_id: str
    song_id: str
    song_kind: str
    reviewer: str
    summary: str
    scores: dict[str, Any] = field(default_factory=dict)
    timestamped_notes: str = ""
    linked_pattern_ids: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PatternDatabase:
    """SQLite FTS5 knowledge base of empirical vocal patterns and song critiques."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        if db_path is None:
            self.db_path: str = ":memory:"
        else:
            path_str = str(db_path)
            if path_str != ":memory:":
                Path(path_str).parent.mkdir(parents=True, exist_ok=True)
            self.db_path = path_str

        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "PatternDatabase":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS patterns (
                pattern_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                domain TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('PROVEN', 'FALSIFIED', 'CANDIDATE')),
                wave TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL,
                evidence TEXT NOT NULL DEFAULT '',
                actionable_rule TEXT NOT NULL,
                tags_json TEXT NOT NULL DEFAULT '[]',
                applies_to_original_songs INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        cur.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS patterns_fts USING fts5(
                pattern_id UNINDEXED,
                title,
                domain,
                status,
                summary,
                evidence,
                actionable_rule,
                tags_text
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS critiques (
                critique_id TEXT PRIMARY KEY,
                song_id TEXT NOT NULL,
                song_kind TEXT NOT NULL CHECK(song_kind IN ('original', 'reference', 'standard')),
                reviewer TEXT NOT NULL CHECK(reviewer IN ('director', 'ai_studio', 'gemini_agent', 'white_box')),
                scores_json TEXT NOT NULL DEFAULT '{}',
                summary TEXT NOT NULL,
                timestamped_notes TEXT NOT NULL DEFAULT '',
                linked_pattern_ids_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def _row_to_pattern(self, row: sqlite3.Row) -> PatternRecord:
        return PatternRecord(
            pattern_id=str(row["pattern_id"]),
            title=str(row["title"]),
            domain=str(row["domain"]),
            status=str(row["status"]),
            wave=str(row["wave"]),
            summary=str(row["summary"]),
            evidence=str(row["evidence"]),
            actionable_rule=str(row["actionable_rule"]),
            tags=list(json.loads(row["tags_json"] or "[]")),
            applies_to_original_songs=bool(row["applies_to_original_songs"]),
        )

    def _row_to_critique(self, row: sqlite3.Row) -> CritiqueRecord:
        return CritiqueRecord(
            critique_id=str(row["critique_id"]),
            song_id=str(row["song_id"]),
            song_kind=str(row["song_kind"]),
            reviewer=str(row["reviewer"]),
            scores=dict(json.loads(row["scores_json"] or "{}")),
            summary=str(row["summary"]),
            timestamped_notes=str(row["timestamped_notes"]),
            linked_pattern_ids=list(json.loads(row["linked_pattern_ids_json"] or "[]")),
            created_at=str(row["created_at"]),
        )

    def upsert_pattern(self, record: PatternRecord) -> None:
        """Insert or update a pattern and keep ``patterns_fts`` synchronized."""
        status = record.status.upper()
        if status not in VALID_STATUSES:
            raise ValueError(
                f"Invalid pattern status '{record.status}'. Expected one of {sorted(VALID_STATUSES)}."
            )
        tags_json = json.dumps(list(record.tags))
        tags_text = " ".join(record.tags)
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO patterns (
                pattern_id, title, domain, status, wave,
                summary, evidence, actionable_rule, tags_json, applies_to_original_songs
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(pattern_id) DO UPDATE SET
                title = excluded.title,
                domain = excluded.domain,
                status = excluded.status,
                wave = excluded.wave,
                summary = excluded.summary,
                evidence = excluded.evidence,
                actionable_rule = excluded.actionable_rule,
                tags_json = excluded.tags_json,
                applies_to_original_songs = excluded.applies_to_original_songs
            """,
            (
                record.pattern_id,
                record.title,
                record.domain,
                status,
                record.wave,
                record.summary,
                record.evidence,
                record.actionable_rule,
                tags_json,
                1 if record.applies_to_original_songs else 0,
            ),
        )
        cur.execute("DELETE FROM patterns_fts WHERE pattern_id = ?", (record.pattern_id,))
        cur.execute(
            """
            INSERT INTO patterns_fts (
                pattern_id, title, domain, status, summary, evidence, actionable_rule, tags_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.pattern_id,
                record.title,
                record.domain,
                status,
                record.summary,
                record.evidence,
                record.actionable_rule,
                tags_text,
            ),
        )
        self._conn.commit()

    def load_seed(self, seed_path: Path | str | None = None) -> int:
        """Idempotently load and upsert all patterns from a ``vocal-patterns/v1`` JSON file."""
        path = Path(seed_path) if seed_path is not None else default_patterns_seed_path()
        payload = json.loads(path.read_text(encoding="utf-8"))
        items = payload.get("patterns", [])
        count = 0
        for item in items:
            rec = PatternRecord(
                pattern_id=str(item["pattern_id"]),
                title=str(item["title"]),
                domain=str(item["domain"]),
                status=str(item["status"]),
                wave=str(item.get("wave", "")),
                summary=str(item["summary"]),
                evidence=str(item.get("evidence", "")),
                actionable_rule=str(item["actionable_rule"]),
                tags=[str(t) for t in item.get("tags", [])],
                applies_to_original_songs=bool(item.get("applies_to_original_songs", True)),
            )
            self.upsert_pattern(rec)
            count += 1
        return count

    def import_candidates(
        self,
        candidates_payload: dict[str, Any] | list[dict[str, Any]],
        *,
        promote_status: str | None = None,
    ) -> int:
        """Upsert extracted candidate patterns without clobbering existing ``PROVEN`` records.

        Accepts either a ``vocal-patterns/v1`` mapping with a ``"patterns"`` key or a
        plain list of pattern record dicts. When ``promote_status`` is provided, all
        imported records are assigned that status and may overwrite existing ``PROVEN``
        entries.
        """
        norm_promote: str | None = None
        if promote_status is not None:
            norm_promote = promote_status.upper()
            if norm_promote not in VALID_STATUSES:
                raise ValueError(
                    f"Invalid promote_status '{promote_status}'. "
                    f"Expected one of {sorted(VALID_STATUSES)}."
                )

        if isinstance(candidates_payload, dict):
            items = candidates_payload.get("patterns", [])
            if not isinstance(items, list):
                raise ValueError("Candidate bundle 'patterns' field must be a list.")
        elif isinstance(candidates_payload, list):
            items = candidates_payload
        else:
            raise ValueError(
                "candidates_payload must be a vocal-patterns/v1 dict or a list of pattern dicts."
            )

        imported = 0
        for item in items:
            pattern_id = str(item["pattern_id"])
            if norm_promote is None:
                existing = self._conn.execute(
                    "SELECT status FROM patterns WHERE pattern_id = ?",
                    (pattern_id,),
                ).fetchone()
                if existing is not None and str(existing["status"]) == "PROVEN":
                    continue
            status = norm_promote if norm_promote is not None else str(item.get("status", "CANDIDATE"))
            rec = PatternRecord(
                pattern_id=pattern_id,
                title=str(item["title"]),
                domain=str(item["domain"]),
                status=status,
                wave=str(item.get("wave", "")),
                summary=str(item["summary"]),
                evidence=str(item.get("evidence", "")),
                actionable_rule=str(item["actionable_rule"]),
                tags=[str(t) for t in item.get("tags", [])],
                applies_to_original_songs=bool(item.get("applies_to_original_songs", True)),
            )
            self.upsert_pattern(rec)
            imported += 1
        return imported

    def list_patterns(
        self,
        *,
        domain: str | None = None,
        status: str | None = None,
        original_song_only: bool = False,
    ) -> list[PatternRecord]:
        """List patterns filtered by optional domain, status, and original-song applicability."""
        clauses: list[str] = []
        params: list[Any] = []
        if domain:
            clauses.append("LOWER(domain) = LOWER(?)")
            params.append(domain)
        if status:
            norm_status = status.upper()
            if norm_status not in VALID_STATUSES:
                raise ValueError(
                    f"Invalid pattern status '{status}'. Expected one of {sorted(VALID_STATUSES)}."
                )
            clauses.append("status = ?")
            params.append(norm_status)
        if original_song_only:
            clauses.append("applies_to_original_songs = 1")

        sql = "SELECT * FROM patterns"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY pattern_id ASC"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_pattern(r) for r in rows]

    def search(self, query: str, limit: int = 15) -> list[PatternRecord]:
        """Search patterns using FTS5 ``MATCH`` with safe escaping and ``LIKE`` fallback."""
        cleaned = (query or "").strip()
        if not cleaned or limit <= 0:
            return []

        fts_expr = _safe_fts_query(cleaned)
        rows: list[sqlite3.Row] = []
        if fts_expr:
            try:
                rows = self._conn.execute(
                    """
                    SELECT p.* FROM patterns_fts f
                    JOIN patterns p ON p.pattern_id = f.pattern_id
                    WHERE patterns_fts MATCH ?
                    ORDER BY bm25(patterns_fts), p.pattern_id ASC
                    LIMIT ?
                    """,
                    (fts_expr, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = []

        if not rows:
            like_pat = f"%{cleaned}%"
            rows = self._conn.execute(
                """
                SELECT * FROM patterns
                WHERE pattern_id LIKE ?
                   OR title LIKE ?
                   OR domain LIKE ?
                   OR status LIKE ?
                   OR summary LIKE ?
                   OR evidence LIKE ?
                   OR actionable_rule LIKE ?
                   OR tags_json LIKE ?
                ORDER BY pattern_id ASC
                LIMIT ?
                """,
                (like_pat, like_pat, like_pat, like_pat, like_pat, like_pat, like_pat, like_pat, limit),
            ).fetchall()

        return [self._row_to_pattern(r) for r in rows]

    def record_critique(self, critique: CritiqueRecord) -> None:
        """Persist or update a song critique entry in the ``critiques`` table."""
        if critique.song_kind not in VALID_SONG_KINDS:
            raise ValueError(
                f"Invalid song_kind '{critique.song_kind}'. Expected one of {sorted(VALID_SONG_KINDS)}."
            )
        if critique.reviewer not in VALID_REVIEWERS:
            raise ValueError(
                f"Invalid reviewer '{critique.reviewer}'. Expected one of {sorted(VALID_REVIEWERS)}."
            )
        self._conn.execute(
            """
            INSERT INTO critiques (
                critique_id, song_id, song_kind, reviewer,
                scores_json, summary, timestamped_notes, linked_pattern_ids_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(critique_id) DO UPDATE SET
                song_id = excluded.song_id,
                song_kind = excluded.song_kind,
                reviewer = excluded.reviewer,
                scores_json = excluded.scores_json,
                summary = excluded.summary,
                timestamped_notes = excluded.timestamped_notes,
                linked_pattern_ids_json = excluded.linked_pattern_ids_json,
                created_at = excluded.created_at
            """,
            (
                critique.critique_id,
                critique.song_id,
                critique.song_kind,
                critique.reviewer,
                json.dumps(critique.scores),
                critique.summary,
                critique.timestamped_notes,
                json.dumps(list(critique.linked_pattern_ids)),
                critique.created_at,
            ),
        )
        self._conn.commit()

    def promote_pattern(
        self,
        pattern_id: str,
        new_status: str,
        *,
        evidence_note: str | None = None,
        actionable_rule: str | None = None,
    ) -> PatternRecord:
        """Update a pattern's lifecycle status, refresh FTS5, and return the updated record."""
        norm_status = str(new_status).upper()
        if norm_status not in VALID_STATUSES:
            raise ValueError(
                f"Invalid pattern status '{new_status}'. Expected one of {sorted(VALID_STATUSES)}."
            )
        row = self._conn.execute(
            "SELECT * FROM patterns WHERE LOWER(pattern_id) = LOWER(?)",
            (pattern_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"Pattern '{pattern_id}' not found.")
        current = self._row_to_pattern(row)
        merged_evidence = current.evidence
        if evidence_note:
            note = evidence_note.strip()
            if note:
                merged_evidence = f"{merged_evidence} | {note}" if merged_evidence else note
        next_rule = actionable_rule if actionable_rule is not None else current.actionable_rule
        updated = PatternRecord(
            pattern_id=current.pattern_id,
            title=current.title,
            domain=current.domain,
            status=norm_status,
            wave=current.wave,
            summary=current.summary,
            evidence=merged_evidence,
            actionable_rule=next_rule,
            tags=list(current.tags),
            applies_to_original_songs=current.applies_to_original_songs,
        )
        self.upsert_pattern(updated)
        return updated

    def list_critiques(
        self,
        *,
        song_id: str | None = None,
        song_kind: str | None = None,
        reviewer: str | None = None,
        limit: int = 50,
    ) -> list[CritiqueRecord]:
        """Return recorded critiques newest-first, optionally filtered."""
        clauses: list[str] = []
        params: list[Any] = []
        if song_id:
            clauses.append("song_id = ?")
            params.append(song_id)
        if song_kind:
            if song_kind not in VALID_SONG_KINDS:
                raise ValueError(
                    f"Invalid song_kind '{song_kind}'. Expected one of {sorted(VALID_SONG_KINDS)}."
                )
            clauses.append("song_kind = ?")
            params.append(song_kind)
        if reviewer:
            if reviewer not in VALID_REVIEWERS:
                raise ValueError(
                    f"Invalid reviewer '{reviewer}'. Expected one of {sorted(VALID_REVIEWERS)}."
                )
            clauses.append("reviewer = ?")
            params.append(reviewer)
        sql = "SELECT * FROM critiques"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at DESC, critique_id DESC LIMIT ?"
        params.append(max(0, int(limit)))
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_critique(r) for r in rows]

    def stats(self) -> dict[str, Any]:
        """Return aggregate pattern and critique counts for dashboard/CLI reporting."""
        by_status = {st: 0 for st in ("PROVEN", "FALSIFIED", "CANDIDATE")}
        for status, cnt in self._conn.execute(
            "SELECT status, COUNT(*) FROM patterns GROUP BY status"
        ).fetchall():
            by_status[str(status)] = int(cnt)
        by_domain: dict[str, int] = {}
        for domain, cnt in self._conn.execute(
            "SELECT domain, COUNT(*) FROM patterns GROUP BY domain ORDER BY domain ASC"
        ).fetchall():
            by_domain[str(domain)] = int(cnt)
        by_reviewer: dict[str, int] = {}
        for reviewer, cnt in self._conn.execute(
            "SELECT reviewer, COUNT(*) FROM critiques GROUP BY reviewer ORDER BY reviewer ASC"
        ).fetchall():
            by_reviewer[str(reviewer)] = int(cnt)
        total_critiques, unique_songs = self._conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT song_id) FROM critiques"
        ).fetchone()
        return {
            "total_patterns": sum(by_status.values()),
            "by_status": by_status,
            "by_domain": by_domain,
            "total_critiques": int(total_critiques or 0),
            "unique_songs_audited": int(unique_songs or 0),
            "by_reviewer": by_reviewer,
        }

    def export_songwriting_brief(
        self,
        genre: str = "ballad",
        include_falsified: bool = True,
    ) -> str:
        """Render a crisp Markdown songwriting brief ready to paste into AI Studio or Gemini Agent."""
        proven = self.list_patterns(status="PROVEN", original_song_only=True)
        falsified = self.list_patterns(status="FALSIFIED", original_song_only=True) if include_falsified else []
        candidates = self.list_patterns(status="CANDIDATE", original_song_only=True)

        lines: list[str] = [
            f"# Songwriting & Synthesis Brief ({genre})",
            "",
            f"Generated from {len(proven)} PROVEN patterns"
            + (f" and {len(falsified)} FALSIFIED anti-patterns" if include_falsified else "")
            + ".",
            "",
            "## PROVEN Levers (Apply)",
            "",
        ]
        for pat in proven:
            lines.append(f"- **{pat.pattern_id} — {pat.title}** (`{pat.domain}`): {pat.actionable_rule}")
        if include_falsified:
            lines.extend(["", "## FALSIFIED Anti-Patterns (Avoid)", ""])
            for pat in falsified:
                lines.append(f"- **{pat.pattern_id} — {pat.title}** (`{pat.domain}`): {pat.actionable_rule}")
        if candidates:
            lines.extend(["", "## CANDIDATE Experiments", ""])
            for pat in candidates:
                lines.append(f"- **{pat.pattern_id} — {pat.title}** (`{pat.domain}`): {pat.actionable_rule}")
        lines.append("")
        return "\n".join(lines)
