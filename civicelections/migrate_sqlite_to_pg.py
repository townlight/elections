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

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from townlight_core.handoff import canonical_json, canonical_sha256

from civicelections import handoff as elections_handoff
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


def _record_legacy_link_handoff(
    connection: Any,
    *,
    link: sqlite3.Row,
    approval: sqlite3.Row | None,
    revision: sqlite3.Row | None,
) -> int:
    """Add one delivered handoff for an existing link; return 1 when inserted.

    The row is written as already delivered, with the migrated link as its
    first receipt.  ``ON CONFLICT`` on the link's idempotency key makes a
    second migration run add nothing.
    """
    identifier = link["identifier"]
    source_revision = int(link["source_revision"])
    article_id = link["article_id"]
    article_revision = int(link["article_revision"])
    if approval is not None:
        approver_id = approval["actor_id"]
        approved_sha256 = approval["sha256"]
    elif revision is not None:
        approver_id = revision["author_id"]
        approved_sha256 = revision["sha256"]
    else:
        approver_id = "unknown"
        approved_sha256 = ""
    source_sha256 = (
        revision["sha256"] if revision is not None else approved_sha256
    )
    receipt_document = elections_handoff.receipt(
        article_id,
        article_revision,
        json.loads(link["receipt_json"]) if link["receipt_json"] is not None else None,
    )
    handoff_payload = elections_handoff.payload(
        identifier,
        source_revision,
        source_sha256,
        article_id,
        article_revision,
    )
    handoff_id = connection.execute(
        text(
            "INSERT INTO townlight_core_handoffs "
            "(scope_id, handoff_id, source_id, source_revision, approval_ref, "
            "correlation_id, idempotency_key, payload_json, payload_sha256, status, "
            "created_at, updated_at) "
            "VALUES (:scope_id, :handoff_id, :source_id, :source_revision, :approval_ref, "
            ":correlation_id, :idempotency_key, CAST(:payload AS jsonb), :payload_sha256, "
            "'delivered', :created_at, :created_at) "
            "ON CONFLICT (scope_id, idempotency_key) DO NOTHING "
            "RETURNING handoff_id"
        ),
        {
            "scope_id": SCOPE_ID,
            "handoff_id": uuid.uuid4(),
            "source_id": elections_handoff.source_id(identifier),
            "source_revision": source_revision,
            "approval_ref": elections_handoff.approval_ref(
                approver_id, approved_sha256
            ),
            "correlation_id": elections_handoff.correlation_id(
                identifier, source_revision
            ),
            "idempotency_key": elections_handoff.idempotency_key(
                identifier, source_revision, article_id, article_revision
            ),
            "payload": canonical_json(handoff_payload),
            "payload_sha256": canonical_sha256(handoff_payload),
            "created_at": link["created_at"],
        },
    ).scalar_one_or_none()
    if handoff_id is None:
        return 0
    connection.execute(
        text(
            "INSERT INTO townlight_core_handoff_receipts "
            "(scope_id, handoff_id, receipt_json, receipt_sha256, delivered_at) "
            "VALUES (:scope_id, :handoff_id, CAST(:receipt AS jsonb), :receipt_sha256, "
            ":delivered_at) "
            "ON CONFLICT (scope_id, handoff_id) DO NOTHING"
        ),
        {
            "scope_id": SCOPE_ID,
            "handoff_id": handoff_id,
            "receipt": canonical_json(receipt_document),
            "receipt_sha256": canonical_sha256(receipt_document),
            "delivered_at": link["created_at"],
        },
    )
    return 1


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

    approvals_by_key = {
        (approval["identifier"], int(approval["revision"])): approval
        for approval in approvals
    }
    revisions_by_key = {
        (revision["identifier"], int(revision["revision"])): revision
        for revision in revisions
    }

    ensure_elections_schema(engine)
    inserted = {"items": 0, "revisions": 0, "approvals": 0, "links": 0, "handoffs": 0}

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
            inserted["handoffs"] += _record_legacy_link_handoff(
                connection,
                link=link,
                approval=approvals_by_key.get(
                    (link["identifier"], int(link["source_revision"]))
                ),
                revision=revisions_by_key.get(
                    (link["identifier"], int(link["source_revision"]))
                ),
            )

    found = {
        "items": len(items),
        "revisions": len(revisions),
        "approvals": len(approvals),
        "links": len(links),
        "handoffs": len(links),
    }
    return {
        "scope_id": SCOPE_ID,
        "sqlite_path": str(path),
        "found": found,
        "inserted": inserted,
        "skipped": {key: found[key] - inserted[key] for key in found},
    }


__all__ = ["migrate"]
