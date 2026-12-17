<a id="civicelections"></a>

# Townlight Elections

Townlight Elections 0.2.0 is included in Townlight Windows 1.12.0.1. Separate official approval, an official citation, and an archive for each published revision provide a trace from draft to correction.

[Signed Windows installer and acceptance](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.12.0.1) · [Townlight staff integration guide](https://github.com/townlight/townlight/blob/main/docs/windows-utilities-library-elections.md) · [Versions and modules](https://townlight.github.io/versions.html)

This module is released as part of the Townlight Windows suite. For the current release, see [Townlight Windows 1.12.0.1](https://github.com/townlight/townlight/releases/tag/townlight-windows-v1.12.0.1).

## Windows workflow

The administrator designates another eligible staff member. The clerk drafts the checklist and the official HTTPS source and version. A distinct official approves the exact revision. Communications publishes the exact approved text. Archive v1. Obtain fresh source and Communications approvals for the v2 correction at the same URL. Read both Records versions.

Keep official election decisions and voting operations with the responsible election authority. Townlight Elections is not a voter registration system. Registration, ballot marking, tabulation, and certification remain outside this workflow.

See the [user manual](USER-MANUAL.md) for the full procedure and recovery guidance.

## Verification

Fresh hosted Windows acceptance covered official approval, publication, the same-URL correction, and both Records versions. Elections approval after upgrading from Windows 1.10.0.1 and the subsequent profile-preserving uninstall were not fully verified.

## Historical standalone foundation

Historical standalone install/API helper instructions (not current suite installation):

```bash
python -m pip install -e ".[dev]"
python -m uvicorn civicelections.main:app --host 127.0.0.1 --port 8141
```

Townlight Elections 0.2.0 depends on `townlight-core==1.3.0.dev3`.

New host data is stored in `data/elections.sqlite3` with the existing common backup and stores versioned checklist/publication drafts, approvals, and verified article/archive links; it does not store the old candidate filing or canvass prototype workpapers. Those historical standalone helpers still use the optional `CIVICELECTIONS_WORKPAPER_DB_URL` SQLAlchemy setting; leaving it unset makes only those old helpers stateless and never affects new Windows drafts. No voting, registration, ballot, certification, or other election-system connectors are included.

## License

Code: Apache-2.0. See [LICENSE](LICENSE).
Documentation: CC BY 4.0 ([LICENSE-DOCS](LICENSE-DOCS)).
