"""Copy a SQLite Elections publication store into Core's PostgreSQL tables.

Builds a SQLite store with two items, three revisions, one approval and one
link, migrates it, and compares each revision's number, content and SHA-256
with the PostgreSQL copy.  Needs ``TOWNLIGHT_ELECTIONS_TEST_PG_URL``; skips
otherwise.
"""

import os
import sys
from datetime import datetime
from pathlib import Path

import pytest
import sqlalchemy as sa

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from civicelections.migrate_sqlite_to_pg import migrate
from civicelections.publication import (
    ElectionPrincipal,
    ElectionPublicationRepository,
    NotFound,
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

_TABLES = (
    "townlight_core_handoff_receipts",
    "townlight_core_handoffs",
    "townlight_core_source_links",
    "elections_source_link_receipts",
    "townlight_core_source_approvals",
    "townlight_core_source_revisions",
    "townlight_core_source_items",
)

SECRET = "ELECTION-PRIVATE-NOTE-DO-NOT-EXPORT"
DESIGNATED = frozenset({"official-1", "official-2"})

CLERK = ElectionPrincipal("clerk-1", "Clerk One", frozenset({"elections-clerk"}))
OFFICIAL_1 = ElectionPrincipal("official-1", "Official One", frozenset({"elections-official"}))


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


def _build_sqlite_store(path):
    repo = ElectionPublicationRepository(path, designated_officials=DESIGNATED)
    first = repo.create(
        CLERK,
        title="Fictional Election Notice",
        jurisdiction="Fictional City",
        election="Fictional General Election 2026",
        official_source="https://example.gov/elections/fictional",
        source_version="2026-01",
        description="Fictional official-source election notice.",
        private_notes=SECRET,
    )
    second_item = repo.create(
        CLERK,
        title="Fictional Candidate Filing Notice",
        jurisdiction="Fictional City",
        election="Fictional General Election 2026",
        official_source="https://example.gov/elections/filing",
        source_version="2026-02",
        description="A second fictional election notice.",
    )
    edited = repo.edit(CLERK, first["id"], 1, title="Fictional Election Notice, Revised")
    repo.approve(OFFICIAL_1, edited["id"], edited["revision"], edited["sha256"])
    repo.link_receipts(
        CLERK,
        first["id"],
        1,
        "article-1",
        7,
        {"receipt_id": "receipt-1", "archive_sha256": "b" * 64},
    )
    repo.link_receipts(CLERK, second_item["id"], 1, "article-2", 3)
    return repo, [first["id"], second_item["id"]]


def _history(repo, identifier):
    loaded = []
    revision = 1
    while True:
        try:
            loaded.append(repo.get(CLERK, identifier, revision))
        except NotFound:
            return loaded
        revision += 1


def test_migration_copies_every_revision_approval_and_link(tmp_path, engine):
    sqlite_path = tmp_path / "elections.sqlite3"
    sqlite_repo, identifiers = _build_sqlite_store(sqlite_path)
    before = sqlite_path.read_bytes()
    history_before = {identifier: _history(sqlite_repo, identifier) for identifier in identifiers}
    assert [len(history_before[identifier]) for identifier in identifiers] == [2, 1]

    report = migrate(sqlite_path, engine)
    assert report["inserted"] == {
        "items": 2,
        "revisions": 3,
        "approvals": 1,
        "links": 2,
        "handoffs": 2,
    }

    pg_repo = ElectionPublicationPgRepository(engine, DESIGNATED)
    history_after = {identifier: _history(pg_repo, identifier) for identifier in identifiers}
    for identifier in identifiers:
        assert [row["revision"] for row in history_after[identifier]] == [
            row["revision"] for row in history_before[identifier]
        ]
        for before_row, after_row in zip(history_before[identifier], history_after[identifier]):
            assert after_row["sha256"] == before_row["sha256"]
            assert after_row["content"] == before_row["content"]
            assert after_row["private_notes"] == before_row["private_notes"]
            assert after_row["author"] == before_row["author"]
            assert datetime.fromisoformat(after_row["created_at"]) == datetime.fromisoformat(
                before_row["created_at"]
            )

    current_before = sqlite_repo.get(CLERK, identifiers[0])
    current_after = pg_repo.get(CLERK, identifiers[0])
    assert current_after["approval"]["sha256"] == current_before["approval"]["sha256"]
    assert current_after["approval"]["actor_id"] == current_before["approval"]["actor_id"]
    assert current_after["links"] == current_before["links"]

    # Every migrated link gets exactly one delivered handoff as its first receipt.
    with engine.connect() as connection:
        handoffs = (
            connection.execute(
                sa.text(
                    "SELECT h.source_id, h.source_revision, h.status, "
                    "h.idempotency_key, r.receipt_json "
                    "FROM townlight_core_handoffs AS h "
                    "JOIN townlight_core_handoff_receipts AS r "
                    "ON r.scope_id = h.scope_id AND r.handoff_id = h.handoff_id "
                    "ORDER BY h.idempotency_key"
                )
            )
            .mappings()
            .all()
        )
    assert len(handoffs) == 2
    assert {row["status"] for row in handoffs} == {"delivered"}
    by_identifier = {row["source_id"]: row for row in handoffs}
    assert set(by_identifier) == set(identifiers)
    first_handoff = by_identifier[identifiers[0]]
    second_handoff = by_identifier[identifiers[1]]
    assert first_handoff["idempotency_key"] == f"{identifiers[0]}:1:article-1:7"
    assert second_handoff["idempotency_key"] == f"{identifiers[1]}:1:article-2:3"
    assert first_handoff["receipt_json"] == {
        "article_id": "article-1",
        "article_revision": 7,
        "records_receipt": {"receipt_id": "receipt-1", "archive_sha256": "b" * 64},
    }
    assert second_handoff["receipt_json"] == {
        "article_id": "article-2",
        "article_revision": 3,
        "records_receipt": None,
    }

    # The SQLite file is untouched by the migration.
    assert sqlite_path.read_bytes() == before

    # A second run adds nothing.
    second = migrate(sqlite_path, engine)
    assert second["inserted"] == {
        "items": 0,
        "revisions": 0,
        "approvals": 0,
        "links": 0,
        "handoffs": 0,
    }
    assert second["skipped"] == {
        "items": 2,
        "revisions": 3,
        "approvals": 1,
        "links": 2,
        "handoffs": 2,
    }
    with engine.connect() as connection:
        counts = {
            table: connection.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar()
            for table in _TABLES
        }
    assert counts["townlight_core_source_items"] == 2
    assert counts["townlight_core_source_revisions"] == 3
    assert counts["townlight_core_source_approvals"] == 1
    assert counts["townlight_core_source_links"] == 2
    assert counts["townlight_core_handoffs"] == 2
    assert counts["townlight_core_handoff_receipts"] == 2
