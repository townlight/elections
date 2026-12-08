"""Record Elections article links in Core's durable handoff store.

Elections links an approved item revision to a Communications article revision,
optionally with a Records receipt, in ``townlight_core_source_links`` and
``elections_source_link_receipts``.  This adapter records the same link in
Core's durable handoff store under the ``elections`` scope, so the delivery has
one durable receipt and an exact retry returns that first receipt instead of
linking the article twice.

The item identifier is the handoff source, the item revision is the exact
source revision, the approval reference carries the approver and the approved
digest, and the idempotency key names the item revision and the article
revision it was sent to.  Delivery writes ``{article_id,
article_revision, records_receipt}`` as the receipt.

The adapter takes the caller's ``Connection``, so enqueue and delivery join
the transaction that writes the link rows: a failed link leaves no handoff
behind, and a delivered handoff always has its link.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.engine import Connection

from townlight_core.handoff import HandoffStore

SCOPE_ID = "elections"
MAX_KEY = 200


def _clip(value: str) -> str:
    """Return ``value`` within the handoff store's column limit."""
    return value[:MAX_KEY]


def source_id(identifier: str) -> str:
    """Return the handoff source id for one Elections item."""
    return identifier


def source_revision(revision: int) -> int:
    """Return the exact item revision the link was made from."""
    return int(revision)


def approval_ref(approver_id: str, sha256: str) -> str:
    """Return the approval reference recorded with one link."""
    return _clip(f"{approver_id}:{sha256}")


def correlation_id(identifier: str, revision: int) -> str:
    """Return a stable correlation id for one item revision."""
    return _clip(f"{SCOPE_ID}:{identifier}:{revision}")


def idempotency_key(
    identifier: str, revision: int, article_id: str, article_revision: int
) -> str:
    """Return the key that identifies one exact item-to-article link."""
    return _clip(f"{identifier}:{revision}:{article_id}:{article_revision}")


def payload(
    identifier: str,
    revision: int,
    sha256: str,
    article_id: str,
    article_revision: int,
) -> dict[str, Any]:
    """Return the JSON payload recorded with one handoff."""
    return {
        "identifier": identifier,
        "source_revision": int(revision),
        "sha256": sha256,
        "article_id": article_id,
        "article_revision": int(article_revision),
    }


def receipt(
    article_id: str,
    article_revision: int,
    records_receipt: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return the delivery receipt for one link."""
    return {
        "article_id": article_id,
        "article_revision": int(article_revision),
        "records_receipt": records_receipt,
    }


def record_link(
    conn: Connection,
    *,
    identifier: str,
    revision: int,
    sha256: str,
    approver_id: str,
    article_id: str,
    article_revision: int,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Enqueue one link and return its handoff and first receipt, if delivered.

    The enqueue is idempotent under the link's idempotency key: an exact retry
    returns the existing handoff and its first delivery receipt.
    """
    store = HandoffStore(conn)
    handoff = store.enqueue(
        SCOPE_ID,
        source_id=source_id(identifier),
        source_revision=source_revision(revision),
        approval_ref=approval_ref(approver_id, sha256),
        correlation_id=correlation_id(identifier, revision),
        idempotency_key=idempotency_key(
            identifier, revision, article_id, article_revision
        ),
        payload=payload(identifier, revision, sha256, article_id, article_revision),
    )
    full = store.get(handoff["handoff_id"], scope_id=SCOPE_ID)
    first = full.get("receipt")
    return handoff, (first["receipt"] if first is not None else None)


def mark_delivered(
    conn: Connection,
    handoff: dict[str, Any],
    *,
    article_id: str,
    article_revision: int,
    records_receipt: dict[str, Any] | None,
) -> dict[str, Any]:
    """Record delivery of one link; the first receipt wins."""
    store = HandoffStore(conn)
    return store.mark_delivered(
        handoff["handoff_id"],
        receipt(article_id, article_revision, records_receipt),
    )


__all__ = [
    "SCOPE_ID",
    "approval_ref",
    "correlation_id",
    "idempotency_key",
    "mark_delivered",
    "payload",
    "receipt",
    "record_link",
    "source_id",
    "source_revision",
]
