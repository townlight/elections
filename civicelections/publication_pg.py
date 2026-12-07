"""PostgreSQL-backed elections publication store on Core's shared source tables.

This is the second backend for ``civicelections.publication``.  It keeps
Elections' public field checks, role checks, designated-official rule,
identifiers, revision numbering and SHA-256 semantics (the digest is taken over
the allow-listed public projection) while storing the records in Townlight
Core's shared ``source_approval`` tables under ``scope_id="elections"``.  The
SQLite backend remains the default; choosing a backend at runtime is a later
work order.

Why some writes bypass ``SourceApprovalRepository.save_revision``
------------------------------------------------------------------
Core's shared store hashes the full ``content`` document.  Elections hashes the
public projection instead, and its existing SQLite revisions carry those
digests.  To keep the two backends byte-for-byte equivalent (so the migrator
preserves every ``sha256`` and a later runtime switch does not invalidate
approvals) revision appends are written with the same SQL Core uses, with the
stored digest computed by Elections' own function.  Approvals, links and reads
go through the Core repository.

Link mapping
------------
Core's ``townlight_core_source_links`` holds a generic target
(``target_kind``/``target_id``).  Elections additionally records the article
revision and an optional Records receipt, which the shared table has no column
for, so they live in ``elections_source_link_receipts`` keyed by the same link
identity.  ``target_kind`` is ``"article"`` and ``target_id`` is the article id.

Self-approval and designation
-----------------------------
Elections already refuses self-approval and approves only an actor holding the
``elections-official`` role who appears in ``designated_officials``.  This
backend keeps both rules and additionally runs Core's ``prohibit`` policy.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from townlight_core.source_approval import SourceApprovalRepository
from townlight_core.source_approval.policy import (
    SelfApprovalPolicy,
    ensure_approval_allowed,
)

from civicelections import handoff as elections_handoff
from civicelections.publication import (
    Conflict,
    ElectionPrincipal,
    ElectionPublicationRepository,
    InvalidInput,
    NotFound,
    Unauthorized,
    _https_source,
    _identifier,
    _now,
    _positive_int,
    _sha256,
    _text,
)

SCOPE_ID = "elections"
LINK_TARGET_KIND = "article"

_COMPANION_SCHEMA = """
CREATE TABLE IF NOT EXISTS elections_source_link_receipts (
    scope_id varchar(64) NOT NULL,
    identifier varchar(200) NOT NULL,
    source_revision integer NOT NULL,
    target_kind varchar(40) NOT NULL,
    target_id varchar(200) NOT NULL,
    article_revision integer NOT NULL CHECK (article_revision >= 1),
    receipt_json jsonb,
    PRIMARY KEY (scope_id, identifier, source_revision, target_kind, target_id),
    FOREIGN KEY (scope_id, identifier, source_revision, target_kind, target_id)
        REFERENCES townlight_core_source_links
            (scope_id, identifier, source_revision, target_kind, target_id)
)
"""


def ensure_elections_schema(engine: Engine | Connection) -> None:
    """Create Elections' receipt companion table beside Core's shared tables."""
    if isinstance(engine, Engine):
        with engine.begin() as connection:
            connection.execute(text(_COMPANION_SCHEMA))
    else:
        engine.execute(text(_COMPANION_SCHEMA))


def _iso(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _revision_row(conn: Connection, scope_id: str, identifier: str, revision: int) -> Any:
    return (
        conn.execute(
            text(
                "SELECT revision, content_json, public_json, sha256, author_id, "
                "author_name, created_at FROM townlight_core_source_revisions "
                "WHERE scope_id = :scope_id AND identifier = :identifier "
                "AND revision = :revision"
            ),
            {"scope_id": scope_id, "identifier": identifier, "revision": revision},
        )
        .mappings()
        .first()
    )


def _approval_row(conn: Connection, scope_id: str, identifier: str, revision: int) -> Any:
    return (
        conn.execute(
            text(
                "SELECT revision, actor_id, actor_name, approved_at, sha256 "
                "FROM townlight_core_source_approvals "
                "WHERE scope_id = :scope_id AND identifier = :identifier "
                "AND revision = :revision"
            ),
            {"scope_id": scope_id, "identifier": identifier, "revision": revision},
        )
        .mappings()
        .first()
    )


class ElectionPublicationPgRepository(ElectionPublicationRepository):
    """Elections publication store backed by Core's shared PostgreSQL tables."""

    def __init__(
        self,
        engine: Engine,
        designated_officials: frozenset[str],
        *,
        self_approval_policy: SelfApprovalPolicy | str = SelfApprovalPolicy.PROHIBIT,
        scope_id: str = SCOPE_ID,
    ) -> None:
        if not isinstance(engine, Engine):
            raise TypeError("engine must be a SQLAlchemy Engine")
        self.engine = engine
        self.scope_id = scope_id
        self.designated_officials = frozenset(designated_officials)
        self.repository = SourceApprovalRepository(
            engine, self_approval_policy=self_approval_policy
        )
        ensure_elections_schema(engine)

    def _repository_for(self, connection: Connection) -> SourceApprovalRepository:
        """Bind the Core repository to the transaction we already own."""
        return SourceApprovalRepository(
            connection,
            self_approval_policy=self.repository.self_approval_policy,
        )

    # -------------------------------------------------------------- helpers
    @staticmethod
    def _item(conn: Connection, scope_id: str, identifier: str, *, lock: bool = False) -> Any:
        sql = (
            "SELECT current_revision, created_at FROM townlight_core_source_items "
            "WHERE scope_id = :scope_id AND identifier = :identifier"
        )
        if lock:
            sql += " FOR UPDATE"
        return (
            conn.execute(
                text(sql), {"scope_id": scope_id, "identifier": identifier}
            )
            .mappings()
            .first()
        )

    @staticmethod
    def _approval_dict(row: Any) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "actor_id": row["actor_id"],
            "name": row["actor_name"],
            "approved_at": _iso(row["approved_at"]),
            "revision": row["revision"],
            "sha256": row["sha256"],
        }

    def _links(self, conn: Connection, identifier: str, revision: int) -> list[dict[str, Any]]:
        rows = (
            conn.execute(
                text(
                    "SELECT l.target_id, l.created_at, r.article_revision, r.receipt_json "
                    "FROM townlight_core_source_links AS l "
                    "LEFT JOIN elections_source_link_receipts AS r "
                    "ON r.scope_id = l.scope_id AND r.identifier = l.identifier "
                    "AND r.source_revision = l.source_revision "
                    "AND r.target_kind = l.target_kind AND r.target_id = l.target_id "
                    "WHERE l.scope_id = :scope_id AND l.identifier = :identifier "
                    "AND l.source_revision = :revision AND l.target_kind = :target_kind "
                    "ORDER BY l.created_at, l.target_id"
                ),
                {
                    "scope_id": self.scope_id,
                    "identifier": identifier,
                    "revision": revision,
                    "target_kind": LINK_TARGET_KIND,
                },
            )
            .mappings()
            .all()
        )
        return [
            {
                "identifier": identifier,
                "source_revision": revision,
                "article_id": row["target_id"],
                "article_revision": row["article_revision"],
                "records_receipt": row["receipt_json"],
                "created_at": _iso(row["created_at"]),
            }
            for row in rows
        ]

    def _assemble(
        self,
        conn: Connection,
        identifier: str,
        revision: int | None,
        *,
        staff: bool,
    ) -> dict[str, Any]:
        if revision is None:
            item = self._item(conn, self.scope_id, identifier)
            if item is None:
                raise NotFound("item not found")
            revision = int(item["current_revision"])
        row = _revision_row(conn, self.scope_id, identifier, revision)
        if row is None:
            raise NotFound("revision not found")
        content = row["public_json"]
        result: dict[str, Any] = {
            "id": identifier,
            "revision": revision,
            "title": content["title"],
            "sha256": row["sha256"],
            "content": content,
            "approval": self._approval_dict(
                _approval_row(conn, self.scope_id, identifier, revision)
            ),
            "links": self._links(conn, identifier, revision),
        }
        if staff:
            full = row["content_json"]
            result["private_notes"] = full.get("private_notes", "")
            result["author"] = {
                "actor_id": row["author_id"],
                "display_name": row["author_name"],
            }
            result["created_at"] = _iso(row["created_at"])
        return result

    def _append_revision(
        self,
        conn: Connection,
        identifier: str,
        revision: int,
        content: dict[str, str],
        principal: ElectionPrincipal,
        created_at: str,
    ) -> None:
        public = self._public_content(identifier, revision, content)
        conn.execute(
            text(
                "INSERT INTO townlight_core_source_revisions "
                "(scope_id, identifier, revision, content_json, public_json, sha256, "
                "author_id, author_name, created_at) "
                "VALUES (:scope_id, :identifier, :revision, CAST(:content AS jsonb), "
                "CAST(:public AS jsonb), :sha256, :author_id, :author_name, :created_at)"
            ),
            {
                "scope_id": self.scope_id,
                "identifier": identifier,
                "revision": revision,
                "content": _canonical(content),
                "public": _canonical(public),
                "sha256": _sha256(public),
                "author_id": principal.actor_id.strip(),
                "author_name": principal.display_name.strip(),
                "created_at": created_at,
            },
        )

    # ----------------------------------------------------------------- API
    def create(self, principal: ElectionPrincipal, **fields: Any) -> dict[str, Any]:
        self._staff(principal)
        self._check_fields(fields)
        content = self._normalize(fields)
        identifier = str(uuid.uuid4())
        created_at = _now()
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO townlight_core_source_items "
                    "(scope_id, identifier, current_revision, created_at) "
                    "VALUES (:scope_id, :identifier, 1, :created_at)"
                ),
                {
                    "scope_id": self.scope_id,
                    "identifier": identifier,
                    "created_at": created_at,
                },
            )
            self._append_revision(conn, identifier, 1, content, principal, created_at)
            return self._assemble(conn, identifier, 1, staff=True)

    def list_items(self, principal: ElectionPrincipal) -> list[dict[str, Any]]:
        self._staff(principal)
        with self.engine.begin() as conn:
            rows = (
                conn.execute(
                    text(
                        "SELECT identifier FROM townlight_core_source_items "
                        "WHERE scope_id = :scope_id ORDER BY created_at, identifier"
                    ),
                    {"scope_id": self.scope_id},
                )
                .mappings()
                .all()
            )
            return [
                self._assemble(conn, row["identifier"], None, staff=True) for row in rows
            ]

    def get(
        self, principal: ElectionPrincipal, identifier: str, revision: int | None = None
    ) -> dict[str, Any]:
        self._staff(principal)
        identifier = _identifier(identifier)
        if revision is not None:
            revision = _positive_int(revision, "revision")
        with self.engine.begin() as conn:
            return self._assemble(conn, identifier, revision, staff=True)

    def edit(
        self,
        principal: ElectionPrincipal,
        identifier: str,
        expected_revision: int,
        **fields: Any,
    ) -> dict[str, Any]:
        self._staff(principal)
        identifier = _identifier(identifier)
        expected_revision = _positive_int(expected_revision, "expected_revision")
        self._check_fields(fields)
        with self.engine.begin() as conn:
            item = self._item(conn, self.scope_id, identifier, lock=True)
            if item is None:
                raise NotFound("item not found")
            current = int(item["current_revision"])
            if expected_revision != current:
                raise Conflict("expected_revision does not match current revision")
            row = _revision_row(conn, self.scope_id, identifier, current)
            if row is None:
                raise NotFound("revision not found")
            merged = dict(row["content_json"])
            merged.update(fields)
            content = self._normalize(merged)
            new_revision = current + 1
            self._append_revision(conn, identifier, new_revision, content, principal, _now())
            conn.execute(
                text(
                    "UPDATE townlight_core_source_items SET current_revision = :revision "
                    "WHERE scope_id = :scope_id AND identifier = :identifier"
                ),
                {
                    "revision": new_revision,
                    "scope_id": self.scope_id,
                    "identifier": identifier,
                },
            )
            return self._assemble(conn, identifier, new_revision, staff=True)

    def approve(
        self,
        principal: ElectionPrincipal,
        identifier: str,
        expected_revision: int,
        expected_sha256: str,
    ) -> dict[str, Any]:
        self._official(principal)
        identifier = _identifier(identifier)
        expected_revision = _positive_int(expected_revision, "expected_revision")
        if not isinstance(expected_sha256, str) or not expected_sha256.strip():
            raise InvalidInput("expected_sha256 must be nonblank")
        expected_sha256 = expected_sha256.strip()
        with self.engine.begin() as conn:
            item = self._item(conn, self.scope_id, identifier, lock=True)
            if item is None:
                raise NotFound("item not found")
            current = int(item["current_revision"])
            if expected_revision != current:
                raise Conflict("expected_revision is not the latest revision")
            row = _revision_row(conn, self.scope_id, identifier, current)
            if row is None:
                raise NotFound("revision not found")
            if row["sha256"] != expected_sha256:
                raise Conflict("expected_sha256 does not match the revision")
            if row["author_id"] == principal.actor_id.strip():
                raise Unauthorized("a drafter may not approve their own revision")
            full = row["content_json"]
            if not full.get("official_source", "").strip() or not full.get(
                "source_version", ""
            ).strip():
                raise InvalidInput(
                    "official_source and source_version are required for approval"
                )
            _https_source(full["official_source"])
            if _approval_row(conn, self.scope_id, identifier, current) is None:
                ensure_approval_allowed(
                    self.repository.self_approval_policy,
                    author_id=row["author_id"],
                    actor_id=principal.actor_id.strip(),
                    scope_id=self.scope_id,
                    identifier=identifier,
                    revision=current,
                )
                self._repository_for(conn).approve(
                    self.scope_id,
                    identifier,
                    current,
                    actor_id=principal.actor_id.strip(),
                    actor_name=principal.display_name.strip(),
                    sha256=expected_sha256,
                )
            return self._assemble(conn, identifier, current, staff=True)

    def public_snapshot(
        self, principal: ElectionPrincipal, identifier: str, revision: int | None = None
    ) -> dict[str, Any]:
        self._staff(principal)
        identifier = _identifier(identifier)
        if revision is not None:
            revision = _positive_int(revision, "revision")
        with self.engine.begin() as conn:
            snapshot = self._assemble(conn, identifier, revision, staff=False)
            if snapshot["approval"] is None:
                raise NotFound("no approved public snapshot for this revision")
            return snapshot

    def link_receipts(
        self,
        principal: ElectionPrincipal,
        identifier: str,
        revision: int,
        article_id: str,
        article_revision: int,
        records_receipt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._staff(principal)
        identifier = _identifier(identifier)
        revision = _positive_int(revision, "revision")
        article_id = _text(article_id, "article_id", 200)
        article_revision = _positive_int(article_revision, "article_revision")
        if records_receipt is not None:
            if not isinstance(records_receipt, dict):
                raise InvalidInput("records_receipt must be a JSON object")
            try:
                json.dumps(records_receipt, sort_keys=True)
            except (TypeError, ValueError) as exc:
                raise InvalidInput("records_receipt must be JSON serializable") from exc
        with self.engine.begin() as conn:
            revision_row = _revision_row(conn, self.scope_id, identifier, revision)
            if revision_row is None:
                raise NotFound("revision not found")
            approval = _approval_row(conn, self.scope_id, identifier, revision)
            if approval is not None:
                approver_id = str(approval["actor_id"])
                approved_sha256 = str(approval["sha256"])
            else:
                approver_id = principal.actor_id.strip()
                approved_sha256 = str(revision_row["sha256"])
            handoff_row, delivered = elections_handoff.record_link(
                conn,
                identifier=identifier,
                revision=revision,
                sha256=str(revision_row["sha256"]),
                approver_id=approver_id,
                article_id=article_id,
                article_revision=article_revision,
            )
            existing = (
                conn.execute(
                    text(
                        "SELECT target_id, created_at FROM townlight_core_source_links "
                        "WHERE scope_id = :scope_id AND identifier = :identifier "
                        "AND source_revision = :revision AND target_kind = :target_kind "
                        "ORDER BY created_at, target_id"
                    ),
                    {
                        "scope_id": self.scope_id,
                        "identifier": identifier,
                        "revision": revision,
                        "target_kind": LINK_TARGET_KIND,
                    },
                )
                .mappings()
                .all()
            )
            if existing:
                link = existing[0]
                if link["target_id"] != article_id:
                    raise Conflict("revision is already linked to a different article")
                companion = (
                    conn.execute(
                        text(
                            "SELECT article_revision, receipt_json "
                            "FROM elections_source_link_receipts "
                            "WHERE scope_id = :scope_id AND identifier = :identifier "
                            "AND source_revision = :revision AND target_kind = :target_kind "
                            "AND target_id = :target_id"
                        ),
                        {
                            "scope_id": self.scope_id,
                            "identifier": identifier,
                            "revision": revision,
                            "target_kind": LINK_TARGET_KIND,
                            "target_id": article_id,
                        },
                    )
                    .mappings()
                    .first()
                )
                if companion is None or int(companion["article_revision"]) != article_revision:
                    raise Conflict("revision is already linked to a different article")
                if records_receipt is not None:
                    current_receipt = companion["receipt_json"]
                    if current_receipt is None:
                        conn.execute(
                            text(
                                "UPDATE elections_source_link_receipts "
                                "SET receipt_json = CAST(:receipt AS jsonb) "
                                "WHERE scope_id = :scope_id AND identifier = :identifier "
                                "AND source_revision = :revision AND target_kind = :target_kind "
                                "AND target_id = :target_id"
                            ),
                            {
                                "receipt": _canonical(records_receipt),
                                "scope_id": self.scope_id,
                                "identifier": identifier,
                                "revision": revision,
                                "target_kind": LINK_TARGET_KIND,
                                "target_id": article_id,
                            },
                        )
                        current_receipt = records_receipt
                    elif current_receipt != records_receipt:
                        raise Conflict("a different Records receipt is already attached")
                else:
                    current_receipt = companion["receipt_json"]
                if delivered is None:
                    elections_handoff.mark_delivered(
                        conn,
                        handoff_row,
                        article_id=article_id,
                        article_revision=article_revision,
                        records_receipt=current_receipt,
                    )
                return {
                    "identifier": identifier,
                    "source_revision": revision,
                    "article_id": article_id,
                    "article_revision": article_revision,
                    "records_receipt": current_receipt,
                    "created_at": _iso(link["created_at"]),
                }
            if delivered is not None:
                raise Conflict("the link handoff is delivered but its link row is missing")
            created = self._repository_for(conn).link(
                self.scope_id,
                identifier,
                revision,
                target_kind=LINK_TARGET_KIND,
                target_id=article_id,
            )
            conn.execute(
                text(
                    "INSERT INTO elections_source_link_receipts "
                    "(scope_id, identifier, source_revision, target_kind, target_id, "
                    "article_revision, receipt_json) "
                    "VALUES (:scope_id, :identifier, :revision, :target_kind, :target_id, "
                    ":article_revision, CAST(:receipt AS jsonb))"
                ),
                {
                    "scope_id": self.scope_id,
                    "identifier": identifier,
                    "revision": revision,
                    "target_kind": LINK_TARGET_KIND,
                    "target_id": article_id,
                    "article_revision": article_revision,
                    "receipt": (
                        _canonical(records_receipt) if records_receipt is not None else None
                    ),
                },
            )
            elections_handoff.mark_delivered(
                conn,
                handoff_row,
                article_id=article_id,
                article_revision=article_revision,
                records_receipt=records_receipt,
            )
            return {
                "identifier": identifier,
                "source_revision": revision,
                "article_id": article_id,
                "article_revision": article_revision,
                "records_receipt": records_receipt,
                "created_at": _iso(created["created_at"]),
            }


__all__ = [
    "LINK_TARGET_KIND",
    "SCOPE_ID",
    "ElectionPublicationPgRepository",
    "ensure_elections_schema",
]
