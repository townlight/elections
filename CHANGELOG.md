# Changelog

License note: versions already released keep the license they shipped with (AGPL-3.0-only); new versions are Apache-2.0 for code and CC BY 4.0 for documents.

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
