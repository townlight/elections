<a id="civicelections-user-manual"></a>

# Townlight Elections User Manual

Townlight Elections 0.2.0 is included in Townlight for Windows 1.13.0.2. Separate official approval, an official citation, and an archive for each published revision provide a trace from draft to correction.

[Signed Windows beta 1.13.0.2](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.2) · [Download signed MSI](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.2/Townlight-Windows-x64-1.13.0.2.msi) · [Checksums](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.2/SHA256SUMS-Windows-1.13.0.2.txt) · [Acceptance](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.2/ACCEPTANCE-Windows-1.13.0.2.md) · [Townlight staff integration guide](https://github.com/townlight/townlight/blob/main/docs/windows-utilities-library-elections.md) · [Versions and modules](https://townlight.github.io/versions.html)

This module is released as part of the Townlight Windows suite. For the current release, see [Townlight for Windows 1.13.0.2](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.2).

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

The shared Windows host keeps Elections workpapers in the shared PostgreSQL database when it is available; it is available in the Townlight for Windows 1.13.0.2 installation. On first start, existing data in `elections.sqlite3` is copied once into PostgreSQL; the SQLite file stays unchanged. Follow the Suite backup instructions to preserve the full Data and configuration with writers stopped. After recovery, reopen the original IDs and compare the saved revisions and receipts.

## Windows 1.13.0.2 current release

Townlight for Windows 1.13.0.2 is the current signed public beta. See the [release notes](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.13.0.2) and [acceptance record](https://github.com/townlight/townlight/releases/download/townlight-windows-v1.13.0.2/ACCEPTANCE-Windows-1.13.0.2.md).

Townlight for Windows 1.13.0.2 was tested on the exact signed installer: a fresh installation and upgrades from 1.10.0.1, 1.11.0.1, 1.12.0.1 and 1.13.0.1 passed, and uninstall kept every city data file unchanged. These tests use synthetic data and a test portal, not real city data.

## Historical standalone helper setup

The Windows 1.13.0.2 installation is the path for city staff. The historical standalone prototype notes are kept in the repository for maintainers. Townlight Elections 0.2.0 depends on Townlight Core 1.3.0.dev4. New host data is stored in the shared PostgreSQL database when it is available; it is available in the Townlight for Windows 1.13.0.2 installation. On first start, existing data in `data/elections.sqlite3` is copied once into PostgreSQL; the SQLite file stays unchanged. The store holds versioned checklist/publication drafts, approvals, and verified article/archive links; it does not store old candidate filing or canvass prototype workpaper (a staff working document that is never published) records. Those historical standalone helpers still use the optional workpaper database setting; leaving it unset makes only those old helpers stateless and never affects new Windows drafts. No voting, registration, ballot, certification, or other election-system connectors are included.

![Townlight Elections architecture](docs/architecture-civicelections.svg)
