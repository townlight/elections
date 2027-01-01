"""Agent-Ready Standard v1.0 regression tests for Townlight Elections."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib import robotparser

import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from townlight_core import __version__ as CORE_VERSION
from townlight_core.agent_ready import load_policy_from_env

from civicelections import __version__
from civicelections.agent_ready import (
    ENV_PREFIX,
    PUBLIC_ROUTES,
    mount_elections_agent_ready,
    require_agent_operator,
    resolve_agent_access_path,
)
from civicelections.main import _dispose_workpaper_repository, app
from civicelections.persistence import ElectionWorkpaperRepository, candidate_filing_records

REPO_ROOT = Path(__file__).resolve().parents[1]
STAFF_HEADERS = {
    "X-CivicElections-Staff-Key": "test-only-key",
    "X-CivicElections-Role": "staff",
}
CANDIDATE_FILING_PAYLOAD = {"office": "Mayor", "requirements": ["Petition"]}
CANVASS_PAYLOAD = {"election_name": "2027", "items": ["Reconcile"]}
PUBLIC_POST_ROUTES = {
    "/api/v1/civicelections/voter-guidance": {"question": "where vote"},
    "/api/v1/civicelections/ballot-summary": {"title": "Tax", "facts": ["Parks"]},
    "/api/v1/civicelections/worker-training": {"topic": "check-in", "procedures": ["Verify"]},
    "/api/v1/civicelections/campaign-finance-summary": {
        "filer": "Committee",
        "filings": ["Report"],
    },
    "/api/v1/civicelections/accessibility-review": {
        "material_name": "guide",
        "languages": ["Spanish"],
    },
}
PUBLIC_GET_ROUTES = (
    "/health",
    "/",
    "/civicelections",
)


@pytest.fixture(autouse=True)
def _configured_operator_auth(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("CIVICELECTIONS_STAFF_API_KEY", "test-only-key")
    monkeypatch.delenv("CIVICELECTIONS_WORKPAPER_DB_URL", raising=False)
    yield


@pytest.fixture(autouse=True)
def _reset_agent_policy() -> Any:
    store = app.state.agent_access_store
    store.update_policy(
        public_agents_enabled=True,
        ai_training_allowed=False,
        delegated_agents_enabled=False,
        rate_limit_per_minute=60,
    )
    yield
    store.update_policy(
        public_agents_enabled=True,
        ai_training_allowed=False,
        delegated_agents_enabled=False,
        rate_limit_per_minute=60,
    )


def _client(ip: str = "198.51.100.20") -> TestClient:
    return TestClient(app, client=(ip, 50000))


def _operator_client() -> TestClient:
    return TestClient(app, client=("127.0.0.1", 50000))


def test_discovery_endpoints_and_public_openapi() -> None:
    client = _client("198.51.100.21")
    health = client.get("/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "civicelections"
    assert payload["version"] == __version__
    assert payload["civiccore_version"] == CORE_VERSION

    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    robots_text = robots.text
    assert "# ForkCommons Agent-Ready Standard v1.0" in robots_text
    assert "Content-Signal: search=yes, ai-input=yes, ai-train=no" in robots_text
    assert robots_text.index("Allow:") < robots_text.index("Disallow:")

    parser = robotparser.RobotFileParser()
    parser.parse(robots_text.splitlines())
    assert parser.can_fetch("*", "/health")
    assert parser.can_fetch("*", "/llms.txt")
    assert parser.can_fetch("*", "/civicelections")
    assert parser.can_fetch("*", "/api/v1/public/openapi.json")
    assert not parser.can_fetch("*", "/api/v1/civicelections/candidate-filing")
    assert not parser.can_fetch("*", "/api/v1/civicelections/candidate-filing/f-001")
    assert not parser.can_fetch("*", "/api/v1/civicelections/canvass-checklist")
    assert not parser.can_fetch("*", "/api/v1/civicelections/canvass-checklist/c-001")
    assert not parser.can_fetch("*", "/api/v1/agent/mcp")
    assert not parser.can_fetch("*", "/openapi.json")
    assert not parser.can_fetch("*", "/docs")
    assert not parser.can_fetch("*", "/redoc")

    llms = client.get("/llms.txt")
    assert llms.status_code == 200
    assert "Townlight Elections" in llms.text
    assert __version__ in llms.text
    for route in PUBLIC_ROUTES:
        assert route in llms.text
    for route in PUBLIC_POST_ROUTES:
        assert f"- POST `{route}`\n" in llms.text, route
        assert f"- `{route}`\n" not in llms.text, route
    assert "operator controls are API-only on unreleased `main`, dedicated UI/CLI pending" in llms.text
    assert "Policy changes and token administration" in llms.text
    assert "Municipal publication windows" not in llms.text
    assert "host module supplies operator UI controls" not in llms.text
    assert "## Operator Control Surface Status" in llms.text
    assert "Turning public agent access off also returns 403" in llms.text
    assert "Persisted candidate filing and canvass checklist workpaper routes" in llms.text
    assert "API docs (`/openapi.json`, `/docs`, `/redoc`, `/favicon.ico`, `/docs/oauth2-redirect`) are blocked for agent Bearer tokens." in llms.text
    assert "agent tokens are blocked on all four" in llms.text
    assert "check for a login" not in llms.text
    assert "When `CIVICELECTIONS_WORKPAPER_DB_URL` is configured, all four workpaper routes require the operator staff key" in llms.text
    assert "when `CIVICELECTIONS_WORKPAPER_DB_URL` is configured, those four routes require the operator staff key" in llms.text
    assert "- `/api/v1/civicelections/candidate-filing`\n" not in llms.text
    assert "- `/api/v1/civicelections/canvass-checklist`\n" not in llms.text

    public_openapi = client.get("/api/v1/public/openapi.json")
    assert public_openapi.status_code == 200
    schema = public_openapi.json()
    assert set(schema["paths"]) == set(PUBLIC_GET_ROUTES)
    assert "securitySchemes" not in schema.get("components", {})
    for item in schema["paths"].values():
        for operation in item.values():
            assert "security" not in operation
    for private_path in (
        "/api/v1/civicelections/candidate-filing",
        "/api/v1/civicelections/candidate-filing/{filing_id}",
        "/api/v1/civicelections/canvass-checklist",
        "/api/v1/civicelections/canvass-checklist/{canvass_id}",
        "/api/v1/agent/policy",
        "/api/v1/agent/tokens",
        "/api/v1/agent/audit",
        "/api/v1/agent/mcp",
    ):
        assert private_path not in schema["paths"], private_path
    for post_only_public in PUBLIC_POST_ROUTES:
        assert post_only_public not in schema["paths"], post_only_public

    full_paths = app.openapi()["paths"]
    for route in PUBLIC_ROUTES:
        assert route in full_paths, f"runtime app missing public route {route}"

    static_llms = (REPO_ROOT / "docs" / "llms.txt").read_text(encoding="utf-8")
    assert llms.text.splitlines() == static_llms.splitlines()
    static_api = (REPO_ROOT / "docs" / "AGENT-API.md").read_text(encoding="utf-8")
    for route in PUBLIC_ROUTES:
        assert route in static_llms
        assert route in static_api
    for route in PUBLIC_POST_ROUTES:
        assert f"- POST `{route}`\n" in static_llms, route
        assert f"- `{route}`\n" not in static_llms, route
    assert "Municipal publication windows" not in static_llms
    assert "Policy changes and token administration" in static_llms
    assert "## Operator Control Surface Status" in static_llms
    assert "civiccore_version" in static_api
    assert "1.3.0.dev7" in static_api
    assert "CIVICELECTIONS_STAFF_API_KEY" in static_api
    assert "check for a login" not in static_llms
    assert "civicelections.json" in static_api

    manifest = json.loads((REPO_ROOT / "install-manifest.json").read_text(encoding="utf-8"))
    assert manifest["product"] == "Townlight Elections"
    assert manifest["version"] == "1.13.0.3"
    assert manifest["agent_readiness_level"] == 1
    assert manifest["unreleased_main_level"] == 3
    assert manifest["public_endpoints"]["api_base"] == "/api/v1/civicelections"
    windows = manifest["platforms"][0]
    assert "townlight-windows-v1.13.0.3" in windows["download_url"]
    assert "townlight-windows-v1.13.0.3" in windows["checksums_url"]
    assert "-PassThru" in windows["headless_bootstrap"]
    assert "exit $p.ExitCode" in windows["headless_bootstrap"]
    assert "API docs (/openapi.json, /docs, /redoc, /favicon.ico, /docs/oauth2-redirect); agent tokens blocked" in manifest[
        "human_only_gates"
    ]


def test_public_agents_off_switch_and_workpaper_routes_still_work() -> None:
    public_client = _client("198.51.100.22")
    operator_client = _operator_client()
    assert public_client.get("/").status_code == 200
    assert public_client.get("/civicelections").status_code == 200
    assert public_client.get("/health").status_code == 200
    assert public_client.get("/robots.txt").status_code == 200

    policy = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": False},
    )
    assert policy.status_code == 200, policy.text
    assert policy.json()["public_agents_enabled"] is False

    robots = public_client.get("/robots.txt")
    assert robots.status_code == 200
    assert "Content-Signal: search=no, ai-input=no, ai-train=no" in robots.text
    assert "Disallow: /" in robots.text

    for path in (
        "/llms.txt",
        "/api/v1/public/openapi.json",
        "/",
        "/civicelections",
    ):
        response = public_client.get(path)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "public_agents_disabled"

    for path, payload in PUBLIC_POST_ROUTES.items():
        response = public_client.post(path, json=payload)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "public_agents_disabled"

    assert public_client.get("/health").status_code == 200
    assert public_client.get("/robots.txt").status_code == 200

    # Persisted workpaper routes remain reachable when public agents are off.
    filing = public_client.post(
        "/api/v1/civicelections/candidate-filing", json=CANDIDATE_FILING_PAYLOAD
    )
    assert filing.status_code == 200, filing.text
    assert filing.json()["filing_id"] is None
    canvass = public_client.post(
        "/api/v1/civicelections/canvass-checklist", json=CANVASS_PAYLOAD
    )
    assert canvass.status_code == 200, canvass.text
    assert canvass.json()["canvass_id"] is None
    retrieval = public_client.get("/api/v1/civicelections/candidate-filing/example")
    assert retrieval.status_code == 503


def test_public_rate_limit_and_health_exemption() -> None:
    operator_client = _operator_client()
    policy = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"rate_limit_per_minute": 1},
    )
    assert policy.status_code == 200

    client = _client("198.51.100.23")
    first = client.get("/civicelections")
    assert first.status_code == 200
    second = client.get("/civicelections")
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1
    assert second.json()["error"]["code"] == "public_rate_limited"
    assert client.get("/health").status_code == 200
    assert client.get("/robots.txt").status_code == 200

    # Discovery and public routes (including public compute POST routes) share one bucket.
    for path in (
        "/llms.txt",
        "/api/v1/public/openapi.json",
        "/",
    ):
        limited = client.get(path)
        assert limited.status_code == 429, path
        assert int(limited.headers["retry-after"]) >= 1
        assert limited.json()["error"]["code"] == "public_rate_limited"
    for path, payload in PUBLIC_POST_ROUTES.items():
        limited_post = client.post(path, json=payload)
        assert limited_post.status_code == 429, path
        assert int(limited_post.headers["retry-after"]) >= 1
        assert limited_post.json()["error"]["code"] == "public_rate_limited"

    # Persisted workpaper routes are not subject to the public bucket.
    filing = client.post(
        "/api/v1/civicelections/candidate-filing", json=CANDIDATE_FILING_PAYLOAD
    )
    assert filing.status_code == 200

    # A different client address gets its own bucket.
    other = _client("198.51.100.29")
    assert other.get("/").status_code == 200
    other_limited = other.get("/")
    assert other_limited.status_code == 429
    assert other_limited.json()["error"]["code"] == "public_rate_limited"


def test_delegated_mcp_lifecycle_audit_and_revocation() -> None:
    operator_client = _operator_client()
    minted = operator_client.post(
        "/api/v1/agent/tokens",
        headers=STAFF_HEADERS,
        json={"name": "elections-test-agent", "scopes": ["read"]},
    )
    assert minted.status_code == 201, minted.text
    token = minted.json()["bearer_token"]
    token_id = minted.json()["token"]["id"]
    agent_headers = {"Authorization": f"Bearer {token}"}
    agent_client = _client("198.51.100.24")

    disabled = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert disabled.status_code == 403
    assert disabled.json()["error"]["code"] == "delegated_agents_disabled"

    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"delegated_agents_enabled": True},
    )
    assert enabled.status_code == 200

    init = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "Townlight Elections"

    notified = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert notified.status_code == 202

    tools = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    )
    tool_names = {tool["name"] for tool in tools.json()["result"]["tools"]}
    assert tool_names == {"elections_health"}

    call_health = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "elections_health", "arguments": {}},
        },
    )
    assert call_health.status_code == 200
    health_payload = json.loads(call_health.json()["result"]["content"][0]["text"])
    assert health_payload["status"] == "ok"
    assert health_payload["service"] == "civicelections"
    assert health_payload["version"] == __version__
    assert health_payload["civiccore_version"] == CORE_VERSION

    for _ in range(5):
        ping = agent_client.post(
            "/api/v1/agent/mcp",
            headers=agent_headers,
            json={"jsonrpc": "2.0", "id": 5, "method": "ping"},
        )
        assert ping.status_code == 200

    audit = operator_client.get("/api/v1/agent/audit", headers=STAFF_HEADERS)
    assert audit.status_code == 200
    audit_payload = audit.json()
    assert audit_payload["ping_count"] >= 5
    entries = audit_payload["entries"]
    assert any(entry["path_or_tool"] == "mcp:tool:elections_health" for entry in entries)
    for entry in entries:
        assert {"token_id", "token_name", "method", "path_or_tool", "outcome", "status_code"} <= set(
            entry
        )

    tokens = operator_client.get("/api/v1/agent/tokens", headers=STAFF_HEADERS)
    assert tokens.status_code == 200
    assert token not in tokens.text

    revoked = operator_client.delete(
        f"/api/v1/agent/tokens/{token_id}",
        headers=STAFF_HEADERS,
    )
    assert revoked.status_code == 200
    after_revoke = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "id": 6, "method": "tools/list"},
    )
    assert after_revoke.status_code == 401
    assert after_revoke.json()["error"]["code"] == "agent_token_revoked"


def test_human_only_gate_blocks_agent_tokens_on_workpaper_and_control_routes() -> None:
    operator_client = _operator_client()
    minted = operator_client.post(
        "/api/v1/agent/tokens",
        headers=STAFF_HEADERS,
        json={"name": "human-gate-agent", "scopes": ["read"]},
    )
    assert minted.status_code == 201
    agent_headers = {"Authorization": f"Bearer {minted.json()['bearer_token']}"}
    agent_client = _client("198.51.100.25")

    for method, path, payload in (
        ("POST", "/api/v1/civicelections/candidate-filing", CANDIDATE_FILING_PAYLOAD),
        ("GET", "/api/v1/civicelections/candidate-filing/f-001", None),
        ("POST", "/api/v1/civicelections/canvass-checklist", CANVASS_PAYLOAD),
        ("GET", "/api/v1/civicelections/canvass-checklist/c-001", None),
        ("GET", "/api/v1/agent/policy", None),
        ("PUT", "/api/v1/agent/policy", {}),
        ("GET", "/api/v1/agent/tokens", None),
        ("POST", "/api/v1/agent/tokens", {"name": "x", "scopes": ["read"]}),
        ("DELETE", "/api/v1/agent/tokens/tok-001", None),
        ("GET", "/api/v1/agent/audit", None),
        ("GET", "/openapi.json", None),
        ("GET", "/docs", None),
        ("GET", "/redoc", None),
        ("GET", "/favicon.ico", None),
        ("GET", "/docs/oauth2-redirect", None),
    ):
        response = agent_client.request(method, path, headers=agent_headers, json=payload)
        assert response.status_code == 403, f"{method} {path} returned {response.status_code}"
        assert response.json()["detail"] == "This operation requires a human operator session."

    # Discovery and public routes remain reachable with an agent Bearer token.
    for path in (
        "/health",
        "/robots.txt",
        "/llms.txt",
        "/api/v1/public/openapi.json",
        "/",
        "/civicelections",
    ):
        assert agent_client.get(path, headers=agent_headers).status_code == 200, path
    guidance = agent_client.post(
        "/api/v1/civicelections/voter-guidance",
        headers=agent_headers,
        json=PUBLIC_POST_ROUTES["/api/v1/civicelections/voter-guidance"],
    )
    assert guidance.status_code == 200


def test_workpaper_persistence_is_human_only_with_database_configured(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_path = tmp_path / "civicelections-agent-ready.db"
    db_url = f"sqlite+pysqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("CIVICELECTIONS_WORKPAPER_DB_URL", db_url)
    _dispose_workpaper_repository()
    try:
        operator_client = _operator_client()
        minted = operator_client.post(
            "/api/v1/agent/tokens",
            headers=STAFF_HEADERS,
            json={"name": "persistence-gate-agent", "scopes": ["read"]},
        )
        assert minted.status_code == 201, minted.text
        agent_headers = {"Authorization": f"Bearer {minted.json()['bearer_token']}"}
        agent_client = _client("198.51.100.27")

        blocked_filing = agent_client.post(
            "/api/v1/civicelections/candidate-filing",
            headers=agent_headers,
            json=CANDIDATE_FILING_PAYLOAD,
        )
        assert blocked_filing.status_code == 403
        assert blocked_filing.json()["detail"] == (
            "This operation requires a human operator session."
        )
        blocked_canvass = agent_client.post(
            "/api/v1/civicelections/canvass-checklist",
            headers=agent_headers,
            json=CANVASS_PAYLOAD,
        )
        assert blocked_canvass.status_code == 403

        repository = ElectionWorkpaperRepository(db_url=db_url)
        try:
            with repository.engine.begin() as connection:
                count = connection.execute(
                    sa.select(sa.func.count()).select_from(candidate_filing_records)
                ).scalar_one()
            assert count == 0
        finally:
            repository.engine.dispose()

        # Without the staff key, the workpaper routes return 403 and write no rows.
        unauthenticated_client = _client("198.51.100.28")
        no_key_filing = unauthenticated_client.post(
            "/api/v1/civicelections/candidate-filing",
            json=CANDIDATE_FILING_PAYLOAD,
        )
        assert no_key_filing.status_code == 403, no_key_filing.text
        no_key_canvass = unauthenticated_client.post(
            "/api/v1/civicelections/canvass-checklist",
            json=CANVASS_PAYLOAD,
        )
        assert no_key_canvass.status_code == 403, no_key_canvass.text
        no_key_get = unauthenticated_client.get(
            "/api/v1/civicelections/candidate-filing/f-001"
        )
        assert no_key_get.status_code == 403, no_key_get.text
        repository = ElectionWorkpaperRepository(db_url=db_url)
        try:
            with repository.engine.begin() as connection:
                assert connection.execute(
                    sa.select(sa.func.count()).select_from(candidate_filing_records)
                ).scalar_one() == 0
        finally:
            repository.engine.dispose()

        # A human POST writes a row and the filing can be retrieved.
        saved = operator_client.post(
            "/api/v1/civicelections/candidate-filing",
            headers=STAFF_HEADERS,
            json=CANDIDATE_FILING_PAYLOAD,
        )
        assert saved.status_code == 200, saved.text
        filing_id = saved.json()["filing_id"]
        assert filing_id
        fetched = operator_client.get(
            f"/api/v1/civicelections/candidate-filing/{filing_id}",
            headers=STAFF_HEADERS,
        )
        assert fetched.status_code == 200
        assert fetched.json()["office"] == "Mayor"

        # With public agents OFF, a human POST to the workpaper route still succeeds.
        off = operator_client.put(
            "/api/v1/agent/policy",
            headers=STAFF_HEADERS,
            json={"public_agents_enabled": False},
        )
        assert off.status_code == 200
        still_saved = operator_client.post(
            "/api/v1/civicelections/canvass-checklist",
            headers=STAFF_HEADERS,
            json=CANVASS_PAYLOAD,
        )
        assert still_saved.status_code == 200, still_saved.text
        assert still_saved.json()["canvass_id"]
    finally:
        _dispose_workpaper_repository()


def test_operator_requires_human_staff_session_in_default_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client("198.51.100.26")
    monkeypatch.delenv("CIVICELECTIONS_STAFF_API_KEY", raising=False)
    unconfigured = client.get("/api/v1/agent/policy")
    assert unconfigured.status_code == 503
    assert "Staff API key auth is not configured." in unconfigured.text
    assert "CIVICELECTIONS_STAFF_API_KEY" in unconfigured.text

    monkeypatch.setenv("CIVICELECTIONS_STAFF_API_KEY", "test-only-key")
    missing = client.get("/api/v1/agent/policy")
    assert missing.status_code == 403
    assert missing.json()["detail"]["message"] == "Staff role required."

    wrong_role = client.get(
        "/api/v1/agent/policy",
        headers={
            "X-CivicElections-Staff-Key": "test-only-key",
            "X-CivicElections-Role": "viewer",
        },
    )
    assert wrong_role.status_code == 403
    assert wrong_role.json()["detail"]["message"] == "Staff role required."

    wrong_key = client.get(
        "/api/v1/agent/policy",
        headers={
            "X-CivicElections-Staff-Key": "not-the-key",
            "X-CivicElections-Role": "staff",
        },
    )
    assert wrong_key.status_code == 403
    assert wrong_key.json()["detail"]["message"] == "Staff API key is missing or invalid."

    # An agent Bearer token cannot administer Agent Access.
    agent_token_headers = {"Authorization": "Bearer tl_agent_not-a-real-token"}
    agent_policy = client.get("/api/v1/agent/policy", headers=agent_token_headers)
    assert agent_policy.status_code == 403
    assert agent_policy.json()["detail"] == "This operation requires a human operator session."

    allowed = client.get("/api/v1/agent/policy", headers=STAFF_HEADERS)
    assert allowed.status_code == 200
    assert allowed.json()["public_agents_enabled"] is True

    app.dependency_overrides[require_agent_operator] = lambda: "override-operator"
    try:
        overridden = client.get("/api/v1/agent/policy")
        assert overridden.status_code == 200
    finally:
        app.dependency_overrides.pop(require_agent_operator, None)


def test_env_policy_typo_fails_closed_and_sidecar_precedence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    policy = load_policy_from_env("CIVICELECTIONS")
    assert policy.public_agents_enabled is True
    assert policy.ai_training_allowed is False
    assert policy.delegated_agents_enabled is False
    assert policy.rate_limit_per_minute == 60

    monkeypatch.setenv("CIVICELECTIONS_PUBLIC_AGENTS_ENABLED", "tru")
    typo_policy = load_policy_from_env("CIVICELECTIONS")
    assert typo_policy.public_agents_enabled is False

    override = tmp_path / "override.json"
    profile_root = tmp_path / "profile"
    monkeypatch.setenv("CIVICELECTIONS_AGENT_ACCESS_PATH", str(override))
    monkeypatch.setenv("TOWNLIGHT_PROFILE_ROOT", str(profile_root))
    # When both are set, the explicit agent-access override wins.
    assert resolve_agent_access_path() == override

    monkeypatch.delenv("CIVICELECTIONS_AGENT_ACCESS_PATH")
    assert resolve_agent_access_path() == profile_root / "agent-access" / "civicelections.json"

    monkeypatch.delenv("TOWNLIGHT_PROFILE_ROOT")
    monkeypatch.setenv("CIVICELECTIONS_TESTING", "1")
    testing_path = resolve_agent_access_path()
    assert testing_path.parent.name == "townlight-agent-access"
    assert testing_path.name.startswith("civicelections-")

    monkeypatch.delenv("CIVICELECTIONS_TESTING")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    if os.name == "nt":
        assert resolve_agent_access_path().name == "civicelections.json"


def test_mount_uses_civicelections_env_prefix_for_default_policy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert ENV_PREFIX == "CIVICELECTIONS"
    monkeypatch.setenv("CIVICELECTIONS_AGENT_ACCESS_PATH", str(tmp_path / "agent-access.json"))
    monkeypatch.setenv("CIVICELECTIONS_PUBLIC_AGENTS_ENABLED", "false")
    monkeypatch.setenv("CIVICELECTIONS_AI_TRAINING_ALLOWED", "true")
    monkeypatch.setenv("CIVICELECTIONS_DELEGATED_AGENTS_ENABLED", "true")
    monkeypatch.setenv("CIVICELECTIONS_AGENT_RATE_LIMIT_PER_MINUTE", "17")

    fresh_app = FastAPI()
    store = mount_elections_agent_ready(fresh_app)
    policy = store.policy()
    assert policy.public_agents_enabled is False
    assert policy.ai_training_allowed is True
    assert policy.delegated_agents_enabled is True
    assert policy.rate_limit_per_minute == 17

    # A different prefix must not pick up CIVICELECTIONS_* values.
    other = load_policy_from_env("OTHER_MODULE")
    assert other.public_agents_enabled is True
    assert other.ai_training_allowed is False
    assert other.delegated_agents_enabled is False
    assert other.rate_limit_per_minute == 60


def test_root_path_prefix_enforces_public_policy_and_mcp() -> None:
    operator_client = _operator_client()
    minted = operator_client.post(
        "/api/v1/agent/tokens",
        headers=STAFF_HEADERS,
        json={"name": "root-path-agent", "scopes": ["read"]},
    )
    assert minted.status_code == 201, minted.text
    token = minted.json()["bearer_token"]
    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"delegated_agents_enabled": True, "public_agents_enabled": False},
    )
    assert enabled.status_code == 200

    prefixed = TestClient(app, client=("198.51.100.30", 50000), root_path="/elections")
    off_page = prefixed.get("/elections/civicelections")
    assert off_page.status_code == 403
    assert off_page.json()["error"]["code"] == "public_agents_disabled"

    mcp = prefixed.post(
        "/elections/api/v1/agent/mcp",
        headers={"Authorization": f"Bearer {token}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp.status_code == 200, mcp.text
    assert {tool["name"] for tool in mcp.json()["result"]["tools"]} == {"elections_health"}


def test_trusted_proxy_isolates_resident_public_rate_limit_buckets() -> None:
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    operator_client = _operator_client()
    policy = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"rate_limit_per_minute": 1},
    )
    assert policy.status_code == 200

    proxied = ProxyHeadersMiddleware(app, trusted_hosts=["172.30.0.1"])
    gateway_client = TestClient(proxied, client=("172.30.0.1", 50000))
    resident_a = gateway_client.get(
        "/civicelections",
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert resident_a.status_code == 200
    resident_b = gateway_client.get(
        "/civicelections",
        headers={"X-Forwarded-For": "203.0.113.11"},
    )
    assert resident_b.status_code == 200
    resident_a_again = gateway_client.get(
        "/civicelections",
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert resident_a_again.status_code == 429
    assert resident_a_again.json()["error"]["code"] == "public_rate_limited"

    # An untrusted peer cannot rotate X-Forwarded-For to get fresh buckets.
    untrusted = TestClient(proxied, client=("198.51.100.40", 50000))
    first = untrusted.get(
        "/civicelections",
        headers={"X-Forwarded-For": "203.0.113.20"},
    )
    assert first.status_code == 200
    second = untrusted.get(
        "/civicelections",
        headers={"X-Forwarded-For": "203.0.113.21"},
    )
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "public_rate_limited"


class _UvicornRootPath:
    """Simulate uvicorn setting scope['path'] = root_path + request path."""

    def __init__(self, target_app: Any, root_path: str) -> None:
        self.app = target_app
        self.root_path = root_path

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            scope = dict(scope)
            scope["root_path"] = self.root_path
            scope["path"] = self.root_path + scope["path"]
        await self.app(scope, receive, send)


def test_trailing_newline_path_cannot_bypass_public_policy_or_rate_limit() -> None:
    operator_client = _operator_client()
    off = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": False},
    )
    assert off.status_code == 200

    client = _client("198.51.100.41")
    for path in (
        "/civicelections%0A",
        "/llms.txt%0A",
        "/api/v1/public/openapi.json%0A",
    ):
        response = client.get(path)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "public_agents_disabled"
    for path, payload in PUBLIC_POST_ROUTES.items():
        response = client.post(path + "%0A", json=payload)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "public_agents_disabled"

    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": True, "rate_limit_per_minute": 1},
    )
    assert enabled.status_code == 200
    app.state.public_rate_limiter.reset()

    limited_client = _client("198.51.100.42")
    first = limited_client.post(
        "/api/v1/civicelections/voter-guidance%0A",
        json=PUBLIC_POST_ROUTES["/api/v1/civicelections/voter-guidance"],
    )
    assert first.status_code != 429, first.text
    for _ in range(2):
        limited = limited_client.post(
            "/api/v1/civicelections/voter-guidance%0A",
            json=PUBLIC_POST_ROUTES["/api/v1/civicelections/voter-guidance"],
        )
        assert limited.status_code == 429, limited.text
        assert limited.json()["error"]["code"] == "public_rate_limited"

    other = _client("198.51.100.43")
    first_page = other.get("/civicelections%0A")
    assert first_page.status_code in {200, 404}, first_page.text
    second_page = other.get("/civicelections%0A")
    assert second_page.status_code == 429
    assert second_page.json()["error"]["code"] == "public_rate_limited"


def test_trailing_slash_root_path_enforces_public_policy_rate_limit_and_mcp() -> None:
    operator_client = _operator_client()
    minted = operator_client.post(
        "/api/v1/agent/tokens",
        headers=STAFF_HEADERS,
        json={"name": "trailing-slash-root-agent", "scopes": ["read"]},
    )
    assert minted.status_code == 201, minted.text
    token = minted.json()["bearer_token"]
    off = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"delegated_agents_enabled": True, "public_agents_enabled": False},
    )
    assert off.status_code == 200

    prefixed = TestClient(app, client=("198.51.100.31", 50000), root_path="/elections/")
    for path in (
        "/elections//civicelections",
        "/elections//llms.txt",
        "/elections//api/v1/public/openapi.json",
    ):
        response = prefixed.get(path)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "public_agents_disabled"
    for path, payload in PUBLIC_POST_ROUTES.items():
        response = prefixed.post("/elections/" + path, json=payload)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "public_agents_disabled"

    mcp = prefixed.post(
        "/elections//api/v1/agent/mcp",
        headers={"Authorization": f"Bearer {token}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp.status_code == 200, mcp.text
    assert {tool["name"] for tool in mcp.json()["result"]["tools"]} == {"elections_health"}

    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": True, "rate_limit_per_minute": 1},
    )
    assert enabled.status_code == 200
    app.state.public_rate_limiter.reset()
    limited = TestClient(app, client=("198.51.100.32", 50000), root_path="/elections/")
    first = limited.post(
        "/elections//api/v1/civicelections/voter-guidance",
        json=PUBLIC_POST_ROUTES["/api/v1/civicelections/voter-guidance"],
    )
    assert first.status_code != 429, first.text
    for _ in range(2):
        blocked = limited.post(
            "/elections//api/v1/civicelections/voter-guidance",
            json=PUBLIC_POST_ROUTES["/api/v1/civicelections/voter-guidance"],
        )
        assert blocked.status_code == 429, blocked.text
        assert blocked.json()["error"]["code"] == "public_rate_limited"


def test_odd_root_path_values_enforce_public_policy_and_rate_limit() -> None:
    operator_client = _operator_client()
    off = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": False},
    )
    assert off.status_code == 200

    for index, root_path in enumerate(("elections", "elections/", "//elections")):
        wrapped = _UvicornRootPath(app, root_path)
        client = TestClient(wrapped, client=(f"198.51.100.{60 + index}", 50000))
        for path in ("/", "/civicelections", "/llms.txt", "/api/v1/public/openapi.json"):
            response = client.get(path)
            assert response.status_code == 403, (root_path, path, response.text)
            assert response.json()["error"]["code"] == "public_agents_disabled"
        post_response = client.post(
            "/api/v1/civicelections/voter-guidance",
            json=PUBLIC_POST_ROUTES["/api/v1/civicelections/voter-guidance"],
        )
        assert post_response.status_code == 403, (root_path, post_response.text)
        assert post_response.json()["error"]["code"] == "public_agents_disabled"

    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": True, "rate_limit_per_minute": 1},
    )
    assert enabled.status_code == 200
    for index, root_path in enumerate(("elections", "elections/", "//elections")):
        app.state.public_rate_limiter.reset()
        wrapped = _UvicornRootPath(app, root_path)
        client = TestClient(wrapped, client=(f"198.51.100.{70 + index}", 50000))
        first = client.get("/civicelections")
        assert first.status_code == 200, (root_path, first.text)
        second = client.get("/civicelections")
        assert second.status_code == 429, (root_path, second.text)
        assert second.json()["error"]["code"] == "public_rate_limited"
