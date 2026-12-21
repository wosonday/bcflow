# `agy` Guide — Hydrogen, Neon, Orchestrator (Argon) and Opus High

In the [four-role team](AGM-TEAM.md), Agy WSL handles independent analysis and review of the exact diff. Report missing context explicitly.

Antigravity CLI (`agy`) absorbs **architecture offloading, technical advising, harness optimization, research, and docs/report updates** to protect Claude Code and Codex quotas.

> **General `agy` rules:**
> - Check available models for your signed-in Google account with `agy models`.
> - **`agy` vs `gemini-api` quota:** `agy` runs on your Google subscription windows (`5h`/weekly). For stateless shell/CI scripts, heavy PDF/screenshot/log analysis, crawl+extract summarization, or background `deep-research` on a **separate** `GEMINI_API_KEY` quota pool, use [GEMINI-API-CLI.md](GEMINI-API-CLI.md).
> - `agy` does **not** enforce `.opencode/agent/*.md` permissions. Read-only one-shot lookups must use `--mode plan --sandbox` outside the repo (or `agm ask`, which runs in temp dir `agmag-ask` and records tokens to `agm.db`). **Never use `--dangerously-skip-permissions`.**
> - Never include secrets (`.env*`), passwords, or real customer data in prompts.

---

## 1. Choose a Model by Role

Catalog check 2026-12-17 (`agy` 1.5.30): `agy models` also lists Gemini 4 Carbon (`gemini-4-carbon-low`/`-medium`/`-high`), which stays unassigned here, and all three Orchestrator variants (`gemini-pro-orchestrator-argon`, `gemini-pro-orchestrator-neon`, `gemini-pro-orchestrator`), which serve as user-selected **`agy` Orchestrator** coordinators alongside Opus (`agy-3p` `claude-opus-5-5-high` / Claude Code `claude-opus-5-5`). **Quota buckets:** each `agy` account (`win` and `wsl`) reports its independent pools in `agm quota --refresh`: `agy-gemini` (Hydrogen/Neon), **`agy-3p`** (third-party Anthropic Claude models `claude-sonnet-5-5-medium`/`-high` & `claude-opus-5-5-medium`/`-high`, separate from Claude Code quota), and `agy-argon` (`gemini-pro-orchestrator-*`; verify exact Orchestrator bucket mapping per account with `agm quota --refresh`). Actively balance load across all pools on `win` and `wsl`.

### 1.1. `agy-3p` (`claude-opus-5-5-medium`/`-high` & `claude-sonnet-5-5-medium`/`-high`) — Active Pool on `win` & `wsl`
- **Purpose:** actively utilize the separate `agy-3p` (`win`) and `agy-3p@wsl` (`wsl`) quota buckets so neither sits idle while protecting Claude Code and Codex quotas:
  1. **Primary / Substitute Coordinator (`win`, user-selected):** run interactively on lane `win` (`claude-opus-5-5-high` keeping `--conversation <id>`, or when the user chooses an `agy` Orchestrator, `gemini-pro-orchestrator-argon`, `gemini-pro-orchestrator-neon`, or `gemini-pro-orchestrator`). Receives/updates `.agents/memory/HANDOFF.md` (≤ 300 words), uses Ponytail `off`/`lite`, writes `BRANCHES.md` via `agm branch set` on `win`, and approves/publishes `.agents/memory/published/` only for the session/lane where it is the active designated coordinator. Keeps all hard CEO guardrails (no autonomous push/deploy/Extra Usage; no self-review of Claude-authored code; quota shifts never auto-transfer CEO publishing rights).
  2. **Co-Architect / Design & Task Splitting (`win`):** multi-turn design discussions with `claude-opus-5-5-high` to lock `.agents/decisions/<ID>.md` or split `.agents/tasks/<ID>.md`.
  3. **Cross-Family Independent Reviewer (`wsl` primary, `win` fallback):** run `claude-sonnet-5-5-high` (routine/mid diffs) or `claude-opus-5-5-high` (hard/high-risk arbitration) on `agy-3p@wsl` to give **true cross-family review** for code authored by `agy-gemini` or **Codex**—without spending Claude Code or Codex quota. Never use `agy-3p` to review code authored by `agy-3p` or Claude Code.
  4. **Paired `worker-mid` / `worker-strong` Editor (`win` & `wsl`):** when `agy-3p` or `agy-3p@wsl` has spare headroom (e.g., > 50% left on 5h/weekly window) or `codex` / `agy-gemini` is tight, dispatch `claude-sonnet-5-5-medium` (`worker-mid`) or `claude-opus-5-5-medium` (`worker-strong`) with `--mode accept-edits --sandbox` in the task worktree, then review cross-family with `agy-gemini` (`gemini-4-hydrogen-high` / `gemini-4-neon-high`) or read-only Codex.
- **Optimal execution (keep an interactive session in-repo for `cache_read_tokens`, do NOT use one-shot `agm ask`):**
  - Launch inside the repo or worktree (`--mode plan --sandbox`) via `sparring-opus` or:
    ```powershell
    agy --model claude-opus-5-5-high --mode plan --sandbox
    # Resume an ongoing session:
    agy --model claude-opus-5-5-high --mode plan --sandbox --conversation <conversation-id>
    ```
  - **Why not `agm ask` for Opus High:** `agm ask` starts a fresh temp session (`agmag-ask`) per call → `cache_read_tokens = 0` (always pays 100% fresh input tokens) and forces pasting raw diffs into CLI args (~32k char limit on Windows). Keeping an interactive session in-repo lets `agy` read exact files and leverage prompt caching while `agm` still tracks tokens from `transcript.jsonl`.

### 1.2. `agy` Orchestrator (Argon / Neon / Carbon) — Coordinator, Technical Advisor & Harness Optimizer
- **Two core responsibilities:**
  1. **User-Selected Coordinator & Technical Advising (`win`):** `agy models` lists `gemini-pro-orchestrator-argon`, `gemini-pro-orchestrator-neon`, and `gemini-pro-orchestrator` (Carbon). When the user selects an `agy` Orchestrator to coordinate a project/session, run interactively on `win` with Ponytail `off`/`lite` (single designated coordinator per session/lane; manages task briefs, quota balancing, and `.agents/memory/published/`). For standalone read-only advising, pass the relevant evidence to `agm ask --model gemini-pro-orchestrator-argon "<question>"` (verify Orchestrator bucket usage per account via `agm quota --refresh`).
  2. **Cross-Session Harness Optimization:** after each batch/session, use `.agents/reports/`, `.agents/log/`, `.agents/reviews/` and `agm inbox` to identify recurring failures. For an OpenCode Free task, include retries and paid rework through review before recommending a change to routing or templates.
- **Harness editing rules:**
  - Read-only advising/review: `agm ask` / `--mode plan --sandbox`.
  - Editing harness files: run `argon-advisor` on a **dedicated branch/worktree** (`harness/<topic>`), document the root cause and expected improvement in `.agents/decisions/<ID>.md`, and commit. Any relaxation of hard rules/permissions/gates (Class B) requires explicit user approval.

### 1.3. Gemini 4 Hydrogen — Docs, Reports & Diff Review
- **Prefer lightweight tiers for small docs & final reports (`.agents/reports/<ID>.md`):**
  - For **summarizing `.agents/reports/<ID>.md`** (from existing `log/` + `reviews/`) or **1–2 short doc edits**: use **`gemini-4-hydrogen-low`**.
  - Use **`gemini-4-hydrogen-medium`** for longer architectural docs or multi-file `docs/*.md` updates after Reviewer approval (before calling GitHub Copilot).
  - **Workflow:** read `.agents/tasks/<ID>.md`, `.agents/log/<ID>.md`, `.agents/reviews/<ID>-*.md`, and `git diff`; update affected docs + `.agents/reports/<ID>.md`, append to `.agents/log/<ID>.md`, and commit on the branch to produce the final `head` SHA for `copilot-git`.
- **`gemini-4-hydrogen-high` (optional diff-bundle review):**
  - Useful for reviewing packaged spec/doc diffs outside the repo.

### 1.4. Research and summaries
- For a short lookup or summary, select `gemini-4-hydrogen-low` explicitly with `agm ask --model`. The separate `gemini-api models` catalog is not a source of `agy` model IDs. Use `agy` (`gemini-4-hydrogen-low`/`-medium`) or `gemini-api` (`deep-research` / `analyze`) to offload **GitHub OSS prior-art comparisons** (2–3 repos, architecture trade-offs, license compatibility) for unfamiliar features (`N = 2`) before `system-design`/`planning`, without sending internal secrets.
- **Verification rule:** Gemini research output is **advisory only** (it once misreported an npm package version despite citing the right URL). Always verify versions, prices, licenses, and CLI flags with source commands (`npm view`, `--help`, official docs/repos) before writing `.agents/tasks/<ID>.md`.

### 1.5. Reviewer Routing: `agy-gemini` ↔ `agy-3p` Cross-Family → Codex → Claude Code
<a id="15-reviewer-routing-hydrogen-high--neon-high--claude"></a>
- **User decision (2026-11-24, updated for `agy-3p`):** `agy` handles reviews across **both** its independent buckets (`agy-gemini` and `agy-3p`) on `wsl` and `win` to protect Claude Code and Codex quotas while preserving model-family independence:
  1. **Default Reviewer:** `gemini-4-hydrogen-high` (`agy-gemini@wsl`, `--mode plan --sandbox`, file input per Section 4) for Codex/OpenCode/`agy-3p` diffs; or **`claude-sonnet-5-5-high` (`agy-3p@wsl`)** when balancing `agy-3p@wsl` headroom or reviewing **`agy-gemini`-authored code** (true cross-family independence).
  2. **Hard analysis and high-risk changes:** `gemini-4-neon-high` (`-xhigh` if needed) for non-Gemini code, or **`claude-opus-5-5-high` (`agy-3p@wsl` → `agy-3p` `win`)** for Gemini/Codex-authored high-risk code. Remember: code authored by `agy-3p` (Claude) or Claude Code must be reviewed by **`agy-gemini`** (`hydrogen-high`/`neon-high`) or read-only **Codex**, never by `agy-3p`.
  3. **Cross-environment fallback (same bucket/model first):** when one `agy` environment (`win` or `wsl`) exhausts its `agy-gemini` or `agy-3p` quota window, move the review to the other environment on the **same model** before switching families. Switching environments/accounts does **not** make a reviewer independent.
  4. **Fallback after `agy-gemini` and `agy-3p`:** read-only **Codex** (`codex exec -o <file>`, [Codex Guide §6](CODEX-ENGINEERING.md#6-headless-verification-with-codex)), and **Claude Code** Opus only after `agy` and Codex fail or for explicit high-risk escalations (never use OpenCode Free as a code reviewer).
- **Neon pre-review of high-risk specs:** before dispatching a rework specification that touches concurrency, exit paths or data formats, give Neon the specification **plus the real source files** it changes. Workers follow a specification literally, including its mistakes.
- **Docs reviews:** add a dump of the real public signatures (for Python, an `ast` listing of public functions and parameters) so the reviewer can check every documented name and argument against the code.
- **Splitting Minor findings:** when a `PASS` review leaves several independent Minor findings, dispatch them as small parallel follow-up tasks (one worktree each) instead of one long rework round.

### 1.6. `agy` Editors (`agy-gemini` Effort `medium` + `agy-3p` Sonnet/Opus `medium`)
<a id="16-hydrogen-as-a-fallback-editor"></a>
- For `worker-mid` and paired `worker-strong` tasks (on both `win` and `wsl`, alongside Codex), balance across **both** `agy` quota pools so neither window is wasted:
  - **`agy-gemini` pool:** `agy --model gemini-4-hydrogen-medium --mode accept-edits --sandbox -p="..."` (or `gemini-4-neon-medium` for harder strong tasks) → reviewed cross-family by **`agy-3p@wsl`** (`claude-sonnet-5-5-high` / `claude-opus-5-5-high`) or read-only Codex (or `neon-high` for routine non-high-risk code).
  - **`agy-3p` pool (`win` & `wsl`):** `agy --model claude-sonnet-5-5-medium --mode accept-edits --sandbox -p="..."` (`worker-mid`) or `agy --model claude-opus-5-5-medium --mode accept-edits --sandbox -p="..."` (`worker-strong`) → reviewed cross-family by **`agy-gemini@wsl`** (`gemini-4-hydrogen-high` / `gemini-4-neon-high`) or read-only Codex.
- In both cases the editor reads and edits only allowed files following `skill_refs:`; the coordinator runs the tests and commits. A worker that stops because its quota ran out leaves uncommitted edits—check `git status` in the worktree before dispatching the next editor.

### 1.7. Two Environments (`win` and `wsl`) & Six Independent `agy` Buckets
- **Role split by environment (locked by `harness:account-lanes` in [WINDOWS-AGENT-RUNTIME.md](WINDOWS-AGENT-RUNTIME.md#15-parallel-windows-and-wsl-lanes-win-and-wsl)):**
  - **Lane `win` (Windows/herdr — `agy-gemini`, `agy-3p`, `agy-argon`):** interactive long sessions that benefit from prompt cache (**Opus** `agy-3p` `claude-opus-5-5-high` or **`agy` Orchestrator** `gemini-pro-orchestrator-*` as user-selected Coordinator / Co-Architect / Senior Reviewer) plus Windows worktree `worker-mid`/`worker-strong` edits balancing `agy-gemini` (`hydrogen-medium`) and `agy-3p` (`claude-sonnet-5-5-medium` / `claude-opus-5-5-medium`).
  - **Lane `wsl` (WSL `Ubuntu-D` — personal account; buckets `agy-gemini@wsl`, `agy-3p@wsl`, `agy-argon@wsl`):** stateless headless `agy -p` reviews (`agy-gemini@wsl` `hydrogen-high`/`neon-high` **and** cross-family `agy-3p@wsl` `claude-sonnet-5-5-high`/`claude-opus-5-5-high`), Linux worktree `worker-mid`/`worker-strong` edits (`hydrogen-medium` / `claude-sonnet-5-5-medium` / `claude-opus-5-5-medium`), `hydrogen-low` docs/reports, and research.
- **Separate windows, shared memory:** Each environment holds its own login and separate `5h`/weekly quota windows for `agy-gemini`, `agy-3p`, and `agy-argon` (tracked in `agm quota --refresh` and `agm quota --account wsl --refresh`), while sharing `.agents/memory/` (`published/` stays active CEO only). Never record email addresses or credentials in harness files—refer to environments as `win` and `wsl`.
- **No session transfer:** `conversation_id` lives inside each environment's own `brain/` directory and cannot be resumed on the other side. When switching environments, transfer work through a concise handoff (<= 300 words) per [CONTEXT-ROTATION.md](CONTEXT-ROTATION.md).
- **Check both catalogs and share skills:** Run `agy models` in **both** `win` and `wsl` because available models can differ by account. Register the shared Windows skill folders in WSL via `~/.gemini/config/skills.json` (and `~/snap/antigravity-cli/common/.gemini/config/skills.json` for `snap`-installed `agy`) pointing at `/mnt/d/.harnessing/...`.

---

## 2. Shared Policies & Prompt-Cache Hygiene

- **Skills, Ponytail & Shared Memory:** follow the canonical SSOT rules in [AGENTS-TUTORIAL.md](../AGENTS-TUTORIAL.md#12-chính-sách-ponytail-theo-agent-ssot) and [SKILL-ROUTING.md](SKILL-ROUTING.md) (`off`/`lite` for design/advisory/substitute CEO, `full` for dev/review; resolve `skill_refs:` in `agy` before dispatch; propose/flag conflicts to `.agents/memory/inbox/<ID>-agy.md`; edit `published/` **only** when acting as substitute CEO while Claude quota is exhausted; never self-review `agy`-authored code).
- **Latency & Prompt-Cache Hygiene (`agy-fast` v0.3.2):** when `agy-fast` is enabled in Antigravity (`~/.gemini/config/plugins/agy-fast/`), batch multi-query searches via `batch_search`, map unknown files >300 lines with `quick_outline` before parallel ranged `read_file` (<=200 lines), combine multi-hunk edits and fast verification via `apply_edits(verify=...)`, and delegate visual inspection of `.png`/`.jpg` figures to a subagent returning text findings so raw images do not invalidate the prompt cache in long coding sessions.

## 3. Token Tracking in `agm`

- **`agm ask` sessions:** usage and summaries are recorded directly in `agm.db` and deduplicated against transcript files.
- **Interactive `agy` CLI sessions:** `agm` scans `transcript.jsonl` under `~/.gemini/antigravity-cli/brain/` and correlates `antigravity` terminals by working directory.
- **Note:** Antigravity IDE chats do not write `transcript.jsonl`, so they show step summaries only (no token counts unless invoked via `agm ask`).

## 4. Headless Mode (`agy -p`)

- **Pass long prompts as a file (Windows ~32 KB command-line cap):** write `REVIEW-INPUT.md` (task, design decisions, `git diff main...HEAD`, instructions) into a scratch snapshot folder, `cd` there, and run `agy --model gemini-4-hydrogen-high --mode plan --sandbox -p="Use only your file-read tool (never run commands) to read REVIEW-INPUT.md in the current folder, then follow its instructions."`
- **Runtime gotchas:** always check output size (not just exit code `0`), review docs edits made under `--mode accept-edits --sandbox`, and strip local `file:///` links before committing. Full field notes: [WINDOWS-AGENT-RUNTIME.md §4](WINDOWS-AGENT-RUNTIME.md#4-agy-in-headless-mode).
