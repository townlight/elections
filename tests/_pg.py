"""One disposable, migrated PostgreSQL database for the publication tests.

The database comes from ``TOWNLIGHT_ELECTIONS_TEST_PG_URL`` when that variable
is set.  Otherwise it comes from a testcontainers ``pgvector/pgvector:pg16``
container when Docker and testcontainers are available (the CI runners).
Otherwise the tests skip with one clear reason.
"""

import os

import pytest
import sqlalchemy as sa

ENV_VAR = "TOWNLIGHT_ELECTIONS_TEST_PG_URL"

# Child tables first so TRUNCATE can clear them without a CASCADE.
TABLES = (
    "townlight_core_handoff_receipts",
    "townlight_core_handoffs",
    "townlight_core_source_links",
    "elections_source_link_receipts",
    "townlight_core_source_approvals",
    "townlight_core_source_revisions",
    "townlight_core_source_items",
)


def _start_container():
    """Return ``(container, None)`` or ``(None, reason)`` when Docker is unavailable."""
    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError as exc:
        return None, f"testcontainers[postgres] is not installed ({exc})"
    try:
        container = PostgresContainer("pgvector/pgvector:pg16")
        container.start()
    # Docker missing, daemon down, or image pull failed all mean "skip here".
    except Exception as exc:  # noqa: BLE001
        return None, f"Docker is not available ({type(exc).__name__}: {exc})"
    return container, None


def _migrate(url):
    """Bring Core's tables to head and create Elections' own table, then empty them."""
    from townlight_core.migrations.runner import upgrade_to_head

    from civicelections.publication_pg import ensure_elections_schema

    engine = sa.create_engine(url)
    try:
        with engine.connect() as connection:
            present = connection.execute(
                sa.text("SELECT to_regclass('townlight_core_source_revisions')")
            ).scalar()
        if present is None:
            previous = os.environ.get("DATABASE_URL")
            os.environ["DATABASE_URL"] = url
            try:
                upgrade_to_head()
            finally:
                if previous is None:
                    os.environ.pop("DATABASE_URL", None)
                else:
                    os.environ["DATABASE_URL"] = previous
        ensure_elections_schema(engine)
        with engine.begin() as connection:
            connection.execute(sa.text(f"TRUNCATE {', '.join(TABLES)}"))
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def pg_database_url():
    url = os.environ.get(ENV_VAR)
    container = None
    if not url:
        container, reason = _start_container()
        if container is None:
            pytest.skip(
                f"{ENV_VAR} is not set and no disposable PostgreSQL is available: "
                f"{reason}. Set {ENV_VAR} to a disposable PostgreSQL database, or run "
                "where Docker is available."
            )
        url = container.get_connection_url()
    try:
        _migrate(url)
        yield url
    finally:
        if container is not None:
            container.stop()
