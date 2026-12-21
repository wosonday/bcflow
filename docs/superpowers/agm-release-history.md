# `agm` Release History Archive (`0.4.0` → `0.11.4`)

> Archived changelog and historical design context split out of [docs/AGM-0.4.0-GUIDE.md](../../docs/AGM-0.4.0-GUIDE.md) so the operational guide stays concise and focused on `agm 0.12.0`.

## `0.4.0` – `0.4.1` (Phase 1: `agm branch`, `agm mcp`, Ready Guard)

- Introduced synchronous stdio JSON-RPC `agm mcp` (originally 7 tools; `Caller::Agent` only, no `kill`/`interrupt`/`manage`/`cleanup`/`reply`/`done`) and `agm branch get|set`.
- Original `0.4.0–0.9.0` lock used directory `.agents/.runtime/locks/branches` with 60 s stale reclaim and 30 s wait timeout (**replaced in `0.10.2` by OS file lock `branches.lock`**).
- `0.4.1` added the `status: ready` review commit guard (`review=.agents/reviews/<ID>-<n>.md@<sha>`, committed at HEAD, mentioning 7-char SHA, no edits outside `.agents/` since `<sha>`).

## `0.5.0` – `0.7.0` (Phase 2 & 3: Approvals, Workflows, Skills over MCP, Provider Hard Block)

- **`0.5.0` (schema v5):** Added `approval_grants`, `[policy].delegated_actions`, `agm approval add|revoke|ls|check`, `agm_approval_check` MCP tool, and `interactive_ctx_warn` / `interactive_ctx_rotate`.
- **`0.6.0` (schema v6):** Added durable `agm workflow` (`task_runs`, 0-token gate, automatic tier escalation after 2 failures, `agm_workflow_submit`/`agm_workflow_status`) and `agm log --grep`.
- **`0.6.1`:** Added `agm sys --check`, `[policy].spawn_max_ram_pct` / `spawn_warn_cpu_pct` / `spawn_min_free_disk_gb`, and `sysinfo`-based process-tree termination refusing trees containing Claude Code or Codex.
- **`0.7.0`:** Added Skills over MCP (`resources/list|read`, `skill://`, `agm skills ls|resolve`), role-filtered MCP (`agm mcp --role`), TUI `workflows` panel, and `agm budget set provider:... --action block`.

## `0.8.0` – `0.9.0` (Phase 4 & Headless Runs)

- **`0.8.0`–`0.8.1` (schema v7/v8):** Added `[workflow].gate_shell`, `[workflow].update_branches`, `[workflow].auto_resume = "answered"`, `[workflow].regate_after_docs` (**deprecated in `0.10.3`**), FTS5 trigram index for `agm log --grep`, built-in skills (`agm-worker-protocol`, `agm-reviewer-protocol`, `agm-branch-ready-protocol`), MCP `prompts`, percent-decoding in `skill://`, Linux `pidfd` termination, and `skills:`/`skill_refs:` check on submit.
- **`0.9.0` (schema v9):** Added `agm run` (`headless_runs`), English message kinds (`ASSIGN|REPORT|ERROR|QUESTION|BLOCKED|PASS|FAIL`), `[tui].messages_max_age_h`, and `agm messages prune`.

## `0.10.0` – `0.10.3` (Multi-Language Gates, OS File Lock, TLA+ Models)

- **`0.10.0`–`0.10.1` (schema v10/v11):** Extended `block_lint_bypass` from JS/TS to Python (`setup.cfg`/`tox.ini`) and Rust (multiline `#[allow]`/`#[expect]`), added `files_allowed` enforcement, `[workflow].strict_brief`, `[branches].require_verdict`, and workflow `audit_receipts`.
- **`0.10.2`:** Replaced 60 s directory lock with `File::try_lock` OS file lock (`branches.lock`, instant 0 s kernel release on crash) and PID+counter atomic temp files (`BRANCHES.md.tmp-<pid>-<n>`).
- **`0.10.3` (schema v12):** Added `retire_pending`, `gate_sha` (replacing deprecated `regate_after_docs`), `agm workflow resume --extra-round`, `[policy].spawn_wait_max_min`, `waiting_idle` notices, and verified 3 TLA+/TLC models in `agmag/docs/tla/` (`BranchesFileLock`, `WorkflowLifecycle`, `ManagedRotation`).

## `0.11.0` – `0.11.4` (Lane Receipts, Skill Scoping, Daemon Lifecycle, Quota Retirement)

- **`0.11.0`:** Added `[policy].block_on_stale_quota`, auto-JSON pipe output for `agm run ls|show`, and built-in Rust `agm ratchet report`.
- **`0.11.1` (schema v13):** Added `lane_receipts`, CLI-only `agm gate run`, `[branches].require_lane_receipt`, protection of `.mypy.ini` / `pyrightconfig.json`, and multi-language auto-detection in `scripts/agm-run.sh`.
- **`0.11.2`:** Added `agm mcp --skills a,b`, `[workflow].max_brief_skills` (default `3`), unified `agm daemon --bg|status|stop` lifecycle (`daemon.lock`, `daemon.pid`, `daemon.stop`, `daemon.log`), and hardened runner rollback.
- **`0.11.3` (schema v14):** Added persisted daemon interval (`daemon.json`), `agm daemon restart`, `[policy].provider_wait_max_min`, and NUL-delimited restore safety checks.
- **`0.11.4`:** Added `CREATE_NO_WINDOW` for Windows child processes, `[policy].quota_retire_days`, `agm quota forget <provider>`, `retired_budget` and `agy_bucket` inbox alerts.
