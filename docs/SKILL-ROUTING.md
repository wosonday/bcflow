# Skill Routing by Phase, Role and Work Type

The [four-role team](AGM-TEAM.md) uses OpenCode Free-Only (`opencode/deepseek-v4.1-flash-free`) for narrow leaf `worker-fast` tasks, and native **Codex (`openai/gpt-6.3-astra`)** + **`agy` effort `medium`** (`gemini-4-hydrogen-medium` / `gemini-4-neon-medium` / `claude-sonnet-5-5-medium`) for `worker-mid` and `worker-strong`. The tier determines model routing, scope, tests and review.

This is the operational guide for selecting skills alongside Ponytail in [AGENTS-TUTORIAL.md](../AGENTS-TUTORIAL.md). Use `agm skills resolve <csv>` to resolve a comma-separated list to local `SKILL.md` paths; check the target client's actual skill IDs separately.

## 1. Compose Three Layers

1. **Behavior:** Ponytail controls completeness, reuse and unnecessary complexity. It does not replace design, debugging, testing or review workflows and does not consume a workflow/domain slot.
2. **Workflow:** select the skill for the current phase from the matrix below. Start with one workflow; add another only when a concrete phase requirement calls for it.
3. **Domain:** normally add one skill for the actual stack or artifact. Rust, frontend, database and document skills are task-specific, not a universal startup bundle.

**One workflow plus one domain skill is a default, not a hard cap.** Final `verification-before-completion` and requirements imposed by the active client or project must not be dropped to meet a number. Record additional skills and their reason in the brief or task log. Mechanical work may use no workflow/domain skill; its required checks still run.

Keep skills discoverable and read their full instructions only when relevant. Changing phase changes what to select next; it does not uninstall skills or erase instructions already read from the conversation. Start a fresh session with a compact handoff if accumulated context becomes a problem.

For CEO and Codex High, use [Context Rotation](CONTEXT-ROTATION.md): proactively request a managed handoff at 50% context used, with a safe handoff band through 55%; choose an earlier target (normally 40%) for long/context-heavy work. Preserve selected skills, resolved references, approved permissions and active task IDs in the successor's handoff instead of restarting discovery or duplicating work.

### 1.1. Task Complexity Scoring (SNC Rubric for Tier Selection)

Before assigning a worker tier (`tier: nhanh | vừa | mạnh`) or skipping design/planning, the manager scores the task on three axes adapted from `common-task-complexity-routing` ([agent-skills-standard](https://github.com/HoangNguyen0403/agent-skills-standard)):

| Axis | `0` (Low) | `1` (Medium) | `2` (High) |
|---|---|---|---|
| **Spread (`S`)** | 1-2 files inside one module | 3-5 files across 1-2 modules | Cross-cutting (>5 files or multi-package/schema/IPC boundary) |
| **Novelty (`N`)** | Existing pattern, rename or mechanical fix | Clear spec with minor edge-case decisions | Ambiguous spec, new algorithm/protocol or 2 prior gate failures |
| **Centrality (`C`)** | Leaf utility, docs or isolated UI/test | Shared service or standard API handler | Core auth, lock/state machine, DB migration, security or `touches_hotspot: true` |

Map the total **SNC score (`S + N + C`, 0-6)** and any hotspot flag to the execution tier and phase gates:

| SNC Score / Guard | Default `tier` | Phase and routing requirement |
|---|---|---|
| **0-1** (with `C = 0`) | `nhanh` (`worker-fast`: OpenCode Free) | Direct `implementation`; use `work_type: mechanical` (`skills:` empty) for pure rename/format tasks, or `feature`/`bugfix` when logic changes |
| **2-3** (with `C <= 1`) | `vừa` (`worker-mid`: `agy` effort `medium` or Codex WSL) | Direct `implementation` with one primary workflow (`test-driven-development` or `systematic-debugging`) plus one domain skill |
| **4-6**, `C = 2`, or `touches_hotspot: true` | `mạnh` (`worker-strong`: Codex or `agy` effort `medium`) | Do **not** dispatch to `worker-fast` (OpenCode Free); run `system-design` / `adr` / `writing-plans` first when `N = 2`, and require independent cross-family review for high-risk paths |

The canonical implementation of this mapping is `get_tier()` in `scripts/harness_routing.py`, and Task Briefs may include `snc: S/N/C` (checked by `templates/check_brief.py`).

- **OSS Prior-Art Research (`N = 2` / Unfamiliar Features):** Before coding an unfamiliar feature or technique from scratch (when no proven pattern exists in-repo; skip for `N = 0` mechanical edits or familiar `≤ 3` file fixes), the Coordinator/Architect searches and compares **2–3 established GitHub open-source implementations** during `discovery` / `system-design` / `planning` (comparing architecture, trade-offs, edge cases, maintenance, and **license compatibility**; optionally offloading the comparison to `agy` or `gemini-api` without sending repo secrets). Choose whether to adopt an existing package or adapt a proven pattern, and record the decision in `.agents/decisions/<ID>.md` or Brief `refs:` before dispatching workers—avoiding trial-and-error coding, wasted tokens, and unnecessary custom complexity. Workers remain scope-locked to the Brief and do not browse GitHub.

When `C = 2`—or when a flow involves event ordering, retries, or multi-state transitions even with `C < 2`—**assess** whether opt-in Layer 4 TLA+/TLC modeling applies ([VERIFICATION-LAYERS.md](VERIFICATION-LAYERS.md#6-layer-4-opt-in-tla--tlc-statechart-playbook)); do not default to TLA+ for CRUD or UI work, and treat `/statechart` or `/create-formal-verification-skill` as optional repo patterns resolved via `skill_refs` only if installed.

## 2. Canonical Workflow Matrix

The first column contains logical phase IDs, not CLI commands. The third column identifies the owner and the condition for any additional skill. Lint rejects deleted or weakened rows.

<!-- harness:skill-routing:start -->
| Role | Primary workflow | Owner and selection condition |
|---|---|---|
| `discovery` | `brainstorming` | Claude CEO or agy Co-Architect: clarify a new or ambiguous goal; optionally use `grill-me` for unresolved assumptions instead of a second duplicate interview |
| `system-design` | `system-design` | Claude or agy Opus/Argon: boundaries, APIs, data flow, scale, reliability and trade-offs; Codex may advise on hard engineering constraints |
| `adr` | `architecture` | Architect: record or evaluate a concrete decision and its consequences; use after design when an ADR is needed |
| `planning` | `writing-plans` | Claude CEO or Codex manager: translate an approved design into scoped tasks and acceptance commands |
| `test-strategy` | `testing-strategy` | Manager or senior engineer: plan coverage across components, critical paths or missing test architecture |
| `feature` | `test-driven-development` | Workers, Codex Dev or agy Dev: implement non-trivial logic with behavior tests; add the relevant domain skill |
| `bugfix` | `systematic-debugging` | Capable worker, Codex or agy: reproduce and find the cause before editing; add domain knowledge for the failing area |
| `review-fix` | `receiving-code-review` | Original implementer: validate feedback against the code; add debugging if the cause is still unknown |
| `review-request` | `requesting-code-review` | Manager or authorized implementer: package requirements, exact base/head and test evidence for the existing independent reviewer |
| `review` | `code-review` | Fresh independent Codex, agy or qualified OpenCode reviewer: correctness, security, performance and tests; add a relevant domain skill |
| `audit` | `script/CI` | Deterministic lint, typecheck, tests, build and scope checks; call an agent only to interpret a failure |
| `docs` | `documentation` | agy Docs: technical docs, API docs, runbooks and reports; add an artifact skill only for the requested format |
| `verification` | `verification-before-completion` | Implementer, reviewer, manager or Copilot: run the required checks, inspect actual output and report limitations before claiming completion |
| `skill-authoring` | `writing-skills` | Assigned agy Argon or Codex: change reusable skills; use `skill-creator` when creating a new skill, not for every harness wording edit |
| `mechanical` | `none` | Worker: scoped rename, formatting or simple wording; no discovery/TDD ritual, but retain project checks and final verification |
<!-- harness:skill-routing:end -->

The matrix chooses a workflow, not a model. `audit` (`script/CI`) is deterministic: skills only interpret a reported failure afterward and never certify a passing run. Existing model qualification, quota, review independence, permissions and release gates remain in force. Do not promote a worker just because a skill name is available.

## 3. Role Boundaries and Ponytail

| Role | Ponytail | Skill boundaries |
|---|---|---|
| Claude CEO / Architect | `off` for exploration, `lite` for a focused decision | Discovery, design/ADR and planning as separate phases; use available evidence rather than repeating an approved discovery interview |
| Codex manager | `lite` for planning; `full` for scoped engineering | `writing-plans`; `using-git-worktrees` only when isolation must be created or verified; request review without becoming the routine reviewer |
| Codex Developer | `full` | Feature, bugfix or review-fix workflow plus the actual domain |
| agy Co-Architect / design advisor | `off` or `lite` | `system-design` / `architecture` when designing; no coding workflow solely because the CLI can edit |
| agy Developer | `full` | Same feature/bugfix/review-fix selection as other implementers |
| Codex / agy / OpenCode Reviewer | `full` | `code-review` plus relevant domain knowledge; Ponytail checks complexity and reuse without replacing correctness/security review |
| OpenCode workers | Compact inline rules | Use the approved brief and current implementation phase; no self-spawning, managerial discovery loop or scope expansion |
| agy Docs | `lite` only when useful; otherwise `off` | `documentation`; no extra model/skill pass for a trivial report |
| agy Argon harness advisor | `off` / `lite` for analysis; `full` for a scoped edit | Use evidence in logs/reviews; invoke skill-authoring tools only when reusable skills actually change |
| Audit / explore / Copilot | `off` by default | Scripts first for Audit/Git; scoped read/search for explore; verification before completion |

`ultra` is never the default. Changing Ponytail mode must not silently broaden write access, narrow approved requirements or cancel checks.

### Review Is Three Different Jobs

- `requesting-code-review` belongs to the role arranging review. In this harness, hand the package to the existing assigned reviewer; do not spawn a duplicate reviewer or bypass role authorization because a generic skill suggests delegation.
- `code-review` belongs to the independent reviewer. The review report identifies the input base/head and provides file:line evidence. The skill alone does not authorize writes to product code.
- `receiving-code-review` belongs to the implementer processing feedback. It is not an instruction to agree with every finding or a substitute for independent review.

`ponytail-review` may supplement a specific complexity/reuse check when available. It is not a replacement for `code-review`, and it does not add another mandatory review stage.

## 4. Domain Selection and Availability

| Task | Domain skill to consider | Boundary |
|---|---|---|
| Rust code, projects and tooling | `rust-best-practices`, `ohmyrust` | Select `rust-best-practices` for Rust logic, ownership and error handling. Select `ohmyrust` for new Rust projects, Rust tooling, build cache and target directory hygiene, linting and porting. In repositories whose gates forbid lint or CI config edits or lint suppressions (such as agmag), use only the read-only `ohmyrust doctor` and `ohmyrust audit` commands. Never run `init`, `fix --apply`, `improve --apply`, `waive`, `mcp install`, or any pipe-to-shell or global install listed in the skill references in those repositories. |
| TypeScript / JavaScript modules or Node services | Available TypeScript/Node domain skill (e.g. `typescript-best-practices` from `agent-skills-standard`) | Pair with static `eslint --max-warnings 0` and typecheck gates |
| Streamlit implementation or troubleshooting | `developing-with-streamlit` | Follow the installed Streamlit version and the skill's own scope |
| React or Next.js frontend changes | Available React/Next.js best-practices skill | Use the actual installed name/namespace; no assumed generic skill ID |
| Python, Go or backend service logic | Available language/framework domain skill | Load only the active stack skill for the target worktree |
| SQL, schema, migration or query behavior | Available database/provider skill | Match the existing provider and task; do not migrate a backend to fit a skill |
| Auth, input trust boundary, secrets or IPC | Available security domain skill (e.g. `common-owasp`) | Supplement, never replace, independent review and deterministic CI checks |
| DOCX, PDF, slides or spreadsheets | Relevant artifact skill | Select by requested output format; plain Markdown docs use `documentation` |
| Obsidian notes, canvases, bases or vault automation | `obsidian-markdown`, `json-canvas`, `obsidian-bases`, `obsidian-cli` | Use `obsidian-markdown` for `.md` notes, `json-canvas` for `.canvas` files, `obsidian-bases` for `.base` files, and `obsidian-cli` for live vault operations via the Obsidian CLI. In vaults shared with other editors (the agent-tutorial vault and a repo's `.agents/memory`), use standard Markdown links instead of wikilinks, as required by `WINDOWS-AGENT-RUNTIME.md` section 12. Use `obsidian-headless` (Sync/Publish), `defuddle` and `knap` only when the user asks. The user installs their CLIs and runs any login. |

### 4.1. Pre-Dispatch Index Resolution

When a domain catalog such as [agent-skills-standard](https://github.com/HoangNguyen0403/agent-skills-standard) is installed, **only the Architect, CEO/coordinator, or independent Reviewer** designates skills for a task:

- **Architect / CEO resolves, Reviewer may specify fix skills, worker executes:** Architect or CEO consults category indexes (`_INDEX.md`) / `agm skills ls` and writes resolved `skills:` + `skill_refs:` into `.agents/tasks/<ID>.md` before dispatch. On `CHƯA ĐẠT`, the Reviewer may record a single-line CSV `required_skills: <csv>` in `.agents/reviews/<ID>-<n>.md` (validated by `templates/check_review.py`); the CEO/coordinator resolves those names via `agm skills resolve` into the Brief for the rework round. Workers across all tiers must **not** traverse `_INDEX.md` trees at runtime, self-select unlisted skills, or load raw SDLC router tables that conflict with Section 2.
- **No wholesale SDLC override:** Import only **Layer 3 domain playbooks** and the **Section 1.1 SNC rubric** from external skill collections; keep Section 2 (`harness:skill-routing`) as the sole workflow authority.
- **Dual-mode runtime enforcement (MCP + Headless):**
  1. **MCP sessions (`agm >= 0.11.2`; [guide §10.5](AGM-0.4.0-GUIDE.md#105-skills-over-mcp-070) & [§14.3](AGM-0.4.0-GUIDE.md#143-bản-0112)):** Mount **`agm mcp --role worker --skills <csv>`** matching the Brief's `skills:`. AGM exposes only `agm_send`, `agm_quota`, `agm_branch_get`, `agm-worker-protocol`, and the allowlisted `skill://<name>/SKILL.md` resources—hiding `agm_spawn`, `agm_branch_update`, `agm_workflow_submit`, and every unassigned skill.
  2. **Headless sessions (`opencode run` / `agy -p` without MCP):** Run `agm skills resolve <csv>` to populate exact `SKILL.md` paths in `skill_refs:` (validated by `templates/check_brief.py`), configure default-deny worker permissions (`"*": deny`) allowing `read` **only** on `files_allowed`, `.agents/tasks/<ID>.md`, `refs:`, and the exact `skill_refs:` files, and require the worker to record `skills_applied:` in `.agents/log/<ID>.md`.

The matrix uses logical skill names. **Available in Codex does not imply available in Claude Code, OpenCode or agy.** Before dispatch, the manager resolves each selected name to an installed skill ID/path or `skill://<name>/SKILL.md` URI (or an approved equivalent playbook) in that runtime and records it in `skill_refs:`; a cache directory alone is not proof that a client exposes it.

If a required skill is unavailable, report the gap. Use an existing approved equivalent only when it covers the workflow and is recorded explicitly; otherwise mark the affected phase blocked and request installation separately. Do not claim an unavailable skill ran or silently replace it with Ponytail. This update installs no plugins or skills globally.

## 5. Task Brief and Phase Changes

Retain a **single-line, comma-separated `skills:` field**, as consumed by the documented dispatch wrapper. Do not use YAML block lists there. An empty field means no selected workflow/domain skill; it does not waive verification.

The brief records `phase`, `work_type`, `ponytail`, `skills`, resolved `skill_refs`, any `skill_reason` for extra skills, `files_allowed`, relevant context refs, goal, exclusions and `verify`/Done-when commands. These are coordination fields, not new AGM configuration keys.

### Example: Feature

```text
task_id: add-total
owner: worker-mid
tier: vừa
phase: implementation
work_type: feature
ponytail: compact
skills: test-driven-development, rust-best-practices
skill_refs: skill://test-driven-development/SKILL.md, skill://rust-best-practices/SKILL.md
files_allowed: src/total.rs, tests/total.rs, .agents/log/add-total.md
goal: Return the documented total, including empty input and overflow behavior.
out_of_scope: Changing storage or the public API.
verify: cargo test --offline; cargo clippy --all-targets -- -D warnings
```

### Example: Bugfix and Review Feedback

```text
task_id: fix-total
owner: codex-dev
tier: mạnh
phase: review-fix
work_type: bugfix
ponytail: full
skills: receiving-code-review, systematic-debugging, rust-best-practices, verification-before-completion
skill_reason: Validate the finding, diagnose its unresolved cause, apply Rust constraints and verify the fix.
skill_refs: skill://receiving-code-review/SKILL.md, skill://systematic-debugging/SKILL.md, skill://rust-best-practices/SKILL.md, skill://verification-before-completion/SKILL.md
files_allowed: src/total.rs, tests/total.rs, .agents/log/fix-total.md
refs: src/total.rs (overflow handling); .agents/memory/published/invariants.md (approved overflow rule, at the task base)
goal: Reproduce and fix the confirmed overflow finding.
out_of_scope: Unrelated refactors.
verify: cargo test --offline; cargo clippy --all-targets -- -D warnings
```

### Example: Mechanical Work

```text
task_id: rename-label
owner: worker-fast
tier: nhanh
phase: implementation
work_type: mechanical
ponytail: compact
skills:
skill_refs: none
files_allowed: docs/labels.md, .agents/log/rename-label.md
goal: Apply the approved terminology change.
out_of_scope: Changes to code or policy.
verify: Run the project's Markdown/link checks and inspect the diff.
```

### Conditional `verify:` Items From Recurring Blockers

Add an item to `verify:` **only when its trigger applies to the task**, so prompts grow only where the risk is. Each item comes from a review blocker or friction that recurred (2026-12 `codex-friction` survey). It applies to every implementer, not only Codex.

| Trigger in the task | Add to `verify:` | Seen in |
|---|---|---|
| Uses a new env var, CLI flag or external API name | Show the name exists: cite `file:line` or the `--help`/docs line in the log before using it | `HERDR_TERMINAL` instead of `HC_TERMINAL_ID` (3 rounds) |
| Mocks an external tool or service | Record one real output, including a failure case, before writing the mock; if the service is unreachable from the sandbox, cite its docs or an existing captured fixture instead | A CLI returned `ok:true` exit 0 for a missing DOI; the mock assumed an error |
| A test asserts elapsed time | Make the upper bound at least 2× the expected duration and write it from the named constant (e.g. `<= 2 * FETCH_TIMEOUT`); no bare numbers | 8 s timeout asserted as `<= 8` s while runs took 8.3 s (flaky) |
| The project ships on Windows and Linux | Run the tests on each target; a skip on one platform counts as not run | Green in WSL, red on Windows (path case, `csv` behavior) |
| `goal:` lists several requirements | In the log, map each requirement to the `file:line` that meets it | `print_quota` ignored the requested `stale` label |

Rust `let _ = name;` needs no item: `check_guardrails.py` rejects it (GUARD001).

At completion, apply `verification-before-completion` (or its explicitly approved runtime playbook), record checks and skipped work, and preserve the existing audit/reviewer gates. For an active mandatory client workflow, follow its higher-priority instructions rather than treating the matrix as a way to disable it.

The implementer may add final verification or a client-mandated skill without waiting for a skill-count approval. For another workflow/domain addition, stay within existing task authorization and record the reason. The manager updates the brief or handoff when the phase changes; discovery/planning questions remain with the authorized coordinator.

## 6. Verification and Sources

Run `python -B scripts/lint_harness.py` and `python -B -m unittest discover -s tests -v` from the collection root. Contract tests reject missing phases, Ponytail replacing debugging/review, and swapped review responsibilities. Bash fixture tests execute the actual dispatch example with zero, three and four selected skills while intercepting agent launch.

These checks verify document contracts and the example wrapper. They do not prove that every CLI discovers a skill or that a model applies it correctly; resolve and smoke-check the intended runtime separately before operational rollout.

- [Ponytail rules](https://github.com/DietrichGebert/ponytail/blob/main/skills/ponytail/SKILL.md)
- [Agent Skills Standard (domain playbooks and SNC complexity rubric)](https://github.com/HoangNguyen0403/agent-skills-standard)
- [OpenAI skill discovery and progressive disclosure](https://learn.chatgpt.com/docs/build-skills)
- [OpenCode skill discovery, loading and permissions](https://opencode.ai/docs/skills/)
