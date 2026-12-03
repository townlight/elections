"""Copy an Elections SQLite publication store into Core's shared PostgreSQL tables.

``migrate(sqlite_path, engine)`` reads the old ``elections.sqlite3`` store with a
read-only connection and writes every item, revision, approval and link into
the ``scope_id="elections"`` rows of Core's shared ``source_approval`` tables.
Revision numbers, content, approvals and SHA-256 digests are copied exactly;
the migrator never recomputes a digest.

The copy is idempotent: each row is inserted with ``ON CONFLICT DO NOTHING``
under its natural key, so a second run adds nothing and reports zero inserts.
The SQLite file is opened in read-only mode and is never written.

Elections' link rows carry an article revision and an optional Records receipt,
which Core's shared link table has no columns for; they are copied beside it
into ``elections_source_link_receipts`` (created by
``civicelections.publication_pg.ensure_elections_schema``).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from civicelections.publication_pg import (
    LINK_TARGET_KIND,
    SCOPE_ID,
    ensure_elections_schema,
)


def _read(sqlite_path: Path, query: str) -> list[sqlite3.Row]:
    uri = sqlite_path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        return connection.execute(query).fetchall()
    finally:
        connection.close()


def migrate(sqlite_path: str | Path, engine: Engine) -> dict[str, Any]:
    """Copy one Elections SQLite publication store into Core's PostgreSQL tables."""
    path = Path(sqlite_path)
    if not path.is_file():
        raise FileNotFoundError(f"SQLite publication store not found: {path}")
    if not isinstance(engine, Engine):
        raise TypeError("engine must be a SQLAlchemy Engine")

    items = _read(path, "SELECT * FROM items ORDER BY created_at, identifier")
    revisions = _read(path, "SELECT * FROM revisions ORDER BY identifier, revision")
    approvals = _read(path, "SELECT * FROM approvals ORDER BY identifier, revision")
    links = _read(path, "SELECT * FROM links ORDER BY identifier, source_revision")

    ensure_elections_schema(engine)
    inserted = {"items": 0, "revisions": 0, "approvals": 0, "links": 0}

    with engine.begin() as connection:
        for item in items:
            result = connection.execute(
                text(
                    "INSERT INTO townlight_core_source_items "
                    "(scope_id, identifier, current_revision, created_at) "
                    "VALUES (:scope_id, :identifier, :current_revision, :created_at) "
                    "ON CONFLICT (scope_id, identifier) DO NOTHING"
                ),
                {
                    "scope_id": SCOPE_ID,
                    "identifier": item["identifier"],
                    "current_revision": int(item["current_revision"]),
                    "created_at": item["created_at"],
                },
            )
            inserted["items"] += result.rowcount

        for revision in revisions:
            result = connection.execute(
                text(
                    "INSERT INTO townlight_core_source_revisions "
                    "(scope_id, identifier, revision, content_json, public_json, sha256, "
                    "author_id, author_name, created_at) "
                    "VALUES (:scope_id, :identifier, :revision, CAST(:content AS jsonb), "
                    "CAST(:public AS jsonb), :sha256, :author_id, :author_name, :created_at) "
                    "ON CONFLICT (scope_id, identifier, revision) DO NOTHING"
                ),
                {
                    "scope_id": SCOPE_ID,
                    "identifier": revision["identifier"],
                    "revision": int(revision["revision"]),
                    "content": revision["content_json"],
                    "public": revision["public_json"],
                    "sha256": revision["sha256"],
                    "author_id": revision["author_id"],
                    "author_name": revision["author_name"],
                    "created_at": revision["created_at"],
                },
            )
            inserted["revisions"] += result.rowcount

        for approval in approvals:
            result = connection.execute(
                text(
                    "INSERT INTO townlight_core_source_approvals "
                    "(scope_id, identifier, revision, actor_id, actor_name, approved_at, sha256) "
                    "VALUES (:scope_id, :identifier, :revision, :actor_id, :actor_name, "
                    ":approved_at, :sha256) "
                    "ON CONFLICT (scope_id, identifier, revision) DO NOTHING"
                ),
                {
                    "scope_id": SCOPE_ID,
                    "identifier": approval["identifier"],
                    "revision": int(approval["revision"]),
                    "actor_id": approval["actor_id"],
                    "actor_name": approval["actor_name"],
                    "approved_at": approval["approved_at"],
                    "sha256": approval["sha256"],
                },
            )
            inserted["approvals"] += result.rowcount

        for link in links:
            result = connection.execute(
                text(
                    "INSERT INTO townlight_core_source_links "
                    "(scope_id, identifier, source_revision, target_kind, target_id, created_at) "
                    "VALUES (:scope_id, :identifier, :revision, :target_kind, :target_id, "
                    ":created_at) "
                    "ON CONFLICT (scope_id, identifier, source_revision, target_kind, target_id) "
                    "DO NOTHING"
                ),
                {
                    "scope_id": SCOPE_ID,
                    "identifier": link["identifier"],
                    "revision": int(link["source_revision"]),
                    "target_kind": LINK_TARGET_KIND,
                    "target_id": link["article_id"],
                    "created_at": link["created_at"],
                },
            )
            inserted["links"] += result.rowcount
            connection.execute(
                text(
                    "INSERT INTO elections_source_link_receipts "
                    "(scope_id, identifier, source_revision, target_kind, target_id, "
                    "article_revision, receipt_json) "
                    "VALUES (:scope_id, :identifier, :revision, :target_kind, :target_id, "
                    ":article_revision, CAST(:receipt AS jsonb)) "
                    "ON CONFLICT (scope_id, identifier, source_revision, target_kind, target_id) "
                    "DO NOTHING"
                ),
                {
                    "scope_id": SCOPE_ID,
                    "identifier": link["identifier"],
                    "revision": int(link["source_revision"]),
                    "target_kind": LINK_TARGET_KIND,
                    "target_id": link["article_id"],
                    "article_revision": int(link["article_revision"]),
                    "receipt": link["receipt_json"],
                },
            )

    found = {
        "items": len(items),
        "revisions": len(revisions),
        "approvals": len(approvals),
        "links": len(links),
    }
    return {
        "scope_id": SCOPE_ID,
        "sqlite_path": str(path),
        "found": found,
        "inserted": inserted,
        "skipped": {key: found[key] - inserted[key] for key in found},
    }


__all__ = ["migrate"]
