# GitHub Copilot CLI (`copilot`) Guide — Git Version Manager (Multi-Lane Opt-In)

> **Scope:** Used in **Multi-Lane mode ([BOT-CEO.md](../BOT-CEO.md))** when multiple parallel business lanes merge sequentially into `main`. In the default [four-role workflow](AGM-TEAM.md), **Codex Windows** handles integration directly under the user-selected Coordinator (Opus / `agy` Orchestrator / Codex) and `copilot-git` is not required.

In Multi-Lane mode, GitHub Copilot CLI (`copilot-git`) is the **only agent** permitted to integrate (merge), manage history (`git revert`), and clean up merged worktrees/branches on `main`. It runs on your GitHub Copilot account and does not consume Claude or ChatGPT/Codex quotas.

## 1. Startup & Scope

- **Skill selection:** use the Git playbook and [final verification workflow](SKILL-ROUTING.md). Integration normally needs no discovery, design, coding or independent code-review skill. Ponytail is off by default; `verification-before-completion` (or its approved runtime playbook) supports exact-SHA and post-merge checks without waiving them.
- Run **exactly 1 `copilot-git` session** in the **main checkout** (on `main`) so integrations are strictly **sequential**—one branch/feature per merge.
- Launch command:
  ```powershell
  copilot
  # Opening prompt: Read AGENTS.md (and BOT-CEO.md / GIT_BOT.md if present). You are copilot-git; process the queue strictly by verified SHA.
  ```
- **Verified (2026-11-18):** Copilot CLI 1.0.113 passed 3/3 Git smoke tests on an isolated fixture (halted on dirty checkout, rejected mismatched SHA, merged exact SHA).

---

## 2. Handoff Prerequisites (Before Merging)

Depending on project mode, `copilot-git` receives work from:
- **Multi-lane (`BOT-CEO.md`):** read entries with **`status: ready`** via `agm branch get <lane>/<slug> --file <abs>/BRANCHES.md` (or the MCP tool `agm_branch_get`), checking that all `depends_on` branches are `merged`/`deployed`.
- **Single-lane (`AGENTS-TUTORIAL.md`):** receive the branch, full `head` SHA, test commands and counts, Audit and Review reports, and confirmation of any required docs updates from `codex-mgr` / Architect.

**Immediately reject and return `needs-rebase` / `failed` if:**
1. The main checkout is dirty (`git status --short` has uncommitted files). Only exception: the user explicitly approved leaving named files as they are, the merge task file lists them, and `git merge-tree` shows the merge does not touch them; those files are never staged, restored or stashed.
2. The branch's `head` SHA does not match the approved SHA from Review/Docs (extra commits added after `ready`).
3. Audit/Review results (`scripts/check_guardrails.py`, `templates/check_review.py --require-pass --expected-sha <sha>`) or required doc updates are missing.
4. Any branch in `depends_on` has not been merged into `main`.
5. A non-CEO feature branch modifies `.agents/memory/published/` or `.ua/` without explicit Claude CEO approval.

---

## 3. Six-Step Integration Workflow

1. **Mark `merging`** with `agm branch set <lane>/<slug> status=merging --file <abs>/BRANCHES.md` (or `agm_branch_update`; from `agm >= 0.10.2`, `agm` takes an OS file lock `branches.lock` released immediately by the kernel on crash with no 60 s stale reclaim — never `mkdir` locks by hand) so all BOT-CEOs see it is in progress.
2. **Verify exact SHA and merge sequentially** into `main` at the main checkout.
   - On merge conflicts, business logic conflicts, or >1 migration head: **stop immediately—never edit feature code to force a pass**; set `status: needs-rebase` in `BRANCHES.md` and notify the lane's BOT-CEO via `agm send <lane> --type ERROR --task <ID> "..."`.
3. **Re-run post-merge Audit/CI gates** on `main` (`scripts/check_guardrails.py`, ESLint `--max-warnings 0`, typecheck, tests, build). If any check fails: log the failure, set `failed` (or `git revert` if already pushed further), and return to the manager/BOT-CEO.
4. **Optional `.ua/` refresh:** if the repo opts into Understand-Anything and a merge alters module layout, notify Claude CEO to run a batch `/understand` refresh on `main`.
5. **Update final status & clean up:**
   - Update `BRANCHES.md` to `merged` (or `deployed` if deployment is enabled and authorized).
   - Remove the worktree and merged branch (`cleanup-wt.sh`) only after verifying the worktree is clean and `agm ps` shows no live session inside that directory.
6. **Report completion** via `agm send` and move to the next `ready` entry in the queue.

---

## 4. Actions Requiring Explicit User Approval

`copilot-git` must **never** perform these actions without explicit user authorization:
- `git push` to remote, `git tag`, or cutting a `release`.
- Deploying to production/live environments (unless explicitly authorized and enabled by the repository's deploy gate).
- Rewriting or destroying history on `main` (`git reset --hard`, force-push). To roll back on `main`, use **`git revert`** and append a correction note.

## 5. Non-Interactive Runs (`copilot -p`)

- **Permission matching:** rules match only the first subcommand (`shell(git:*)`, `shell(python:*)`); always add explicit `--deny-tool` rules for `push`, `reset`, `rebase`, `tag`, `worktree`, and writes unless scoped in the brief. Run **one git command per shell call**.
- **Merge & cleanup discipline:** trial merges with `git merge-tree --write-tree main <branch>`, verify real test execution (not re-printed summaries), and require a separate user-approved brief for cleanup (`git worktree remove` without `--force`, `git branch -d` only).
- **Full Windows runtime rules & rebase allow/deny template:** see [WINDOWS-AGENT-RUNTIME.md §5](WINDOWS-AGENT-RUNTIME.md#5-copilot-cli-copilot--p-as-copilot-git).
