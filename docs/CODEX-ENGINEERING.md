# Codex Guide — Senior Engineering & Verification

> **Verified Active Defaults (2026-12-17):** Both Windows (`codex-cli 0.178.0`) and WSL `Ubuntu-D` (`codex-cli 0.177.3`) default to **`gpt-6.3-astra`** in `~/.codex/config.toml` (listed as `openai/gpt-6.3-astra` in [harness routing](OPENCODE-WORKERS-REVIEWER.md); legacy `openai/gpt-6.1-sol` and `openai/gpt-6.2-sol` remain in `EXTRA_MODELS`). Always run native Codex CLI (`wsl_agent.sh` on WSL or interactive `codex` on Windows)—do **not** route Codex through OpenCode (`openai/*`).

## 1. When to Use Codex (and When NOT To)

| Use Codex (`openai/gpt-6.3-astra`) | Do Not Use Codex (offload elsewhere) |
|---|---|
| **Hard engineering:** complex logic, multi-file refactors, DB migrations, performance tuning | **Mechanical 1–2 file tasks with tests:** `worker-fast` uses [OpenCode Free-Only first](OPENCODE-WORKERS-REVIEWER.md#dispatch-with-opencode-free) for qualified edits |
| **Debugging after 2 failed attempts** by `worker-fast` / `worker-mid` | **Audit & lint/CI gating:** scripts/CI; approved free/local LLM only when needed |
| **Complex logic cross-reviews** (second opinion / cross-family fallback when Gemini or `agy-3p`/Claude authored code) when `agm quota` has headroom | **Routine Reviewer:** `agy-gemini@wsl` (`gemini-4-hydrogen-high` / `gemini-4-neon-high`) for non-Gemini diffs, or cross-family **`agy-3p@wsl`** (`claude-sonnet-5-5-high` / `claude-opus-5-5-high`) for Gemini-authored diffs (Hydrogen and Neon are both Gemini family); read-only native Codex (`scripts/wsl_agent.sh codex`) is the cross-family fallback when `agy` is unavailable. |
| **Integration, Windows verification & optional 1-lane coordination** when requested by the user or balancing quota | **Coordinator when Opus or `agy` Orchestrator is active:** the user-selected Opus / `agy` Orchestrator coordinates and publishes `.agents/memory/published/` |
| — | **Final reports `.agents/reports/<ID>.md`:** use `gemini-4-hydrogen-low` |

## 2. Two Ways to Run Native Codex

1. **Headless WSL `Ubuntu-D` via [`scripts/wsl_agent.sh`](../scripts/wsl_agent.sh) (primary headless path):**
   ```powershell
   # Implementation (default `secrets` profile via codex_profiles.py; never add -s/--sandbox):
   wsl -d Ubuntu-D --exec bash /mnt/d/.harnessing/agent-tutorial/scripts/wsl_agent.sh codex-impl <workdir> <brief-file> <report-file> gpt-6.3-astra [extra-dir...]

   # Read-only check/review (`-p review` profile + isolated brief staging):
   wsl -d Ubuntu-D --exec bash /mnt/d/.harnessing/agent-tutorial/scripts/wsl_agent.sh codex <brief-dir> <out-file> gpt-6.3-astra
   ```
   Routing tables denote the model as `openai/gpt-6.3-astra`, whereas native `codex exec -m` expects `gpt-6.3-astra` (`wsl_agent.sh` strips a leading `openai/` prefix automatically).
2. **Interactive Windows Codex CLI (`codex` in `herdr-core`, e.g., `codex-mgr` or `t1cq`):**
   - Launch in `herdr-core` for Windows-native verification, integration, or user-requested single-lane management (`agm manage <terminal>`).
   - Codex High requests `agm rotate <own-terminal>` at 50% context used (40% for context-heavy work); AGM also applies `interactive_ctx_rotate` to idle managed sessions. See [Context Rotation](CONTEXT-ROTATION.md).
   - Select skills for the active role from [Skill Routing](SKILL-ROUTING.md) rather than loading a fixed startup bundle.

### Why Not Run Codex via OpenCode (`openai/*`)

Under **strict OpenCode Free-Only**, `opencode run --standalone -m openai/...` is **removed from dispatch and automatic fallback** (even when Windows headless hits `CryptUnprotectData failed` or a second OpenAI account has spare quota):
- **No OS secret-deny sandbox:** OpenCode filters LLM tool permissions only; shell subprocesses can still read `~/.ssh`, `~/.codex/auth.json`, and `AppData`, bypassing [`codex_profiles.py`](../scripts/codex_profiles.py) (`bwrap` `secrets`/`review`).
- **`agm quota` blind spot & untracked accounts:** OpenCode `openai/*` usage is not recorded in `opencode.db`, only surfaces later if Codex CLI writes `rate_limits` for the same account, and cannot be tracked separately for `"OpenAI 2"`.
- **Machine-wide credential race:** `opencode auth switch` mutates the single global active credential in `opencode.db`, making parallel sessions unsafe.
- **Headless runtime friction:** Non-interactive `opencode run` auto-rejects `ask` permissions (compound commands like `cd X && ...`), has no Linux binary in `Ubuntu-D`, and lacks `wsl_agent.sh`'s `INCOMPLETE` (`approval request failed`) guard.

If neither WSL `wsl_agent.sh` nor interactive Windows `codex` can execute a Windows-only task, report **`BLOCKED`** to the coordinator/user instead of routing `openai/*` through OpenCode.

## 3. Controlling ChatGPT 5h / 7d Quota (Balanced Multi-Pool)

- Check quota across both environments before heavy waves:
  ```powershell
  agm quota --refresh
  agm quota --account wsl --refresh
  ```
- **Multi-pool balancing rule:** Filter candidates by permissions, OS (`win`/`wsl`), SNC tier, and cross-family independence first; for each real account take the lowest `% LEFT` across applicable windows (stale/missing data = unknown; never double-count clients sharing an account):
  - **Under 30% left:** proactively shift new mid/strong work to the **other Codex lane** (`win` ↔ `wsl`) if it uses a separate account with headroom, or to **`agy-gemini`** (`gemini-4-hydrogen-medium` / `gemini-4-neon-medium`) / **`agy-3p`** (`claude-sonnet-5-5-medium` / `claude-opus-5-5-medium`).
  - **Under 20% left:** reserve remaining Codex quota strictly for genuine blockers.
  - Shifting coding/review work for quota balance never transfers CEO `.agents/memory/published/` publishing rights.
- **Quota exhausted on both Codex accounts:** route mid/strong tasks to `agy-gemini` and `agy-3p` (`--mode accept-edits --sandbox`), and narrow leaf tasks (`SNC 0–1`, `C = 0`) to OpenCode Free (`opencode/deepseek-v4.1-flash-free`). Never fall back to unapproved pay-as-you-go APIs or `opencode run -m openai/*`.

### Switching OpenAI Accounts in OpenCode (v2.4.2)

*(Archived/Ad-Hoc Manual Reference Only — **excluded from default dispatch and automatic fallback** under strict OpenCode Free-Only. Require explicit user approval before any ad-hoc manual OAuth exception; never auto-switch accounts, never resume history across accounts, and never use a pay-as-you-go API key.)*

Verified on Windows (`opencode v2.4.2`) across two stored OpenAI accounts (`"OpenAI"` and `"OpenAI 2"`):

1. Inspect configured credentials and switch the active OpenAI account:
   ```powershell
   opencode auth list
   opencode auth switch openai "OpenAI 2"
   ```
2. Continue the same OpenCode session across account switches using `-c` (or `-s <session-id>`) with `--standalone` and closed stdin (`$null |`):
   ```powershell
   opencode auth switch openai "OpenAI 2"
   $null | opencode run --standalone -m openai/gpt-6.1-sol "<task prompt>"

   opencode auth switch openai "OpenAI"
   $null | opencode run --standalone -c -m openai/gpt-6.1-sol "<follow-up prompt>"
   ```
   Conversation history lives in `opencode.db` and remains intact after switching accounts.

Operational limits to respect:
- **Global state, not per-session:** `opencode auth switch` flips the machine-wide active `openai` credential in `opencode.db`. Do not switch mid-flight while another concurrent OpenCode session expects the previous OpenAI account.
- **No active marker in `auth list`:** `opencode auth list` prints `stored` for every account without marking which one is active; rely on an explicit `opencode auth switch` exiting `0` before launching a run.
- **No automatic failover:** OpenCode CLI has no built-in auto-switch on `429` or quota exhaustion. Any retry/failover loop in scripts must explicitly call `opencode auth switch` between attempts (exit-code/output handling on `429` is not automatically handled by `opencode` or `agm`).
- **TUI and shared background service unverified:** switching was verified across sequential `--standalone` `opencode run` calls, not while an interactive TUI or shared background `opencode service` session is already open.

## 4. Shared Context, Memory & Ponytail Policy

- **Trace impact:** find the symbol, callers and tests at the reviewed SHA. Use UA as an optional index for unfamiliar flows; a missing edge is not proof of no callers. Never write `.ua/` from a worker worktree.
- **Shared Memory permissions (`Propose, write task findings`):** Read `.agents/memory/published/` as canonical truth. Write task-level findings to `.agents/log/<ID>.md` and cross-task proposals to `.agents/memory/inbox/<ID>-codex.md`—never edit `.agents/memory/published/` directly. Do not forward raw chat history; use standardized short reports.
- **Workflow by work type:** feature logic uses `test-driven-development`; unresolved bugs use `systematic-debugging`; fixes from review use `receiving-code-review`. Add an appropriate domain skill, such as `rust-best-practices`, and preserve final `verification-before-completion`. One workflow plus one domain is a default, not a hard count limit.
- **Review responsibilities:** managers arrange the existing independent review with `requesting-code-review`; reviewers use `code-review` and domain knowledge. Resolve actual installed IDs/paths in `skill_refs`; a plugin available to Codex is not automatically available to OpenCode.
- **Ponytail (`full` for development/review, `off` / `lite` for design/planning; never `ultra` by default):**
  - **Codex Reviewer:** Ponytail supplements complexity/reuse checks per [ESLINT-CI-GUARDRAILS.md](ESLINT-CI-GUARDRAILS.md#21-mandatory-code-hygiene--minimal-tryexcept-contract) and [Function Naming Conventions](ESLINT-CI-GUARDRAILS.md#22-function-naming-conventions-all-languages). Flag unnecessary `try/except` in domain logic or tests, blind `except Exception`, dead branches, speculative single-use wrappers, and vague/non-English/inconsistent function names. Invoke `ponytail-review` only when available and useful; it does not replace `code-review` or add another mandatory review stage.
  - **Codex Developer:** Keep changes complete and targeted; keep `try/except` strictly at core boundaries (use precondition checks / `.get()` / `pytest.raises` elsewhere), name functions with clear English action verbs following the language case convention without repeating class/module context, reuse existing helpers, and avoid defensive bloat without dropping the selected workflow, domain constraints or verification.

## 5. Worktree & Git Discipline

- When acting as an engineering worker in a worktree: edit only files listed in `.agents/tasks/<ID>.md`, log steps in `.agents/log/<ID>.md`, prefix commits with `<ID>:`, never touch `BRANCHES.md`, `.agents/memory/published/`, or `.ua/`, and never merge/push.
- When acting as manager (single-lane): do not edit worker code directly; check `agm inbox --json`, escalate worker models after 2 failures, verify `git status` / `git diff --stat`, update `BRANCHES.md` via `agm branch set` (when used), and hand off branch + final SHA to `copilot-git` via `agm send copilot-git --type ASSIGN --task <ID> ...`.
- Like Claude, interactive Codex sessions are **never auto-killed by `agm`**—only the user (TTY + `y`) can stop them.

## 6. Headless Verification with Codex

In Bash, run headless `codex exec` with `< /dev/null`. With stdin left open, it prints `Reading additional input from stdin...` and waits until the timeout.

For a read-only verification round on WSL, use [`scripts/wsl_agent.sh`](../scripts/wsl_agent.sh) `codex` (which applies `-p review` and `-o <file>` outside the worktree; **never** combine `-p` with `-s`/`--sandbox`). On interactive Windows runs, instruct Codex to make no edits and run no state-changing Git or Cargo commands, then confirm `git status --porcelain` is clean.

## 7. Parallel Windows (`win`) and WSL (`wsl`) Lanes

Codex can run on both Windows (`win`, personal account) and WSL `Ubuntu-D` (`wsl`, school account) without colliding on login state, while sharing `.agents/memory/` across both environments (no hard data-boundary split is required between the two Codex accounts).

- **Role split by environment (`harness:account-lanes` in [WINDOWS-AGENT-RUNTIME.md](WINDOWS-AGENT-RUNTIME.md#15-parallel-windows-and-wsl-lanes-win-and-wsl)):**
  - **Lane `win`** · Integrate patches, verify Windows/remote SHAs/CI, maintain `BRANCHES.md` (`win`-only), and coordinate single-lane batches when requested by the user or balancing quota.
  - **Lane `wsl`** · Implement scoped changes with [`wsl_agent.sh codex-impl`](../scripts/wsl_agent.sh) (`default_permissions = "secrets"`) and run Linux tests in Ubuntu-D. Use a separate build directory for each worktree.
- **Same-model fallback and review independence:** If one environment's Codex quota runs low, shift new work to the other environment on `openai/gpt-6.3-astra` before shifting mid/strong tasks to `agy-gemini` (`gemini-4-hydrogen-medium` / `gemini-4-neon-medium`) or `agy-3p` (`claude-sonnet-5-5-medium` / `claude-opus-5-5-medium`). Codex on `win` and Codex on `wsl` are still the **same model family**—switching environments never satisfies a cross-family review requirement.
- **Linux sandbox** · Headless WSL runs use [`codex_profiles.py`](../scripts/codex_profiles.py) (`default_permissions = "secrets"` for writes, `-p review` for read-only)—never pass `-s` or `--sandbox` on WSL because doing so reverts Codex to legacy mode and exposes secrets. Keep skills and paths local to each environment.
- **Quota tracking** · AGM 0.12.0 reports `codex` on Windows and `codex@wsl` for the configured WSL account. Keep one daemon per database.

## 8. Known `codex exec` Errors on WSL (`Ubuntu-D`)

Seen on 2026-12-16/17 with `codex-cli 0.177.3` (WSL) and `0.178.0` (Windows). Every `codex exec` run below exited `0`, so read the report: exit `0` does not mean every step happened.

| Symptom in the log | Cause | What to do |
|---|---|---|
| `This thread is configured to ask a human for approval. codex exec … immediately rejects approval requests`; later `approval request failed` | `approval: on-request`, but `exec` has nobody to ask, so every request to write outside `-C <workdir>` is rejected. Codex still exits `0` and lists the skipped step in its report | Pass `--add-dir <dir>` for each extra folder Codex must write (for example a `specs/` folder next to the workdir). Prefer this to `approval_policy="never"`, because the sandbox then opens only the folders you list |
| `Codex could not find bubblewrap on PATH … will use the bundled bubblewrap` | The `bubblewrap` package is not installed in Ubuntu-D | Harmless: the bundled copy sandboxes correctly. To silence it, the user runs `sudo apt install bubblewrap` (agents do not install software) |
| `Reading additional input from stdin...` | stdin left open | Add `< /dev/null` ([§6](#6-headless-verification-with-codex)) |
| Many more tests skipped than on Windows (36 against 7) | The sandbox on `/mnt/d` cannot make symlinks or FIFOs, and cannot call `wsl.exe` | **Not a pass** (`required-check-skips = fail`). Re-run the full suite on Windows, record real pass/skip counts, and keep Linux evidence for Linux-specific tests |
| Every command fails when started with cwd = `$HOME` | bwrap: `~/.aws` is a symlink to the C: drive inside a writable root | Start Codex with `-C <project>`, never from `$HOME` |
| Secrets readable despite a permission profile | `-p <profile>` combined with `-s`/`--sandbox`: the legacy sandbox mode wins | Never pass `-s` or `--sandbox` on WSL. Profiles are managed by [`codex_profiles.py`](../scripts/codex_profiles.py) (`status`, `check`) |
| Windows `pwsh.exe` `CreateProcessAsUserW failed: 5` or `codex --version` arg0 PATH alias warning | WindowsApps `pwsh.exe` launcher fails in restricted token (even when Windows PowerShell is requested) while `cmd.exe` succeeds; arg0 alias warning is non-fatal | Distinguish from DPAPI `CryptUnprotectData failed`; verify real executable & minimal read command in `cmd.exe` before switching lanes, and never treat `--version` alone as tool readiness |

Use the `codex-impl` mode of [`wsl_agent.sh`](../scripts/wsl_agent.sh), which closes the WSL traps above: default `secrets` profile only, `< /dev/null`, one `--add-dir` per extra folder, refuses `$HOME` as workdir and pre-existing `-o` files, strips a leading `openai/` prefix automatically, reports `INCOMPLETE` (exit `1`) when the log shows `approval request failed`, and calls `agm_finish` only after final verification:

```powershell
wsl -d Ubuntu-D --exec bash /mnt/d/.harnessing/agent-tutorial/scripts/wsl_agent.sh codex-impl <workdir> <brief-file> <report-file> gpt-6.3-astra <extra-dir>...
```

The final report goes to `<report-file>` and the full transcript to `<report-file>.log`; the report must end with a `Khuyến nghị:` line. Default timeout 5400 s (`WSL_AGENT_TIMEOUT`).

**Friction for the Ratchet:** each failed `codex-impl` run appends one line `- friction: <slug> exit=<n> model=<m> brief=<file> ts=<UTC>` so that `templates/ratchet_report.py --logs` counts recurring Codex failures. Slugs: `codex-timeout` (exit 124), `codex-usage-limit` (quota reached: move the task to another lane or pool, not a code defect), `codex-exit-nonzero`, `codex-approval-rejected`, `codex-no-verdict`. The line goes to `WSL_AGENT_TASK_LOG` if set; else to `<workdir>/.agents/log/$AGM_TASK.md` when `AGM_TASK` is set and that folder already exists; else to `friction.log` next to the report. The script never creates folders in the workdir (it may be a public repository) and never copies raw output into the line. Windows-only failures (`CryptUnprotectData`, `CreateProcessAsUserW`) do not pass through this script: record them by hand as `friction: win-dpapi` / `friction: win-createprocess` in the task log.
Pass the native CLI model slug (`gpt-6.3-astra`, or `openai/gpt-6.3-astra` which `wsl_agent.sh` strips automatically). After the run, read the end of the log (Codex's own report, including any "steps I could not do" list) and the diff, then re-verify on Windows.

