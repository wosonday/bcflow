# agm Phase 2 — durable workflow engine, deterministic gate, `agm log --grep` — design

Status: shipped in **agm 0.6.0**. This design records the decisions of 2026-11-30; see the [workflow guide](../../../docs/AGM-0.4.0-GUIDE.md#102-agm-workflow-engine-bền-vững-trong-daemon-060) for usage.
Phase 1 shipped as [0.4.0](../../../docs/AGM-0.4.0-GUIDE.md); 0.4.1 and 0.5.0 added the review guard, `agm_approval_check`, schema v5
(`approval_grants`) and the `interactive_ctx_*` thresholds (see `CHANGELOG.md`).
Implementation plan in the `agmag` source repository: `docs/superpowers/plans/2026-11-30-agm-phase2-workflow-plan.md`.

## Open questions for the user (defaults are already chosen; the plan implements the defaults)

1. **Retiring superseded workers.** When a worker is replaced (tier escalation, re-spawn, task ready) its terminal
   would otherwise keep counting against `[policy].max_workers`. Default: `[workflow].retire_workers = true` — the
   engine stops the old terminal **only if its app is `opencode`**, through `actions::kill` with
   `Caller::Agent(Some("agm-workflow"))`, so `actions::authorize` still decides. Claude Code, Codex and unknown apps
   are never passed to `kill` at all. Set `false` to never stop anything.
2. **Tier vocabulary.** Default: canonical tiers `fast | mid | strong` (what `.agents/tasks/*.md` in this repo use);
   the Vietnamese values `nhanh | vừa | mạnh` and `low | medium | high` are accepted as aliases on input.
3. **Uncommitted changes fail the gate.** Default: yes — step 0 of the gate is `Git::is_clean(worktree)`; a dirty
   worktree is a gate failure ("commit your work") and counts towards escalation.
4. **Leaving `paused`.** Default: only `agm workflow resume <ID>` (or the MCP-less CLI) moves a paused run on; the
   engine does not auto-resume when the blocked inbox item is resolved.

## Changes from the original proposal

| Upgrade spec says | This design | Why |
|---|---|---|
| Schema **v4**, `src/store/schema_v4.sql` | Schema **v6**, `src/store/schema_v6.sql`, `SCHEMA_VERSION = 6` | v4 = `sessions.effort` (0.3.0), v5 = `approval_grants` (0.5.0) — see `Store::initialize` in `src/store/mod.rs` |
| Target v0.3.0 | **0.6.0** | 0.3.x–0.5.0 already released |
| `tier` values `nhanh/vừa/mạnh` | stored as `fast/mid/strong`, aliases accepted | repo task files use `tier: mid` |
| `task_id` ≤ 27 chars | `[a-z0-9_-]{1,24}` | engine terminal names `wf-<task>-<w\|r\|d><n>` must pass `actions::valid_name` (≤ 32) |
| `task_runs` has 16 columns | + `task_file, base_sha, tier_failures, review_rounds, paused_from, stage_terminal, spawn_role, spawn_name, spawn_seq, brief_extra, msg_seen_id, stage_ms`; `gate_cmd` is NOT NULL | needed for restart safety, escalation counting and message watermarks |
| `workflow::tick` is a free function | `workflow::Engine::tick(&mut self, …)` | the engine owns in-memory gate jobs (background threads); everything else is in the DB |
| `daemon_loop` in the lib | it lives in `src/ops.rs` (binary crate) | code reality; the engine is in the lib and is wired there |
| Gate checks the diff for `eslint-disable` etc. in all files | only JS/TS sources (`*.ts *.tsx *.js *.jsx *.mjs *.cjs *.mts *.cts`) + any change to `eslint.config.*` / `.eslintrc*` | same rule as `docs/ESLINT-CI-GUARDRAILS.md` §4–5; Markdown that mentions the words is not a bypass |
| `agm log --grep` via `LIKE` / FTS5, `actions` + `task_runs.last_error` | `LIKE` only (no FTS5) over `actions`, `messages` and `task_runs.last_error`; "< 2 ms" is a release-build target, the test uses a generous bound | `LIKE` on these small tables is fast enough; `--task`/`--kind` naturally match messages |
| MCP `agm_workflow_submit` / `agm_workflow_status` (listed in §3.1) | added in Phase 2; `agm_workflow_submit` refuses callers whose terminal role is `worker` (same rule as `branches::ensure_writer`) | Phase 3 generalises this into role-filtered MCP |
| Resume only (`agm workflow resume`) | `agm workflow submit \| ls \| show \| resume \| cancel` | an operator needs to see and stop runs; `cancel` never kills |
| Gate on `verify:` of the task file | precedence `--gate` > task-file `gate:` > task-file `verify:` > `[workflow].default_gate`, and every gate segment's program must be on `PATH` at submit time | `verify:` is often prose ("Run the project's Markdown checks…"); running prose would burn six worker spawns before failing |

Deferred to **Phase 2b** (not in this plan): selectable gate shell (`pwsh`), auto-update of `BRANCHES.md` on `ready`,
re-running the gate after the docs stage, FTS5 search, auto-resume of `paused`.

## Goals

1. `agm.db` holds one durable row per workflow run (`task_runs`); the daemon advances every run each cycle.
2. Deterministic gate with **0 LLM tokens**: clean-worktree check, lint-bypass diff check, then the gate command; a
   reviewer is spawned only after the gate passes.
3. Fan-out: every `queued` run may spawn in the same cycle until `[policy].max_workers` live `role=worker`
   terminals exist.
4. Two gate failures at the same tier → automatic escalation `fast → mid → strong`; two failures at `strong` →
   `needs_attention` + inbox, never more spawns.
5. Restart safety: a daemon restart (or crash at any point) never spawns a second terminal for the same step.
6. Human interrupt: a blocked worker or a `HỎI`/`CHẶN` message pauses the run; nothing is spawned or sent until
   `agm workflow resume`.
7. `agm policy off` stops the engine completely (no spawn, no gate, no state change).
8. `agm log --grep/--task/--kind` searches history without scanning session logs.

Non-goals: no `tokio`/async, no new crate, no automatic merge/push, no change to `BRANCHES.md`, no kill or
interrupt of Claude Code/Codex sessions ever, no new MCP tool that kills/interrupts/cleans up.

## Hard rules (every task must keep these)

- Crate stays synchronous; background work uses `std::thread` + `std::sync::mpsc` exactly like
  `agy_quota::AgyQuotaPoller`. No new dependency (`Cargo.toml` `[dependencies]` unchanged).
- `cargo test --offline` and `cargo clippy --all-targets -- -D warnings` pass after every task (also run
  `cargo fmt --check`).
- The engine stops terminals only through `actions::kill(store, hc, &Caller::Agent(Some(WORKFLOW_ACTOR.into())), …)`
  and only after it has checked `TerminalRow.app == Some("opencode")`. It never calls `Hc::kill`/`Hc::interrupt`
  directly and never calls `actions::interrupt`. `src/workflow/*.rs` must not contain `Caller::User`.
- `src/mcp.rs` still never builds `Caller::User`.
- Config stays backward compatible: `Config.workflow` is `#[serde(default)]`; `WorkflowCfg` is
  `#[serde(default, deny_unknown_fields)]`. A `providers.toml` without `[workflow]` loads unchanged.
- Migration is forward-only and runs inside the existing `BEGIN IMMEDIATE` block of `Store::initialize`.
- Line endings: new files LF. When editing a file keep its committed line endings — `src/main.rs`, `src/tui.rs` and
  `CHANGELOG.md` are committed **CRLF**, everything else touched here is LF (`git ls-files --eol <file>`).

## Architecture

```text
src/config.rs           + WorkflowCfg ([workflow] in providers.toml)
src/store/schema_v6.sql   task_runs table + log indexes
src/store/mod.rs          SCHEMA_VERSION = 6, `if version < 6` migration step
src/store/workflow.rs     TaskRun row type + CRUD + CAS update + message watermark queries
src/git.rs                Git trait: + rev_parse, current_branch, worktree_add, diff_since (default bodies bail)
src/workflow/mod.rs       pub use; constants (WORKFLOW_ACTOR, states)
src/workflow/meta.rs      Tier, task-file parsing, task-id validation, gate splitting/preflight, names, briefs
src/workflow/gate.rs      lint-bypass diff scan, GateJob/GateOutcome/GateExec, ShellGate (thread + timeout)
src/workflow/engine.rs    submit/list/resume/cancel + Engine::tick state machine
src/history.rs            agm log search (actions + messages + task_runs.last_error)
src/ops.rs                daemon_loop: engine tick after rotation::tick; CLI glue for `agm workflow`
src/main.rs               Cmd::Workflow, Cmd::Log extended
src/mcp.rs                agm_workflow_submit, agm_workflow_status
src/actions.rs            normalize_done_source accepts "workflow"
```

## Configuration (`~/.agmag/providers.toml`)

```toml
[workflow]
fast_template = "worker-fast"      # tier → hc template
mid_template = "worker-mid"
strong_template = "worker-strong"
reviewer_template = "reviewer"     # "" = no review stage
docs_template = ""                 # "" = no docs stage (default)
default_gate = ""                  # "" = none; used only when the task has no gate:/verify:
block_lint_bypass = true
retire_workers = true
max_review_rounds = 3              # CHƯA ĐẠT verdicts before needs_attention (>= 1)
stage_timeout_min = 120            # working / reviewing / docs_updating (>= 1)
gate_timeout_min = 30              # one gate run (>= 1)
worktree_root = ""                 # "" = <parent of repo>/<repo dir name>.wt
```

```rust
#[derive(Deserialize, Debug, Clone, PartialEq)]
#[serde(default, deny_unknown_fields)]
pub struct WorkflowCfg {
    pub fast_template: String, pub mid_template: String, pub strong_template: String,
    pub reviewer_template: String, pub docs_template: String, pub default_gate: String,
    pub block_lint_bypass: bool, pub retire_workers: bool,
    pub max_review_rounds: u32, pub stage_timeout_min: u64, pub gate_timeout_min: u64,
    pub worktree_root: String,
}
```

`Default` gives the values above. `WorkflowCfg::validate()` (called from `Config::load` next to
`policy.validate()`, error context `Invalid [workflow] in <path>`) rejects: empty tier templates, template names that
`hc::load_template` would call unsafe (anything outside `[A-Za-z0-9_-]`; empty allowed only for reviewer/docs),
`max_review_rounds == 0`, `stage_timeout_min == 0`, `gate_timeout_min == 0`, and a non-empty `worktree_root` that is
not absolute. `Config` gains `#[serde(default)] pub workflow: WorkflowCfg`. `assets/providers.default.toml` is **not**
changed (defaults come from `Default`).

## Data model — schema v6

`src/store/schema_v6.sql`:

```sql
-- v6: durable workflow runs (agm workflow) + indexes for agm log search.
CREATE TABLE IF NOT EXISTS task_runs (
    task_id        TEXT PRIMARY KEY NOT NULL,   -- [a-z0-9_-]{1,24}
    repo_cwd       TEXT NOT NULL,               -- absolute main checkout
    task_file      TEXT,                        -- absolute .agents/tasks/<id>.md if it existed at submit
    worktree_path  TEXT NOT NULL,
    branch         TEXT NOT NULL,
    base_sha       TEXT NOT NULL,               -- full SHA the branch starts from; base of the bypass diff
    tier           TEXT NOT NULL DEFAULT 'fast',-- fast | mid | strong
    attempt        INTEGER NOT NULL DEFAULT 0,  -- completed gate runs (pass or fail)
    tier_failures  INTEGER NOT NULL DEFAULT 0,  -- consecutive gate failures at the current tier
    review_rounds  INTEGER NOT NULL DEFAULT 0,  -- CHƯA ĐẠT verdicts received
    state          TEXT NOT NULL,
    paused_from    TEXT,                        -- state that `resume` returns to
    terminal       TEXT,                        -- current worker terminal address
    stage_terminal TEXT,                        -- current reviewer/docs terminal address
    spawn_role     TEXT,                        -- worker | reviewer | docs (while spawning)
    spawn_name     TEXT,                        -- deterministic terminal name being spawned
    spawn_seq      INTEGER NOT NULL DEFAULT 0,  -- spawns so far (name suffix), capped at 99
    manager        TEXT,                        -- terminal that receives notifications
    gate_cmd       TEXT NOT NULL,
    review_tpl     TEXT,                        -- NULL = no review stage
    docs_tpl       TEXT,                        -- NULL = no docs stage
    head_sha       TEXT,                        -- HEAD that passed the gate / is ready
    last_error     TEXT,                        -- <= 2000 chars, tail of the failure
    brief_extra    TEXT,                        -- failure/review text appended to the next worker brief
    msg_seen_id    INTEGER NOT NULL DEFAULT 0,  -- messages.id watermark for the current stage terminal
    stage_ms       INTEGER NOT NULL,            -- when the current state was entered
    created_ms     INTEGER NOT NULL,
    updated_ms     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_task_runs_state ON task_runs(state);
CREATE INDEX IF NOT EXISTS idx_actions_ts ON actions(ts_ms);
CREATE INDEX IF NOT EXISTS idx_messages_task ON messages(task);
```

`Store::initialize`: `const SCHEMA_VERSION: i64 = 6;` and after the `version < 5` block:

```rust
if version < 6 {
    conn.execute_batch(include_str!("schema_v6.sql"))?;
    conn.execute_batch("PRAGMA user_version = 6;")?;
}
```

Existing tests that assert `user_version == 5` or the exact table list (`tests/store_test.rs`
`open_creates_file`, `concurrent_open_on_fresh_db_all_succeed`, `dedupe_is_scoped_to_session_and_no_future_tables_exist`;
`tests/store_v2_test.rs` `opening_migrated_db_does_not_wait_for_write_lock`, `migrates_v4_to_v5_and_keeps_v4_data`)
are updated to 6 / add `task_runs`. A new test migrates a hand-built v5 DB (with data) to v6.

### Store API (`src/store/workflow.rs`, `mod workflow;` + `pub use workflow::TaskRun;` in `src/store/mod.rs`)

```rust
#[derive(Debug, Clone, Default, PartialEq, serde::Serialize)]
pub struct TaskRun { /* one field per column above, same names; Option<String> for nullable TEXT */ }

impl Store {
    pub fn insert_task_run(&self, r: &TaskRun) -> Result<()>;                 // PK conflict → Err
    pub fn task_run(&self, task_id: &str) -> Result<Option<TaskRun>>;
    pub fn task_runs(&self, active_only: bool) -> Result<Vec<TaskRun>>;      // active = not ready/cancelled; ORDER BY created_ms, task_id
    pub fn delete_task_run(&self, task_id: &str) -> Result<bool>;
    /// Compare-and-set: writes every mutable column of `r` (all except task_id, created_ms) WHERE task_id = r.task_id
    /// AND state = expected_state. Returns false when another writer changed the state first.
    pub fn cas_task_run(&self, r: &TaskRun, expected_state: &str) -> Result<bool>;
    pub fn max_message_id(&self) -> Result<i64>;                              // COALESCE(MAX(id), 0)
    /// Messages with id > after_id whose from_t is one of `from`, ascending by id.
    pub fn messages_from_since(&self, from: &[String], after_id: i64) -> Result<Vec<MessageRow>>;
}
```

All writers (daemon engine and the `resume`/`cancel` CLI) use `cas_task_run`, so a CLI `cancel` racing a daemon tick
can never be overwritten: the loser sees `false` and drops its change.

## State machine

States: `queued`, `spawning`, `working`, `gate_checking`, `reviewing`, `docs_updating` (active);
`paused`, `needs_attention` (hold — engine does nothing); `ready`, `cancelled` (final).

```text
submit ─► queued ──(ensure worktree, retire superseded worker, CAS → spawning)──► spawning(worker)
spawning(role) ──(adopt existing terminal by name | spawn)──► working | reviewing | docs_updating
working ──(REPORT/PASS/ERROR msg from worker, or worker terminal finished)──► gate_checking
working ──(worker status blocked, or QUESTION/BLOCKED msg)──► paused (paused_from = working)
gate_checking ──pass──► spawning(reviewer) | spawning(docs) | ready
gate_checking ──fail, tier_failures == 1──► working (error sent to live worker) | queued (new worker, same tier)
gate_checking ──fail, tier_failures == 2, tier < strong──► queued (tier+1, tier_failures = 0)
gate_checking ──fail, tier_failures == 2, tier == strong──► needs_attention (paused_from = queued)
reviewing ──PASS, HEAD == head_sha──► spawning(docs) | ready
reviewing ──PASS, HEAD moved──► gate_checking
reviewing ──FAIL, review_rounds < max──► working (feedback sent) | queued (feedback in brief)
reviewing ──FAIL, review_rounds >= max──► needs_attention (paused_from = queued)
docs_updating ──(REPORT/PASS or docs terminal finished)──► ready
any of working/reviewing/docs_updating ──stage timeout──► needs_attention (paused_from = same state)
paused | needs_attention ──agm workflow resume──► paused_from (default queued)
any non-final ──agm workflow cancel──► cancelled (no terminal is stopped)
```

Message kinds are the stored Vietnamese codes (`actions::KINDS`): REPORT = `BÁO CÁO`, PASS = `ĐẠT`, FAIL = `CHƯA ĐẠT`,
ERROR = `LỖI`, QUESTION = `HỎI`, BLOCKED = `CHẶN`. A stage terminal's messages are rows of `messages` with
`from_t IN (address, name)` and `id > msg_seen_id` (the worker's `agm send` writes `from_t = HC_TERMINAL_ID`, i.e.
the address; MCP writes the same). They are processed in id order; each processed message advances `msg_seen_id`.

### `Engine::tick(&mut self, store, cfg, hc, git, now) -> Result<()>`

1. `if !policy::enabled(store)? { return Ok(()) }` — nothing else happens.
2. Drop entries of `self.pending` whose run is no longer `gate_checking`.
3. For each run of `store.task_runs(true)` in order: call `advance(run)`; an `Err` is logged
   (`store.log_action(WORKFLOW_ACTOR, "workflow_error", task_id, "<error>", false, now)` and `eprintln!`) and the
   loop continues with the next run.

`advance` dispatches on `state`:

**queued**
1. Ensure the worktree (idempotent): if `git.current_branch(worktree_path)` is `Ok(b)` → `b == branch` reuse, else
   `needs_attention("worktree <path> is on branch <b>, expected <branch>")`. If it errs and the path does not exist →
   `git.worktree_add(repo_cwd, worktree_path, branch, base_sha)`; any other error → `needs_attention`.
2. If `task_file` is set and `<worktree>/.agents/tasks/<id>.md` is missing, create the directories and copy it
   (`GitCli::is_clean` already ignores `.agents/tasks`).
3. If `terminal` is set: `retire(terminal)` (see below).
4. `begin_spawn(run, "worker")`: `spawn_seq + 1 > 99` → `needs_attention("too many spawns")`; else
   CAS `queued → spawning` with `spawn_role = "worker"`, `spawn_name = wf-<task>-w<seq>`, `spawn_seq = seq`,
   `msg_seen_id = store.max_message_id()`, `stage_ms = now`; then `attempt_spawn`.

**spawning** → `attempt_spawn(run)`:
1. Store adoption: a **live** terminal in `store.terminals(true)` whose `name == spawn_name` → `adopt(addr)`.
2. `spawn_role == "worker"` and live `role=worker` terminals (`role` trimmed, lowercased) `>= cfg.policy.max_workers`
   → return (stay `spawning`, retried next tick).
3. `hc.ls(false)`: `Err` → return (retry next tick). A returned terminal whose `name == spawn_name` → upsert it
   with `hc::terminal_row_from` (set `task`/`role` from the run if missing) and `adopt(addr)`.
4. Otherwise call `actions::spawn(store, hc, cfg, &SpawnReq { template, task: task_id, role: spawn_role,
   name: Some(spawn_name), cwd: Some(worktree_path), text: vec![brief] }, now)` where the template is the tier
   template (worker) / `review_tpl` / `docs_tpl` and the brief comes from `meta::worker_brief` /
   `meta::reviewer_brief` / `meta::docs_brief`.
   - `Ok(addr)` → `adopt(addr)`.
   - Every error goes through `pub fn classify_spawn_error(&anyhow::Error) -> SpawnError`
     (`pub enum SpawnError { Undelivered { address: String, detail: String }, Other(String) }`, using
     `err.downcast_ref::<actions::BriefUndelivered>()`, which also sees through `.context(...)`).
   - `SpawnError::Undelivered { address, .. }` (= `actions::BriefUndelivered`) → record the address in `terminal` /
     `stage_terminal` and `needs_attention` with `paused_from` = the stage state (`working`/`reviewing`/
     `docs_updating`) — never spawn again for this step.
   - any other `Err` → `needs_attention(error)` with `paused_from = "spawning"` (resume retries with the same name,
     which re-runs adoption first).

`adopt(addr)`: CAS `spawning → working|reviewing|docs_updating` setting `terminal` (worker) or `stage_terminal`
(reviewer/docs), clearing `spawn_role`/`spawn_name`, `brief_extra = None` for workers, `stage_ms = now`; keep the
`msg_seen_id` written by `begin_spawn` (it predates the spawn, so an early report is never missed). Log
`workflow_spawn` with detail `<role> <addr> (<template>, tier <tier>)`.

**working** (T = `store.terminal(terminal)`):
1. New messages from T: `BÁO CÁO`, `ĐẠT`, `LỖI` → `to_gate`; `HỎI`, `CHẶN` → `pause("worker asked: <text>")`;
   other kinds only advance the watermark.
2. T missing or `T.state != "live"` → `to_gate` (the gate decides whether the work is good).
3. `T.status == Some("blocked")` → `pause("worker is blocked")`.
4. `now - stage_ms > stage_timeout_min * 60_000` → `needs_attention("no report within N min")`,
   `paused_from = "working"`.

`to_gate`: CAS `→ gate_checking`, `stage_ms = now`.

**gate_checking**
1. If `self.pending` has a receiver for the run: `try_recv` → `Ok(outcome)` → apply it (below); `Empty` → return;
   `Disconnected` → remove it and fall through (the job is restarted).
2. No job: pre-gate checks, synchronously, 0 tokens:
   a. `git.is_clean(worktree)?` false → fail with `"worktree has uncommitted changes: commit your work"`.
   b. if `cfg.workflow.block_lint_bypass`: `gate::lint_bypass_violations(&git.diff_since(worktree, base_sha)?)`
      non-empty → fail with `"lint bypass blocked:\n<one violation per line>"`. **The gate command is not started and
      no reviewer is spawned** (this is the "0 LLM tokens" rule).
   c. `self.exec.start(GateJob { task_id, cwd: worktree, cmd: gate_cmd, timeout })` → insert the receiver into
      `self.pending`, then `try_recv` once (a synchronous fake finishes in the same tick).
3. Apply `GateOutcome { ok, output }`:
   - **pass**: `attempt += 1`, `tier_failures = 0`, `last_error = None`, `head_sha = git.head(worktree)?`, log
     `workflow_gate` `pass attempt N`; next stage = reviewer if `review_tpl` is set, else docs if `docs_tpl` is set,
     else `finalize_ready`. Reviewer/docs use `begin_spawn(run, "reviewer"|"docs")` (CAS from `gate_checking`), with
     names `wf-<task>-r<seq>` / `wf-<task>-d<seq>`.
   - **fail**: `attempt += 1`, `tier_failures += 1`, `last_error = meta::tail_chars(output, 2000)`, log
     `workflow_gate` `fail attempt N: <first line>`, then:
     - `tier_failures >= 2` and tier `strong` → `needs_attention("gate failed twice at strong")`,
       `paused_from = "queued"`, `brief_extra = last_error`.
     - `tier_failures >= 2` otherwise → `tier = tier.next()`, `tier_failures = 0`, `brief_extra = last_error`,
       CAS `→ queued`; log `workflow_escalate` `fast → mid`; notify manager (`LỖI`).
     - `tier_failures == 1`: if the worker terminal is live → `actions::send(store, hc, WORKFLOW_ACTOR, worker, "CHƯA ĐẠT",
       Some(task), meta::gate_feedback(attempt, tier, gate_cmd, last_error), now)`; status `sent` → CAS `→ working`
       with `stage_ms = now` and `msg_seen_id = store.max_message_id()`; status `failed` or worker not live →
       `brief_extra = last_error`, CAS `→ queued` (new worker, same tier).

**reviewing** (R = `store.terminal(stage_terminal)`):
- New messages from R: `ĐẠT` → `retire(R)`; if `git.head(worktree)? != head_sha` → CAS `→ gate_checking`
  (log "HEAD moved after gate"); else docs stage if `docs_tpl` set, else `finalize_ready`.
  `CHƯA ĐẠT` → `retire(R)`, `review_rounds += 1`; `>= max_review_rounds` → `needs_attention`
  (`paused_from = "queued"`, `brief_extra` = verdict text); else forward the verdict text to a live worker with
  `actions::send(… "CHƯA ĐẠT" …)` → `working`, or `brief_extra` + `queued`.
  `HỎI`/`CHẶN` → `pause`.
- R missing / not live without a verdict → prepare a fresh reviewer step: `spawn_role = "reviewer"`,
  `spawn_seq += 1`, `spawn_name = wf-<task>-r<seq>`, `needs_attention("reviewer exited without verdict")`,
  `paused_from = "spawning"`.
- R blocked → `pause`; timeout → `needs_attention` (`paused_from = "reviewing"`).

**docs_updating** (D = `stage_terminal`): `BÁO CÁO`/`ĐẠT` or D not live → `retire(D)`, `finalize_ready`;
`HỎI`/`CHẶN`/blocked → `pause`; timeout → `needs_attention` (`paused_from = "docs_updating"`).

**paused, needs_attention, ready, cancelled**: nothing.

`finalize_ready`: `git.is_clean(worktree)?` false → `needs_attention("uncommitted changes after <stage>")` with
`paused_from = "gate_checking"`; else `head_sha = git.head(worktree)?`, `retire(worker)`, CAS `→ ready`, inbox
`store.open_inbox(None, "workflow", Some("ready"), "workflow <id> ready: branch <b> head <sha12> worktree <path>", now)`,
`ĐẠT` to the manager if set, log `workflow_ready`.

`pause(reason)`: CAS `→ paused`, `paused_from = <current state>`, `last_error = reason`, log `workflow_pause`. No
inbox item (the blocked/question item already exists).

`needs_attention(reason)`: CAS `→ needs_attention` with the given `paused_from`, `last_error = reason`,
`store.open_inbox(None, "workflow", Some("needs_attention"), "workflow <id> needs attention: <reason> — fix it, then run `agm workflow resume <id>`", now)`,
`LỖI` to the manager if set, log `workflow_attention`.

Notifications to the manager use `actions::send(store, hc, WORKFLOW_ACTOR, manager, kind, Some(task_id), text, now)`;
a failed send is only logged (the message row records it). They never go to `user` (the inbox item covers the
user).

`retire(addr)`: does nothing unless `cfg.workflow.retire_workers`, the row exists, `state == "live"` and
`app == Some("opencode")`. Then `actions::kill(store, hc, &Caller::Agent(Some(WORKFLOW_ACTOR.into())), addr, now)`;
on `Ok` → `store.finish_terminal(addr, None, now)` (frees the `max_workers` slot immediately, as `rotation.rs` does);
on `Err` → log `workflow_retire` with `ok = false` and continue.

### Fan-out and `max_workers`

Every `queued` run is advanced in the same tick. The slot check sits in `attempt_spawn` step 2, after store
adoption, so (a) any number of runs can be spawned per tick until `max_workers` live workers exist, (b) runs over the
limit simply stay `spawning` and are retried, and (c) a terminal created just before a crash is adopted even when it
already fills the last slot. Reviewer (`role=reviewer`) and docs (`role=docs`) terminals never count.

### Restart safety (why a restart never double-spawns)

- Every spawn is preceded by a durable CAS into `spawning` with a deterministic `spawn_name`.
- A run found in `spawning` first looks for a live terminal with that name in the store, then in `hc ls`; only when
  `hc ls` succeeds and has none is `actions::spawn` called. An `hc ls` error means "wait", never "spawn".
- `BriefUndelivered` records the opened terminal and stops (needs_attention), so a terminal that is open but un-briefed
  is never duplicated.
- Gate jobs are the only in-memory state. A run left in `gate_checking` after a restart simply re-runs the gate;
  `attempt` is incremented only when an outcome is applied, so a lost job is not counted.
- All other state (watermarks, counters, terminals) is in `task_runs`.

## Gate (`src/workflow/gate.rs`)

```rust
pub struct GateJob { pub task_id: String, pub cwd: String, pub cmd: String, pub timeout: std::time::Duration }
pub struct GateOutcome { pub ok: bool, pub output: String }
pub trait GateExec { fn start(&self, job: GateJob) -> std::sync::mpsc::Receiver<GateOutcome>; }
pub struct ShellGate;
pub fn lint_bypass_violations(diff: &str) -> Vec<String>;
```

`ShellGate::start` spawns one `std::thread` that runs the segments of `meta::split_gate(cmd)` (split on `;`, trimmed,
empty segments dropped) **in order** in `cwd`, stopping at the first non-zero exit:
- Windows: `Command::new("cmd").args(["/D", "/S", "/C"]).raw_arg(format!("\"{segment}\""))`
  (`std::os::windows::process::CommandExt::raw_arg`, so cmd.exe sees the segment verbatim, `&&` works).
- Unix: `Command::new("sh").args(["-c", segment])`.
- stdin null; stdout and stderr piped and drained by two reader threads, each keeping only its last 64 KiB.
- Timeout: poll `child.try_wait()` every 200 ms; past `job.timeout` → `child.kill()` (the gate's own shell process —
  never an agent terminal) and the outcome is `ok = false`, output `"gate timed out after <N> s: <segment>"`.
- Output of a failed segment: `"$ <segment>\nexit <code>\n<stdout tail>\n<stderr tail>"`; a passing run returns
  `ok = true` and the last segment's output.

`lint_bypass_violations(diff)` parses `git diff --unified=0` text: the current file is taken from `+++ b/<path>`
(`+++ /dev/null` = deleted file, no added lines) and `diff --git a/<x> b/<y>` lines.
- Any file whose path matches `(^|/)(eslint\.config\.[^/]+|\.eslintrc[^/]*)$` in a `diff --git` header (added,
  modified, deleted or renamed) → violation `"<path>: ESLint config changed"`.
- For files ending in `.ts .tsx .js .jsx .mjs .cjs .mts .cts`: every added line (starts with `+`, not `+++`) that
  contains `eslint-disable`, `@ts-ignore` or `@ts-nocheck` → violation `"<path>: <trimmed line, max 200 chars>"`.
- Order: diff order; duplicates allowed.

## Submit and task metadata (`src/workflow/meta.rs`, `src/workflow/engine.rs`)

```rust
pub enum Tier { Fast, Mid, Strong }  // parse: fast|nhanh|low → Fast; mid|vừa|vua|medium → Mid; strong|mạnh|manh|high → Strong (trimmed, lowercase); next(): Fast→Mid→Strong→None; as_str()
pub struct TaskMeta { pub tier: Option<String>, pub gate: Option<String>, pub verify: Option<String> }
pub fn parse_task_file(text: &str) -> TaskMeta;   // first line (after optional BOM, CRLF ok) matching ^(tier|gate|verify):\s*(.*)$ at column 0, value trimmed, empty = None; front matter or body alike
pub fn valid_task_id(id: &str) -> bool;           // [a-z0-9_-]{1,24}
pub fn split_gate(cmd: &str) -> Vec<String>;
pub fn gate_preflight(cmd: &str) -> anyhow::Result<()>; // every segment's first token (quotes stripped) is a shell builtin (echo exit cd set true false test [ ) or resolvable: an existing path, or a file in a PATH dir (Windows: also with each PATHEXT extension). Error names the segment.
pub fn tail_chars(s: &str, n: usize) -> String;  // last n chars, char-boundary safe
pub fn stage_name(task: &str, role_letter: char, seq: i64) -> String; // wf-<task>-<w|r|d><seq>
pub fn worker_brief(run: &TaskRun, report_to: &str) -> String;
pub fn reviewer_brief(run: &TaskRun, report_to: &str) -> String;
pub fn docs_brief(run: &TaskRun, report_to: &str) -> String;
pub fn gate_feedback(attempt: i64, tier: &str, gate: &str, error: &str) -> String;
```

`report_to` = `manager` if set, else `"user"`. Each brief states: task id, worktree, branch, what to read
(`.agents/tasks/<id>.md`), the gate command, the forbidden bypasses (no `eslint-disable`/`@ts-ignore`/`@ts-nocheck`,
no ESLint config edits), and the exact report command
`agm send <report_to> --type "BÁO CÁO" --task <id> "<summary>"` (reviewer: `--type ĐẠT` / `--type "CHƯA ĐẠT"`),
plus `--type HỎI` for questions. A worker brief with `brief_extra` ends with `Previous attempt failed:\n<brief_extra>`.

```rust
pub struct SubmitReq {
    pub task_id: String, pub repo_cwd: String, pub task_file: Option<String>, pub gate: Option<String>,
    pub tier: Option<String>, pub manager: Option<String>, pub worktree: Option<String>, pub branch: Option<String>,
    pub base: Option<String>, pub review_template: Option<String>, pub docs_template: Option<String>,
}
pub fn submit(store: &Store, cfg: &Config, git: &dyn Git, req: &SubmitReq, actor: &str, now: i64) -> Result<TaskRun>;
pub fn resume(store: &Store, task_id: &str, actor: &str, now: i64) -> Result<TaskRun>;
pub fn cancel(store: &Store, task_id: &str, actor: &str, now: i64) -> Result<TaskRun>;
```

`submit`: `valid_task_id`; `repo_cwd` absolute and a directory; task file = `req.task_file` (must exist) or
`<repo>/.agents/tasks/<id>.md` (optional); tier = `req.tier` › meta `tier` › `fast`, parsed with `Tier::parse`
(unknown → error); gate = `req.gate` › meta `gate` › meta `verify` › `cfg.workflow.default_gate` (empty = none →
error "no gate command"), then `gate_preflight`; `base_sha = git.rev_parse(repo_cwd, base.unwrap_or("HEAD"))`;
branch default `feat/<id>`; worktree default `<worktree_root or <repo parent>/<repo dir>.wt>/<id>` (must be absolute);
review/docs template = request › config, empty string → `None`. Existing row: state `ready`/`cancelled` → delete
and insert again (log `workflow_resubmit`); otherwise error `"<id> is already in the workflow (state <s>)"`. Insert
with `state = "queued"`, `stage_ms = created_ms = updated_ms = now`; log `workflow_submit` (actor = caller).

`resume`: only from `paused`/`needs_attention`; CAS to `paused_from.unwrap_or("queued")`, `paused_from = None`,
`stage_ms = now`, and `tier_failures = 0` when the target is `queued`; log `workflow_resume`. `msg_seen_id` is kept
(a report sent while paused is still seen).
`cancel`: from any non-final state; CAS `→ cancelled`; log `workflow_cancel`; the CLI prints that running terminals
were left alone.

## CLI

```text
agm workflow submit <TASK_ID> --repo <PATH> [--task-file PATH] [--gate CMD] [--tier T] [--manager TERMINAL]
                    [--worktree PATH] [--branch B] [--base REF] [--review-template T] [--docs-template T]
agm workflow ls [--all]           # table: task, tier, attempt, state, terminal, updated; --json array of TaskRun
agm workflow show <TASK_ID>       # all fields incl. last_error; --json object
agm workflow resume <TASK_ID>
agm workflow cancel <TASK_ID>
```

Help text in English (the `cli_help_is_english_for_every_command` test gets the new commands). `submit` uses the
real `GitCli`; the actor is `ops::hc_terminal()` or `"user"`.

## MCP (Phase 2 part)

- `agm_workflow_submit` — properties `task_id`, `repo_cwd` (absolute path), `task_file`, `gate_cmd`, `tier`,
  `manager` (all strings; required `task_id`, `repo_cwd`). Caller terminal with `role == "worker"` → tool error
  (`"workers may not submit workflows"`). `manager` defaults to the caller terminal when it is known (not `"agent"`).
  Calls `workflow::submit` with `GitCli` from `McpCtx.git`; returns the `TaskRun` JSON.
- `agm_workflow_status` — property `task_id` (optional); returns `{"runs": [TaskRun…]}` (all active runs, or the one
  run; unknown id → tool error).
- Both go through `reject_unknown_keys`; the tool list becomes 10 tools. Neither kills, interrupts or spawns
  directly (spawning is the daemon's job).

## `agm log` search (`src/history.rs`)

```rust
pub struct LogQuery { pub grep: Option<String>, pub task: Option<String>, pub kind: Option<String>, pub limit: usize }
#[derive(Debug, Clone, PartialEq, serde::Serialize)]
pub struct LogHit { pub ts_ms: i64, pub source: String, pub kind: String, pub actor: String,
                    pub target: String, pub task: Option<String>, pub text: String, pub ok: Option<bool> }
pub fn search(store: &Store, q: &LogQuery) -> Result<Vec<LogHit>>;
pub fn like_pattern(s: &str) -> String; // "%" + escape(\ % _ with \) + "%"
```

One SQL statement: `UNION ALL` of
- `actions` → `source "action"`, `kind = actions.kind`, `actor`, `target`, `task = NULL`, `text = detail`, `ok`;
- `messages` → `source "message"`, `kind = messages.kind` (stored code), `actor = from_t`, `target = to_t`, `task`,
  `text`, `ok = NULL`;
- `task_runs WHERE last_error IS NOT NULL` → `source "workflow"`, `kind = state`, `actor "agm-workflow"`,
  `target = task_id`, `task = task_id`, `text = last_error`, `ts_ms = updated_ms`, `ok = NULL`;

`ORDER BY ts_ms DESC LIMIT ?`. Filters (all optional, ANDed): `grep` → `LIKE ? ESCAPE '\'` over text, target and
kind (ASCII case-insensitive, SQLite semantics); `task` → actions: `target = ?task OR detail LIKE '%task=' || ?task || ' %'`
(matches the `spawn` action detail `"<tpl> task=<id> role=<r>"`), messages: `task = ?task`, task_runs: `task_id = ?task`;
`kind` → case-insensitive equality, with English message kinds mapped through `actions::kind_from_english`
(`REPORT` matches `BÁO CÁO`).

CLI: `Cmd::Log { session: Option<String>, limit, full, grep: Option<String>, task: Option<String>, kind: Option<String> }`.
`session` + any filter → error; neither → error `usage: agm log <SESSION> | agm log --grep TEXT [--task ID] [--kind KIND]`;
`--full` only with a session. **The log scan runs only when a session is given** (`scan_since_ms` matches
`Cmd::Log { session: Some(_), .. }`), so a search touches only `agm.db`. Human output: table
`time (UTC) | source | kind | actor → target | text` (text one line, max 120 chars); `--json`: array of `LogHit`.
Performance: the plan's test seeds 5,000 actions + 5,000 messages and requires `search` < 200 ms in a debug build; the
2 ms figure is checked manually on a release build (`Measure-Command { agm log --grep x }`).

## Daemon integration

`src/ops.rs::daemon_loop` creates `let mut workflow = agmag::workflow::Engine::new(Box::new(agmag::workflow::ShellGate));`
next to `hc`/`git`, and adds `report("workflow", workflow.tick(store, cfg, &hc, &git, now));` right after the
`rotation::tick` line. `actions::normalize_done_source` accepts `workflow` so `agm done --source workflow` works.

## Testing strategy

- Pure functions (`meta`, `gate::lint_bypass_violations`, `history::like_pattern`) — unit tests in
  `tests/workflow_meta_test.rs` / `tests/history_test.rs`.
- Store — `tests/store_v2_test.rs` (migration) and `tests/workflow_store_test.rs` (CRUD, CAS).
- `ShellGate` — `tests/workflow_gate_test.rs` with real `cmd`/`sh` and tiny commands.
- Engine — `tests/workflow_test.rs` with three fakes defined in that file: `WfHc` (implements `agmag::hc::Hc`;
  sequential addresses `t1, t2, …`, records calls, `ls` returns live terminals, per-template app, `templates()` lists
  `worker-fast worker-mid worker-strong reviewer docs`, flags `fail_ls`/`fail_run`; `run` returns
  `{"address","name","argv","cwd","labels","state":"live","status":{"app":<app>,"state":"idle"}}`), `WfGit`
  (implements `Git` with `RefCell` state: clean flag, diff text, head, branch, worktree_add log) and `FakeGate`
  (implements `GateExec`; pops queued outcomes and sends them before returning the receiver; counts starts).
  Required scenarios: full happy path; fan-out with `max_workers`; policy off; escalation after 2 failures; strong
  exhausted; eslint-disable in diff blocked with `FakeGate` never started and no reviewer `run`; review FAIL loop;
  pause/resume; stage timeout; restart/crash recovery (adopt from store, adopt from `hc ls`, `hc ls` error waits,
  dropping the `Engine` and building a new one does not spawn again); retire never kills `claude-code`/`codex`.
- CLI — `tests/cli_test.rs` (`agm workflow …`, `agm log --grep`, help is English).
- MCP — `tests/mcp_test.rs` (tool list of 10, submit/status, worker refused, `no_tool_call_ever_kills` extended).
