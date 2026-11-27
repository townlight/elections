# Changelog

## [Unreleased] - 0.2.0

### Added

- Candidate election workflow: current fields for fictional or official source/jurisdiction/election/title/text/version/private notes; administrator designation of a separate active clerk/city-staff official; clerk draft; separate designated official approval of exact revision/hash; citation/version gates; Comms handoff; linked-article correction with v1 archive; and immutable Records history readback.
- New host data at `data/elections.sqlite3` with the existing common backup.

### Changed

- Current dependency is `townlight-core==1.3.0.dev2`; historical 0.1.1 notes below are retained.
- Release qualification is pending; no voting, registration, ballot, certification, or other election-system connectors are included.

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
