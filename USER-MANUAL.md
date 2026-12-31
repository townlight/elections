<a id="civicelections-user-manual"></a>

# Townlight Elections User Manual

Townlight Elections 0.2.0 is included in Townlight for Windows 1.13.0.3. Separate official approval, an official citation, and an archive for each published revision provide a trace from draft to correction.

[Signed Windows beta 1.13.0.3](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.3) · [Download signed MSI](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.3/Townlight-Windows-x64-1.13.0.3.msi) · [Checksums](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.3/SHA256SUMS-Windows-1.13.0.3.txt) · [Acceptance](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.3/ACCEPTANCE-Windows-1.13.0.3.md) · [Townlight staff integration guide](https://github.com/townlight/townlight/blob/main/docs/windows-utilities-library-elections.md) · [Versions and modules](https://townlight.github.io/versions.html)

This module is released as part of the Townlight Windows suite. For the current release, see [Townlight for Windows 1.13.0.3](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.3).

## Before you begin

Use an authorized staff account in Townlight Windows. A shared installation uses the Townlight staff host. Check configured module access and the resident portal before a publication or resident delivery.

## Publish and correct approved election guidance

1. An administrator designates another eligible active clerk or city-staff user as the election official.
2. A clerk drafts the public checklist with jurisdiction, election, title, text, official HTTPS source, and source version. Save private notes separately.
3. A designated official other than the author confirms and approves the exact saved revision. Missing citations or versions block approval. Editing resets source approval.
4. Send the approved revision to Communications and complete its review, approval, and schedule. Archive the exact published version in Records and verify its link.
5. For a correction, keep the public v1 article at its existing URL until v2 receives separate official and Communications approvals. Publish the correction to that same URL, then verify both immutable Records versions.

Keep official election decisions and voting operations with the responsible election authority. Registration, ballot marking, tabulation, and certification remain outside this workflow.

## Data and recovery

The shared Windows host keeps Elections workpapers in the shared PostgreSQL database when it is available; it is available in the Townlight for Windows 1.13.0.3 installation. On first start, existing data in `elections.sqlite3` is copied once into PostgreSQL; the SQLite file stays unchanged. Follow the Suite backup instructions to preserve the full Data and configuration with writers stopped. After recovery, reopen the original IDs and compare the saved revisions and receipts.

## Windows 1.13.0.3 current release

Townlight for Windows 1.13.0.3 is the current signed public beta. See the [release notes](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.3) and [acceptance record](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.3/ACCEPTANCE-Windows-1.13.0.3.md).

Townlight for Windows 1.13.0.3 was tested on the exact signed installer: a fresh installation and an upgrade from 1.13.0.2 passed in strict mode, and uninstall kept every city data file unchanged. These tests use synthetic data and a test portal, not real city data.

## Historical standalone helper setup

The Windows 1.13.0.3 installation is the path for city staff. The historical standalone prototype notes are kept in the repository for maintainers. On unreleased `main`, Townlight Elections 0.2.0 depends on Townlight Core 1.3.0.dev6. Windows 1.13.0.3 ships Townlight Core 1.3.0.dev4. New host data is stored in the shared PostgreSQL database when it is available; it is available in the Townlight for Windows 1.13.0.3 installation. On first start, existing data in `data/elections.sqlite3` is copied once into PostgreSQL; the SQLite file stays unchanged. The store holds versioned checklist/publication drafts, approvals, and verified article/archive links; it does not store old candidate filing or canvass prototype workpaper (a staff working document that is never published) records. Those historical standalone helpers still use the optional workpaper database setting; leaving it unset makes only those old helpers stateless and never affects new Windows drafts. No voting, registration, ballot, certification, or other election-system connectors are included.

## Agent-Ready Standard v1.0

### For Non-Technical Users

Townlight Elections publishes a small public discovery surface for automated assistants: `/robots.txt`, `/llms.txt`, and a read-only OpenAPI description at `/api/v1/public/openapi.json`. Public agents can read the root status JSON and the public elections page at `/civicelections`, and use the public elections helper POST routes (`/api/v1/civicelections/voter-guidance`, `/ballot-summary`, `/worker-training`, `/campaign-finance-summary`, `/accessibility-review`). AI model training crawlers are off by default.

Staff can turn public-agent access on or off and set a per-minute rate limit through the authenticated Agent Access API (`/api/v1/agent/policy`). These Agent Access controls are part of the unreleased standalone service API on `main`, not the Windows app. Turning public-agent access off also pauses the shared public routes (`/`, `/civicelections`, and the public elections helper POST routes) for human visitors until it is turned back on; `/health` and `/robots.txt` stay available, and the persisted workpaper routes keep working. Delegated agent access is off until a staff operator mints a scoped token and enables it. The persisted candidate filing and canvass checklist workpaper routes (`POST /api/v1/civicelections/candidate-filing`, `GET /api/v1/civicelections/candidate-filing/{filing_id}`, `POST /api/v1/civicelections/canvass-checklist`, `GET /api/v1/civicelections/canvass-checklist/{canvass_id}`), Agent Access controls, and API documentation pages are blocked for delegated agent tokens. When `CIVICELECTIONS_WORKPAPER_DB_URL` is configured, all four workpaper routes and the Agent Access controls require the `X-CivicElections-Staff-Key` staff key matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`.

### For IT and Technical Staff

- Discovery endpoints: `GET /robots.txt`, `GET /llms.txt`, `GET /api/v1/public/openapi.json`.
- Public routes (policy and shared per-client rate limit): `GET /`, `GET /civicelections`, and `POST /api/v1/civicelections/voter-guidance`, `POST /api/v1/civicelections/ballot-summary`, `POST /api/v1/civicelections/worker-training`, `POST /api/v1/civicelections/campaign-finance-summary`, `POST /api/v1/civicelections/accessibility-review`; `GET /health` and `GET /robots.txt` are exempt.
- Persisted workpaper routes (agent tokens blocked; not public and not rate-limited): `POST /api/v1/civicelections/candidate-filing`, `GET /api/v1/civicelections/candidate-filing/{filing_id}`, `POST /api/v1/civicelections/canvass-checklist`, `GET /api/v1/civicelections/canvass-checklist/{canvass_id}`. Agent tokens are blocked on all four. The POST routes persist a workpaper when `CIVICELECTIONS_WORKPAPER_DB_URL` is configured (stateless otherwise); when it is configured, all four routes require the `X-CivicElections-Staff-Key` staff key matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`.
- Operator controls (human operator staff-key session: `X-CivicElections-Staff-Key` matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`; unconfigured key 503, wrong role or missing/invalid key 403; API-only on unreleased `main`, dedicated UI/CLI pending): `GET/PUT /api/v1/agent/policy`, `GET/POST /api/v1/agent/tokens`, `DELETE /api/v1/agent/tokens/{id}`, `GET /api/v1/agent/audit`.
- API docs and docs assets (`/openapi.json`, `/docs`, `/redoc`, `/favicon.ico`, `/docs/oauth2-redirect`): agent tokens blocked.
- Delegated MCP endpoint: `POST /api/v1/agent/mcp` (JSON-RPC 2.0; default off; scoped `Authorization: Bearer tl_agent_...` tokens; tool `elections_health`).
- Environment defaults: `CIVICELECTIONS_PUBLIC_AGENTS_ENABLED` (default true), `CIVICELECTIONS_AI_TRAINING_ALLOWED` (default false), `CIVICELECTIONS_DELEGATED_AGENTS_ENABLED` (default false), the rate-limit environment variable documented in `docs/AGENT-API.md` (default 60), `CIVICELECTIONS_AGENT_ACCESS_PATH` (sidecar path). Invalid boolean values fail closed; invalid rate-limit values fall back to 60; once the sidecar exists, it wins over environment defaults.
- Behind a reverse proxy, start the app with uvicorn `--proxy-headers --forwarded-allow-ips=<gateway IP>` (never `*`) so per-client rate limits see the real client address.
- See `docs/AGENT-API.md` for the full route and policy reference, and `install-manifest.json` for the Windows 1.13.0.3 Level 1 manifest.

### Architecture

```mermaid
flowchart LR
  Agent["Public agent or delegated MCP agent"] --> Disc["Discovery: /robots.txt, /llms.txt, /api/v1/public/openapi.json"]
  Disc --> Public["Public routes: /, /health, /civicelections, public helper POST routes"]
  Agent --> MCP["POST /api/v1/agent/mcp (scoped Bearer token, default off)"]
  Operator["Human operator (staff key)"] --> Controls["Agent Access API: policy, tokens, audit"]
  Controls --> Sidecar["Agent Access sidecar (policy, tokens, audit log)"]
  Sidecar --> Policy["Public-agent OFF switch and shared rate limit"]
  Policy --> Public
  Sidecar --> MCP
```

![Townlight Elections architecture](docs/architecture-civicelections.svg)
