# Mandatory ESLint & CI Guardrails for All Models (Trading Static Checks for Lightweight Models)

Supplement to [AGENTS-TUTORIAL.md](../AGENTS-TUTORIAL.md) (§1.3, §4), [VERIFICATION-LAYERS.md](VERIFICATION-LAYERS.md), [HERDR-CORE-BOT.md](../HERDR-CORE-BOT.md) (§1.4 `auditor.md`), and [OPENCODE-WORKERS-REVIEWER.md](OPENCODE-WORKERS-REVIEWER.md).

---

## 1. Why Strict ESLint + CI Unlocks Lightweight Models

Every model, including Codex, `agy`, and OpenCode Free, needs guardrails; lightweight or approved free/local fallbacks are no exception. Check six failure groups:
1. Inserting `any`, `@ts-ignore`, or `// eslint-disable` to silence compiler/linter errors.
2. Writing 400-line files or 150-line deeply nested functions that bloat context for downstream agents.
3. Forgetting `await` on Promises or writing empty `catch (e) {}` blocks that swallow errors silently.
4. Leaving `console.log`, unused variables, or cross-lane/layer imports behind.
5. Wrapping internal logic or tests in defensive `try/except` / `try/catch` bloat, keeping dead/unreachable branches, or adding speculative one-off wrappers instead of reusing existing helpers.
6. Using vague, non-English, or inconsistent function names (`handleData()`, `doWork()`, `calcPrc()`, mixing `get`/`load`/`pull` verbs, or repeating class/module prefixes).

Enforcing **ESLint (`--max-warnings 0`) + `git diff` bypass checks + hard CI gates** solves this:
- Lint catches configured static errors and returns locations for workers to fix; no benchmark supports an “80% in 1 second” guarantee. It does not replace business tests or review.
- The [four-role team](AGM-TEAM.md) uses OpenCode Free for narrow leaf `worker-fast` tasks and Codex / `agy` effort `medium` for `worker-mid`/`worker-strong`. All workers pass the same CI and independent review gates.

---

## 2. Eight Mandatory Static Guardrail Groups for Every Model

| Group | Mandatory Static Rules / Tools | Failure Prevented |
|---|---|---|
| **A. File & Function Size Caps (Context Hygiene)** | `max-lines` (≤ 350 LOC), `max-lines-per-function` (≤ 70 LOC), `complexity` (≤ 10), `max-depth` (≤ 3), `max-params` (≤ 4) | Prevents "God files" / giant functions that bloat context for later agents |
| **B. No TypeScript Escape Hatches** | `@typescript-eslint/no-explicit-any`, `@typescript-eslint/ban-ts-comment` (forbids `ts-ignore`/`ts-nocheck`), `@typescript-eslint/no-unused-vars`, `@typescript-eslint/consistent-type-imports` | Stops `: any` and `// @ts-ignore` workarounds when a model struggles with types |
| **C. Async Safety** | `@typescript-eslint/no-floating-promises`, `@typescript-eslint/no-misused-promises`, `@typescript-eslint/await-thenable` | Catches missing `await` and unsafe async callbacks |
| **D. No Swallowed Errors or Debug Junk** | `no-empty` (`allowEmptyCatch: false`), `no-console` (`warn`/`error` only), `no-debugger`, `no-param-reassign`, `eqeqeq`, `prefer-const`, `no-var` | Prevents silent `catch {}` blocks and leftover `console.log` |
| **E. Architecture & Lane Boundaries** | `no-restricted-imports`, `no-duplicate-imports` | Prevents core/domain layers from importing UI layers or crossing into other lanes |
| **F. Minimal `try/catch` & Anti-Bloat Hygiene** | `no-useless-catch`, `no-unreachable`, `no-else-return`, `no-useless-return`, `no-lonely-if`, `no-unneeded-ternary`, `no-extra-boolean-cast`, `no-unused-expressions`, `@typescript-eslint/no-unnecessary-condition`, `@typescript-eslint/no-redundant-type-constituents` | Eliminates redundant `try/catch` wrappers, dead branches, trivial `else` after `return`, and defensive bloat |
| **G. Function Naming & Case Conventions** | `@typescript-eslint/naming-convention`, `id-length`, `id-denylist` | Enforces language case rules, clear verb-first naming, and bans vague placeholders or cryptic abbreviations |
| **H. Strict Types, Boundaries, Unused Exports & AST Codemods** | `tsconfig` (`strict: true`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`), `pyright`/`mypy --strict`; `eslint-plugin-boundaries`/`dependency-cruiser`/`import-linter`/Cargo crate visibility; `knip`/`vulture`/`cargo-machete`; AST codemods (`ast-grep`/`jscodeshift`/`libcst`) | Keeps module boundaries strict, catches repo-wide dead exports, and performs mechanical migrations via AST rather than error-prone agent edit loops |

### 2.1. Mandatory Code Hygiene & Minimal `try/except` Contract

<!-- harness:code-hygiene:start -->
| Rule | Requirement | Scope |
|---|---|---|
| `try-except-scope` | `core-boundaries-only` | Only external I/O & parsing, orchestrator per-unit fault isolation, OS/process/signal cleanup, or UI error boundaries; forbidden in pure domain/algorithmic logic |
| `try-except-in-tests` | `forbidden-use-framework-asserts` | Use `pytest.raises` / `expect(...).toThrow` / `#[should_panic]`; narrow exceptions only for stdlib-only subprocesses, OS-capability skips, or process-exit races |
| `silent-catch-or-bare-except` | `forbidden` | No empty `catch {}`, bare `except:`, blind `except Exception` outside documented fault-isolation points, or silent fallback swallowing |
| `dead-code-and-unused` | `zero-tolerance` | No unused imports/vars/params, unreachable branches, redundant `else` after `return`/`raise`, debug prints, or commented-out dead code |
| `redundant-abstraction` | `reuse-first-no-speculative-wrappers` | Reuse existing helpers; no single-use pass-through wrappers, duplicate blocks, or speculative flags/defensive guards outside the approved Task Brief |
| `function-naming-intent` | `english-verb-first-no-vague-abbreviations` | Start with a clear action verb (`get`, `fetch`, `create`, `update`, `delete`, `calculate`, `validate`, `format`) or boolean prefix (`is`, `has`, `can`, `should`); standard English only; describe purpose, not internals; ban cryptic abbreviations (`calcPrc`, `btnClk`) and vague names (`handleData`, `doWork`, `process1`) |
| `function-naming-consistency` | `language-case-context-singular-plural` | Follow language case (`camelCase` JS/TS/Java, `snake_case` Python/Ruby/C/C++/Rust, `PascalCase` C#/components); do not repeat class/module names (`User.updateProfile()`); match singular/plural (`getUser` vs `getUsers`); keep one verb family project-wide |
| `lint-bypass-directives` | `forbidden-in-diff` | No newly added `eslint-disable`, `@ts-ignore`, `@ts-nocheck`, unapproved `# noqa`/`# type: ignore`, `#[allow(...)]`, or Rust `let _ = name;` that only silences an unused binding in feature diffs |
<!-- harness:code-hygiene:end -->

Allowed `try/except` (`try/catch`) boundaries must stay limited to four core layers (marked on Python `try:` lines with `# boundary: io|parse|orchestration|process|ui` and enforced deterministically by `scripts/check_guardrails.py --check-try-boundary`, which emits `GUARD007` and bans `try/except` in `domain/**`):
1. **External I/O & untrusted input parsing:** config loaders, JSON/YAML/CSV/file readers, network/DB boundaries.
2. **Explicit per-item fault isolation at orchestrator boundaries:** e.g., catching per-task/per-variable failures in a pipeline or writer so one failed unit does not abort independent units.
3. **OS, process, signal, and resource cleanup:** `KeyboardInterrupt`/signal handling, subprocess management, temp-file cleanup (`finally` / context managers preferred), or OS metric probes.
4. **Edge library/unit translation & UI error presentation:** normalizing third-party parse errors or rendering user-facing errors without crashing the UI loop.

Forbidden patterns across all languages:
- Wrapping pure algorithms, numerical calculations, data transforms, or internal helper calls in `try/except` instead of validating preconditions, using dict `.get()`, and letting real bugs fail fast.
- Writing `try/except` blocks inside unit/integration tests to assert or hide errors; always use `pytest.raises(...)`, `unittest.TestCase.assertRaises(...)`, `expect(...).toThrow(...)`, or `#[should_panic]`.
- Creating speculative pass-through wrappers, compatibility shims for unused paths, duplicate logic blocks, or dead branches to "be safe".

### 2.2. Function Naming Conventions (All Languages)

Function names must let a reader understand the behavior immediately without reading the body:

1. **Start with an action verb (purpose over mechanics):**
   - Use concrete verbs such as `get`, `fetch`, `create`, `update`, `delete`, `calculate`, `validate`, `format` (e.g., `calculateTotalPrice`, `validateEmail`).
   - Boolean-returning functions use question/state prefixes: `is`, `has`, `can`, `should` (e.g., `isValidUser`, `hasPermission`).
   - Name the **purpose and outcome**, not internal mechanics (prefer `findActiveSubscribers()` over `loopArrayAndFilterActive()`).
2. **Follow the language's case convention:**
   - `camelCase` for JavaScript, TypeScript, and Java functions/methods (e.g., `getUserById()`).
   - `snake_case` for Python, Ruby, C/C++, and Rust functions (e.g., `calculate_total_price()`).
   - `PascalCase` for C# methods, or UI components/constructors where idiomatic (e.g., `UserProfileCard`).
3. **Use clear, standard English:**
   - Write standard English identifiers aligned with libraries and teams; avoid unaccented local/Vietnamese names or slang.
   - Avoid cryptic abbreviations (`calcPrc()`, `btnClk()`); write full readable words (`calculatePrice()`, `handleButtonClick()`).
   - Reject vague placeholder names (`handleData()`, `doWork()`, `process1()`).
4. **Leverage context and keep project-wide consistency:**
   - Omit redundant class or module prefixes: inside class `User` (or module `user`), write `updateProfile()`, not `updateUserProfile()`.
   - Match singular vs. plural to input/output cardinality (`getUser()` vs. `getUsers()`).
   - Keep one verb vocabulary across the codebase: if API reads use `fetch...`, do not randomly mix `get...`, `load...`, and `pull...` for the same operation.

---

## 3. Reference `eslint.config.mjs` (ESLint v9 Flat Config)

Place at the root of any JS/TS project. **No agent may edit this file** except on an explicit, user-approved `harness/*` branch:

```javascript
// eslint.config.mjs — Mandatory guardrails for all models (CI fails on > 0 warnings/errors)
import tseslint from "typescript-eslint";

export default tseslint.config(
  {
    ignores: ["dist/**", "build/**", "coverage/**", ".wt/**", ".agents/**"],
  },
  ...tseslint.configs.recommendedTypeChecked,
  {
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    linterOptions: {
      reportUnusedDisableDirectives: "error",
    },
    rules: {
      // Group A: Size & complexity caps to keep agent context lean
      "max-lines": ["error", { max: 350, skipBlankLines: true, skipComments: true }],
      "max-lines-per-function": ["error", { max: 70, skipBlankLines: true, skipComments: true, IIFE: true }],
      "complexity": ["error", 10],
      "max-depth": ["error", 3],
      "max-params": ["error", 4],

      // Group B: No TypeScript escape hatches
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/ban-ts-comment": [
        "error",
        {
          "ts-ignore": true,
          "ts-nocheck": true,
          "ts-check": false,
          "ts-expect-error": "allow-with-description",
          minimumDescriptionLength: 12,
        },
      ],
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_" },
      ],
      "@typescript-eslint/consistent-type-imports": ["error", { prefer: "type-imports" }],

      // Group C: Async safety
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": "error",
      "@typescript-eslint/await-thenable": "error",

      // Group D: No swallowed errors or debug junk
      "no-empty": ["error", { allowEmptyCatch: false }],
      "no-console": ["error", { allow: ["warn", "error"] }],
      "no-debugger": "error",
      "no-param-reassign": ["error", { props: false }],
      "eqeqeq": ["error", "always"],
      "prefer-const": "error",
      "no-var": "error",

      // Group E: Architecture & import hygiene (customize patterns per repo)
      "no-duplicate-imports": "error",
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["**/../.wt/**"],
              message: "Do not import from worktree directories (.wt).",
            },
          ],
        },
      ],

      // Group F: Minimal try/catch & anti-bloat hygiene
      "no-useless-catch": "error",
      "no-unreachable": "error",
      "no-else-return": ["error", { allowElseIf: false }],
      "no-useless-return": "error",
      "no-lonely-if": "error",
      "no-unneeded-ternary": ["error", { defaultAssignment: false }],
      "no-extra-boolean-cast": "error",
      "no-unused-expressions": "error",
      "@typescript-eslint/no-unnecessary-condition": "error",
      "@typescript-eslint/no-redundant-type-constituents": "error",

      // Group G: Function naming & case conventions
      "@typescript-eslint/naming-convention": [
        "error",
        {
          selector: "function",
          format: ["camelCase", "PascalCase"],
        },
        {
          selector: "method",
          format: ["camelCase"],
        },
        {
          selector: "variable",
          types: ["boolean"],
          format: ["PascalCase"],
          prefix: ["is", "has", "can", "should", "will", "did"],
        },
      ],
      "id-length": ["error", { min: 2, exceptions: ["i", "j", "k", "x", "y", "z", "_"] }],
      "id-denylist": ["error", "doWork", "handleData", "processData", "process1", "calcPrc", "btnClk"],
    },
  },
  {
    files: ["**/*.test.{ts,tsx,js,jsx,mts,cts}", "**/*.spec.{ts,tsx,js,jsx,mts,cts}"],
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "TryStatement",
          message: "Do not use try/catch in tests; use expect(...).toThrow().",
        },
      ],
    },
  },
  {
    files: ["src/domain/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "TryStatement",
          message: "Keep try/catch out of pure domain logic; handle errors at io/ or orchestrator boundaries.",
        },
      ],
    },
  }
);
```

---

## 4. Blocking Lint Bypasses & Config Tampering on `git diff`

When models hit `max-lines-per-function`, `no-explicit-any`, or strict Python/Rust lints, they may try to insert `eslint-disable`, `@ts-ignore`, `# noqa`, `# type: ignore`, or `#[allow(...)]`, or edit lint/type/CI configs to make checks pass. Both **Audit** and **CI** run [scripts/check_guardrails.py](../scripts/check_guardrails.py) (which fails closed on invalid bases, blocks TS/JS/Python/Rust suppressions including multiline Rust attributes, blocks unauthorized config/workflow/verification-script changes, and protects `.agents/memory/published/` and `.ua/`):

```bash
#!/usr/bin/env bash
# scripts/check-no-lint-bypass.sh — Multi-language lint bypass & config guard
set -euo pipefail
BASE="${1:-origin/main}"
PY=python3
command -v python3 >/dev/null 2>&1 || PY=python
"$PY" scripts/check_guardrails.py --base "$BASE" --head HEAD --range-mode three-dot
```

---

## 5. Blocking GitHub Actions CI Workflow (`.github/workflows/ci-guardrails.yml`)

The guard runs **before** dependency installation (`npm ci`) so modified configs or install scripts cannot run before tampering is caught, and uses the explicit PR base or push `before` SHA (never `HEAD~1`, which misses earlier commits in a multi-commit push). Protect the workflow file and `scripts/check_guardrails.py` via repository branch protection so no feature branch can weaken its own gate. Any violation fails CI and **`copilot-git` rejects the merge** (`status: failed`):

```yaml
name: CI Guardrails (Model Compliance)

on:
  pull_request:
  push:
    branches: [main, "feat/**", "**/*"]

jobs:
  lint-and-verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Guard lint bypasses and config tampering (before install)
        env:
          PR_BASE_SHA: ${{ github.event.pull_request.base.sha }}
          PUSH_BEFORE_SHA: ${{ github.event.before }}
          EVENT_NAME: ${{ github.event_name }}
        run: |
          BASE_REF="${PR_BASE_SHA:-${PUSH_BEFORE_SHA:-}}"
          set -euo pipefail
          [ -n "$BASE_REF" ] || { echo "::error::Missing explicit base SHA." >&2; exit 2; }
          case "$BASE_REF" in
            0000000000000000000000000000000000000000)
              echo "::error::All-zero push before SHA requires an explicit base." >&2
              exit 2
              ;;
          esac
          RANGE_MODE="three-dot"
          if [ "${EVENT_NAME:-}" = "push" ]; then RANGE_MODE="two-dot"; fi
          PY=python3
          command -v python3 >/dev/null 2>&1 || PY=python
          "$PY" scripts/check_guardrails.py --base "$BASE_REF" --head HEAD --range-mode "$RANGE_MODE"

      - uses: actions/setup-node@v4
        with:
          node-version: 22
          cache: npm

      - run: npm ci

      - name: Strict ESLint (0 warnings, 0 errors)
        run: npx eslint . --max-warnings 0 --report-unused-disable-directives

      - name: TypeScript typecheck
        run: npx tsc --noEmit

      - name: Run Unit Tests
        run: npm test
```

---

## 6. Three Enforcement Gates (Applies Analogously to Python / Rust)

1. **Gate 1 — Worker worktree (`worker-fast/mid/strong`):**
   - Before every commit, the worker must pass `npx eslint . --max-warnings 0` (or `ruff check .` for Python, `cargo clippy --all-targets -- -D warnings` for Rust). No reporting `done` while lint/tests fail.
2. **Gate 2 — `auditor` (`script/CI`; model only interprets failures afterwards):**
   - Deterministically runs lint + typecheck + `scripts/check_guardrails.py` + tests. Any violation or suppression triggers immediate **`CHƯA ĐẠT` (`FAIL`)** back to the worker **without spending Reviewer tokens**; a free/local model is invoked only to summarize or interpret an already-failed log when needed.
3. **Gate 3 — CI & `copilot-git`:**
    - If post-merge checks or CI fail on `main`, `copilot-git` aborts/`git revert`s and marks `status: failed` in `BRANCHES.md`.

### 6.1. Python (Ruff + Typechecker) & Rust (Clippy) Anti-Bloat & Guardrail Rules

For Python repositories, configure Ruff in `pyproject.toml` alongside a strict typechecker (`pyright` or `mypy --strict` — Ruff is not a typechecker), `scripts/check_guardrails.py --check-test-try` (AST check for test `try/except`), and `--check-try-boundary` (AST check requiring `# boundary: io|parse|orchestration|process|ui` and banning `try/except` in `domain/**`):

```toml
[tool.ruff.lint]
select = [
  "F",      # pyflakes: unused imports/vars, undefined names
  "E", "W", # pycodestyle, including E722 bare except
  "I",      # isort: import ordering
  "N",      # pep8-naming: N801/N802/N803/N806 snake_case functions & PascalCase classes
  "UP",     # pyupgrade: remove legacy syntax compatibility noise
  "B",      # bugbear: B017 blind assertRaises, B014/B025 duplicate excepts
  "SIM",    # simplify: SIM105 contextlib.suppress, redundant conditions/if-else
  "RET",    # flake8-return: RET505/506/507/508 unnecessary else after return/raise
  "PIE",    # flake8-pie: PIE790 unnecessary pass/..., redundant statements
  "C4",     # flake8-comprehensions: unnecessary list()/dict() wrappers
  "BLE",    # flake8-blind-except: BLE001 forbid broad `except Exception` / `except BaseException`
  "TRY",    # tryceratops: TRY002/004/203/300/301 forbid useless/bloated try/except blocks
  "PT",     # flake8-pytest-style: pytest conventions (supplement with AST --check-test-try)
  "ERA",    # eradicate: remove commented-out dead code
  "PGH",    # pygrep-hooks: PGH003/PGH004 require specific codes on type: ignore / noqa
  "RUF100", # Ruff: flag unused noqa directives
  "PLC2401", "PLC2403", # flag non-ASCII identifiers (does not verify English grammar)
  "C901",   # mccabe complexity cap
  "PLR0911", "PLR0912", "PLR0913", "PLR0915", # too many returns/branches/args/statements
]

[tool.ruff.lint.mccabe]
max-complexity = 10

[tool.ruff.lint.per-file-ignores]
# Explicitly list only documented core fault-isolation modules (e.g., pipeline/writers)
```

- **Never run `ruff check --fix` blindly across an entire repository:** auto-fix can delete intentional module re-exports or test-monkeypatched imports (when `__all__` or explicit comments are missing). Always inspect `ruff check` output first or declare `__all__` explicitly.
- **Python diff & AST audit:** `scripts/check_guardrails.py` blocks newly added `# noqa`, `# type: ignore`, `# pyright: ignore`, `[tool.ruff]`/`[tool.mypy]`/`[tool.pyright]`/`[tool.pytest]` edits, `try/except` blocks in Python tests (`--check-test-try`, `GUARD006`, allowing `# allow-test-try:` only for OS/subprocess cases), and unmarked or `domain/**` `try/except` (`--check-try-boundary`, `GUARD007`, requiring `# boundary: io|parse|orchestration|process|ui`); combine with `vulture` for repo-wide dead code and `import-linter`/`tach` for module boundaries.

For Rust repositories, enforce formatting, tests, and Clippy with zero warnings plus suppression/anti-bloat lints:

```sh
cargo fmt --check
cargo clippy --all-targets -- -D warnings \
  -W clippy::redundant_else \
  -W clippy::needless_return \
  -W clippy::unnecessary_wraps \
  -W clippy::module_name_repetitions \
  -W clippy::wrong_self_convention \
  -W clippy::cognitive_complexity \
  -W clippy::allow_attributes \
  -W clippy::allow_attributes_without_reason
```

- **Semantic naming & unused crates:** beyond static linters (`naming-convention`, Ruff `N`, Clippy `module_name_repetitions`), Audit/Reviewer checks naming intent ([Section 2.2](#22-function-naming-conventions-all-languages)); Clippy does not prove absence of unused public exports or dependencies, so pair it with `-D dead_code` / `cargo-machete` where appropriate.
- `scripts/check_guardrails.py` rejects newly added `#[allow(...)]`, `#![allow(...)]`, `#[expect(...)]`, `cfg_attr(..., allow(...))` (including multiline attributes) and unauthorized edits to `clippy.toml` or `Cargo.toml` `[lints]`.

## 7. Lint the Harness Documents Themselves

Run `python -B scripts/lint_harness.py` and `python -B -m unittest discover -s tests -v` from the collection root; see [HARNESS-LINT.md](HARNESS-LINT.md). This checker has code/tests; it does not replace application ESLint.

The ESLint/CI examples above require `typescript-eslint`, a TS project and project-specific test scripts before use; they are not automatically installed gates in every repository. When changing examples, test at least: nonexistent base, bypass directives in `.mjs`/`.mts`, nested lint-config edits and a clean diff. An initial commit without `HEAD~1` requires an explicit valid base; missing base must fail, not be skipped.
