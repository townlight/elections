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

Townlight Elections 0.2.0 depends on `townlight-core==1.3.0.dev4`.

New host data is stored in the shared PostgreSQL database when it is available; it is available in the Townlight for Windows 1.13.0.3 installation. On first start, existing data in `data/elections.sqlite3` is copied once into PostgreSQL; the SQLite file stays unchanged. The store holds versioned checklist/publication drafts, approvals, and verified article/archive links; it does not store the old candidate filing or canvass prototype workpaper (a staff working document that is never published) records. Those historical standalone helpers still use the optional workpaper database setting; leaving it unset makes only those old helpers stateless and never affects new Windows drafts. No voting, registration, ballot, certification, or other election-system connectors are included.

## Developer setup (not needed for the Windows installer)

```bash
python -m pip install -e ".[dev]"
python -m uvicorn civicelections.main:app --host 127.0.0.1 --port 8141
```

## License

Code: Apache-2.0. See [LICENSE](LICENSE).
Documentation: CC BY 4.0 ([LICENSE-DOCS](LICENSE-DOCS)).
