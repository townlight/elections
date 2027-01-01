<a id="civicelections"></a>

# Townlight Elections

Townlight Elections, in the Townlight for Windows public beta, gives town staff election checklists and guidance with cited official sources and separate approval, and it is not a voting system. [A Fork Commons project](https://forkcommons.org/townlight.html#shipping-now).

Townlight Elections 0.2.0 is included in Townlight for Windows 1.13.0.3. Separate official approval, an official citation, and an archive for each published revision provide a trace from draft to correction.

[Signed Windows beta 1.13.0.3](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.3) · [Download signed MSI](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.3/Townlight-Windows-x64-1.13.0.3.msi) · [Checksums](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.3/SHA256SUMS-Windows-1.13.0.3.txt) · [Acceptance](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.3/ACCEPTANCE-Windows-1.13.0.3.md) · [Townlight staff integration guide](https://github.com/townlight/townlight/blob/main/docs/windows-utilities-library-elections.md) · [Versions and modules](https://townlight.github.io/versions.html)

This module is released as part of the Townlight Windows suite. For the current release, see [Townlight for Windows 1.13.0.3](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.3).

## Windows workflow

The administrator designates another eligible staff member. The clerk drafts the checklist and the official HTTPS source and version. A distinct official approves the exact revision. Communications publishes the exact approved text. Archive v1. Obtain fresh source and Communications approvals for the v2 correction at the same URL. Read both Records versions.

Keep official election decisions and voting operations with the responsible election authority. Townlight Elections is not a voter registration system. Registration, ballot marking, tabulation, and certification remain outside this workflow.

See the [user manual](USER-MANUAL.md) for the full procedure and recovery guidance.

## Windows 1.13.0.3 current release

Townlight for Windows 1.13.0.3 is the current signed public beta. See the [release notes](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.3) and [acceptance record](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.3/ACCEPTANCE-Windows-1.13.0.3.md).

Townlight for Windows 1.13.0.3 was tested on the exact signed installer: a fresh installation and an upgrade from 1.13.0.2 passed in strict mode, and uninstall kept every city data file unchanged. These tests use synthetic data and a test portal, not real city data.

## Historical standalone foundation

Historical standalone helper instructions are kept in the repository for maintainers and are not the current suite installation.

On unreleased `main`, Townlight Elections 0.2.0 depends on `townlight-core==1.3.0.dev7`. Windows 1.13.0.3 ships Townlight Core 1.3.0.dev4.

New host data is stored in the shared PostgreSQL database when it is available; it is available in the Townlight for Windows 1.13.0.3 installation. On first start, existing data in `data/elections.sqlite3` is copied once into PostgreSQL; the SQLite file stays unchanged. The store holds versioned checklist/publication drafts, approvals, and verified article/archive links; it does not store the old candidate filing or canvass prototype workpaper (a staff working document that is never published) records. Those historical standalone helpers still use the optional workpaper database setting; leaving it unset makes only those old helpers stateless and never affects new Windows drafts. No voting, registration, ballot, certification, or other election-system connectors are included.

## Agent-Ready Standard v1.0

Townlight Elections implements the [ForkCommons Agent-Ready Standard v1.0](https://github.com/forkcommons/.github/blob/main/docs/AGENT-READY-STANDARD.md).

- **Signed Windows release `townlight-windows-v1.13.0.3`:** Level 1. `install-manifest.json` describes the signed MSI, checksums, silent install, headless bootstrap, and `/health` probe; the MSI ships Townlight Elections 0.2.0 with Townlight Core 1.3.0.dev4.
- **Unreleased `main` (Townlight Core 1.3.0.dev7):** Level 3. Adds `/robots.txt`, `/llms.txt`, `/api/v1/public/openapi.json`, operator-managed public-agent policy and per-client rate limit, scoped delegated Bearer tokens, `POST /api/v1/agent/mcp` (tool `elections_health`), and a bounded persisted audit log.
- **Public routes:** `GET /health` (exempt), `GET /`, `GET /civicelections`, and public compute POST routes `POST /api/v1/civicelections/voter-guidance`, `/ballot-summary`, `/worker-training`, `/campaign-finance-summary`, `/accessibility-review`.
- **Operator controls (API-only on unreleased `main`; dedicated UI/CLI pending):** `/api/v1/agent/policy`, `/api/v1/agent/tokens`, `DELETE /api/v1/agent/tokens/{id}`, `/api/v1/agent/audit`, secured by the staff-key contract (`X-CivicElections-Staff-Key` matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`).
- **Human-only gates:** delegated agent Bearer tokens are blocked on the persisted candidate filing and canvass checklist workpaper routes (`POST /api/v1/civicelections/candidate-filing`, `GET /api/v1/civicelections/candidate-filing/{filing_id}`, `POST /api/v1/civicelections/canvass-checklist`, `GET /api/v1/civicelections/canvass-checklist/{canvass_id}`), Agent Access controls, and API docs (`/openapi.json`, `/docs`, `/redoc`, `/favicon.ico`, `/docs/oauth2-redirect`). The two workpaper POST routes persist when `CIVICELECTIONS_WORKPAPER_DB_URL` is configured; when it is configured, all four workpaper routes require the `X-CivicElections-Staff-Key` staff key matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`.
- Turning public agent access off returns `403 public_agents_disabled` on the shared public routes (`/`, `/civicelections`, and the public compute POST routes) and discovery (`/llms.txt`, `/api/v1/public/openapi.json`) for human visitors until it is turned back on; `/health`, `/robots.txt`, and the persisted workpaper routes keep working.
- See [docs/AGENT-API.md](docs/AGENT-API.md), [docs/llms.txt](docs/llms.txt), and [install-manifest.json](install-manifest.json).

## Developer setup (not needed for the Windows installer)

```bash
python -m pip install -e ".[dev]"
python -m uvicorn civicelections.main:app --host 127.0.0.1 --port 8141
```

## License

Code: Apache-2.0. See [LICENSE](LICENSE).
Documentation: CC BY 4.0 ([LICENSE-DOCS](LICENSE-DOCS)).
