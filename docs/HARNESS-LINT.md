# Harness Lint — Execute Checks, Fail on Errors


For the `agent-tutorial` collection; does not edit documents or OpenCode settings. Requires Python **3.11+**, not Git, networking, API keys or third-party packages.

## 1. Required Handoff Commands

Run from the collection root:

```powershell
# Fast Gate (Python-only offline check):
python -B scripts/lint_harness.py
# Full Gate (requires Git + Bash, and WSL Ubuntu-D on Windows; fails if required tools are missing):
$env:HARNESS_REQUIRE_TOOLS="1"; python -B -m unittest discover -s tests -v
```

For machine-readable output, run `python -B scripts/lint_harness.py --format json`. Never report "fast passed" when required full checks were skipped.

**Exit 0**: all checks completed without errors. **Exit 1**: lint errors; **2**: invalid CLI arguments. Traversal/read errors or missing required documents are not a pass. Text output: `file:line: CODE message`.

## 2. Coverage

| Group | Codes | Gate |
|---|---|---|
| Text/Markdown | `ENC*`, `MD*` | UTF-8, no BOM/NUL/trailing whitespace/conflict markers, final newline, one H1, no heading jumps, closed fences, table column counts |
| Links | `LINK*` | Existing relative files, root containment, exact case, heading/HTML anchors, URL-encoded paths/fragments, images and defined reference links |
| Models | `MODEL*` | Verified DeepSeek Free and NVIDIA IDs (`MODEL001`–`MODEL004`) plus Gemini 4, Claude, and OpenAI snapshots (`MODEL005`). |
| Routing & Ratchet | `POLICY*` | Complete, correct, unique model roles, phase workflows, verification gates, and enforcement-map rules (`RESIDUAL_BUDGET` ratchet `POLICY009`, referenced `script:` existence `POLICY010`). |
| Templates | `TPL001` | Validates `templates/AGENTS.md` exists, stays `<= 80` lines, and includes canonical tutorial/layers/guardrail/memory references. |
| Required policy guides | `POLICY006` | A guide named in `scripts/harness_routing.py` is missing or unreadable. The check does not detect prose language. |
| Secrets | `SEC001` | Selected common NVIDIA/Anthropic/OpenAI/Google AI key patterns; values are not printed in diagnostics |
| Input | `IO*` | Valid root, required documents, traversable/readable inputs; symlinks are not silently followed outside the tree |

Scans every `.md` under the root except `.git`, `.wt`, `.agents`, `.obsidian`, `.opencode`, `.ua`, `.venv`, `.venv-windows`, `.pytest_cache`, `.ruff_cache`, `outputs`, `dist`, `target`, `node_modules`, `__pycache__`. Opening the tutorial as a vault excludes only Obsidian's settings and plugins; ordinary notes in the scanned tree are still checked. Fenced/inline code examples are not treated as live links/headings. Symlinks outside ignored directories fail without reading their target tree.

Obsolete-model checks exclude history under `docs/superpowers/`, and `docs/reviews/` so past designs and dated review records can keep retired IDs verbatim; **Markdown, links and secret patterns are still checked**. Current defaults belong only in operational guides.

## 3. Machine-Checkable Routing Contracts

- [OPENCODE-WORKERS-REVIEWER.md](OPENCODE-WORKERS-REVIEWER.md) uses `harness:routing`.
- [SKILL-ROUTING.md](SKILL-ROUTING.md) uses `harness:skill-routing` for the approved phase workflows, including distinct review request, execution and feedback roles. Removing the guide or weakening a route fails lint.
- [ESLINT-CI-GUARDRAILS.md](ESLINT-CI-GUARDRAILS.md) uses `harness:code-hygiene` to lock minimal `try/except` (core boundaries only, banned in tests), zero dead/redundant code, reuse-first abstraction, clear English verb-first/consistent function naming, and no lint-bypass directives in diffs.
- [VERIFICATION-LAYERS.md](VERIFICATION-LAYERS.md) uses `harness:enforcement-map` (binding every `CODE_HYGIENE` rule to a deterministic enforcer or counting against `RESIDUAL_BUDGET = 2`) and `harness:verification` (locking deterministic Audit ownership, explicit comparison bases, pre-install guards, and non-skipping full gates).
- [WINDOWS-AGENT-RUNTIME.md](WINDOWS-AGENT-RUNTIME.md) uses `harness:account-lanes` to lock the Windows (`win`) and WSL (`wsl`) role lanes for `agy` and Codex, same-model cross-environment fallback, model-family review independence, Windows-only `BRANCHES.md` writes, and shared `.agents/memory/`.
- *(Note: [NVIDIA-BACKGROUND.md](NVIDIA-BACKGROUND.md) is an optional non-mandatory appendix; its model IDs are still checked by `MODEL002`/`MODEL003`, but it is not a required policy block.)*
- `contract()` validates columns 1–2 only; column 3 explanatory notes are not enforced by lint. Start/end markers must be standalone, ordered and unique outside fences. Deleting a table, omitting rows, duplicating roles or hiding markers in examples cannot pass.
- Canonical assignments and variant snapshots live in `scripts/harness_routing.py`. Policy/model changes require an approved harness task updating the canonical contract, the `docs/` guide and tests; do not loosen checks just to make them green.
- These are document contracts, not installed agents, schedulers or enforced billing limits.

## 4. Tests That Prove Rejection

Tests create independent valid/invalid fixtures covering broken links/anchors, Unicode/parentheses/case-sensitive paths, traversal, broken fences, malformed tables, wrong provider/model/variant, missing/duplicate/unsafe contracts, missing/invalid-UTF-8 files and CLI exit codes.

`tests/test_guardrail_examples.py` extracts the Bash and CI examples from `docs/ESLINT-CI-GUARDRAILS.md` and executes them alongside `scripts/check_guardrails.py` in temporary Git fixtures. Invalid bases, TS/Python/Rust bypasses, nested/manifest config edits, multi-commit push bypasses, and protected-path edits must fail; clean diffs and filenames containing bypass keywords must pass. Setting `HARNESS_REQUIRE_TOOLS=1` fails the Full Gate if Git or Bash is missing rather than silently skipping. `tests/test_wsl_agent_impl.py` likewise needs Linux, or on Windows a WSL `Ubuntu-D` that actually starts (an installed `wsl.exe` with no distribution counts as missing).

Run lint and tests. Pretty output or positive tests alone do not prove the checker works; negative cases must actually be rejected.

`tests/test_skill_routing.py` rejects deleted/fenced matrices, missing debugging/verification, Ponytail substituted for a workflow and confused review responsibilities. The Bash fixture group also executes the HERDR dispatch example with zero, three and four selected skills, intercepting `agm` so no agent is started. The wrapper must not impose a hard two-skill cap. These tests do not establish actual skill installation or model behavior in any CLI.

## 5. Explicit Limitations

- This is a targeted Markdown checker for this collection, not a full CommonMark parser. It does not support all extensions, shortcut references, autolinks, HTML links or complex heading slugs; use explicit Markdown links in new docs.
- No external HTTP requests, quota/pricing checks, API benchmarks or tool-calling qualification.
- It cannot prove full translation equivalence or detect every prose contradiction. Automated gates protect **contract tables**; explanatory prose still requires independent human/model review.
- Pattern scanning is not a complete secret scanner. Never put credentials in the repository and rely on lint to protect them.
- Does not replace application ESLint/typechecks/tests. Code guardrails remain in [ESLINT-CI-GUARDRAILS.md](ESLINT-CI-GUARDRAILS.md); this checker does not authorize lint-config edits in other projects.
