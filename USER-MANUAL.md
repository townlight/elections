<a id="civicelections-user-manual"></a>

# Townlight Elections User Manual

Townlight Elections 0.2.0 is included in Townlight for Windows 1.13.0.1. Separate official approval, an official citation, and an archive for each published revision provide a trace from draft to correction.

[Signed Windows beta 1.13.0.1](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.1) · [Download signed MSI](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.1/Townlight-Windows-x64-1.13.0.1.msi) · [Checksums](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.1/SHA256SUMS-Windows-1.13.0.1.txt) · [Acceptance](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.1/ACCEPTANCE-Windows-1.13.0.1.md) · [Townlight staff integration guide](https://github.com/townlight/townlight/blob/main/docs/windows-utilities-library-elections.md) · [Versions and modules](https://townlight.github.io/versions.html)

This module is released as part of the Townlight Windows suite. For the current release, see [Townlight for Windows 1.13.0.1](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.1).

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

The shared Windows host keeps `elections.sqlite3` in its authoritative data root. Follow the Suite backup instructions to preserve the full Data and configuration with writers stopped. After recovery, reopen the original IDs and compare the saved revisions and receipts.

## Verification

Signed fresh hosted Windows installation of Townlight for Windows 1.13.0.1 passed for the Utilities, Library and Elections workflows, website publication, backup and recovery. Hosted upgrades from 1.10.0.1 and 1.12.0.1 passed (run 50713111776 for 1.12.0.1). An upgrade from 1.11.0.1 was not checked. After the strict runs, uninstall kept every city data file unchanged. Hosted tests use synthetic data and a test portal, not real city data.

## Historical standalone helper setup

Install the historical standalone prototype with `python -m pip install -e ".[dev]"` and run with `python -m uvicorn civicelections.main:app --host 127.0.0.1 --port 8141`. Depends on `townlight-core==1.3.0.dev4`. New host data in `data/elections.sqlite3` with the existing common backup stores versioned checklist/publication drafts, approvals, and verified article/archive links; it does not store old candidate filing or canvass prototype workpapers. Those historical standalone helpers still use the optional `CIVICELECTIONS_WORKPAPER_DB_URL` SQLAlchemy setting; leaving it unset makes only those old helpers stateless and never affects new Windows drafts. No voting, registration, ballot, certification, or other election-system connectors are included.

![Townlight Elections architecture](docs/architecture-civicelections.svg)
