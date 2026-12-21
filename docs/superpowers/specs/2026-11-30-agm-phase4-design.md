# agm Phase 4 — deferred workflow, skills/MCP and process-safety items — design

Status: shipped in **agm 0.8.0**. Design base: `main` at agm 0.7.0 (6753888). See the [0.8.0 operating guide](../../../docs/AGM-0.4.0-GUIDE.md#11-agm-080-phase-4) for the delivered behavior.
Sources: the "Deferred to Phase 2b" list of `docs/superpowers/specs/2026-11-30-agm-phase2-workflow-design.md`, the
"Deferred to Phase 3b" list of `docs/superpowers/specs/2026-11-30-agm-phase3-skills-mcp-design.md`, and the accepted
residual risk "pidfd-based termination on Linux" in `docs/reviews/2026-11-30-phase2b-copilot.md` (round 3 triage).
Implementation plan in the `agmag` source repository: `docs/superpowers/plans/2026-11-30-agm-phase4-plan.md`.
Conventions (state machine, CAS writes, fakes, line endings) are the ones of the Phase 2 and Phase 3 designs; this
document only describes what changes.

## Open questions for the user (answered 2026-11-30: all defaults accepted; the plan implements them)

1. **Re-run the gate after the docs stage.** Default: on (`[workflow].regate_after_docs = true`), but only when the
   docs stage moved HEAD with changes outside `.agents/`. A post-docs gate failure goes to `needs_attention` (no tier
   escalation, no new worker). Set `false` for the 0.7.0 behaviour (docs stage → `ready` directly).
2. **Auto-update `BRANCHES.md` on `ready`.** Default: off (`[workflow].update_branches = false`) because it writes a
   shared file in the main checkout. When on, the entry is `<repo dir name, lowercased>/<task_id>` unless the submit
   gives `--branch-entry`. The 0.4.1 review guard is never bypassed: if it refuses, the run stays `ready` and an inbox
   item carries the exact `agm branch set …` command.
3. **Auto-resume of `paused` runs.** Default: off (`[workflow].auto_resume = "off"`). `"answered"` resumes a run paused
   by a worker/reviewer/docs question once somebody answered that terminal (a message to it, or a successful
   `agm reply`). `needs_attention` never auto-resumes.
4. **Who may choose the gate shell.** Default: the user (CLI `--gate-shell`) and the operator (`[workflow].gate_shell`).
   Agent callers (MCP, agent CLI) cannot pass a shell; their runs use `[workflow].gate_shell`.
5. **Built-in skills.** Default: three embedded skills, flat names `agm-worker-protocol`, `agm-reviewer-protocol`,
   `agm-branch-ready-protocol` (URI `skill://<name>/SKILL.md`), enabled by `[skills].builtin = true`. A disk skill with
   the same name is shadowed by the built-in (the built-in documents this binary's own protocol).
6. **Linux without pidfd (kernel < 5.3).** Default: fail closed — a process that cannot be pinned by a pidfd is not
   signalled and is reported as a survivor. Non-Linux Unix (macOS/BSD) keeps 0.7.0 behaviour (signal by checked PID).
7. **Managed Claude/Codex successor while the provider is blocked.** Default: the rotation waits (stays `pending` /
   `handoff_ready`, one `rotation_wait` action per reason) instead of going to `needs_attention`; nothing is killed,
   interrupted or sent.
8. **`agm log --grep` semantics.** Default: patterns of 3+ characters use an FTS5 trigram index (Unicode
   case-insensitive, so `đạt` now finds `ĐẠT`); shorter patterns keep the 0.7.0 `LIKE` path.
9. **Pruned items** (see "Scope"): `resources/subscribe` + `listChanged` notifications and provider inference from a
   template's `command:`. Say if either should come back.
7. **Owned `codex app-server` cleanup (decided 2026-11-30: yes).** `codex_quota::fetch_usage` may terminate the
   `codex app-server --stdio` child it spawned itself — exact cmd, parent = agm, matching start time, stopped through
   the `Child` handle. Every other Codex/Claude process stays protected on every path (plan Task 13).

## Scope

| Deferred item | Decision | Reason |
|---|---|---|
| Selectable gate shell | **In** (Task 2) | `pwsh`-only gate commands cannot run under `cmd /C`; small, self-contained |
| Auto-update `BRANCHES.md` on `ready` | **In**, opt-in (Tasks 3, 5) | needs a committed review record, so the reviewer brief and the HEAD rule change first |
| Re-run the gate after the docs stage | **In** (Task 4) | today a docs commit reaches `ready` ungated |
| FTS5 for `agm log --grep` | **In** (Task 7) | `libsqlite3-sys 0.40.0` (bundled SQLite 3.54.1) is built with `-DSQLITE_ENABLE_FTS5`; trigram tokenizer exists; gains Unicode case folding |
| Auto-resume of `paused` | **In**, opt-in (Task 6) | cheap; reuses message watermarks |
| Built-in operational skills | **In** (Task 9) | flat URI keeps the `skill://<name>/` grammar |
| URI percent-decoding | **In** (Task 8) | clients encode spaces in reference file names |
| `resources/subscribe`, `listChanged` | **Pruned** | the stdio loop blocks on stdin, so a notification needs a second writer thread sharing stdout or can only piggyback on the next request; the catalog is already re-scanned on every request, so clients that re-list are never stale |
| MCP prompts | **In** (Task 10) | Claude Code shows MCP prompts as slash commands; read-only, reuses the catalog |
| Provider inference from template `command:` | **Pruned** | every real hc template here is `command: opencode` with the model chosen in the global `opencode.json`; inference could only detect `claude`/`codex` templates, which one explicit `[templates.X].provider` line already covers |
| Provider block for managed Claude/Codex successors | **In** (Task 11) | maps `claude-code` → `claude`, `codex` → `codex`; never kills or interrupts |
| Linux pidfd termination | **In** (Task 12) | closes the accepted PID-reuse window with `libc::syscall` (no new crate) |

## Changes from earlier designs

| Earlier text says | This design | Why |
|---|---|---|
| Built-in skill `skill://agm/branch-ready-protocol/SKILL.md` | `skill://agm-branch-ready-protocol/SKILL.md` | keeps the one-segment name grammar of `skills::parse_uri`; no special case in the parser |
| Phase 2 open question 4: only `agm workflow resume` leaves `paused` | still the default; `auto_resume = "answered"` is opt-in | user choice kept |
| Phase 2: `finalize_ready` after docs needs no gate | gate re-runs when docs moved HEAD outside `.agents/` | deferred item |
| Phase 2: reviewer `ĐẠT` with HEAD moved → re-gate | re-gate only if files **outside `.agents/`** changed since the gated SHA | the reviewer now commits `.agents/reviews/<id>-<n>.md`; without this rule every review would loop |
| Phase 3: URIs with `%` are rejected | `%XX` is decoded per segment, then the same rejections apply to the decoded text | deferred item |
| Phase 3: capabilities `tools`, `resources` | + `prompts: {listChanged: false}` | deferred item |
| Upgrade spec: `agm log` via `LIKE` / FTS5 | FTS5 trigram for patterns of 3+ chars, `LIKE` below that and for `task_runs.last_error` | trigram needs 3 chars; `task_runs` is tiny |
| Schema stays v6 (Phase 3) | **v7** (task_runs columns) and **v8** (FTS tables + triggers) | two independent forward-only steps, one per task |

## Hard rules (every task)

- Synchronous crate (no tokio), no new dependency: `Cargo.toml` `[dependencies]` and `[target.*.dependencies]` stay as
  they are; `cargo test --offline` must build. `libc` (unix) and `windows-sys` (windows) are already present.
- Gates after every task: `cargo fmt --check`, `cargo clippy --offline --all-targets -- -D warnings`,
  `cargo test --offline`.
- `actions::authorize` stays fail-closed; everything reached through MCP runs as `Caller::Agent`; `src/mcp.rs` never
  builds `Caller::User` and never calls `actions::kill` / `actions::interrupt`.
- Never kill or interrupt Claude Code or Codex. No new code path calls `Hc::kill`, `Hc::interrupt`, `actions::kill` or
  `actions::interrupt` except the existing workflow `retire` (unchanged guards) and `src/proc.rs` (unchanged
  `plan_kill` protection). Sole exception, decided by the user on 2026-11-30: the owned `codex app-server --stdio` child
  of a quota fetch (plan Task 13); interactive Codex/Claude sessions are never touched.
- Config stays backward compatible: every new key has a `Default` value through the existing `#[serde(default)]`
  structs; a 0.7.0 `providers.toml` loads unchanged.
- DB migrations are forward-only, run inside the existing `BEGIN IMMEDIATE` block of `Store::initialize`, and each has
  a test that migrates a populated older DB.
- Line endings: new files LF; `src/main.rs`, `src/tui.rs`, `CHANGELOG.md` are committed CRLF and stay CRLF; every other
  touched file is LF (`git ls-files --eol <file>`). No whole-file rewrites.

## Architecture

```text
src/store/schema_v7.sql      (none: v7 uses Store::add_column_if_missing for 4 task_runs columns)
src/store/schema_v8.sql      FTS5 trigram tables actions_fts, messages_fts + triggers + rebuild
src/store/mod.rs             pub const SCHEMA_VERSION = 8; `if version < 7`, `if version < 8` steps
src/store/workflow.rs        TaskRun + gate_shell, docs_done, review_ref, branch_entry; Store::answered_since
src/config.rs                WorkflowCfg + gate_shell, regate_after_docs, update_branches, auto_resume;
                             SkillsCfg + builtin (manual Default)
src/workflow/meta.rs         GateShell, ShellInvocation, shell_invocation, resolve_shell_program,
                             gate_preflight_for; reviewer_brief gains the review-record line
src/workflow/gate.rs         GateJob + shell; run_gate builds the command from shell_invocation
src/workflow/engine.rs       SubmitReq + gate_shell, branch_entry (derive Default); head_moved; finish_docs;
                             docs_done gate path; branch_ready; maybe_auto_resume; default_branch_entry
src/history.rs               FTS path for grep patterns of 3+ chars; fts_phrase
src/skills.rs                percent-decoding in parse_uri; Skill.builtin; builtin_skills; catalog;
                             materialize_builtins
assets/skills/agm-*/SKILL.md three embedded skills (include_str!)
src/mcp.rs                   prompts capability, prompts/list, prompts/get; catalog with built-ins;
                             agm_workflow_submit + branch_entry
src/policy.rs                provider_budget_exceeded, successor_blocked
src/actions.rs               spawn_successor_precheck(… cfg, now) returns ProviderBlocked
src/rotation.rs              wait instead of needs_attention while the successor provider is blocked
src/proc.rs                  Linux: pidfd_open before the identity check, pidfd_send_signal(SIGKILL)
src/ops.rs, src/main.rs      --gate-shell, --branch-entry; skills resolve materializes built-ins
```

## Configuration

```toml
[workflow]
gate_shell = ""            # "" = platform default (cmd on Windows, sh on Unix); cmd, pwsh, powershell, sh, bash
regate_after_docs = true   # re-run the gate when the docs stage changed files outside .agents/
update_branches = false    # on ready: agm branch set <entry> status=ready head=… review=… (guarded)
auto_resume = "off"        # "off" or "answered"

[skills]
builtin = true             # serve the embedded agm-* skills
```

```rust
// src/config.rs — new WorkflowCfg fields (Default in brackets)
pub gate_shell: String,        // [""]
pub regate_after_docs: bool,   // [true]
pub update_branches: bool,     // [false]
pub auto_resume: String,       // ["off"]

// SkillsCfg: `#[derive(Default)]` is replaced by a manual Default
pub struct SkillsCfg { pub paths: Vec<String>, pub builtin: bool } // builtin [true]
```

`WorkflowCfg::validate` adds: `meta::GateShell::parse(&self.gate_shell).is_none()` →
`gate_shell = "<v>" must be empty or one of cmd, pwsh, powershell, sh, bash`; `auto_resume` not in `off`, `answered`
→ `auto_resume = "<v>" must be "off" or "answered"`. Both values are trimmed and compared ASCII case-insensitively.
`assets/providers.default.toml` is not changed.

## Data model

### Schema v7 (`task_runs` columns)

`Store::initialize`, after the `version < 6` block:

```rust
if version < 7 {
    for (col, def) in [
        ("gate_shell", "TEXT"),                       // NULL = platform default shell
        ("docs_done", "INTEGER NOT NULL DEFAULT 0"),  // 1 = docs stage finished; a gate pass goes straight to ready
        ("review_ref", "TEXT"),                       // ".agents/reviews/<id>-<n>.md@<gated sha>" of the PASS verdict
        ("branch_entry", "TEXT"),                     // BRANCHES.md entry; NULL = <repo dir>/<task_id>
    ] {
        Self::add_column_if_missing(&conn, "task_runs", col, def)?;
    }
    conn.execute_batch("PRAGMA user_version = 7;")?;
}
```

`TaskRun` gains `gate_shell: Option<String>`, `docs_done: bool`, `review_ref: Option<String>`,
`branch_entry: Option<String>` (serialised as-is); `TASK_RUN_COLS`, `task_run_from`, `insert_task_run` and
`cas_task_run` include them (appended after `updated_ms`, so existing column indices do not move).
`const SCHEMA_VERSION` becomes `pub const SCHEMA_VERSION` and tests compare against it instead of a literal.

### Schema v8 (`src/store/schema_v8.sql`, FTS5)

```sql
-- v8: trigram full-text index for agm log --grep (bundled SQLite 3.54 is built with FTS5).
CREATE VIRTUAL TABLE IF NOT EXISTS actions_fts USING fts5(
    kind, target, detail, content='actions', content_rowid='id', tokenize='trigram');
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    kind, to_t, text, content='messages', content_rowid='id', tokenize='trigram');
CREATE TRIGGER IF NOT EXISTS actions_fts_ai AFTER INSERT ON actions BEGIN
    INSERT INTO actions_fts(rowid, kind, target, detail) VALUES (new.id, new.kind, new.target, new.detail);
END;
CREATE TRIGGER IF NOT EXISTS actions_fts_ad AFTER DELETE ON actions BEGIN
    INSERT INTO actions_fts(actions_fts, rowid, kind, target, detail)
        VALUES ('delete', old.id, old.kind, old.target, old.detail);
END;
CREATE TRIGGER IF NOT EXISTS actions_fts_au AFTER UPDATE OF kind, target, detail ON actions BEGIN
    INSERT INTO actions_fts(actions_fts, rowid, kind, target, detail)
        VALUES ('delete', old.id, old.kind, old.target, old.detail);
    INSERT INTO actions_fts(rowid, kind, target, detail) VALUES (new.id, new.kind, new.target, new.detail);
END;
-- messages_fts_ai / _ad / _au: same shape over (kind, to_t, text).
INSERT INTO actions_fts(actions_fts) VALUES ('rebuild');
INSERT INTO messages_fts(messages_fts) VALUES ('rebuild');
```

`messages` is only ever updated in `status`/`detail` (`src/store/v2.rs`), which the `_au` trigger ignores. The index
roughly triples the text size of `actions`/`messages`; acceptable for a local DB.

## Workflow

### Gate shell

```rust
// src/workflow/meta.rs
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum GateShell { #[default] Platform, Cmd, Pwsh, PowerShell, Sh, Bash }
impl GateShell {
    pub fn parse(s: &str) -> Option<Self>;  // trimmed, ASCII case-insensitive; "" → Platform; unknown → None
    pub fn as_str(self) -> &'static str;    // "", "cmd", "pwsh", "powershell", "sh", "bash"
    pub fn resolve(self) -> Self;           // Platform → Cmd on Windows, Sh on Unix; others unchanged
}
pub struct ShellInvocation { pub program: std::path::PathBuf, pub args: Vec<String>, pub raw_arg: Option<String> }
/// None when the program cannot be found. Never returns the WSL launcher for sh/bash.
pub fn resolve_shell_program(shell: GateShell) -> Option<std::path::PathBuf>;
pub fn shell_invocation(shell: GateShell, program: std::path::PathBuf, segment: &str) -> ShellInvocation;
pub fn gate_preflight_for(cmd: &str, shell: GateShell) -> anyhow::Result<()>;
pub fn gate_preflight(cmd: &str) -> anyhow::Result<()>; // = gate_preflight_for(cmd, GateShell::Platform)
```

`resolve_shell_program(shell.resolve())`:
- `Cmd` → `PathBuf::from("cmd")` (std resolves it to System32, which is correct).
- every other shell → the first `PATH` entry containing `<program>` (on Windows also `<program><ext>` for each
  `PATHEXT` extension; reuse the `on_path`/`pathexts` logic, refactored into `find_on_path(token) -> Option<PathBuf>`).
  On Windows, for `Sh` and `Bash`, candidates whose path starts (case-insensitively) with `%SystemRoot%` are skipped:
  `C:\Windows\System32\bash.exe` is the WSL launcher and would run the gate inside a Linux distribution.

`shell_invocation`:

| Shell | args | raw_arg |
|---|---|---|
| `Cmd` | `/D`, `/S`, `/C` | `"<segment>"` (Windows `CommandExt::raw_arg`; on Unix passed as a normal arg) |
| `Pwsh`, `PowerShell` | `-NoLogo`, `-NoProfile`, `-NonInteractive`, `-Command`, script | none |
| `Sh`, `Bash` | `-c`, segment | none |

The PowerShell script is `$ErrorActionPreference = 'Stop'; <segment>; if ($LASTEXITCODE) { exit $LASTEXITCODE }`: a
failing cmdlet becomes a terminating error (exit 1), a failing native program exits with its own code, success exits 0.
Gate segments are still split on `;` by `split_gate` and each runs in its own shell process (documented; PowerShell
blocks spanning `;` are not supported).

`gate_preflight_for`: same as today, plus for `Pwsh`/`PowerShell` a first token matching
`^[A-Za-z]+-[A-Za-z][A-Za-z0-9]*$` (Verb-Noun cmdlet) is accepted without a `PATH` lookup.

`GateJob` gains `pub shell: GateShell`. `run_gate` (in `src/workflow/gate.rs`) resolves the program once per job
(`None` → outcome `ok = false`, output `gate shell <name> not found on PATH`), builds each segment's `Command` from
`shell_invocation` (`.arg(raw)` on Unix / `.raw_arg(raw)` on Windows when `raw_arg` is set), and keeps everything else
unchanged: `.process_group(0)` on Unix, the poll loop, `kill_gate_tree`, `kill_exited_gate_tree`, reader deadlines.
`Engine::check_gate` passes `GateShell::parse(run.gate_shell.as_deref().unwrap_or("")).context("unknown gate shell")?`.

Submit (`submit_with_hc`): `SubmitReq` gains `gate_shell: Option<String>` and derives `Default`. Order:
1. `req.gate_shell.is_some()` and `caller` is `Caller::Agent(_)` → error
   `gate shell can only be chosen by the user; agent runs use [workflow].gate_shell`.
2. `shell = GateShell::parse(req.gate_shell.as_deref().unwrap_or(&cfg.workflow.gate_shell))`, `None` → error
   `unknown gate shell: <v> (use cmd, pwsh, powershell, sh or bash)`.
3. `shell != Platform` and `resolve_shell_program(shell)` is `None` → error `gate shell <name> not found on PATH`.
4. `gate_preflight_for(gate, shell)` replaces `gate_preflight(gate)`.
5. Row: `gate_shell = (shell != Platform).then(|| shell.as_str().into())`.

The agent gate allow-list check (exact `default_gate` / `gate_allow` match) is unchanged and still runs before preflight.
MCP `agm_workflow_submit` gets no shell parameter.

### Review record and the `.agents/`-only HEAD rule

`meta::reviewer_brief` appends one line (n = `run.review_rounds + 1`, sha12 = first 12 chars of `head_sha`):

```text
Review record: before sending your verdict, write .agents/reviews/<task_id>-<n>.md that names commit <sha12>, and commit only that file.
```

New helper in `engine.rs`:

```rust
/// HEAD differs from the gated SHA in a way that needs a new gate run. Commits that only touch `.agents/`
/// (review records, logs) do not count. Any git error counts as moved (fail-safe: re-gate).
fn head_moved(git: &dyn Git, run: &TaskRun) -> Result<bool>;
// head = git.head(wt)?; gated = run.head_sha (None → true); head == gated → false;
// else git.changed_outside_agents(wt, gated): Ok(files) → !files.is_empty(), Err(_) → true
```

- `review_pass`: first sets `run.review_ref = Some(format!(".agents/reviews/{}-{}.md@{}", task_id, review_rounds + 1, head_sha))`
  (only when `head_sha` is set); then `head_moved` replaces the `run.head_sha != head` comparison.
- `finalize_ready`: for `stage == "reviewing"` the `head != run.head_sha` test becomes `head_moved(git, run)?`.
- The value written to `head_sha` at `ready` is still the real HEAD (it may include the review commit).

### Re-run the gate after the docs stage

`advance_stage` calls a new `finish_docs(store, cfg, hc, git, run, now)` wherever it called `finalize_ready` for the
`docs_updating` stage (a `BÁO CÁO`/`ĐẠT` message from the docs terminal, or the docs terminal no longer live):

```text
finish_docs:
  if cfg.workflow.regate_after_docs && head_moved(git, run)?:
      run.docs_done = true; run.state = "gate_checking"
      if save_stage(store, run, "docs_updating", now)? (CAS):
          retire_stage(...)                       # existing guards: retire_workers, fresh hc get == opencode
          log workflow_docs "HEAD moved after docs: re-running gate"
      return
  finalize_ready(...)                            # unchanged path
```

`apply_gate_outcome` when `run.docs_done`:
- **pass**: `attempt += 1`, `last_error = None`, `head_sha = git.head(wt)?`; clean worktree → `ready` (no reviewer or
  docs spawn); dirty → `needs_attention("uncommitted changes after gate", paused_from = "gate_checking")`.
- **fail**: `attempt += 1`, `last_error = tail(output)`; `tier`, `tier_failures`, `brief_extra` unchanged; no worker
  feedback; `needs_attention("gate failed after docs stage: <first line>")` with `paused_from = "gate_checking"`.
- `resume` from that state goes back to `gate_checking`; `docs_done` stays true, so the next pass goes to `ready`.

### `BRANCHES.md` auto-ready

`SubmitReq` gains `branch_entry: Option<String>`; when set it must pass `branches::validate_entry` at submit (error
otherwise) and is stored in `task_runs.branch_entry`. CLI `--branch-entry <REPO/SLUG>`; MCP `agm_workflow_submit`
gains the optional string property `branch_entry`.

```rust
pub fn default_branch_entry(repo_cwd: &str, task_id: &str) -> String;
// file name of repo_cwd, ASCII-lowercased, every byte outside [a-z0-9._-] replaced by '-', then "/<task_id>"
```

`publish_ready` gains `git: &dyn Git` (callers `finalize_ready` and `apply_gate_outcome` have it). After the inbox
item and the `workflow_ready` action, when `cfg.workflow.update_branches`:

```text
branch_ready(store, git, run, now):
  file  = <repo_cwd>/BRANCHES.md
  entry = run.branch_entry or default_branch_entry(repo_cwd, task_id)
  head  = run.head_sha (full)
  result =
    review = run.review_ref, missing → error "no review record (the run had no review stage)"
    file must be a regular file → else error "<file> not found (agm never creates BRANCHES.md)"
    branches::update(store, git, Some(WORKFLOW_ACTOR),
        &BranchUpdate { file, entry, fields: [status=ready, head=<head>, review=<review_ref>],
                        worktree: Some(worktree_path) },
        Duration::from_secs(5), now)
  Ok  → log workflow_branch ok=true "<entry> ready"
  Err → log workflow_branch ok=false "<error>";
        open_inbox(None, "workflow", Some("branch"),
          "workflow <id> ready but BRANCHES.md was not updated: <error> — run: agm branch set <entry> status=ready head=<head> review=<review_ref or .agents/reviews/<id>-<n>.md@<sha>> --worktree <wt> --file <file>")
```

`branches::update` runs the full 0.4.1 guard (clean worktree, `head` = HEAD, review file committed at HEAD and naming
the reviewed SHA's first 7 chars, nothing outside `.agents/` changed since that SHA) and logs its own `branch` action
with actor `agm-workflow`. A failure never changes the run (it is already `ready`) and there is no retry. Known
interplay: a docs stage that edits files outside `.agents/` after the review makes the guard refuse; the inbox item
then tells the user to re-review or set the entry by hand.

### Auto-resume

`Engine::tick` already iterates `store.task_runs(true)` (which includes `paused`). `advance` gets an arm
`"paused" => maybe_auto_resume(store, cfg, run, now)`:

```text
maybe_auto_resume:
  cfg.workflow.auto_resume != "answered"                      → return
  paused_from not in {working, reviewing, docs_updating}      → return
  address = run.terminal (working) or run.stage_terminal      ; None → return
  T = store.terminal(address); missing, state != "live", or status == Some("blocked") → return
  senders = [address] + [T.name if set]
  store.answered_since(&senders, run.msg_seen_id, run.stage_ms)? false → return
  CAS paused → paused_from (paused_from = None, stage_ms = now, updated_ms = now)
  on CAS win: log workflow_resume actor agm-workflow, detail "<state> (auto: answered)"
```

```rust
// src/store/workflow.rs
/// A message to one of `terminals` with id > after_id whose sender is not one of `terminals`, or a successful
/// `reply` action (actions.kind = 'reply', ok = 1) targeting one of them with ts_ms >= since_ms.
pub fn answered_since(&self, terminals: &[String], after_id: i64, since_ms: i64) -> Result<bool>;
```

`actions::reply` logs `reply` with `target` = the inbox item's terminal and `ok` = whether `hc.send` succeeded, so a
failed reply never resumes a run. `msg_seen_id` is kept, as with the manual `resume`.

## `agm log --grep` with FTS5

`history::search` keeps its signature and output. When `q.grep` is `Some(g)` and `g.chars().count() >= 3`:
- actions filter: `id IN (SELECT rowid FROM actions_fts WHERE actions_fts MATCH ?<fts>)`;
- messages filter: `id IN (SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?<fts>)`;
- workflow (`task_runs.last_error`) filter: unchanged `LIKE` with `like_pattern(g)`.

```rust
/// FTS5 phrase for a literal substring: wrap in double quotes, double every inner quote.
pub fn fts_phrase(s: &str) -> String;
```

Shorter patterns use the existing `LIKE` filters everywhere. `--task`, `--kind`, `--limit`, ordering and the JSON shape
are unchanged. Behaviour change (documented): matching is Unicode case-insensitive for 3+ character patterns.

## Skills and MCP

### URI percent-decoding

`skills::parse_uri` after `skill://`: split into the raw name and the raw path at the first `/`, split the path on
`/`, then for the name and every segment:
1. reject raw `\`, `?`, `#`, `:`, NUL (as today);
2. decode `%XX` (either hex case) to a byte; a `%` not followed by two hex digits → `Invalid`;
3. the decoded bytes must be UTF-8 → else `Invalid`;
4. the decoded text must not contain `/`, `\`, `:`, `?`, `#`, NUL or any char below U+0020, and must not be empty,
   `.` or `..` → else `Invalid`; a decoded `%` is allowed (file `50%.md` is `50%25.md`).

The decoded name must pass `valid_skill_name`; the decoded segments must match `["SKILL.md"]` or
`["references", _, ..]`. `SkillUri::File` carries decoded values; `ResourceContent.uri` echoes the request.
`skill://index.json` is matched before decoding. Every Phase 3 rejection test keeps passing
(`..%2F..%2Fsecret` decodes to a segment containing `/`).

### Built-in operational skills

Files (LF, English, front matter `name` + `description`, exactly one H1, must pass `python scripts/lint_harness.py`):

| File | Content (outline) |
|---|---|
| `assets/skills/agm-worker-protocol/SKILL.md` | read `.agents/tasks/<ID>.md`; work only in the worktree; commit; forbidden lint bypasses; report with `agm send <to> --type "BÁO CÁO" --task <ID>` or MCP `agm_send` kind `REPORT`; ask with `HỎI`/`QUESTION` (the run pauses); never write `BRANCHES.md`, never kill or interrupt terminals |
| `assets/skills/agm-reviewer-protocol/SKILL.md` | review `base..head` from the brief; run the gate; write `.agents/reviews/<ID>-<n>.md` naming the reviewed commit (12+ chars) and commit only that file; send `ĐẠT`/`PASS` or `CHƯA ĐẠT`/`FAIL`; do not edit code |
| `assets/skills/agm-branch-ready-protocol/SKILL.md` | the 0.4.1 ready guard (clean worktree, `head` = HEAD, review record committed and naming the SHA, nothing outside `.agents/` changed since); `agm branch set <repo>/<slug> status=ready head=<sha> review=<file>@<sha> --worktree <wt> --file <abs BRANCHES.md>` or MCP `agm_branch_update`; workers are refused; `[workflow].update_branches` automates it |

```rust
// src/skills.rs
pub struct Skill { pub name: String, pub description: String, pub dir: PathBuf, pub skill_md: PathBuf,
                   pub builtin: Option<&'static str> }            // NEW: embedded text; None = on disk
pub const BUILTIN_SKILLS: [(&str, &str); 3];                       // (name, include_str!(…SKILL.md))
pub fn builtin_skills() -> Vec<Skill>;                             // dir/skill_md empty, description from front matter
pub fn catalog(cfg: &crate::config::SkillsCfg) -> Catalog;         // scan(paths) + built-ins when cfg.builtin
pub fn materialize_builtins(cat: &mut Catalog, root: &Path) -> anyhow::Result<()>;
```

`catalog`: start from `scan(&cfg.paths)`; when `cfg.builtin`, for every built-in: a disk skill with the same name moves
to `shadowed` with warning `"<name> in <dir> is shadowed by built-in"`; push the built-in; sort `skills` by name.
`read_resource`: a built-in with `rel == ["SKILL.md"]` returns its embedded text (`text/markdown`); any other `rel` →
`NotFound("built-in skill <name> has no references")`. `index_json` entries gain `"builtin": true|false` (built-ins
have `"dir": ""`). `materialize_builtins` writes each built-in to `<root>/<name>/SKILL.md` when the file is missing or
differs, then points `dir`/`skill_md` there; `agm skills resolve` calls it with
`root = <AGM_HOME>/skills/builtin-<CARGO_PKG_VERSION>` before `resolve`. `agm skills ls` shows `(built-in)` as the
source and `--json` gains `"builtin"`. `src/mcp.rs` `with_skill_catalog` and `src/ops.rs` use `catalog(&cfg.skills)`.

### MCP prompts

- `initialize` capabilities add `"prompts": {"listChanged": false}`.
- `prompts/list` → `{"prompts": [{"name", "description": short_description, "arguments": [{"name": "request",
  "description": "What to apply the skill to (optional)", "required": false}]}]}` — one per catalog skill (built-ins
  included), sorted by name, no pagination.
- `prompts/get` with `params.name` (missing or not a string → `-32602 "name must be a string"`) and optional
  `params.arguments` (an object; a key other than `request` → `-32602 "unknown prompt argument: <k>"`; a non-string
  value → `-32602 "prompt argument <k> must be a string"`). The name must be a catalog key (else
  `-32602 "unknown prompt: <name>"`, checked before any file access); the text comes from
  `skills::read_resource(cat, "skill://<name>/SKILL.md")` (errors map exactly like `resources/read`). Result:
  `{"description": <short description>, "messages": [{"role": "user", "content": {"type": "text", "text": <t>}}]}`
  with `t = "Apply the skill \"<name>\"" + (" to: <request>" when non-empty) + ".\n\n" + <SKILL.md text>`.
- Config load error → `-32603`. Prompts are read-only and open to every role (same rule as resources).

## Provider block for managed successor sessions

```rust
// src/policy.rs
/// "provider budget <scope> exceeded the hard limit: <v>% / <hard>%" for the first `block` budget of `provider`
/// whose fresh percent is >= hard; None otherwise (stale/missing data never blocks).
pub fn provider_budget_exceeded(store: &Store, cfg: &Config, provider: &str, now_ms: i64) -> Result<Option<String>>;
/// claude-code → "claude", codex → "codex", other apps → Ok(None).
pub fn successor_blocked(store: &Store, cfg: &Config, app: &str, now_ms: i64) -> Result<Option<String>>;
```

`spawn_blocked_by_provider` is re-implemented on top of `provider_budget_exceeded` and keeps its exact message
(`… (template <t> is blocked)`). `successor_blocked` appends ` (successor session for <app> is blocked)`.

`actions::spawn_successor_precheck(store, cfg, task, old_name, old_addr, rot_id, spec, now)` — **signature change**
(adds `cfg` and `now`); after the task-budget check it returns `Err(ProviderBlocked(reason).into())` when
`successor_blocked(store, cfg, &spec.app, now)?` is `Some`. Callers: `src/rotation.rs` and
`tests/actions_test.rs`.

`src/rotation.rs` `advance_interactive`:
- state `pending`: after the idle checks and before the handoff file is created or `hc.send` is called, if
  `policy::successor_blocked(store, cfg, app, now)?` is `Some(reason)` → `rotation_wait(store, r, &reason, now)` and
  return (no handoff request while the successor could not start);
- state `handoff_ready`: a precheck error that downcasts to `actions::ProviderBlocked` → `rotation_wait` and return
  (state stays `handoff_ready`); other precheck errors keep the existing `needs_attention`.

```rust
/// Record the wait once per reason: UPDATE rotations SET detail = ?2, updated_ms = ?3
/// WHERE id = ?1 AND COALESCE(detail, '') <> ?2; when one row changed, log action `rotation_wait`
/// (actor POLICY_ACTOR, target = old terminal, ok = false). No inbox item (the budget opened one).
fn rotation_wait(store: &Store, r: &Rotation, reason: &str, now: i64) -> Result<()>;
```

Nothing here calls `hc.kill`, `hc.interrupt`, `actions::kill` or `actions::interrupt`; the old session keeps running.

## Linux pidfd termination (`src/proc.rs`)

`terminate_plan` today refreshes a PID, compares its identity (start time, name, cmd, exe) with the snapshot and then
signals it by PID; on Unix a PID reused between the check and the signal could be hit. On Linux the order becomes:

```text
for each planned pid with a snapshot entry:
  fd = pidfd_open(pid)                       # libc::syscall(libc::SYS_pidfd_open, pid, 0)
    ESRCH            → process already gone: skip
    any other error  → fail closed: do not signal; record as attempted (reported as survivor if still alive)
  refresh + identity comparison (unchanged code; a changed name/cmd/exe still bails)
  pidfd_send_signal(fd, SIGKILL, null, 0)    # libc::syscall(libc::SYS_pidfd_send_signal, …)
    Ok    → killed
    ESRCH → exited meanwhile, not killed
  fd closed (OwnedFd)
```

Because the pidfd is opened before the identity check, the check and the signal refer to the same process: if the
original exited before `pidfd_open`, the refreshed identity no longer matches (skip); if it exits afterwards, the
signal fails with `ESRCH` and cannot reach a process that reused the PID. Windows keeps its handle-based `terminate`;
other Unix targets keep `process.kill()`. `kill_unreaped_gate_group` (`killpg` on the unreaped shell PID) is unchanged
and its per-PID follow-up goes through the new path. `plan_kill`'s Claude Code/Codex refusal is unchanged.

Helpers (`#[cfg(target_os = "linux")]`, private): `struct PidFd(std::os::fd::OwnedFd)`,
`fn open(pid: u32) -> std::io::Result<PidFd>`, `fn kill(&self) -> std::io::Result<()>`. Unit tests live in an inline
`#[cfg(all(test, target_os = "linux"))] mod pidfd_tests` because the helpers are private.

## CLI summary

```text
agm workflow submit <TASK_ID> --repo <PATH> … [--gate-shell SHELL] [--branch-entry REPO/SLUG]
```

Help (English): `--gate-shell` "Shell for the gate: cmd, pwsh, powershell, sh or bash (default: [workflow].gate_shell,
then the platform shell)"; `--branch-entry` "BRANCHES.md entry updated when the run is ready (default:
<repo dir>/<task id>; needs [workflow].update_branches = true)". No other command changes.

## Testing strategy

- Pure functions: `GateShell::parse/resolve`, `shell_invocation`, `gate_preflight_for`, `default_branch_entry`,
  `history::fts_phrase`, `skills::parse_uri` decoding — `tests/workflow_meta_test.rs`, `tests/history_test.rs`,
  `tests/skills_test.rs`.
- Store: v6 → v7 and v7 → v8 migrations of populated DBs, `answered_since` — `tests/store_v2_test.rs`,
  `tests/workflow_store_test.rs`, `tests/store_test.rs` (table list gains the FTS tables).
- Real shells: `tests/workflow_gate_test.rs` (pwsh/bash cases skip with a printed note when the program is missing).
- Engine: `tests/workflow_test.rs` with the existing `WfHc`/`WfGit`/`FakeGate` fakes; `WfGit` gains
  `file_at_head` and `changed_outside_agents` (configurable, default `["src/lib.rs"]` so existing "HEAD moved" tests
  keep re-gating); `FakeGate` records each `GateJob`'s shell.
- MCP: `tests/mcp_test.rs` (prompts, built-ins, decoded URIs, `branch_entry`).
- Rotation: `tests/rotation_test.rs` (successor block waits, no kill/interrupt/send calls on the fake).
- Linux only: inline pidfd tests in `src/proc.rs`; CI (`.github/workflows/ci.yml`, branch `chore/ci-techdebt`) runs
  them; locally only Windows is available, so the implementer cannot run them.

## Cross-branch notes

- `chore/ci-techdebt` (not yet merged) adds CI and changes the `queued` arm of `advance` in `src/workflow/engine.rs`
  (review finding A2). Start Phase 4 from `main` after it is merged, or expect conflicts in `advance` and
  `tests/workflow_test.rs`.
- `docs/agm-0.7.0` (not yet merged) adds a "Từ 0.5.0 đến 0.7.0" section to `docs/AGM-0.4.0-GUIDE.md`; the 0.8.0 section
  of the release task goes after it when present.
