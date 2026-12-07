"""The SQLite publication behaviors, run against the PostgreSQL backend.

These cases copy the save, edit, approve, link, history, self-approval and
designation behaviors from ``tests/test_publication.py``; that file is not
modified.  They need a disposable PostgreSQL database whose tables were
migrated with ``townlight_core.migrations.runner.upgrade_to_head``.  Set
``TOWNLIGHT_ELECTIONS_TEST_PG_URL`` to that database, or they skip.
"""

import json
import os
import sys
from pathlib import Path

import pytest
import sqlalchemy as sa

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from civicelections.publication import (
    Conflict,
    ElectionPrincipal,
    InvalidInput,
    NotFound,
    Unauthorized,
)
from civicelections.publication_pg import (
    ElectionPublicationPgRepository,
    ensure_elections_schema,
)

PG_URL = os.environ.get("TOWNLIGHT_ELECTIONS_TEST_PG_URL")

pytestmark = pytest.mark.skipif(
    not PG_URL,
    reason="TOWNLIGHT_ELECTIONS_TEST_PG_URL is not set; PostgreSQL tests need a disposable "
    "database migrated with upgrade_to_head()",
)

SECRET = "ELECTION-PRIVATE-NOTE-DO-NOT-EXPORT"
DESIGNATED = frozenset({"official-1", "official-2"})

_TABLES = (
    "townlight_core_handoff_receipts",
    "townlight_core_handoffs",
    "townlight_core_source_links",
    "elections_source_link_receipts",
    "townlight_core_source_approvals",
    "townlight_core_source_revisions",
    "townlight_core_source_items",
)


@pytest.fixture(scope="session", autouse=True)
def _schema():
    if not PG_URL:
        return
    engine = sa.create_engine(PG_URL)
    try:
        with engine.connect() as connection:
            present = connection.execute(
                sa.text("SELECT to_regclass('townlight_core_source_revisions')")
            ).scalar()
        if present is None:
            from townlight_core.migrations.runner import upgrade_to_head

            os.environ["DATABASE_URL"] = PG_URL
            upgrade_to_head()
        ensure_elections_schema(engine)
    finally:
        engine.dispose()


@pytest.fixture()
def engine():
    created = sa.create_engine(PG_URL)
    with created.begin() as connection:
        connection.execute(sa.text(f"TRUNCATE {', '.join(_TABLES)}"))
    try:
        yield created
    finally:
        created.dispose()


@pytest.fixture()
def repo(engine):
    return ElectionPublicationPgRepository(engine, DESIGNATED)


def principal(actor_id="clerk-1", display_name="Clerk One", roles=("elections-clerk",)):
    return ElectionPrincipal(actor_id, display_name, frozenset(roles))


CLERK = principal()
OFFICIAL_1 = principal("official-1", "Official One", ("elections-official",))
OFFICIAL_2 = principal("official-2", "Official Two", ("elections-official",))
OFFICIAL_NOT_DESIGNATED = principal("official-3", "Official Three", ("elections-official",))
LOCAL_ADMIN = principal("admin-1", "Local Admin", ("local-admin",))
OUTSIDER = principal("voter-1", "Voter One", ("voter",))


def create_item(repo, who=CLERK, **overrides):
    fields = {
        "title": "Fictional Election Notice",
        "jurisdiction": "Fictional City",
        "election": "Fictional General Election 2026",
        "official_source": "https://example.gov/elections/fictional",
        "source_version": "2026-01",
        "description": "Fictional official-source election notice.",
        "private_notes": SECRET,
    }
    fields.update(overrides)
    return repo.create(who, **fields)


def approve_current(repo, item, who=OFFICIAL_1):
    return repo.approve(who, item["id"], item["revision"], item["sha256"])


def test_durable_create_edit_list_and_reopen(repo):
    created = create_item(repo)
    assert created["revision"] == 1
    assert created["private_notes"] == SECRET

    reopened = ElectionPublicationPgRepository(repo.engine, DESIGNATED)
    loaded = reopened.get(CLERK, created["id"])
    assert loaded["sha256"] == created["sha256"]
    assert [item["id"] for item in reopened.list_items(CLERK)] == [created["id"]]

    edited = reopened.edit(CLERK, created["id"], 1, title="Fictional Updated Notice")
    assert edited["revision"] == 2
    assert edited["sha256"] != created["sha256"]
    assert reopened.get(CLERK, created["id"], 1)["content"]["title"] == "Fictional Election Notice"


def test_nonstaff_denied_every_api(repo):
    item = create_item(repo)
    calls = [
        lambda: repo.create(OUTSIDER, title="x"),
        lambda: repo.list_items(OUTSIDER),
        lambda: repo.get(OUTSIDER, item["id"]),
        lambda: repo.edit(OUTSIDER, item["id"], 1, title="x"),
        lambda: repo.approve(OUTSIDER, item["id"], 1, item["sha256"]),
        lambda: repo.public_snapshot(OUTSIDER, item["id"]),
        lambda: repo.link_receipts(OUTSIDER, item["id"], 1, "article-1", 1),
    ]
    for call in calls:
        with pytest.raises(Unauthorized):
            call()


def test_public_snapshot_requires_approval_and_excludes_private_notes(repo):
    item = create_item(repo)
    with pytest.raises(NotFound):
        repo.public_snapshot(CLERK, item["id"])
    approved = approve_current(repo, item)
    snapshot = repo.public_snapshot(CLERK, item["id"])
    assert snapshot["approval"]["sha256"] == approved["sha256"]
    assert SECRET not in json.dumps(snapshot)
    assert set(snapshot["content"]) == {
        "id",
        "revision",
        "title",
        "jurisdiction",
        "election",
        "official_source",
        "source_version",
        "description",
    }
    assert set(snapshot) == {"id", "revision", "title", "sha256", "content", "approval", "links"}


def test_approval_rejects_stale_revision_and_hash(repo):
    item = create_item(repo)
    with pytest.raises(Conflict):
        repo.approve(OFFICIAL_1, item["id"], 2, item["sha256"])
    with pytest.raises(Conflict):
        repo.approve(OFFICIAL_1, item["id"], 1, "0" * 64)
    approve_current(repo, item)


def test_edits_preserve_approved_v1_and_new_source_version(repo):
    item = create_item(repo)
    approved_v1 = approve_current(repo, item)
    snapshot_v1 = repo.public_snapshot(CLERK, item["id"])

    v2 = repo.edit(
        CLERK,
        item["id"],
        1,
        official_source="https://example.gov/elections/fictional-revised",
        source_version="2026-02",
    )
    assert v2["revision"] == 2
    assert v2["approval"] is None
    assert v2["sha256"] != approved_v1["sha256"]
    with pytest.raises(NotFound):
        repo.public_snapshot(CLERK, item["id"])

    old = repo.public_snapshot(CLERK, item["id"], 1)
    assert old["sha256"] == snapshot_v1["sha256"]
    assert old["content"]["source_version"] == "2026-01"

    approved_v2 = approve_current(repo, v2, OFFICIAL_2)
    assert approved_v2["sha256"] == v2["sha256"]
    assert approved_v2["sha256"] != approved_v1["sha256"]
    assert approved_v2["content"]["source_version"] == "2026-02"


def test_missing_citation_cannot_be_approved(repo):
    draft = create_item(repo, official_source="", source_version="")
    with pytest.raises(InvalidInput):
        approve_current(repo, draft)
    with pytest.raises(InvalidInput):
        repo.create(
            CLERK,
            title="x",
            jurisdiction="y",
            election="z",
            official_source="http://example.gov/elections",
            source_version="1",
            description="d",
        )


def test_self_approval_and_unauthorized_officials_denied(repo):
    own = create_item(repo, OFFICIAL_1)
    with pytest.raises(Unauthorized):
        approve_current(repo, own, OFFICIAL_1)
    approve_current(repo, own, OFFICIAL_2)

    item = create_item(repo)
    with pytest.raises(Unauthorized):
        repo.approve(OFFICIAL_NOT_DESIGNATED, item["id"], 1, item["sha256"])
    with pytest.raises(Unauthorized):
        repo.approve(CLERK, item["id"], 1, item["sha256"])
    with pytest.raises(Unauthorized):
        repo.approve(LOCAL_ADMIN, item["id"], 1, item["sha256"])


def test_idempotent_receipt_links_and_restart_retain_versions(repo):
    item = create_item(repo)
    first = repo.link_receipts(CLERK, item["id"], 1, "article-1", 7)
    assert first["records_receipt"] is None
    again = repo.link_receipts(CLERK, item["id"], 1, "article-1", 7)
    assert again["created_at"] == first["created_at"]

    receipt = {"receipt_id": "receipt-1", "archive_sha256": "b" * 64}
    attached = repo.link_receipts(CLERK, item["id"], 1, "article-1", 7, receipt)
    assert attached["records_receipt"] == receipt
    same = repo.link_receipts(CLERK, item["id"], 1, "article-1", 7, receipt)
    assert same["records_receipt"] == receipt

    with pytest.raises(Conflict):
        repo.link_receipts(
            CLERK, item["id"], 1, "article-1", 7, {"receipt_id": "different"}
        )
    with pytest.raises(Conflict):
        repo.link_receipts(CLERK, item["id"], 1, "article-2", 7)

    approve_current(repo, item)
    assert repo.public_snapshot(CLERK, item["id"])["sha256"] == item["sha256"]

    reopened = ElectionPublicationPgRepository(repo.engine, DESIGNATED)
    stored = reopened.get(CLERK, item["id"])
    assert stored["sha256"] == item["sha256"]
    assert stored["links"][0]["records_receipt"] == receipt
    assert reopened.public_snapshot(CLERK, item["id"])["links"][0]["article_id"] == "article-1"


def _counts(engine):
    with engine.connect() as connection:
        return {
            "handoffs": connection.execute(
                sa.text("SELECT count(*) FROM townlight_core_handoffs")
            ).scalar(),
            "receipts": connection.execute(
                sa.text("SELECT count(*) FROM townlight_core_handoff_receipts")
            ).scalar(),
            "links": connection.execute(
                sa.text("SELECT count(*) FROM townlight_core_source_links")
            ).scalar(),
        }


def test_link_writes_one_handoff_and_one_receipt(repo):
    item = create_item(repo)
    approved = approve_current(repo, item)
    receipt = {"receipt_id": "receipt-1", "archive_sha256": "b" * 64}

    repo.link_receipts(CLERK, item["id"], 1, "article-1", 7, receipt)

    assert _counts(repo.engine) == {"handoffs": 1, "receipts": 1, "links": 1}
    with repo.engine.connect() as connection:
        handoff = (
            connection.execute(
                sa.text(
                    "SELECT source_id, source_revision, approval_ref, correlation_id, "
                    "idempotency_key, payload_json, status FROM townlight_core_handoffs"
                )
            )
            .mappings()
            .one()
        )
        delivered = (
            connection.execute(
                sa.text("SELECT receipt_json FROM townlight_core_handoff_receipts")
            )
            .mappings()
            .one()
        )
    assert handoff["source_id"] == item["id"]
    assert handoff["source_revision"] == 1
    assert handoff["approval_ref"] == f"official-1:{approved['sha256']}"
    assert handoff["correlation_id"] == f"elections:{item['id']}:1"
    assert handoff["idempotency_key"] == f"{item['id']}:1:article-1:7"
    assert handoff["payload_json"] == {
        "identifier": item["id"],
        "source_revision": 1,
        "sha256": item["sha256"],
        "article_id": "article-1",
        "article_revision": 7,
    }
    assert handoff["status"] == "delivered"
    assert delivered["receipt_json"] == {
        "article_id": "article-1",
        "article_revision": 7,
        "records_receipt": receipt,
    }


def test_exact_retry_returns_first_receipt_and_links_nothing(repo):
    item = create_item(repo)
    approve_current(repo, item)
    receipt = {"receipt_id": "receipt-1", "archive_sha256": "b" * 64}

    first = repo.link_receipts(CLERK, item["id"], 1, "article-1", 7, receipt)
    before = _counts(repo.engine)
    again = repo.link_receipts(CLERK, item["id"], 1, "article-1", 7, receipt)

    assert again == first
    assert _counts(repo.engine) == before == {
        "handoffs": 1,
        "receipts": 1,
        "links": 1,
    }
    with repo.engine.connect() as connection:
        stored = connection.execute(
            sa.text("SELECT receipt_json FROM townlight_core_handoff_receipts")
        ).scalar_one()
    assert stored == {
        "article_id": "article-1",
        "article_revision": 7,
        "records_receipt": receipt,
    }


def test_different_article_revision_makes_a_new_handoff(repo):
    item = create_item(repo)
    repo.link_receipts(CLERK, item["id"], 1, "article-1", 7)

    edited = repo.edit(CLERK, item["id"], 1, title="Fictional New Title")
    repo.link_receipts(CLERK, edited["id"], 2, "article-1", 8)

    assert _counts(repo.engine) == {"handoffs": 2, "receipts": 2, "links": 2}
    with repo.engine.connect() as connection:
        keys = (
            connection.execute(
                sa.text(
                    "SELECT idempotency_key FROM townlight_core_handoffs "
                    "ORDER BY created_at"
                )
            )
            .scalars()
            .all()
        )
    assert keys == [
        f"{item['id']}:1:article-1:7",
        f"{item['id']}:2:article-1:8",
    ]
