"""Copy a SQLite Elections publication store into Core's PostgreSQL tables.

Builds a SQLite store with two items, three revisions, one approval and one
link, migrates it, and compares each revision's number, content and SHA-256
with the PostgreSQL copy.  ``_pg.py`` supplies a disposable migrated database,
or skips when none is available.
"""

import sys
from datetime import datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from _pg import TABLES as _TABLES
from _pg import pg_database_url  # noqa: F401  (pytest fixture, requested by name)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from civicelections.migrate_sqlite_to_pg import migrate
from civicelections.publication import (
    ElectionPrincipal,
    ElectionPublicationRepository,
    NotFound,
)
from civicelections.publication_pg import ElectionPublicationPgRepository

SECRET = "ELECTION-PRIVATE-NOTE-DO-NOT-EXPORT"
DESIGNATED = frozenset({"official-1", "official-2"})

CLERK = ElectionPrincipal("clerk-1", "Clerk One", frozenset({"elections-clerk"}))
OFFICIAL_1 = ElectionPrincipal("official-1", "Official One", frozenset({"elections-official"}))


@pytest.fixture()
def engine(request):
    created = sa.create_engine(request.getfixturevalue("pg_database_url"))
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
        "links": 1,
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

    # The SQLite file is untouched by the migration.
    assert sqlite_path.read_bytes() == before

    # A second run adds nothing.
    second = migrate(sqlite_path, engine)
    assert second["inserted"] == {"items": 0, "revisions": 0, "approvals": 0, "links": 0}
    assert second["skipped"] == {"items": 2, "revisions": 3, "approvals": 1, "links": 1}
    with engine.connect() as connection:
        counts = {
            table: connection.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar()
            for table in _TABLES
        }
    assert counts["townlight_core_source_items"] == 2
    assert counts["townlight_core_source_revisions"] == 3
    assert counts["townlight_core_source_approvals"] == 1
    assert counts["townlight_core_source_links"] == 1
