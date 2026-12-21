# agm Phase 3 — Skills over MCP, role-filtered MCP, TUI workflows, provider hard block — design

Status: shipped in **agm 0.7.0**, built on Phase 2's `task_runs`, `workflow::Engine` and 10-tool MCP list. For usage, see [skills over MCP](../../../docs/AGM-0.4.0-GUIDE.md#105-skills-over-mcp-070).
Implementation plan in the `agmag` source repository: `docs/superpowers/plans/2026-11-30-agm-phase3-skills-mcp-plan.md`.
Phase 2 design (conventions reused here): `docs/superpowers/specs/2026-11-30-agm-phase2-workflow-design.md`.

## Open questions for the user (defaults are already chosen; the plan implements the defaults)

1. **Tools left to restricted roles.** Default: exactly the three the upgrade spec names — `agm_send`, `agm_quota`,
   `agm_branch_get` — plus all `resources/*`. The read-only `agm_approval_check`, `agm_workflow_status`, `agm_ps`
   and `agm_inbox` are hidden too. Say if any read-only tool should be added back.
2. **Which roles are restricted.** Default: `worker`, `explore`, `auditor`, and `audit` (the spelling used in
   `actions::SpawnReq` docs). Every other role, and no role, gets the full tool set.
3. **Template → provider mapping for the hard block.** Default: only explicit `[templates."<name>"] provider = "<quota provider>"`
   entries in `providers.toml`; nothing is inferred from a template's `command:`.
4. **Stale quota and the block.** Default: stale or missing quota data does **not** block (same "stale = no data" rule
   `policy::provider_percent` already applies to every provider budget).

## Changes from the original proposal

| Upgrade spec says | This design | Why |
|---|---|---|
| Built-in skill `skill://agm/branch-ready-protocol/SKILL.md` | deferred to **Phase 3b** | the URI has two path levels before `SKILL.md`, which breaks the `skill://<name>/…` grammar, and its content is not specified |
| `agm mcp --role worker` or role from `HC_TERMINAL_ID` | both are read and **the most restrictive wins**; `--role` can restrict but never widen | a worker must not unlock tools by passing `--role manager` |
| Restricted roles "hide and hard-block `agm_spawn`, `agm_branch_update`" and allow "safe tools" | an **allowlist** (`agm_send`, `agm_quota`, `agm_branch_get`); everything else — including Phase 2's `agm_workflow_submit` — is hidden and refused | fail-closed: a tool added later is hidden from workers until someone allowlists it |
| "`agm budget set provider:... --action block` (when template/provider mapping is configured)" | `block` is valid only for `provider:` scopes; mapping is `[templates."<name>"].provider`; the check runs in `actions::spawn_precheck` (so CLI, MCP, rotation and the workflow engine all obey it) | single choke point |
| `agm tui` gets an always-on `── WORKFLOWS ──` block | a new selectable section `workflows` (`view workflows …`), rendered by the dashboard text renderer and shown as a bridged panel in the ratatui overview, like Budgets | the overview keeps `MAX_VIEW = 3`; Phase 2 of the TUI already bridges text sections |
| URIs may carry any characters | `%`, `\`, `:`, `?`, `#`, NUL and `.`/`..`/empty segments are rejected (no percent-decoding) | fail-closed path-traversal defence; skill files use plain names |
| `resources/list` + `resources/read` | also `resources/templates/list` (two URI templates) | MCP clients (Claude Code) call it; it is static |

Deferred to **Phase 3b** (not in this plan): built-in operational skills (embedded `agm-*` skills), percent-decoding of
URIs, `resources/subscribe` / `listChanged` notifications, inferring a template's provider from its `command:`,
the MCP `prompts` capability, a provider block for managed Claude/Codex successor sessions
(`actions::spawn_successor_precheck`).

## Goals

1. One skill store on disk (`[skills].paths`) served to every MCP client as resources: a ~30-token-per-skill
   catalog (`resources/list`) and on-demand file reads (`resources/read`), with path traversal rejected.
2. `agm skills ls | resolve <csv>` for headless sessions that do not mount MCP (`skill_refs:` in task briefs).
3. Role-filtered MCP: workers/explorers/auditors can mount `agm mcp` safely — they read skills, send messages,
   read quota and BRANCHES.md, and can never spawn, write BRANCHES.md or submit workflows.
4. `agm tui` shows workflow runs (task, tier, attempt, state, terminal) and renders cleanly at 110 columns.
5. `agm budget set provider:<p>:<min> --soft S --hard H --action block` refuses spawns of templates mapped to `<p>`
   while the hard limit is exceeded; the workflow engine waits instead of failing.

Non-goals: no new crate (no YAML library — front matter is parsed by hand), no async, no write access to skill
files, no change to the 0.6.0 tool semantics for non-restricted callers.

## Hard rules

Same as Phase 2: synchronous crate, no new dependency, `cargo test --offline` + `cargo clippy --all-targets -- -D warnings`
(+ `cargo fmt --check`) green after every task, `Caller::Agent` only in `src/mcp.rs`, no kill/interrupt path added,
`#[serde(default)]` for every new config section, LF for new files and original endings for edited ones
(`src/main.rs`, `src/tui.rs`, `CHANGELOG.md` are CRLF). No schema change in Phase 3 (schema stays v6).

## Configuration

```toml
[skills]
paths = [
  "D:/.harnessing/hydromet-viz-v1/skills",
  "C:/Users/me/.gemini/config/plugins/teach/skills",
]

[templates."worker-mid"]
provider = "opencode-go"      # quota provider name as shown by `agm quota`

[templates."worker-strong"]
provider = "codex"
```

```rust
// src/config.rs
#[derive(Deserialize, Debug, Clone, Default, PartialEq)]
#[serde(default, deny_unknown_fields)]
pub struct SkillsCfg { pub paths: Vec<String> }

#[derive(Deserialize, Debug, Clone, Default, PartialEq)]
#[serde(default, deny_unknown_fields)]
pub struct TemplateCfg { pub provider: Option<String> }

// in Config:
#[serde(default)] pub skills: SkillsCfg,
#[serde(default)] pub templates: BTreeMap<String, TemplateCfg>,
```

Validation (in `Config::load`, after the `[workflow]` check): every `skills.paths` entry non-blank (relative paths are
allowed by the parser but skipped with a warning by the scanner); every `templates.*.provider`, when set, non-blank
with no whitespace.

## Skills (`src/skills.rs`, `pub mod skills;` in `src/lib.rs`)

```rust
pub struct Skill { pub name: String, pub description: String, pub dir: PathBuf, pub skill_md: PathBuf }
pub struct Catalog { pub skills: Vec<Skill>, pub shadowed: Vec<Skill>, pub warnings: Vec<String> }
pub struct FrontMatter { pub name: Option<String>, pub description: Option<String> }

pub fn parse_front_matter(text: &str) -> FrontMatter;
pub fn valid_skill_name(s: &str) -> bool;            // ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$
pub fn scan(paths: &[String]) -> Catalog;
pub fn short_description(s: &str) -> String;         // whitespace collapsed, max 160 chars + "…"
pub enum SkillUri { Index, File { name: String, rel: Vec<String> } }
pub enum ResourceError { Invalid(String), NotFound(String), Io(String) }
pub fn parse_uri(uri: &str) -> Result<SkillUri, ResourceError>;
pub struct ResourceContent { pub uri: String, pub mime_type: String, pub text: String }
pub fn read_resource(cat: &Catalog, uri: &str) -> Result<ResourceContent, ResourceError>;
pub fn list_resources(cat: &Catalog) -> Vec<serde_json::Value>;
pub fn index_json(cat: &Catalog) -> serde_json::Value;
pub fn resolve(cat: &Catalog, csv: &str) -> anyhow::Result<Vec<(String, PathBuf)>>;
```

**Front matter.** Strip a UTF-8 BOM, normalise CRLF to LF. The file must start with a line `---`; the block ends at
the next line that is exactly `---`. Inside, only top-level `name:` and `description:` (column 0) are read:
- `key: value` → value trimmed; surrounding `"…"` (with `\"` and `\\` unescaped) or `'…'` (with `''` → `'`) removed;
- `key: >`, `>-`, `|`, `|-` (block scalar) → the following lines indented by at least one space, joined with a single
  space (catalog use only — line breaks do not matter);
- anything else is ignored; no front matter → both `None`.

**Scan.** For each entry of `paths`, in order: not absolute → warning `"skipped relative path <p>"`; not a directory →
warning `"missing <p>"`. Read its direct children sorted by file name; a child directory `D` containing a regular
file `SKILL.md` (≤ 1 MiB; bigger → warning) is a skill. Name = front-matter `name` if `valid_skill_name`, else the
directory name if valid, else warning and skip. Description = front-matter `description` or `""`. The first skill
with a given name wins (`skills`); later ones go to `shadowed` with a warning `"<name> in <dir> is shadowed by <dir>"`.
`skills` is sorted by name. One level only — no recursion.

**URIs.**
- `skill://index.json` → `SkillUri::Index`.
- `skill://<name>/SKILL.md` and `skill://<name>/references/<seg>(/<seg>)*` → `SkillUri::File`.
- Rejected with `ResourceError::Invalid` (JSON-RPC `-32602`): wrong scheme; any of `%`, `\`, `:` (after the scheme),
  `?`, `#`, NUL; an empty, `.` or `..` segment; a name that fails `valid_skill_name`; a path that is neither
  `SKILL.md` nor `references/<…>`; `references` with no file segment.

**Read.** `Index` → `index_json` serialised, mime `application/json`. `File` → look up `name` in `cat.skills`
(exact, case-sensitive; unknown → `NotFound`, JSON-RPC `-32002`). Join `skill.dir` + segments; `canonicalize` both
the skill dir and the target (missing target → `NotFound`); the target must `starts_with` the canonical skill dir
(else `Invalid("path escapes the skill directory")` — catches symlinks/junctions) and be a regular file ≤ 1 MiB
(else `Invalid`); content must be UTF-8 (else `Invalid`). Mime: `.md` → `text/markdown`, `.json` →
`application/json`, everything else `text/plain`. The returned `uri` is the requested URI.

**List.** `list_resources` returns the index first, then one entry per skill:

```json
{"uri": "skill://index.json", "name": "skill-index", "description": "Catalog of all skills (JSON)", "mimeType": "application/json"}
{"uri": "skill://<name>/SKILL.md", "name": "<name>", "description": "<short_description>", "mimeType": "text/markdown"}
```

`index_json` = `{"skills": [{"name", "description" (full, whitespace-collapsed), "uri", "dir"}]}`.

**Resolve.** Split `csv` on `,`, trim, drop empty entries, keep order, drop duplicates. Every name must be in
`cat.skills` (exact); otherwise `Err` listing all unknown names, nothing returned. Result paths are absolute
`skill_md` paths.

## MCP changes (`src/mcp.rs`)

```rust
pub struct McpCtx<'a> {
    pub store: &'a Store, pub hc: &'a dyn Hc, pub git: &'a dyn Git, pub cfg_path: PathBuf,
    pub caller_terminal: Option<String>, pub clock: fn() -> i64,
    pub role: Option<String>,          // NEW: value of `agm mcp --role`
}
pub const RESTRICTED_ROLES: [&str; 4] = ["worker", "explore", "auditor", "audit"];
pub const RESTRICTED_TOOLS: [&str; 3] = ["agm_send", "agm_quota", "agm_branch_get"];
pub fn restricted_role(ctx: &McpCtx) -> Option<String>;
```

Every `McpCtx { … }` literal (`src/main.rs`, `tests/mcp_test.rs`) gains `role: None` (or the role under test).

**`initialize`** capabilities become
`{"tools": {"listChanged": false}, "resources": {"subscribe": false, "listChanged": false}}`.

**`resources/list`**, **`resources/templates/list`**, **`resources/read`** (new arms in `handle_message`). Each loads
`Config::load(&ctx.cfg_path)` (error → JSON-RPC `-32603` with the message) and `skills::scan(&cfg.skills.paths)`
per request (one directory level — cheap; no cache, so edits show up immediately).
- `resources/list` → `{"resources": list_resources(&cat)}` (no pagination; `nextCursor` omitted).
- `resources/templates/list` → `{"resourceTemplates": [{"uriTemplate": "skill://{name}/SKILL.md", "name": "skill", "mimeType": "text/markdown"}, {"uriTemplate": "skill://{name}/references/{path}", "name": "skill-reference"}]}`.
- `resources/read` with `params.uri` (missing / not a string → `-32602`) →
  `{"contents": [{"uri", "mimeType", "text"}]}`; `Invalid` → `-32602`, `NotFound` → `-32002`
  (`"resource not found: <uri>"`), `Io` → `-32603`.
- Resources are available to every role.

**Role filter.**
- `normalize(role) = role.trim().to_ascii_lowercase()`, empty → none.
- `restricted_role(ctx)`: (1) the flag role, if it is in `RESTRICTED_ROLES`; else (2) when `caller_terminal` is set:
  `ctx.store.terminal(t)` → `row.role` or `row.labels["agm.role"]`, normalised, if restricted; a store **error** here
  → `Some("unknown")` (fail-closed); else (3) `None`.
- `tools/list`: when restricted, only tools whose name is in `RESTRICTED_TOOLS`.
- `tools/call`: when restricted and the name is a defined tool but not allowlisted → JSON-RPC error `-32602`
  `"tool not available for role <role>: <name>"`, and `store.log_action(mcp_actor, "mcp_denied", name, "role=<role>", false, now)`.
  This check runs before argument parsing, so a refused call never touches `hc`, git, files or `actions`.
  Undefined names keep the existing `"unknown tool: <name>"`.
- Phase 2's worker check inside `agm_workflow_submit` stays (defence in depth).

**CLI.** `Cmd::Mcp { #[arg(long)] role: Option<String> }`, help:
`"Restrict the tool set for this role (worker, explore, auditor, audit). The caller terminal's role in agm.db also applies; the most restrictive wins"`.
`main.rs` passes `role` into `McpCtx`.

## `agm skills`

```text
agm skills ls [--json]           # table: name | source dir | description (short); then warnings (stderr) and shadowed entries
agm skills resolve <CSV> [--json]   # one absolute SKILL.md path per line, input order; --json: [{"name","path"}]
```

Unknown names in `resolve` → exit 1, stderr lists them, stdout empty. `ls --json` →
`{"skills": [{"name","description","dir","skill_md","uri"}], "shadowed": [...], "warnings": [...]}`. Both read
`providers.toml` only (no DB access needed, but opening the DB is harmless; keep it in `run()` with the other
commands).

## Provider hard block

```rust
// src/policy.rs
pub fn validate_budget(scope: &str, soft: f64, hard: f64, action: &str) -> Result<&'static str>; // returns the unit
pub fn spawn_blocked_by_provider(store: &Store, cfg: &Config, template: &str, now_ms: i64) -> Result<Option<String>>;
```

- `validate_budget` is today's checks from `ops::budget_set` moved into the lib (same messages), plus: actions
  `notify | interrupt | kill` for any scope (unchanged), `block` **only** for `provider:` scopes (task scope →
  error mentioning `block`). `ops::budget_set` calls it. The clap help of `--action` becomes
  `"Action when the hard limit is hit: notify, interrupt or kill (task scopes; never applied to Codex/Claude), or block (provider scopes: refuse spawns of templates mapped to that provider)"`.
- `spawn_blocked_by_provider`: provider = `cfg.templates[template].provider`, none → `Ok(None)`. For every budget with
  `action == "block"` and scope `provider:<p>:<w>` where `p == provider`: `provider_percent(store, cfg, p, w, now_ms)?`
  is `Some(v)` with `v >= hard` → `Some("provider budget <scope> exceeded the hard limit: <v:.0>% / <hard:.0>% (template <t> is blocked)")`.
- `actions::spawn_precheck(store, cfg, req, replacing, now: i64)` — **signature change**; after the task-budget check
  it calls `spawn_blocked_by_provider(store, cfg, &req.template, now)` and bails with the reason. Callers to update:
  `actions::spawn` (pass `now`) and `src/rotation.rs` (`spawn_precheck(store, cfg, &req, Some(&t.address), now)`).
  A blocked OpenCode rotation therefore fails *before* the old worker is stopped (existing precheck-before-kill rule).
- `budgets_tick`: for a `block` budget reaching `hard`, the inbox text adds `"; spawns of templates mapped to <p> are blocked"`.
  No kill/interrupt for provider scopes (unchanged).
- Workflow engine (`attempt_spawn`, Phase 2 design step 2½): after the worker-slot check and before `hc.ls`, if
  `spawn_blocked_by_provider` returns a reason → stay `spawning`; when the reason differs from `last_error`, CAS-store
  it in `last_error` and log `workflow_wait`. No inbox item (the budget already opened one). When the block lifts the
  next tick spawns normally.

## TUI workflows view

```rust
// src/dashboard.rs
#[derive(Debug, Clone, PartialEq)]
pub struct WorkflowView {
    pub task_id: String, pub tier: String, pub attempt: i64, pub state: String,
    pub terminal: String,          // name of the current stage terminal (stage_terminal, else terminal), address if no name, "-" if none
    pub age_s: i64,                // now - updated_ms
    pub last_error: Option<String>,// first line, only for paused / needs_attention
}
// Snapshot gains: pub workflows: Vec<WorkflowView>,
```

`snapshot()` fills `workflows` from `store.task_runs(false)`: every non-final run, plus `ready`/`cancelled` runs
updated in the last 24 h; order `needs_attention`, `paused`, other active states (newest `updated_ms` first), then
final ones; at most 50 rows.

`Section::Workflows` (name `"workflows"`) is added to `Section::ALL` (before `Messages`) and to `Section::SELECTABLE`;
`Section::DEFAULT` and `MAX_VIEW` are unchanged. Text renderer (`render_section`):
- header `section("◇", "WORKFLOWS", width)` (a single-width glyph like the other section icons; avoid emoji);
- empty → gray `  (no workflow runs — agm workflow submit <ID> --repo <PATH>)` wrapped with `wrap_plain_words`;
- otherwise a gray column header and one row per run, at most 20 rows then gray `  … N more`:
  `  {task:<24} {tier:<6} {attempt:>3}  {state:<15} {terminal:<14} {age:>6}` (use `pad_cells`/`one_line` so CJK
  widths are right; age via `format_age_s`); state colour: `needs_attention` red, `paused` yellow, `ready` green,
  `cancelled` gray, others cyan; for paused/needs_attention a second gray line `    └ <last_error>` cut with
  `one_line(…, max_w - 6)`;
- the body must not contain `── ` (test `section_body_drops_header` iterates `Section::ALL`).

ratatui overview (`src/board/global_view.rs`): `Section::Workflows` joins the bridged arm of
`section_desired_rows` and `draw_section` (`draw_bridged`), `section_title` returns `"Workflows"`. Every
`Snapshot { … }` literal (`src/board/app.rs`, `src/board/global.rs` test helpers) gets `workflows: Vec::new()`.
`src/board/ansi.rs` test `real_dashboard_section_roundtrip` adds `Section::Workflows`.

## Testing strategy

- `tests/skills_test.rs`: front matter forms, scan (shadowing, warnings, sorting, one level), URI parsing, traversal
  rejection (incl. a symlink escape test under `#[cfg(unix)]` and a junction-free Windows variant using `..`),
  read size/UTF-8 limits, resolve.
- `tests/mcp_test.rs`: capabilities, `resources/*` over a temp `providers.toml` (`cfg_path` points to it), role filter
  by flag, by DB role, flag cannot widen, store error fails closed, denied call logged and side-effect free,
  resources open to workers.
- `tests/cli_test.rs`: `agm skills ls|resolve`, `agm mcp --help` mentions `--role`, `budget set … --action block`
  accepted for provider and refused for task scopes, help still ASCII.
- `tests/policy_test.rs` / `tests/actions_test.rs`: `validate_budget`, `spawn_blocked_by_provider`, `spawn_precheck`
  refusal, `agm_spawn` refusal via MCP, rotation precheck.
- `tests/workflow_test.rs`: engine waits while blocked, spawns after the block lifts.
- `tests/dashboard_test.rs` + `tests/global_view_test.rs`: workflows section at 60/110 columns, panel title, ASCII mode.
