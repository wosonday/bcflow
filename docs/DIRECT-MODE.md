# Direct Mode — User + `agy` + `gemini-api`

A reduced profile for small or learning projects where one person works with one coding agent. First applied in `blend-learning` (2026-12-06). The multi-agent rules in [AGENTS-TUTORIAL.md](../AGENTS-TUTORIAL.md) are unchanged; a project opts into this profile in its own `AGENTS.md`.

## 1. When to Use It

Use Direct Mode when one session at a time edits one checkout and the user approves results in person. Return to the multi-agent rules when parallel branches, unattended runs or an independent merge gate are needed.

## 2. Roles

| Role | Does | Does not |
|---|---|---|
| User | Sets goals, does visual sign-off, approves changes to `published/decisions.md` and `published/invariants.md`, decides on commits and pushes | — |
| `agy` | Designs, implements, runs lint/typecheck/tests, maintains `HANDOFF.md` | Claim an independent review of its own code |
| `gemini-api` | Stateless analysis of renders, screenshots, PDFs and logs ([guide](GEMINI-API-CLI.md)) | Act as a review or audit gate |

## 3. What Is Kept and What Is Dropped

- **Kept:** `.agents/memory/` (`published/` and `HANDOFF.md`), Ponytail levels by phase, [Skill Routing](SKILL-ROUTING.md) with SNC scoring, [code guardrails](ESLINT-CI-GUARDRAILS.md), [verification layers & enforcement map](VERIFICATION-LAYERS.md), `scripts/check_guardrails.py`, `templates/check_brief.py`, and final verification (deterministic Layers 1–6 checks matter **more** without an independent reviewer).
- **Dropped:** `agm`, `hc`, Claude CEO, Codex, OpenCode workers, Copilot Git, `BRANCHES.md`, `.agents/memory/inbox/`.
- **Consequence:** there is no independent reviewer. For high-risk changes, ask for a review from a different model family before relying on the result.

## 4. Minimal Project Files

1. `AGENTS.md`: the short entry point, pointing at the files below.
2. `docs/HARNESS.md`: roles, Ponytail, skill routing and the verification gate.
3. `.agents/memory/published/`: `decisions.md`, `invariants.md`, `gotchas.md`.
4. `.agents/memory/HANDOFF.md`: current state, at most 30 lines.

## 5. Keep Environment Facts Dated

Record installed tools in `gotchas.md` with the date checked, and check again before relying on an old entry. In `blend-learning`, notes saying that Blender and Git were absent were out of date two days later.
