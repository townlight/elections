"""Durable staff draft and exact-source approval workflow for elections content.

Trust boundary
--------------
``ElectionPrincipal`` objects are host-injected, trusted identity records.  They
are never constructed from untrusted request JSON by this module.  Every public
repository method requires a principal and enforces named staff roles.  Approval
additionally requires the ``elections-official`` role and that the actor appears
in the constructor-supplied ``designated_officials`` set; a drafter may never
approve their own revision.

This module owns staff drafts, immutable source revisions, exact-hash approval,
allowlisted public export and durable Communications link receipts.  It does not
publish, schedule or serve articles (existing Communications) and it does not
archive records (existing Records).  Citations are explicitly staff selected;
no remote source is fetched.

API
---
``ElectionPublicationRepository.create(principal, **fields) -> dict``
``ElectionPublicationRepository.list_items(principal) -> list[dict]``
``ElectionPublicationRepository.get(principal, identifier, revision=None) -> dict``
``ElectionPublicationRepository.edit(principal, identifier, expected_revision, **fields) -> dict``
``ElectionPublicationRepository.approve(principal, identifier, expected_revision, expected_sha256) -> dict``
``ElectionPublicationRepository.public_snapshot(principal, identifier, revision=None) -> dict``
``ElectionPublicationRepository.link_receipts(principal, identifier, revision, article_id, article_revision, records_receipt=None) -> dict``
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


class InvalidInput(ValueError):
    """Caller supplied invalid or out-of-range input."""


class Conflict(ValueError):
    """A revision, hash or link conflicts with durable state."""


class NotFound(LookupError):
    """The requested item or approved snapshot does not exist."""


class Unauthorized(PermissionError):
    """The principal may not perform the requested operation."""


STAFF_ROLES = frozenset(
    {"city-staff", "local-admin", "elections-clerk", "elections-official"}
)
OFFICIAL_ROLE = "elections-official"

_REQUIRED = ("title", "jurisdiction", "election", "description")
_FIELDS = (
    "title",
    "jurisdiction",
    "election",
    "official_source",
    "source_version",
    "description",
    "private_notes",
)
_PUBLIC_ALLOWLIST = (
    "id",
    "revision",
    "title",
    "jurisdiction",
    "election",
    "official_source",
    "source_version",
    "description",
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    identifier TEXT PRIMARY KEY,
    current_revision INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revisions (
    identifier TEXT NOT NULL,
    revision INTEGER NOT NULL,
    content_json TEXT NOT NULL,
    public_json TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    author_id TEXT NOT NULL,
    author_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (identifier, revision)
);
CREATE TABLE IF NOT EXISTS approvals (
    identifier TEXT NOT NULL,
    revision INTEGER NOT NULL,
    actor_id TEXT NOT NULL,
    actor_name TEXT NOT NULL,
    approved_at TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    PRIMARY KEY (identifier, revision)
);
CREATE TABLE IF NOT EXISTS links (
    identifier TEXT NOT NULL,
    source_revision INTEGER NOT NULL,
    article_id TEXT NOT NULL,
    article_revision INTEGER NOT NULL,
    receipt_json TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (identifier, source_revision)
);
"""


@dataclass(frozen=True)
class ElectionPrincipal:
    actor_id: str
    display_name: str
    roles: frozenset[str]

    def __post_init__(self) -> None:
        object.__setattr__(self, "roles", frozenset(self.roles))


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _sha256(content: dict[str, Any]) -> str:
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _text(value: Any, field: str, maximum: int, *, allow_blank: bool = False) -> str:
    if not isinstance(value, str):
        raise InvalidInput(f"{field} must be a string")
    text = value.strip()
    if not text and not allow_blank:
        raise InvalidInput(f"{field} must not be blank")
    if len(text) > maximum:
        raise InvalidInput(f"{field} is too long")
    return text


def _identifier(value: Any) -> str:
    return _text(value, "identifier", 200)


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InvalidInput(f"{field} must be a positive integer")
    return value


def _https_source(value: Any) -> str:
    text = _text(value, "official_source", 2048)
    parts = urlsplit(text)
    if parts.scheme != "https" or not parts.hostname:
        raise InvalidInput("official_source must be an https URL")
    if parts.username or parts.password:
        raise InvalidInput("official_source must not contain credentials")
    host = parts.hostname.lower()
    if host == "localhost" or host.endswith(".localhost") or host in {"127.0.0.1", "::1"}:
        raise InvalidInput("official_source must not point at localhost")
    return text


class ElectionPublicationRepository:
    """SQLite-backed repository for staff election source revisions."""

    def __init__(
        self, db_path: str | Path, designated_officials: frozenset[str]
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.designated_officials = frozenset(designated_officials)
        conn = self._connect()
        try:
            conn.executescript(_SCHEMA)
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), isolation_level=None, timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    # ---------------------------------------------------------------- auth
    @staticmethod
    def _principal(principal: ElectionPrincipal) -> None:
        if not isinstance(principal, ElectionPrincipal):
            raise Unauthorized("trusted principal required")
        if not isinstance(principal.actor_id, str) or not principal.actor_id.strip():
            raise Unauthorized("actor_id must be nonblank")
        if not isinstance(principal.display_name, str) or not principal.display_name.strip():
            raise Unauthorized("display_name must be nonblank")

    def _staff(self, principal: ElectionPrincipal) -> None:
        self._principal(principal)
        if not (principal.roles & STAFF_ROLES):
            raise Unauthorized("staff role required")

    def _official(self, principal: ElectionPrincipal) -> None:
        self._principal(principal)
        if OFFICIAL_ROLE not in principal.roles:
            raise Unauthorized("elections-official role required")
        if principal.actor_id.strip() not in self.designated_officials:
            raise Unauthorized("actor is not a designated official")

    # ---------------------------------------------------------- validation
    @staticmethod
    def _check_fields(fields: dict[str, Any]) -> None:
        unknown = set(fields) - set(_FIELDS)
        if unknown:
            raise InvalidInput(f"unknown fields: {', '.join(sorted(unknown))}")

    @staticmethod
    def _normalize(data: dict[str, Any]) -> dict[str, str]:
        for required in _REQUIRED:
            if required not in data:
                raise InvalidInput(f"{required} is required")
        official_source = data.get("official_source", "")
        if not isinstance(official_source, str):
            raise InvalidInput("official_source must be a string")
        official_source = official_source.strip()
        if official_source:
            official_source = _https_source(official_source)
        return {
            "title": _text(data["title"], "title", 200),
            "jurisdiction": _text(data["jurisdiction"], "jurisdiction", 200),
            "election": _text(data["election"], "election", 200),
            "official_source": official_source,
            "source_version": _text(
                data.get("source_version", ""), "source_version", 100, allow_blank=True
            ),
            "description": _text(data["description"], "description", 5000),
            "private_notes": _text(
                data.get("private_notes", ""), "private_notes", 5000, allow_blank=True
            ),
        }

    @staticmethod
    def _public_content(identifier: str, revision: int, content: dict[str, str]) -> dict[str, Any]:
        public = {
            "id": identifier,
            "revision": revision,
            "title": content["title"],
            "jurisdiction": content["jurisdiction"],
            "election": content["election"],
            "official_source": content["official_source"],
            "source_version": content["source_version"],
            "description": content["description"],
        }
        return {key: public[key] for key in _PUBLIC_ALLOWLIST}

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _revision_row(
        conn: sqlite3.Connection, identifier: str, revision: int
    ) -> sqlite3.Row | None:
        return conn.execute(
            "SELECT * FROM revisions WHERE identifier = ? AND revision = ?",
            (identifier, revision),
        ).fetchone()

    @staticmethod
    def _approval_row(
        conn: sqlite3.Connection, identifier: str, revision: int
    ) -> sqlite3.Row | None:
        return conn.execute(
            "SELECT * FROM approvals WHERE identifier = ? AND revision = ?",
            (identifier, revision),
        ).fetchone()

    @staticmethod
    def _approval_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "actor_id": row["actor_id"],
            "name": row["actor_name"],
            "approved_at": row["approved_at"],
            "revision": row["revision"],
            "sha256": row["sha256"],
        }

    @staticmethod
    def _link_dict(row: sqlite3.Row) -> dict[str, Any]:
        receipt = json.loads(row["receipt_json"]) if row["receipt_json"] is not None else None
        return {
            "identifier": row["identifier"],
            "source_revision": row["source_revision"],
            "article_id": row["article_id"],
            "article_revision": row["article_revision"],
            "records_receipt": receipt,
            "created_at": row["created_at"],
        }

    def _links(self, conn: sqlite3.Connection, identifier: str, revision: int) -> list[dict[str, Any]]:
        rows = conn.execute(
            "SELECT * FROM links WHERE identifier = ? AND source_revision = ? "
            "ORDER BY created_at, article_id",
            (identifier, revision),
        ).fetchall()
        return [self._link_dict(row) for row in rows]

    def _assemble(
        self,
        conn: sqlite3.Connection,
        identifier: str,
        revision: int | None,
        *,
        staff: bool,
    ) -> dict[str, Any]:
        if revision is None:
            item = conn.execute(
                "SELECT * FROM items WHERE identifier = ?", (identifier,)
            ).fetchone()
            if item is None:
                raise NotFound("item not found")
            revision = int(item["current_revision"])
        row = self._revision_row(conn, identifier, revision)
        if row is None:
            raise NotFound("revision not found")
        content = json.loads(row["public_json"])
        approval = self._approval_dict(self._approval_row(conn, identifier, revision))
        result: dict[str, Any] = {
            "id": identifier,
            "revision": revision,
            "title": content["title"],
            "sha256": row["sha256"],
            "content": content,
            "approval": approval,
            "links": self._links(conn, identifier, revision),
        }
        if staff:
            full = json.loads(row["content_json"])
            result["private_notes"] = full.get("private_notes", "")
            result["author"] = {"actor_id": row["author_id"], "display_name": row["author_name"]}
            result["created_at"] = row["created_at"]
        return result

    # ----------------------------------------------------------------- API
    def create(self, principal: ElectionPrincipal, **fields: Any) -> dict[str, Any]:
        self._staff(principal)
        self._check_fields(fields)
        content = self._normalize(fields)
        identifier = str(uuid.uuid4())
        created_at = _now()
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO items (identifier, current_revision, created_at) VALUES (?, ?, ?)",
                (identifier, 1, created_at),
            )
            public = self._public_content(identifier, 1, content)
            conn.execute(
                "INSERT INTO revisions "
                "(identifier, revision, content_json, public_json, sha256, author_id, author_name, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    identifier,
                    1,
                    json.dumps(content, sort_keys=True, separators=(",", ":")),
                    json.dumps(public, sort_keys=True, separators=(",", ":")),
                    _sha256(public),
                    principal.actor_id.strip(),
                    principal.display_name.strip(),
                    created_at,
                ),
            )
            return self._assemble(conn, identifier, 1, staff=True)

    def list_items(self, principal: ElectionPrincipal) -> list[dict[str, Any]]:
        self._staff(principal)
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT identifier FROM items ORDER BY created_at, identifier"
            ).fetchall()
            return [self._assemble(conn, row["identifier"], None, staff=True) for row in rows]

    def get(
        self, principal: ElectionPrincipal, identifier: str, revision: int | None = None
    ) -> dict[str, Any]:
        self._staff(principal)
        identifier = _identifier(identifier)
        if revision is not None:
            revision = _positive_int(revision, "revision")
        with self._tx() as conn:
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
        with self._tx() as conn:
            item = conn.execute(
                "SELECT * FROM items WHERE identifier = ?", (identifier,)
            ).fetchone()
            if item is None:
                raise NotFound("item not found")
            current = int(item["current_revision"])
            if expected_revision != current:
                raise Conflict("expected_revision does not match current revision")
            row = self._revision_row(conn, identifier, current)
            if row is None:
                raise NotFound("revision not found")
            merged = json.loads(row["content_json"])
            merged.update(fields)
            content = self._normalize(merged)
            new_revision = current + 1
            created_at = _now()
            public = self._public_content(identifier, new_revision, content)
            conn.execute(
                "INSERT INTO revisions "
                "(identifier, revision, content_json, public_json, sha256, author_id, author_name, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    identifier,
                    new_revision,
                    json.dumps(content, sort_keys=True, separators=(",", ":")),
                    json.dumps(public, sort_keys=True, separators=(",", ":")),
                    _sha256(public),
                    principal.actor_id.strip(),
                    principal.display_name.strip(),
                    created_at,
                ),
            )
            conn.execute(
                "UPDATE items SET current_revision = ? WHERE identifier = ?",
                (new_revision, identifier),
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
        with self._tx() as conn:
            item = conn.execute(
                "SELECT * FROM items WHERE identifier = ?", (identifier,)
            ).fetchone()
            if item is None:
                raise NotFound("item not found")
            current = int(item["current_revision"])
            if expected_revision != current:
                raise Conflict("expected_revision is not the latest revision")
            row = self._revision_row(conn, identifier, current)
            if row is None:
                raise NotFound("revision not found")
            if row["sha256"] != expected_sha256:
                raise Conflict("expected_sha256 does not match the revision")
            if row["author_id"] == principal.actor_id.strip():
                raise Unauthorized("a drafter may not approve their own revision")
            full = json.loads(row["content_json"])
            if not full.get("official_source", "").strip() or not full.get(
                "source_version", ""
            ).strip():
                raise InvalidInput(
                    "official_source and source_version are required for approval"
                )
            _https_source(full["official_source"])
            existing = self._approval_row(conn, identifier, current)
            if existing is None:
                conn.execute(
                    "INSERT INTO approvals "
                    "(identifier, revision, actor_id, actor_name, approved_at, sha256) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        identifier,
                        current,
                        principal.actor_id.strip(),
                        principal.display_name.strip(),
                        _now(),
                        row["sha256"],
                    ),
                )
            return self._assemble(conn, identifier, current, staff=True)

    def public_snapshot(
        self, principal: ElectionPrincipal, identifier: str, revision: int | None = None
    ) -> dict[str, Any]:
        self._staff(principal)
        identifier = _identifier(identifier)
        if revision is not None:
            revision = _positive_int(revision, "revision")
        with self._tx() as conn:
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
        with self._tx() as conn:
            if self._revision_row(conn, identifier, revision) is None:
                raise NotFound("revision not found")
            existing = conn.execute(
                "SELECT * FROM links WHERE identifier = ? AND source_revision = ?",
                (identifier, revision),
            ).fetchone()
            if existing is not None:
                if (
                    existing["article_id"] != article_id
                    or int(existing["article_revision"]) != article_revision
                ):
                    raise Conflict("revision is already linked to a different article")
                if records_receipt is not None:
                    current_receipt = (
                        json.loads(existing["receipt_json"])
                        if existing["receipt_json"] is not None
                        else None
                    )
                    if current_receipt is None:
                        conn.execute(
                            "UPDATE links SET receipt_json = ? "
                            "WHERE identifier = ? AND source_revision = ?",
                            (
                                json.dumps(records_receipt, sort_keys=True, separators=(",", ":")),
                                identifier,
                                revision,
                            ),
                        )
                    elif current_receipt != records_receipt:
                        raise Conflict("a different Records receipt is already attached")
                row = conn.execute(
                    "SELECT * FROM links WHERE identifier = ? AND source_revision = ?",
                    (identifier, revision),
                ).fetchone()
                assert row is not None
                return self._link_dict(row)
            conn.execute(
                "INSERT INTO links "
                "(identifier, source_revision, article_id, article_revision, receipt_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    identifier,
                    revision,
                    article_id,
                    article_revision,
                    (
                        json.dumps(records_receipt, sort_keys=True, separators=(",", ":"))
                        if records_receipt is not None
                        else None
                    ),
                    _now(),
                ),
            )
            row = conn.execute(
                "SELECT * FROM links WHERE identifier = ? AND source_revision = ?",
                (identifier, revision),
            ).fetchone()
            assert row is not None
            return self._link_dict(row)
