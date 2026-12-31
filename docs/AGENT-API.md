# Townlight Elections Agent API & Discovery Guide

Townlight Elections implements the [ForkCommons Agent-Ready Standard v1.0](https://github.com/forkcommons/.github/blob/main/docs/AGENT-READY-STANDARD.md).

- **Tagged Windows release `townlight-windows-v1.13.0.3` (`1.13.0.3`):** Level 1. `install-manifest.json` describes the signed `Townlight-Windows-x64-1.13.0.3.msi`, its `SHA256SUMS-Windows-1.13.0.3.txt`, silent installation, headless bootstrap, and the `/health` probe. The Windows 1.13.0.3 MSI ships Townlight Elections 0.2.0 with Townlight Core 1.3.0.dev4.
- **Unreleased `main` (Townlight Elections 0.2.0 + Townlight Core 1.3.0.dev6):** Level 3. Adds runtime discovery endpoints (`/robots.txt`, `/llms.txt`, `/api/v1/public/openapi.json`), operator-managed public-agent policy and rate limits, scoped delegated Bearer tokens, the `POST /api/v1/agent/mcp` JSON-RPC endpoint, and the persisted agent audit log.

> **Operator control surface status on unreleased `main`:** The Level 3 operator controls are exposed as authenticated operator API routes (`/api/v1/agent/policy`, `/api/v1/agent/tokens`, `DELETE /api/v1/agent/tokens/{id}`, `/api/v1/agent/audit`) secured by the staff-key contract (`X-CivicElections-Staff-Key` matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`; unconfigured staff key returns `503`, wrong role or missing/invalid staff key returns `403`). A dedicated Agent Access UI panel or CLI command is pending; the API routes are the complete control surface today.

## Default Operator Policy

| Control | Default | Environment Variable | Invalid/Typo Behavior |
| :--- | :--- | :--- | :--- |
| Public live-agent read access (`ai-input`) | **ON** (`true`) | `CIVICELECTIONS_PUBLIC_AGENTS_ENABLED` | Fails closed to `false` (warning logged) |
| AI model training crawlers (`ai-train`) | **OFF** (`false`) | `CIVICELECTIONS_AI_TRAINING_ALLOWED` | Fails closed to `false` (warning logged) |
| Delegated operator agents (Bearer + MCP) | **OFF** (`false`) | `CIVICELECTIONS_DELEGATED_AGENTS_ENABLED` | Fails closed to `false` (warning logged) |
| Public/MCP rate limit (per client IP or token/min) | `60` (`1..=600`) | `CIVICELECTIONS_AGENT_RATE_LIMIT_PER_MINUTE` | Falls back to `60` (warning logged) |
| Agent Access sidecar path | Platform default (see below) | `CIVICELECTIONS_AGENT_ACCESS_PATH` | Overrides profile/testing defaults |

The sidecar path resolves in this order: `CIVICELECTIONS_AGENT_ACCESS_PATH`, `TOWNLIGHT_PROFILE_ROOT/agent-access/civicelections.json`, a per-process temporary file when `CIVICELECTIONS_TESTING=1`, `%LOCALAPPDATA%\CivicSuite\agent-access\civicelections.json` on Windows, and `~/.local/state/townlight/agent-access/civicelections.json` on Linux/macOS. Once the sidecar exists, it wins over environment defaults; change policy through `PUT /api/v1/agent/policy`. The directory that holds the sidecar must be writable by the service account; if the sidecar file cannot be created, the application fails to start. A corrupt sidecar is quarantined (`*.corrupt.<timestamp>`) and fails closed (`public_agents_enabled=false`, `delegated_agents_enabled=false`, `ai_training_allowed=false`).

Behind a reverse proxy, start the app with uvicorn `--proxy-headers --forwarded-allow-ips=<gateway IP>` (never `*`) so per-client rate limits use the real client address; an untrusted proxy header is ignored and all visitors share one bucket.

## Runtime Discovery Endpoints (unreleased `main`)

| Method & Path | Purpose |
| :--- | :--- |
| `GET /health` | JSON liveness probe (`{"status":"ok","service":"civicelections","version":"0.2.0","civiccore_version":"1.3.0.dev6"}`); always available |
| `GET /robots.txt` | Crawler rules with `Content-Signal` matching active policy and `Allow` before `Disallow`; always available |
| `GET /llms.txt` | Plain-Markdown overview, public routes, operator controls, and human-only gates (`403 public_agents_disabled` when off) |
| `GET /api/v1/public/openapi.json` | Filtered OpenAPI 3.1 schema containing only public GET routes, with security schemes and requirements stripped (`403` when off) |

## Public Routes (enforced by public-agent policy and rate limit)

| Method & Path | Purpose |
| :--- | :--- |
| `GET /health` | Dependency/version health JSON (exempt from the public rate limit and OFF switch) |
| `GET /` | Module status and boundaries |
| `GET /civicelections` | Public election administration support page (UI) |
| `POST /api/v1/civicelections/voter-guidance` | Cited voter guidance outline (public compute route; excluded from the public OpenAPI schema because it is POST-only) |
| `POST /api/v1/civicelections/ballot-summary` | Ballot-summary draft (public compute route; excluded from the public OpenAPI schema because it is POST-only) |
| `POST /api/v1/civicelections/worker-training` | Worker training Q&A (public compute route; excluded from the public OpenAPI schema because it is POST-only) |
| `POST /api/v1/civicelections/campaign-finance-summary` | Campaign-finance summary (public compute route; excluded from the public OpenAPI schema because it is POST-only) |
| `POST /api/v1/civicelections/accessibility-review` | Accessibility review (public compute route; excluded from the public OpenAPI schema because it is POST-only) |

The public OpenAPI schema at `/api/v1/public/openapi.json` contains only the GET public routes (`/health`, `/`, `/civicelections`); the POST-only public helper routes are documented here and in `/llms.txt` instead.

The persisted workpaper routes (`POST /api/v1/civicelections/candidate-filing`, `GET /api/v1/civicelections/candidate-filing/{filing_id}`, `POST /api/v1/civicelections/canvass-checklist`, `GET /api/v1/civicelections/canvass-checklist/{canvass_id}`) are excluded from the public OpenAPI schema, the public routes list in `/llms.txt`, `/robots.txt` allow rules, the public-agent OFF switch, and the public rate limit. `POST /api/v1/civicelections/candidate-filing` and `POST /api/v1/civicelections/canvass-checklist` persist a workpaper when `CIVICELECTIONS_WORKPAPER_DB_URL` is configured (stateless otherwise). Agent tokens are blocked on all four. When `CIVICELECTIONS_WORKPAPER_DB_URL` is configured, all four workpaper routes require the operator staff key (`X-CivicElections-Staff-Key` matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`).

All public routes and discovery share one per-client sliding-window rate limit (`CIVICELECTIONS_AGENT_RATE_LIMIT_PER_MINUTE`, default `60` per minute) across `/llms.txt`, `/api/v1/public/openapi.json`, `/`, `/civicelections`, and the public elections helper POST routes. Exceeding it returns HTTP `429 Too Many Requests` with a `Retry-After` header and `{"error":{"code":"public_rate_limited",...}}`. `/health` and `/robots.txt` are exempt from the public rate limit.

Turning public agent access off (`public_agents_enabled=false`) returns HTTP `403` with `{"error":{"code":"public_agents_disabled",...}}` on `/`, `/civicelections`, the public elections helper POST routes, `/llms.txt`, and `/api/v1/public/openapi.json`. Because those are shared public routes, this also blocks human visitors on them until public access is turned back on; `/health`, `/robots.txt`, and the persisted workpaper routes remain available.

## Level 3 Delegated Agent Access (Operator-Controlled, Default Off)

1. An authenticated human operator enables delegated access with `PUT /api/v1/agent/policy` (`{"delegated_agents_enabled": true}`).
2. The operator mints a scoped token with `POST /api/v1/agent/tokens` (`{"name": "...", "scopes": ["read"]}`, optional `ttl_seconds`). The plaintext `tl_agent_<id>.<secret>` token is returned once; only its SHA-256 hash is persisted.
3. The agent calls `POST /api/v1/agent/mcp` with `Authorization: Bearer tl_agent_...` using JSON-RPC 2.0 (`initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`).

Available MCP tools (all require the `read` scope):

| Tool | Description |
| :--- | :--- |
| `elections_health` | Return Townlight Elections health status and version. |

Every authenticated MCP call is recorded in the bounded persisted audit log (`GET /api/v1/agent/audit`) with `token_id`, `token_name`, `method`, `path_or_tool`, `outcome`, and `status_code`. `ping` calls update in-memory counters only and never evict tool-read audit entries. Revoking a token with `DELETE /api/v1/agent/tokens/{id}` immediately rejects further calls with `401 agent_token_revoked`.

## Human-Only Gates

The following routes are blocked for delegated `tl_agent_...` Bearer tokens with `403` (`This operation requires a human operator session.`), even when delegated access is enabled:

- Persisted candidate filing and canvass checklist workpaper routes (`POST /api/v1/civicelections/candidate-filing`, `GET /api/v1/civicelections/candidate-filing/{filing_id}`, `POST /api/v1/civicelections/canvass-checklist`, `GET /api/v1/civicelections/canvass-checklist/{canvass_id}`): agent tokens are blocked on all four. When `CIVICELECTIONS_WORKPAPER_DB_URL` is configured, all four workpaper routes require the operator staff key (`X-CivicElections-Staff-Key` matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`).
- Agent Access policy, token, and audit administration (`/api/v1/agent/policy`, `/api/v1/agent/tokens`, `/api/v1/agent/audit`); requires the `X-CivicElections-Staff-Key` staff key (`CIVICELECTIONS_STAFF_API_KEY`) with `X-CivicElections-Role: staff`
- API docs (`/openapi.json`, `/docs`, `/redoc`, `/favicon.ico`, `/docs/oauth2-redirect`); agent tokens blocked

Discovery/health paths (`/health`, `/robots.txt`, `/llms.txt`, `/api/v1/public/openapi.json`), public routes (`/`, `/civicelections`, and the public elections helper POST routes), and the MCP endpoint `/api/v1/agent/mcp` remain reachable with an agent Bearer token.

## Verifying Locally

```bash
python <forkcommons-.github>/tools/forkcommons-agent-check/agent_check.py verify-manifest install-manifest.json
python <forkcommons-.github>/tools/forkcommons-agent-check/agent_check.py verify-live http://127.0.0.1:8141 --require-level 2 --public-openapi-path /api/v1/public/openapi.json
```
