<a id="civicelections-agent-notes"></a>

# Townlight Elections Agent Notes

Do not implement voter registration, ballot marking, tabulation, official certification, live LLM calls, or election-system connectors in v0.1.1.

## CHECK TESTS TWICE RULE (Scott, Dec 10 2026) - every project, every agent, every time

Check every test twice before you run it, dispatch it, or build on it. Every time. No exceptions.
- Check 1: re-read the test against the code it tests. At each step: what process is running, what state exists, what happened just before (stops, restarts, in-memory vs saved state, timing, machine load).
- Check 2: confirm it another way before spending CI time, a long run, or money: a local run, a fixture test, or a written step-by-step trace.
- Only then run it. In your report, say what each check covered.
- Why: bad tests cost Scott time, usage, effort and money (Dec 10 2026: two rounds of hour-long CI exit runs failed only because of test mistakes a careful trace would have caught).
- Put this rule in every brief, handoff and prompt that you give to another agent.

## Agent-Ready Standard v1.0

- `civicelections/agent_ready.py` mounts the ForkCommons Agent-Ready Standard v1.0 surface (discovery, public OpenAPI, public-agent policy and shared rate limit, human-only gates, operator controls, MCP tool `elections_health`, audit log). Verify with `python -m pytest -q`, `python scripts/check-civiccore-placeholder-imports.py`, `bash scripts/verify-docs.sh`, and `agent_check.py verify-manifest install-manifest.json`.
- Keep `docs/llms.txt` in exact line parity with live `GET /llms.txt`, keep `install-manifest.json` truthful to the signed Windows 1.13.0.3 release (Core 1.3.0.dev4), and never edit license files for licensing findings (flag only).
