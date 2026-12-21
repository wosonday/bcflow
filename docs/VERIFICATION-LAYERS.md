# Verification Layers, Downward Ratchet & Formal/Property Verification

Operational SSOT for pushing defects out of Layer 7 agent prose/review into deterministic Layers 1–6 (inspired by Lauren Tan's AI Engineer framework). The deterministic tooling built around a codebase is the most reliable, token-efficient, vendor-neutral "Factory".

> **Risk-based rule:** The seven layers are complementary tools matched to failure risk, **not seven mandatory gates for every task**. Pure computation, simple CRUD, and routine UI tweaks use Layers 1–3 and 6; **Bombadil**, **TLA+/TLC**, and **Lean 4** are strictly opt-in for their specific risk classes (Section 6).

---

## 1. Seven-Layer Map

| Layer | Purpose | Harness & Project Mechanisms |
|---|---|---|
| **1. Codebase shape** | Make invalid states unrepresentable and bad patterns hard to copy | Strict TS/Python/Rust types, `domain/` vs `io/`/`adapters/` boundaries, AST codemods, deleting dead code/legacy APIs, [templates/AGENTS.md](../templates/AGENTS.md) |
| **2. Static analysis & Lint** | Catch syntax, type, boundary leaks, and suppressions before code runs | [ESLINT-CI-GUARDRAILS.md](ESLINT-CI-GUARDRAILS.md) (`eslint --max-warnings 0`, `ruff` + `pyright`/`mypy --strict`, `clippy -D warnings`), `scripts/check_guardrails.py`, `scripts/lint_harness.py`, `knip`/`vulture`/`cargo-machete` |
| **3. Testing & UI Property Fuzzing** | Prove behavior against real boundaries and explore state spaces automatically | Integration/E2E > mock-heavy unit tests; property-based/fuzzing (`hypothesis`, `fast-check`, `proptest`, `cargo-fuzz`); mutation testing; opt-in **Bombadil** (`@antithesishq/bombadil`) for interactive Web/TUI temporal invariants (Section 4 & 6.1) |
| **4. Formal methods** | Mathematically verify protocols, concurrency, and unbounded invariants | Opt-in **TLA+ / TLC** for finite-state event ordering, queues, retries, workflows, and locks (Section 6.2); opt-in **Lean 4** for machine-checked proofs of pure algorithms, math/accounting laws, and rule soundness (Section 6.3) |
| **5. Runtime** | Enforce invariants in execution and capture verifiable artifacts | Runtime assertions, boundary schemas (Zod/Pydantic), Deterministic Simulation Testing (DST), structured logs/artifacts, feature flags/canary, `agm` guards |
| **6. Feedback loop** | Give agents fast, reproducible, fail-closed signals to self-fix | `lint_harness.py`, `check_guardrails.py`, `agm >= 0.12` (`agm workflow`, `agm gate run`, `agm ratchet report`, `audit_receipts`, `lane_receipts`), `templates/check_*.py` (standalone fallback), Fast vs Full CI gates |
| **7. Agent judgment** | Keep ONLY what Layers 1–6 cannot deterministically decide | Spec soundness, design trade-offs, naming intent, abstraction value, boundary `try/except` justification ([SKILL-ROUTING.md](SKILL-ROUTING.md)) |

### 1.1. Tooling Ownership (Avoid Duplicating `agm` vs. Python Scripts)

| Responsibility | Primary Owner (Repos with `agm >= 0.12`) | Complementary / Standalone Fallback (`scripts/` & `templates/`) |
|---|---|---|
| Diff lint-bypass & config-tampering guard | `agm workflow` / `agm gate run` (writes `audit_receipts` / `lane_receipts`) | [scripts/check_guardrails.py](../scripts/check_guardrails.py) — adds Python AST `--check-test-try` (`GUARD006`) and `--check-try-boundary` (`GUARD007`), `--files-allowed` outside workflow, and pre-install GitHub Actions CI gating |
| Task Brief & Review validation | `agm workflow submit` (`strict_brief`, `max_brief_skills`) & `agm branch set` (`require_verdict`) | [templates/check_brief.py](../templates/check_brief.py) & [templates/check_review.py](../templates/check_review.py) — standalone checks for Direct Mode, manual lanes, `skill_refs:` resolution, and `required_skills:` |
| Sprint Ratchet report | `agm ratchet report` (built-in Rust, no Python needed) | [templates/ratchet_report.py](../templates/ratchet_report.py) — standalone fallback (identical JSON schema) |
| Harness document lint | — | [scripts/lint_harness.py](../scripts/lint_harness.py) — offline Python-only doc/link/contract checker |

---

## 2. Enforcement Map & Gate Integrity Contracts

Every rule in `harness:code-hygiene` ([ESLINT-CI-GUARDRAILS.md](ESLINT-CI-GUARDRAILS.md#21-mandatory-code-hygiene--minimal-tryexcept-contract)) must name a deterministic enforcer or explicitly remain `review` (Layer 7). `lint_harness.py` checks columns 1–2 only and enforces **`RESIDUAL_BUDGET = 2`** (`POLICY009` fails if `review` count exceeds budget; `POLICY010` fails if a referenced `script:<name>` is missing). Column 3 explains scope and target push-down.

<!-- harness:enforcement-map:start -->
| Rule | Enforced by | Residual reason |
|---|---|---|
| `try-except-scope` | `script:check_guardrails.py` | Python AST `--check-try-boundary` enforces `# boundary: <io/parse/orchestration/process/ui>` and bans `try/except` in `domain/**`; Layer 7 checks only disputed boundary validity |
| `try-except-in-tests` | `eslint:no-restricted-syntax@tests+script:check_guardrails.py` | Path-scoped ESLint `TryStatement` ban plus `check_guardrails.py --check-test-try` Python AST check |
| `silent-catch-or-bare-except` | `eslint:no-empty+ruff:E722,BLE001` | Deterministic blocking of empty `catch` and bare/blind `except` outside documented boundaries |
| `dead-code-and-unused` | `eslint:no-unused-vars,no-unreachable+ruff:F,ERA+clippy:dead_code` | Local/commented dead code blocked statically; repo-wide unused exports use `knip`/`vulture` |
| `redundant-abstraction` | `review` | Distinguishing speculative pass-through wrappers from justified reuse remains Layer 7 judgment |
| `function-naming-intent` | `review` | Semantic clarity remains Layer 7 judgment; `id-denylist` blocks known generic placeholders |
| `function-naming-consistency` | `eslint:naming-convention+ruff:N+clippy:module_name_repetitions` | Language casing and redundant class/module prefixes checked statically |
| `lint-bypass-directives` | `script:check_guardrails.py+ruff:PGH004,RUF100+clippy:allow_attributes` | Multi-language diff guard blocks TS/JS, Python, and Rust suppressions (including `let _ = name;`) plus config tampering |
<!-- harness:enforcement-map:end -->

Deterministic gate integrity rules (checked across all workflows, including [DIRECT-MODE.md](DIRECT-MODE.md)):

<!-- harness:verification:start -->
| Rule | Requirement | Scope |
|---|---|---|
| `audit-owner` | `script/CI` | Deterministic tools execute Audit; LLMs only interpret failures afterwards |
| `required-check-skips` | `fail` | Missing required tools in full verification (`HARNESS_REQUIRE_TOOLS=1`) fail rather than silently skipping |
| `comparison-base` | `explicit-valid` | PR base SHA or push `before..after`; invalid or missing base fails closed |
| `gate-inputs` | `code-and-config-bound` | Guardrails run before dependency installation; Audit and review evidence bind exact SHA and config |
| `exceptions` | `trusted-approval` | Config or suppression exceptions require trusted CI/CEO approval, never agent-edited briefs |
| `direct-mode-checks` | `same-deterministic-gates` | Direct Mode drops multi-agent orchestration and independent review, never Layers 1–6 checks |
<!-- harness:verification:end -->

---

## 3. Downward Ratchet (Gardener Loop) & Memory Format

1. **Tag review findings & task friction:** Every Blocker in `.agents/reviews/<ID>-<n>.md` carries a `class:` tag from a closed enum (`CODE_HYGIENE` keys plus `spec`, `security`, `scope`, `concurrency`, `other`), validated by [templates/check_review.py](../templates/check_review.py). Optionally record `friction:` (`brief-ambiguous`, `wrong-tier`, `context-bloat`, `tool-error`, `gate-false-positive`, `missing-ref`, `skill-mismatch`) and `rework: <n>` in `.agents/log/<ID>.md` when a task hits avoidable retries.
2. **Sprint ratchet scan:** At sprint end (alongside `/ponytail-debt`), run **`agm ratchet report [.agents/reviews] [--threshold 2] [--json]`**, or **`python -B templates/ratchet_report.py .agents/reviews --logs .agents/log --experience .agents/memory/published/experience.md`** to also aggregate log friction/rework and flag stale `experience.md` entries (`--ttl-days 30` default).
3. **Propose push-down (Downward Bias, Mini-Eval & Prompt Budget Cap):** When a `class:` or `friction:` appears **>= 2 times** (or once with `severity: high` / `critical`), `argon-advisor` writes a `type: pushdown` proposal to `.agents/memory/inbox/<ID>-agy.md` (single occurrences stay in `experience.md`, never ratchet on a one-off):
   - **Downward Bias:** Prefer a deterministic Layer 1–6 check (`scripts/` + paired negative/positive tests) over adding Layer 7 prose.
   - **Contrastive Mini-Eval:** Before merging any Layer 7 prompt/skill edit, re-run 2–3 past failing cases comparing baseline vs candidate (`first-pass gate rate`, `rework rounds`, `diff cleanliness`) and reject edits that regress or add bloat without measurable gain.
   - **Prompt/Context Budget Cap:** Keep `templates/AGENTS.md` `<= 80` lines; adding a Layer 7 rule must retire/tighten stale prose or demonstrate a net reduction in retries/tokens.
4. **Tighten & retire prose:** On an approved `harness/*` task, add the check and tests, update `harness:enforcement-map`, decrement `RESIDUAL_BUDGET`, and remove retired prose from worker prompts and project `AGENTS.md`.
5. **Opt-in memory format for target projects:**
   - `.agents/memory/published/invariants.md`: `- INV-007 · enforced_by: lint:... | test:... | bombadil:... | assert:... | tla+test:... | lean+test:... | review · <rule>`
   - `.agents/memory/published/gotchas.md`: `- GOT-031 · checked: YYYY-MM-DD · status: open | pushed-down(<mechanism>) · <note>` (`pushed-down` entries collapse to one line; entries with `checked:` older than 14 days must be re-verified before relying on them).
   - `.agents/memory/published/experience.md` (optional): `- EXP-001 · checked: YYYY-MM-DD · status: open | pushed-down(<mechanism>) · trigger: <class/friction> (>=2x) · evidence: <task IDs> · <lesson>` (`open` entries > 30 days are flagged stale by `ratchet_report.py --experience`).

---

## 4. Layer 3 & Layer 5 Guidance (Testing, Runtime Invariants & Gate Tiers)

- **Prefer real boundaries over mocks:** Favor integration, contract, and E2E tests on isolated temp fixtures or real subprocesses over mock-heavy unit suites. Reserve mocks for genuine fault injection (e.g., I/O errors) or external launchers.
- **Paired rejection tests:** Every new lint rule, guard, or invariant check requires both a **violating case** (proving failure) and a **nearby allowed case** (preventing false positives).
- **Targeted advanced testing (no blanket quotas):**
  - **Snapshot tests:** stable CLI diagnostics, JSON schemas, or serialized outputs—never snapshot volatile prose.
  - **Property-based & fuzzing:** parsers, round-trip serializers, and state transitions (`hypothesis`, `fast-check`, `proptest`, `cargo-fuzz`, or seeded stdlib fuzzing).
  - **Autonomous UI property testing (Bombadil):** for stateful Web/TUI apps where click-script E2E misses interaction interleavings (Section 6.1).
  - **Mutation testing:** scheduled or critical-module checks (`mutmut`, `stryker`, `cargo-mutants`) to catch weak assertions.
- **Runtime invariants & DST (Layer 5):** Promote critical `published/invariants.md` items into runtime assertions (`debug_assert!`, domain preconditions, boundary Zod/Pydantic schemas). For retry, queue, lock, or async state machines, prefer **Deterministic Simulation Testing (DST)** with injected clocks, seeds, and fault injectors over flaky `sleep` tests.
- **Fast vs Full Feedback Gates (Layer 6):** Keep a **Fast Gate** (seconds, offline, local feedback loop) for inner coding iterations, and a **Full Gate** (`HARNESS_REQUIRE_TOOLS=1`, real Git/Bash/toolchain integration) before merge/CI. Never report "fast passed" when required full checks were skipped.

---

## 5. Layer 7 Residual Rules (Keep Small & Backed by Evals)

Only these judgment areas legitimately stay in Layer 7:
- Requirement completeness, acceptance criteria, and the "3 worked examples including a failure case" in [BOT-CEO.md](../BOT-CEO.md#41-phân-loại-trước-khi-chạy-tránh-nặng-nề-cho-việc-nhỏ).
- Semantic naming intent (`function-naming-intent`) and speculative vs justified abstractions (`redundant-abstraction`) remain the 2 `review` rules (`RESIDUAL_BUDGET = 2`); `try-except-scope` is pushed down to `scripts/check_guardrails.py --check-try-boundary` (Layer 7 reviews only disputed boundary validity).
- High-risk security, concurrency, and schema migration trade-offs.
- Whenever a Layer 7 rule is disputed or inconsistent across models, run a small reproducible eval before adding more prompt text.

### 5.1. Wave Verification

Use `agy` to verify the wave. If `agy` is out of quota or its terminal is non-idle, use Codex as the read-only verifier on the same bundle. Resolve findings and repeat verification rounds until the verifier returns `PASS`. An override requires the user's approval and a written reason in the review record, with evidence the verifier can judge in the next round. See [headless Codex verification](CODEX-ENGINEERING.md#6-headless-verification-with-codex).

---

## 6. Verification & Rule-Formalization Tool Matrix (Lint, Bombadil, TLA+, Lean 4)

Choose the **lightest deterministic tool** that actually proves the target failure class—never run heavy formal tools on simple CRUD, and never substitute prose review for a check these tools can automate:

| Tool | Layer | Use When (Target Failure Class) | Skip When | Required Receipt / Evidence |
|---|---|---|---|---|
| **Lint + `check_guardrails.py`** | Layer 2 | **Always** — every code/doc diff (syntax, types, complexity, boundaries, lint-bypass & config protection) | Never skipped | Exit `0`, 0 warnings (`--max-warnings 0` / `-D warnings`), exact command & SHA |
| **Bombadil** (`@antithesishq/bombadil`) | Layer 3 / 5 | Stateful Web/TUI interfaces with complex user-action interleavings (checkout, forms, routing, modals, live filters, multi-step UI invariants) | Pure CLI/library, static pages, or trivial single-field CRUD | Target URL/commit SHA, property spec path, seed/run budget, trace inspection output (`0` violations) or minimized failing trace |
| **TLA+ / TLC** | Layer 4 | Event-ordering, concurrency, retry, payment, queue, multi-state workflow, or distributed lock/lease protocols | Pure computation, simple CRUD, or presentation UI | Commit SHA, `.tla`/`.cfg` paths, TLC version, exact command, state bounds, mutation non-vacuity check, and real test reproducing any counterexample |
| **Lean 4** (`lake build`) | Layer 4 | Unbounded mathematical/accounting invariants, conservation laws, parser/serializer round-trip or termination proofs, permission/state-rule soundness | Heuristic/UI code, external I/O glue, or rapidly shifting prototypes | Commit SHA, Lean toolchain version, `lake build` exit `0`, **zero `sorry` / unapproved `axiom`**, and differential/property tests binding the proof spec to production code |

### 6.1. Layer 3/5: Opt-In Bombadil Playbook (Property-Based UI Testing)

Use [Antithesis Bombadil](https://github.com/antithesishq/bombadil) when scripted Playwright/Cypress tests only cover happy paths and miss broken UI states under arbitrary click/type/navigation sequences:

1. **Write temporal invariants, not brittle click scripts:** Specify *Always* / *Eventually* rules tied to `published/invariants.md` (e.g., no uncaught console/page errors, cart total always equals sum of line items, modal/toast counts stay bounded, submitting a valid form eventually reaches a terminal state).
2. **Constrain exploration safely:** Run against an isolated local/staging app instance with disposable test data and explicit action/domain boundaries—never point an autonomous UI fuzzer at production or external paid APIs.
3. **Reproduce & minimize before fixing:** Capture every failing trace (`bombadil browser inspect` / trace artifact), reproduce the minimal sequence deterministically as a regression test or fixed invariant check, then re-run Bombadil to confirm zero violations within the run budget.
4. **Scoped claim only:** State *"Bombadil found no invariant violations across N explored steps/traces on SHA `<sha>`"*—never *"the UI is bug-free."*

### 6.2. Layer 4: Opt-In TLA+ / TLC Statechart Playbook

<a id="6-layer-4-opt-in-tla--tlc-statechart-playbook"></a>

Inspired by `@poteto` (`pstack v0.15.36` `/statechart` + `/create-formal-verification-skill`). Treat slash commands as optional local patterns: resolve via `skill_refs` only if actually installed in the active CLI.

- **Applicability Gate:** Use TLA+ / TLC **only** for event-ordering, interleaving, retry, or stuck-state risks: multi-step payments (hold/capture/refund/retry), async queues (late/duplicate/out-of-order events), idempotency and job retries, multi-state workflows (orders, contracts, approvals), and distributed protocols (locks, leases, leader election — see `agmag/docs/tla/` models `BranchesFileLock`, `WorkflowLifecycle`, and `ManagedRotation`). In [SKILL-ROUTING.md](SKILL-ROUTING.md#11-task-complexity-scoring-snc-rubric-for-tier-selection), `C = 2` means **assess suitability** (not automatic TLA+); event-ordering flows can opt in even when `C < 2`.
- **Six-Step Discipline:**
  1. **Pick a high-consequence flow** where ordering bugs cause data loss, money loss, or a permanently stuck state.
  2. **Plain-language invariants first, then formalize** safety invariants + temporal liveness properties + deadlock expectations in `published/invariants.md` (stating fairness assumptions and legitimate terminal states).
  3. **Model what the code actually does** at real transaction boundaries including external faults (TTL expiry, duplicates, retries); keep current behavior distinct from proposed fixes.
  4. **Keep the model tiny** (1–2 entities, bounded retries) so TLC finishes in seconds.
  5. **Prove non-vacuity** by verifying key transitions are reachable and mutating the model so each critical property fails for the intended reason.
  6. **Reproduce every counterexample as a real test** (integration/DST) on real code before claiming a code defect or fixing it.
- **Execution Receipt & Honesty:** Record commit SHA, model/config path, TLC version, exact command, state bounds, enabled checks, completion summary, and log path. Missing tooling, timeout, or partial exploration means **incomplete (never green)**. Never weaken invariants or prune bad reachable states to force green. Claim only *"TLC found no violations in this finite model under these assumptions."*

### 6.3. Layer 4: Opt-In Lean 4 Playbook (Formal Proofs & Rule Soundness)

Use **Lean 4** when finite-state model checking is insufficient and you need an **unbounded, machine-checked proof** of core mathematical, algorithmic, or policy rules:

1. **Scope tightly to the pure core:** Formalize only the small, high-consequence specification (e.g., fee/ledger conservation laws, tier/permission monotonicity, state-invariant preservation, parser/codec round-trip or termination). Do **not** try to formalize HTTP/UI/DB glue.
2. **Zero escape hatches (`sorry` / `axiom` forbidden):** A proof artifact is only passing when `lake build` exits `0` with **no `sorry`**, no `admit`, and no unapproved custom `axiom` (enforced deterministically via CI grep / `#print axioms`).
3. **Bind proof to real code:** Because Lean proofs cover the formal model rather than arbitrary Python/TS/Rust source, bridge the gap via either executable code extraction or **differential / property-based tests** checking the production implementation against the proven specification on edge cases and random inputs.
4. **Execution Receipt & Honesty:** Record commit SHA, `lean-toolchain` version, exact `lake build` command, `#print axioms` output, and the paired differential test command. Claim only *"Theorem X is machine-checked in Lean 4 for model M under axioms A; differential tests bound implementation I on SHA `<sha>`."*
