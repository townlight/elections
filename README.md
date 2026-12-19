> **Candidate foundation — outside the released Windows suite baseline 1.10.0.1.** Townlight Elections 0.2.0 is candidate/unreleased material, not part of the released Windows 1.10.0.1 acceptance baseline, and is not installed or supported by it. No installed-pass claim is made. Historical examples, package names and dependency pins below are retained as historical prototype material and must not be used as current suite installation instructions unless separately qualified. Use the [released Windows suite, current modules and acceptance limits](https://townlight.github.io/versions.html).

<a id="civicelections"></a>

# Townlight Elections

Townlight Elections 0.2.0 is a candidate release outside the released Windows 1.10.0.1 baseline. It adds election support foundations for cited source records, clerk draft workflows, separate official approval, Comms handoff, linked-article corrections, and immutable history readback: voter guidance, candidate filing checklists, historical standalone candidate/canvass prototype helpers, worker training Q&A, ballot-summary drafts, campaign-finance summaries, canvass checklists, accessibility review, FastAPI runtime, docs, tests, browser QA, and release gates pending qualification.

It is not a voter registration system, ballot marking device, tabulator, election conduct automation system, campaign finance system of record, official certification workflow, live LLM runtime, or voting/registration/ballot/certification/other election-system connector. Current workflow fields are fictional or official source/jurisdiction/election/title/text/version/private notes; administrators designate a separate active clerk or city-staff official (no self-designation), a clerk drafts, and a designated separate official approves the exact revision/hash (the author cannot approve the same revision). Missing citation/version blocks approval, and edits invalidate source approval. Staff send the exact approved title/checklist body/jurisdiction/election/official HTTPS source/version flow into Comms; Comms blocks edits to those approved public text fields until the source is revised and a separate official approves the exact revision; private notes are excluded. Published v1 persists until a separate v2 Comms review approval; the same linked article correction URL is used, v1 is archived before correction, and two immutable Records versions are separately read back.

Historical standalone install/API helper instructions (not current suite installation):

```bash
python -m pip install -e ".[dev]"
python -m uvicorn civicelections.main:app --host 127.0.0.1 --port 8141
```

Townlight Elections 0.2.0 depends on `townlight-core==1.3.0.dev2`.

New host data is stored in `data/elections.sqlite3` with the existing common backup and stores versioned checklist/publication drafts, approvals, and verified article/archive links; it does not store the old candidate filing or canvass prototype workpapers. Those historical standalone helpers still use the optional `CIVICELECTIONS_WORKPAPER_DB_URL` SQLAlchemy setting; leaving it unset makes only those old helpers stateless and never affects new Windows drafts. No voting, registration, ballot, certification, or other election-system connectors are included.

## License

Code: AGPL-3.0-only, with the TownLight Public Institution Exception for qualifying deployments. See [LICENSE](LICENSE) and [LICENSE-EXCEPTION.md](LICENSE-EXCEPTION.md).
Documentation: CC BY 4.0 ([LICENSE-DOCS](LICENSE-DOCS)).
