# Changelog

License note: versions already released keep the license they shipped with (AGPL-3.0-only); new versions are Apache-2.0 for code and CC BY 4.0 for documents.

## [Unreleased]

### Added

- ForkCommons Agent-Ready Standard v1.0 rollout for unreleased `main` (Townlight Core 1.3.0.dev6): runtime discovery endpoints (`/robots.txt`, `/llms.txt`, `/api/v1/public/openapi.json`), operator-managed public-agent policy and shared per-client public rate limit, scoped delegated Bearer tokens, `POST /api/v1/agent/mcp` (tool `elections_health`), and a bounded persisted agent audit log.
- Level 1 `install-manifest.json` for the signed Windows `townlight-windows-v1.13.0.3` release (ships Townlight Elections 0.2.0 with Townlight Core 1.3.0.dev4).
- `docs/AGENT-API.md` and `docs/llms.txt` agent discovery guides.
- Human-only gates block delegated agent Bearer tokens on the persisted candidate filing and canvass checklist workpaper routes, Agent Access controls, and API docs (`/openapi.json`, `/docs`, `/redoc`, `/favicon.ico`, `/docs/oauth2-redirect`). Added a staff-key check (`X-CivicElections-Staff-Key` matching `CIVICELECTIONS_STAFF_API_KEY` plus `X-CivicElections-Role: staff`) on all four persisted workpaper routes when `CIVICELECTIONS_WORKPAPER_DB_URL` is configured; stateless draft calls remain unchanged. Agent Access controls require the same staff key.
- SHA-pinned `agent-manifest` CI job validating the manifest, Draft 2020-12 schema, and `tests/test_agent_ready.py`.

### Changed

- `pyproject.toml` pins `townlight-core==1.3.0.dev6` on unreleased `main`; Windows 1.13.0.3 continues to ship Townlight Core 1.3.0.dev4.
- `README.md`, `README.txt`, `USER-MANUAL.md`, `USER-MANUAL.txt`, `docs/index.html`, and `AGENTS.md` document the Agent-Ready Standard v1.0 surface.

## [0.2.0] - Townlight Windows 1.11.0.1

- The administrator designates another eligible staff member. The clerk drafts the checklist and the official HTTPS source and version. A distinct official approves the exact revision. Communications publishes the exact approved text. Archive v1. Obtain fresh source and Communications approvals for the v2 correction at the same URL. Read both Records versions.
- Keep official election decisions and voting operations with the responsible election authority. Registration, ballot marking, tabulation, and certification remain outside this workflow.
- Fresh hosted Windows acceptance covered official approval, publication, the same-URL correction, and both Records versions. Elections approval after upgrading from Windows 1.10.0.1 and the subsequent profile-preserving uninstall were not fully verified. See the [Suite release](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.11.0.1) for the exact signed installer and evidence.

## [0.1.1] - 2026-04-28 (historical)

### Added

- Optional SQLAlchemy-backed candidate filing and canvass checklist workpaper records via `CIVICELECTIONS_WORKPAPER_DB_URL`.
- Candidate filing and canvass checklist retrieval endpoints for persisted records.

### Changed

- Dependency-alignment release: moved CivicElections to `civiccore==0.3.0` while preserving the existing v0.1.0 runtime foundation behavior.
- Updated CI, verification gates, package metadata, docs, runtime tests, landing page, and public UI labels for the v0.1.1 release.

## [0.1.0] - 2026-04-27

### Added

- CivicElections package, FastAPI runtime, voter guidance, candidate filing checklists, worker training Q&A, ballot-summary drafts, campaign-finance summaries, canvass checklists, accessibility review, docs, tests, browser QA, and release gates.

### Not Shipped

- Voter registration, ballot marking, tabulation, election conduct automation, campaign finance system of record, official certification, live LLM calls, or election-system connector runtime.
