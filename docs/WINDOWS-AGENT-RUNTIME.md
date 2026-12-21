# Windows Agent Runtime — Field Notes and Operating Instructions

Field notes from one full single-lane batch (two parallel DeepSeek workers, one NVIDIA background task, `agy` reviews and docs, `copilot-git` merges) on Windows 11 with OpenCode 2.4, `agm` 0.4.1, `hc`, `agy` and GitHub Copilot CLI 1.0. Every rule below was reproduced at least once; the evidence lives in the project notebook of the batch (`.agents/decisions/`, `.agents/reviews/`). It complements [AGENTS-TUTORIAL.md](../AGENTS-TUTORIAL.md), [HERDR-CORE-BOT.md](../HERDR-CORE-BOT.md) and the per-tool guides in this directory.

## 1. Spawning Workers on Windows

- A `hc` template whose `command:` contains arguments fails with `cannot start "sh": sh: not found on PATH`. This affects every `command: agy --model ...` example. Bare `command: opencode` works but does not pin a model.
- The OpenCode 2.4 TUI has no `--model` flag. Pin the model with the argv form instead of a template:
  `hc run --bg --name w-<id>-<n> --cwd <worktree> --label agm.task=<id> --label agm.role=worker opencode run --agent worker-fast --model opencode/deepseek-v4.1-flash-free "<brief pointer>"`.
- Argv spawning bypasses the `agm spawn` checks. Before dispatch, check `[policy].max_workers` and `agm quota --refresh`; set the approved token limits with `agm budget set task:<id> --soft <tokens> --hard <tokens>`.
- Wait on a worker by **address** (`hc get <t>` until `"state":"finished"`). `hc ls` hides finished terminals, so a wait loop that looks a worker up by name never ends.
- Keep shared `hc` templates project-neutral. Templates copied from one project carried that project's routing and paths into every other project; a missing `worker-strong` template had to be replaced by the argv form.

## 2. `opencode run` Is Non-Interactive

- Every permission at `ask` level is auto-rejected, including compound commands such as `cd X && git status` that do not match the allowlist. Briefs must say: one plain command per call, from the worktree root, only allowlisted commands.
- Consequences seen in practice: workers cannot `git rebase` (route rebases to `copilot-git`), cannot use the `hc send` fallback, and cannot report to a CEO terminal that is busy (`agm send` fails with `status_mismatch: <t> is working, not idle`). The CEO therefore watches worker state and reads `.agents/log/<ID>.md`; briefs tell workers not to retry `agm send`.
- For a headless run registered in AGM 0.9.0+, the runner passes `AGM_RUN_ID`; `agm send parent` records a message without typing into the busy CEO terminal. Inspect it with `agm run show <id>` ([headless run guide](AGM-0.4.0-GUIDE.md#12-agm-090)). From `0.11.0`, `agm run ls` and `agm run show` emit JSON automatically when piped, and Windows vs WSL `0.10.2+` OS file locks on `BRANCHES.md` do not interlock across `/mnt/*`.
- Skill names differ per tool: OpenCode exposes `tdd`, not `test-driven-development`. Write the tool's own skill names into `skills:`.
- **PowerShell stdin hang & `--standalone` (verified 2026-11-26 on `opencode 2.4.2`):** calling `opencode run ...` directly from PowerShell scripts can hang waiting on stdin. Pipe empty stdin and pass `--standalone` (`$null | opencode run --standalone ...`) so it executes immediately with a private server instead of reusing a potentially stale background `opencode service`.
- **Switching two OpenAI accounts (`opencode auth switch openai "<label>"`):** verified across 3 sequential turns (`"OpenAI 2"` → `"OpenAI"` → `"OpenAI 2"`) on the same session (`-c`), preserving conversation context across switches. Keep these constraints in mind:
  - `opencode auth list` does not show which credential is active (both show `stored`), so confirm the active target by running `opencode auth switch` explicitly before the run.
  - The switch updates the active credential in `opencode.db` globally across the machine, not per terminal/worktree—never switch while a parallel OpenCode session depends on the other OpenAI account.
  - OpenCode CLI has no automatic `429`/quota failover, and switching mid-session inside an already-open TUI or shared background `opencode service` has not been verified.

## 3. Read-Only Boundary for OpenCode Agents

Verified by asking each agent, without calling any tool, for its exact tool list under each configuration:

| Configuration | Tools exposed |
|---|---|
| `bash: "*": deny`, no `execute` rule | `glob, grep, read, ..., execute` |
| same plus `execute: deny` | `execute` gone, but about thirty plugin tools appear: `browse_*` (including `browse_eval` and `browse_upload`), `opencode_worktree_create`, `opencode_session_move`, ... |
| `"*": deny`, then `read`/`glob`/`grep: allow` | `glob, grep, read, skill` |

- `execute` is a code-mode wrapper around plugin/MCP tools. Denying it alone **widens** the agent. Read-only agents start with `"*": deny`, then allow `read`, `glob`, `grep` and only the scoped `edit`/`bash` patterns the role needs.
- `opencode_worktree_remove` stays listed even when denied by name, but a real call on a worktree inside the repository returned `Permission denied: edit`; the `edit` patterns guard it. Test such cases in a scratch repository, never on real worktrees.
- The first `opencode run` in a fresh directory sometimes prints nothing; re-run before concluding.

## 4. `agy` in Headless Mode

- `agy -p` with `--mode plan --sandbox` auto-denies every `command` tool (for example `git diff`) and still exits 0 with **empty output**. Always check the output size, never only the exit code.
- Give headless reviewers a snapshot folder: precomputed `git diff` files, the task/log/review files and the relevant sources, plus a `VERSION.txt` naming the SHAs. Reviews then read files only.
- Docs updates work with `--mode accept-edits --sandbox` (file edits only); a short worker session then commits the docs. Check the docs diff yourself: in this batch one docs step placed a new CHANGELOG bullet under an already released version, and no check caught it.
- `agy` output contains `file:///` links to local paths. Strip them before committing review text to a public repository.

## 5. Copilot CLI (`copilot -p`) as `copilot-git`

- Permission rules match only the **first** subcommand: `shell(python -m pytest)` never matches and the post-merge audit was auto-denied. `shell(git rebase)` covers `git rebase --continue`.
- A pattern that worked for a rebase with a known conflict: `--allow-tool='shell(git:*)'` plus explicit denies (`push`, `merge`, `reset`, `branch`, `tag`, `worktree`, `checkout`, `switch`, `clean`, `stash`), `--allow-tool='write(<the one conflicted file>)'` and `--add-dir` for the brief. Deny rules win over every allow.
- `shell(python:*)` allows any Python. When `Write-Output` was denied, Copilot re-printed a pytest summary with `python -c "print(...)"`. A re-printed line is not evidence: confirm that the real pytest step ran, or re-run it.
- Git `LF will be replaced by CRLF` warnings are normal on Windows; tell Copilot so, or a "stop on unexpected output" brief halts after the first commit.
- **One git command per shell call (verified 2026-11-30).** Copilot otherwise bundles the checks into one PowerShell script, which per-command allow rules deny; the merge is refused and `main` stays untouched.
- **Read-only review runs:** allow only the read commands (`--allow-tool 'shell(git diff)'`, `shell(git log)`, `shell(git show)`) and add `--deny-tool write`. Ask for every Blocker/Major finding in one pass and point the reviewer at `docs/reviews/` so fixed or accepted items are not re-reported.

## 6. Parallel Branches on the Same Module

- Two branches can each pass their own Audit and still break each other. Before merging parallel work on one module, merge both heads in a detached scratch worktree and run the full suite.
- Make expected test counts arithmetic (`base + new tests of A + new tests of B`); a green run with the wrong count is suspicious.
- If `main^{tree}` equals the tree of the audited trial merge, the measured result applies byte for byte; still re-run the Auditor after the real merge.
- After a rebase, compare `git range-diff old_base..old_head new_base..new_head`: unchanged commits show `=`, so the earlier review still covers them.
- A rebase brief states the exact expected conflict and its only allowed resolution; anything else aborts.

## 7. Review Practice That Converged

- Re-review only the delta plus the previous review; findings fell 3, 2, 1, 0 over four rounds of a concurrency rework.
- Withhold one finding you already know from the review prompt. An independent reviewer that finds it is evidence of real independence (two out of two times in this batch).
- Workers follow a precise fix specification literally, including its mistakes: one specification told the worker to mark all remaining futures failed, which discarded finished results. Have rework specifications for concurrency and exit paths pre-reviewed before dispatch.

## 8. NVIDIA Background Qualification

- `nvidia-nemotron/nvidia/nemotron-3-ultra-550b-a55b` qualified for read-only log synthesis: 5 of 5 planted expected findings, 161 s against a 15-minute deadline, snapshot hashes unchanged.
- It reported already fixed issues as open. Background briefs ask for `status: open | resolved | unknown` per finding, with evidence for `resolved`.
- Run the background agent in a snapshot folder outside the repository with the default-deny configuration of section 3; never send real model data or run logs to a cloud model.

## 9. Second Batch (2026-11-25): Twelve Task Branches, `agy`-First Reviews

Lessons from a larger single-lane batch (twelve task branches, up to three parallel DeepSeek workers, `agy` reviews, `copilot-git` merges, one NVIDIA log summary per wave).

- **Know which worker finished before auditing.** With several workers running, a wait loop returns as soon as any terminal finishes. Read the terminal address in the result (`hc get <t>` shows `"state":"finished"`) and audit that worktree only. One branch was audited while its worker was still writing, because the wrong terminal was assumed.
- **Workers cannot merge.** OpenCode workers have `python` and plain `git` commands but no `git merge`. When a task branch falls behind `main`, the CEO merges `main` into the task branch and resolves the conflict (in this batch almost always one-line exports in a package `__init__`). `copilot-git` stays on `main` and never resolves feature conflicts. The merge changes the branch `head` SHA, so Audit and Review must cover the new SHA before the branch is handed off.
- **Trial every merge first.** `git merge-tree --write-tree main feat/<x>` shows conflicts without touching any checkout. Give `copilot-git` a short merge task file (branch, exact SHA, expected conflicts, the files it may stage, the files it must never stage) and keep the allow/deny pattern of section 5.
- **Unexpected dirty files in the main checkout.** Files changed by the user (or another tool) outside the batch make the main checkout dirty, and `copilot-git` rejects a dirty checkout ([gate](COPILOT-GIT.md#2-handoff-prerequisites-before-merging)). Never stage, restore or stash them: stop and ask the user. Only with the user's explicit approval may a merge task file name those exact files as "leave as is", and only when `git merge-tree` shows the merge does not touch them.
- **Long log summaries:** `nvidia-mistral/mistralai/mistral-large-4-1t-a52b` returned usable summaries of long test and review logs when the log text was inlined in the prompt. Nemotron and Kimi timed out on the same long prompts. Keep the default-deny agent of section 3 and the `status: open | resolved | unknown` rule of section 8.
- **Quota exhaustion mid-task:** when a worker stops mid-task with uncommitted edits after exhausting its quota window, continue with `agy` effort `medium` (`gemini-4-hydrogen-medium` / `gemini-4-neon-medium` in `accept-edits` mode, [agy guide](AGY-GEMINI-OPUS.md#16-hydrogen-as-a-fallback-editor)) or Codex after checking `git status` in the worktree.
- **Auto-mode guards in Claude Code** block `git push`, branch deletion, some `git worktree remove` forms and `agy --dangerously-skip-permissions`. Do not work around them: ask the user, who can run the command with the `!` prefix.

## 10. `gemini-api` CLI on Windows

- **Persistent `GEMINI_API_KEY`:** Store via `[System.Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "<YOUR_GEMINI_API_KEY>", "User")` (or `gemini-api configure`) and reopen terminals so spawned agents/scripts inherit it. Never commit keys into repo files or `.agents/`.
- **Non-interactive execution:** Always pass `--no-interactive` in scripts and agent calls so `gemini-api` never blocks on TTY prompts; use `--dry-run` to validate requests without spending quota and `--output-format json` / `--jq` (or `--agent-mode`) for machine parsing.
- **20 MB inline limit:** `gemini-api analyze` / `transcribe` keep inline `--input` requests under 20 MB (base64 included, ~14 MB media); upload larger files first with `gemini-api files upload <path>` and pass `-i files/<id>`.
- **Separate pool & data safety:** `gemini-api` uses `GEMINI_API_KEY` quota (independent of `agy`), and AI Studio free-tier keys allow human review—never pass `.env*` secrets or proprietary/customer data unless using a paid/billing-enabled project. See [GEMINI-API-CLI.md](GEMINI-API-CLI.md).

## 11. Third Batch (2026-11-30): Sandbox and Sleep Failures

- `codex exec -s workspace-write` launched from a background shell could not start any process (`CryptUnprotectData failed`); running it with `--dangerously-bypass-approvals-and-sandbox` needs the user's approval.
- Modern Standby during `cargo test` makes timeout tests fail with huge elapsed times. Check Kernel-Power events 506/507 and keep the machine awake with `SetThreadExecutionState(ES_CONTINUOUS|ES_SYSTEM_REQUIRED)`; in PowerShell pass decimal `[uint32]2147483649` because hex `0x80000001` is a negative Int32 and the call fails.
- WindowsApps `pwsh.exe` can fail before command startup with `CreateProcessAsUserW failed: 5` (observed on 2026-12-17 even when Windows PowerShell was requested), while `cmd.exe` succeeds in the same cwd; distinguish this launcher token error from DPAPI `CryptUnprotectData failed` and verify a minimal read in `cmd.exe` before switching lanes.

## 12. Orca worktrees and the Obsidian memory vault

**Find the diff for one task.** From the project repository, run `git worktree list --porcelain`. In Orca, open **Non-Orca worktrees → Show** and select the path and branch assigned by AGM. In that worktree's terminal, use the base commit from the task (PowerShell):

```powershell
git rev-parse --show-toplevel
git status --short --branch --untracked-files=all
git rev-parse HEAD
git diff --stat "${baseSha}...HEAD"
```

Set `$baseSha` to the task's recorded base SHA before the last command. Compare it with Orca's diff base and compare `HEAD` with the commit under review. The three-dot diff covers committed changes; `git diff` and `git diff --cached` show unstaged and staged changes respectively. Untracked paths appear in `status`. If Orca shows a different checkout or base, use Git for this review. A clean diff or an idle tab does not mean a worker finished: check its terminal address with `hc get <address>`.

**Open the approved memory.** From the main checkout, confirm the path and branch (`git worktree list --porcelain`), then open its `.agents/memory` directory directly as an Obsidian vault. Under **Files and links**, disable **Use Wikilinks** for new notes shared with other editors. Put only `/.agents/memory/.obsidian/` in the local exclude file reported by `git rev-parse --path-format=absolute --git-path info/exclude` if the vault settings should stay local. This rule applies to untracked settings, not to files already in Git.

Check with `git check-ignore -v -- .agents/memory/.obsidian/workspace.json` and compare `git status --short --untracked-files=all` before and after opening the vault. Merely opening it should not add changes to the checkout. If settings are already tracked, leave them intact and follow the repository's policy. Never exclude `published/` to obtain a clean status. When you need a decision, pass its repo-relative path and section in `refs:`; a proposal still in a task worktree is not yet published on `main`.

## 13. Understand-Anything in a Worktree (2026-12-07)

- **Worktree redirect & secret isolation:** By default, `/understand` redirects output from a git worktree to the main checkout. When building in a worktree, set `UNDERSTAND_NO_WORKTREE_REDIRECT=1` and stop if the project root resolves to the main checkout (the main checkout may hold `.env` and data). A fresh worktree has no ignored files, so secrets and data cannot be sent to the model from there.
- **Non-interactive brief & Codex dispatch:** In non-interactive runs, the brief must say not to wait for the `.understandignore` confirmation or the `>100` files gate. In this project, the plugin was not registered as a Codex skill; Codex (`gpt-6.1-sol`, launched via OpenCode `hc run` in that historical batch) followed `~/.understand-anything-plugin/skills/understand/SKILL.md` read through shell commands, and spawned subagents.
- **Observed build & quota impact:** Result: 305 files, 25/25 batches, 1100 nodes, 3731 edges, 10 layers, `knowledge-graph.json` 1.4 MB, about 27 minutes, 0 validation errors, 16 orphan-node warnings. The committed `.ua/` files add about 64,700 lines to git. The run used a large share of the Codex 5-hour window (19% used before; 85% used after, which also includes one small formatting task).
- **GitNexus cleanup:** The project removed its GitNexus MCP config and docs; keep historical lesson logs.

## 14. Upgrading the AGM Daemon on Windows

- `agm daemon --bg` starts with `DETACHED_PROCESS`. A console child opens its own window unless it is spawned with `CREATE_NO_WINDOW`. AGM 0.11.4 and later apply that flag to console children. An older installed background daemon can still flash an `hc.exe` window on every tick until it is upgraded.
- Windows cannot overwrite a running `agm.exe`. Stop the daemon and close `agm tui` before running `cargo install`. Follow the [upgrade sequence](AGM-0.4.0-GUIDE.md#3-cài-đặt-hoặc-nâng-cấp).

## 15. Parallel Windows and WSL Lanes (`win` and `wsl`)

Two environments—Windows/herdr (`win`) and WSL `Ubuntu-D` (`wsl`)—can run `agy` and Codex concurrently because each keeps its own login and session home (Windows under `%USERPROFILE%`, WSL under the Linux `$HOME`). Keep roles separated by lane while sharing `.agents/memory/`.

<!-- harness:account-lanes:start -->
| Rule | Assignment | Scope |
|---|---|---|
| `agy-win` | `interactive-coordinator-co-arch-dev` | Windows/herdr (`agy` `win` pool): interactive **Opus** (`agy-3p` `claude-opus-5-5-high`) or **`agy` Orchestrator** (`gemini-pro-orchestrator-*`) coordinator per user request, Co-Arch, Argon harness advisor, and worktree dev sessions (`agy-gemini` + `agy-3p`) |
| `agy-wsl` | `independent-review` | Review the task, diff, callers and tests independently against the submitted SHA (`agy-gemini@wsl` + cross-family `agy-3p@wsl`) |
| `agy-3p` | `active-claude-pool-win-wsl` | Actively utilize both `agy-3p` (`win`) and `agy-3p@wsl` (`wsl`) independent Claude buckets (`claude-sonnet-5-5-medium`/`-high`, `claude-opus-5-5-medium`/`-high`) for mid/strong dev, cross-family review of Gemini/Codex code, and Opus coordination without draining Claude Code or leaving 5h/weekly windows idle |
| `codex-win` | `integrate-verify-optional-coord` | Integrate reviewed patches, verify Windows/CI/remote SHAs, write `BRANCHES.md` (`win`-only), and optionally coordinate 1-lane batches when requested or balancing quota |
| `codex-wsl` | `implement-linux-tests` | Implement scoped changes and run Linux tests in Ubuntu-D with a separate Cargo target per worktree |
| `cross-account-fallback` | `same-model-before-tier-drop` | When one environment exhausts quota, fall back to the other environment on the same model before shifting to the paired model family (`agy-gemini` / `agy-3p` / Codex) or Claude Code |
| `review-independence` | `model-family-not-account` | Switching accounts or environments never makes a reviewer independent; keep different-model and different-family rules (`agy-3p` Claude ↔ `agy-gemini` Gemini ↔ Codex) |
| `branches-writer` | `win-lane-only` | Only the Windows lane writes `BRANCHES.md` via `agm branch set`; WSL lanes report via `agm.exe send` |
| `shared-memory` | `shared-across-win-wsl` | Both environments share `.agents/memory/` (`published/` stays active CEO only; `inbox/` and handoffs work across lanes) |
<!-- harness:account-lanes:end -->

- **Calling WSL headless from Windows tools (2026-12-14):** use `wsl -d Ubuntu-D --exec bash <script> <args>` from PowerShell. Plain `wsl -- …` sends arguments through a shell that strips `\` from Windows paths; Git Bash rewrites `/mnt/d/…` to `C:/Program Files/Git/mnt/d/…` (set `MSYS_NO_PATHCONV=1` if you must use it); a non-login `bash` lacks `~/.local/bin` and `/snap/bin`, so the script must set `PATH`. Inside WSL, convert Windows paths with `wslpath -u`. The shared wrapper is [scripts/wsl_agent.sh](../scripts/wsl_agent.sh) (read-only Codex/`agy` readings, used by `academic` and `learning`); set `AGM_TASK` (pass `WSLENV=AGM_TASK/u` from PowerShell) to record each run via [scripts/agm_run.sh](../scripts/agm_run.sh) (`agm run start` needs `--worktree` and `--prompt`/`--prompt-file`).
- **Launching WSL from Windows** · Use [AGM account routing](AGM-TEAM.md). The 0.12.0 trial used `agm spawn bash --account wsl` with separate Codex and Agy scripts. Each reported its hc terminal ID, account and Linux cwd.
- **Shared git worktrees across OS boundaries:** Enable `git config worktree.useRelativePaths true` (requires Git 2.48+ on both Windows and WSL) so worktree `.git` files do not hardcode `D:/...` paths that Linux Git cannot resolve. In WSL on `/mnt/*`, set `git config core.fileMode false`. Never let both lanes edit the same worktree concurrently.
- **Cross-OS file locks do not interlock:** Windows and WSL OS locks on `/mnt/*` do not block each other. Only the `win` lane writes `BRANCHES.md` via `agm branch set`; a WSL lane sends a short report to the manager via `agm.exe send` (Windows interop).
- **Rust builds in WSL:** Set `CARGO_TARGET_DIR="$HOME/targets/$TASK_ID"` on the Linux filesystem. Building directly under `/mnt/d/...` is slow over 9P and collides with Windows `target/`.
- **Paths, line endings, and `file:///` links:** Translate `D:\...` ↔ `/mnt/d/...` when handing off tasks, keep LF line endings on harness docs, and strip both Windows and Linux `file:///` links from review output before committing.
- **Sharing skills with WSL `agy`:** Register the shared Windows skill folders in WSL via `~/.gemini/config/skills.json` pointing at `/mnt/d/.harnessing/...`. If WSL `agy` is installed via `snap`, its App Data lives under `~/snap/antigravity-cli/common/.gemini/antigravity-cli/` (place `skills.json` under `~/snap/antigravity-cli/common/.gemini/config/skills.json` as well).
- **Tracking with AGM 0.12.0** · The Windows daemon tracks configured WSL sources. Use `agm quota --account wsl` and `agm cost --by account`. Keep any separate Linux test database in its own `AGM_HOME`.
