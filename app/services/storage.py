"""
Phase 3: SQLite persistence + MD/JSON export.
"""

import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

import aiosqlite

from app.config import DB_PATH, EXPORTS_DIR
from app.models import PostMortem, PostMortemRecord

_DB = Path(DB_PATH)
_EXPORTS = Path(EXPORTS_DIR)

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS postmortems (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    title       TEXT NOT NULL,
    severity    TEXT NOT NULL,
    raw_notes   TEXT NOT NULL,
    data_json   TEXT NOT NULL,
    md_path     TEXT,
    json_path   TEXT
)
"""


async def _init_db(db: aiosqlite.Connection) -> None:
    await db.execute(_CREATE_TABLE)
    await db.commit()


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^\w\s-]", "", text.lower())
    slug = re.sub(r"[\s_-]+", "-", slug).strip("-")
    return slug[:max_len]


def _to_markdown(pm: PostMortem, raw_notes: str, record_id: int) -> str:
    lines: list[str] = []

    lines += [f"# Post-Mortem: {pm.title}", ""]
    lines += [
        "| Field     | Value |",
        "|-----------|-------|",
        f"| ID        | {record_id} |",
        f"| Severity  | {pm.severity} |",
        f"| Generated | {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} |",
        "",
    ]

    lines += ["## Summary", "", pm.summary, ""]

    lines += ["## Timeline", ""]
    lines += ["| Time | Event |", "|------|-------|"]
    for e in pm.timeline:
        lines.append(f"| {e.time} | {e.event} |")
    lines.append("")

    lines += ["## Root Cause", "", pm.root_cause, ""]

    lines += ["## Contributing Factors", ""]
    for f in pm.contributing_factors:
        lines.append(f"- {f}")
    lines.append("")

    lines += ["## Impact", "", pm.impact, ""]
    lines += ["## Resolution", "", pm.resolution, ""]

    lines += ["## Action Items", ""]
    lines += ["| Priority | What | Owner |", "|----------|------|-------|"]
    for a in pm.action_items:
        lines.append(f"| {a.priority} | {a.what} | {a.owner} |")
    lines.append("")

    lines += ["## Lessons Learned", ""]
    for lesson in pm.lessons_learned:
        lines.append(f"- {lesson}")
    lines.append("")

    lines += ["---", "## Raw Incident Notes", "", "```", raw_notes.strip(), "```", ""]

    return "\n".join(lines)


class StorageService:

    async def save(self, pm: PostMortem, raw_notes: str) -> PostMortemRecord:
        """Persist a PostMortem to SQLite and write MD + JSON exports."""
        _DB.parent.mkdir(parents=True, exist_ok=True)
        _EXPORTS.mkdir(parents=True, exist_ok=True)

        created_at = datetime.utcnow()
        data_json = pm.model_dump_json()

        async with aiosqlite.connect(_DB) as db:
            await _init_db(db)
            cursor = await db.execute(
                """
                INSERT INTO postmortems (created_at, title, severity, raw_notes, data_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (created_at.isoformat(), pm.title, pm.severity, raw_notes, data_json),
            )
            await db.commit()
            record_id = cursor.lastrowid

        # Build export paths
        slug = _slugify(pm.title)
        ts = created_at.strftime("%Y%m%d-%H%M%S")
        base_name = f"{record_id:04d}-{ts}-{slug}"
        md_path = _EXPORTS / f"{base_name}.md"
        json_path = _EXPORTS / f"{base_name}.json"

        # Write markdown
        md_path.write_text(_to_markdown(pm, raw_notes, record_id), encoding="utf-8")

        # Write JSON
        json_data = {
            "id": record_id,
            "created_at": created_at.isoformat(),
            "raw_notes": raw_notes,
            **json.loads(data_json),
        }
        json_path.write_text(json.dumps(json_data, indent=2), encoding="utf-8")

        # Update DB with file paths
        async with aiosqlite.connect(_DB) as db:
            await db.execute(
                "UPDATE postmortems SET md_path=?, json_path=? WHERE id=?",
                (str(md_path), str(json_path), record_id),
            )
            await db.commit()

        return PostMortemRecord(
            **pm.model_dump(),
            id=record_id,
            created_at=created_at,
            raw_notes=raw_notes,
            md_path=str(md_path),
            json_path=str(json_path),
        )

    async def list_all(self) -> list[dict]:
        """Return a summary list of all saved post-mortems."""
        _DB.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(_DB) as db:
            db.row_factory = aiosqlite.Row
            await _init_db(db)
            async with db.execute(
                "SELECT id, created_at, title, severity, md_path, json_path "
                "FROM postmortems ORDER BY id DESC"
            ) as cursor:
                rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_by_id(self, record_id: int) -> PostMortemRecord | None:
        """Fetch a full PostMortemRecord by ID."""
        _DB.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(_DB) as db:
            db.row_factory = aiosqlite.Row
            await _init_db(db)
            async with db.execute(
                "SELECT * FROM postmortems WHERE id=?", (record_id,)
            ) as cursor:
                row = await cursor.fetchone()

        if row is None:
            return None

        data = json.loads(row["data_json"])
        return PostMortemRecord(
            **data,
            id=row["id"],
            created_at=datetime.fromisoformat(row["created_at"]),
            raw_notes=row["raw_notes"],
            md_path=row["md_path"],
            json_path=row["json_path"],
        )

    async def delete(self, record_id: int) -> bool:
        """Delete a record. Does not remove export files."""
        async with aiosqlite.connect(_DB) as db:
            cursor = await db.execute(
                "DELETE FROM postmortems WHERE id=?", (record_id,)
            )
            await db.commit()
        return cursor.rowcount > 0