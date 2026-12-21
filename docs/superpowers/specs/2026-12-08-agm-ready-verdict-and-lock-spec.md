# Upstream `agmag` Proposal: Verdict/Audit-Bound `ready` Guard & Lock TLA+ Spec

> **Status:** Implemented upstream in `agmag` v0.10.0–v0.10.3 (`[branches].require_verdict`, workflow `audit_receipts` + `gate_sha`, and `BranchesFileLock` OS file lock); manual-lane `agm spawn` receipt deferred to v0.11.1. Originally proposed 2026-12-08 from the 7-layer verification review.

## 1. Extend `agm branch set status=ready` to Enforce Verdict & Audit Receipts

### Problem

Today `agm branch set ... status=ready --worktree <wt>` verifies that `head` is a valid SHA, the worktree is clean, `HEAD == head`, and `review=<path>@<sha>` points to a committed review file mentioning `<sha>` with no non-`.agents/` edits since `<sha>`. However, it **does not inspect the review verdict** and accepts free-text `verify=...`, leaving the final merge-readiness gate in Layer 7 prose (`AGENTS-TUTORIAL.md` §4, `BOT-CEO.md` §3).

### Proposed Upstream Change (`agmag`)

1. **Verdict check:** Parse the committed review file referenced by `review=<path>@<sha>` and reject `status=ready` unless the verdict resolves to `ĐẠT` or `PASS` (fail on `CHƯA ĐẠT`, `FAIL`, `CONFLICT`, missing verdict, or round `> 2` failure).
2. **Audit receipt binding:** Accept `--audit-receipt <path>` (or `.agents/.runtime/audit/<ID>.json`) recording `{head_sha, config_hash, guard_exit: 0, lint_exit: 0, test_exit: 0, test_count}`, and reject `status=ready` unless `head_sha == head` and all exit codes equal `0`.
3. **Fallback until upstream lands:** `copilot-git` and BOT-CEO run `templates/check_review.py --require-pass --expected-sha <sha>` and `scripts/check_guardrails.py` deterministically before merging.

## 2. Opt-In TLA+ / TLC Spec for `BRANCHES.md` Lock Reclaim

### Target Flow

`agm`'s `BRANCHES.md` lock (`.agents/.runtime/locks/branches`) waits up to **30 s** and reclaims locks older than **60 s** (`BOT-CEO.md` §3). Because lock acquisition, slow-holder pauses, and stale-lock reclaim depend on event ordering, this fits Layer 4 TLA+ / TLC modeling.

### Minimal Model Scope & Invariants

- **Entities:** 2 concurrent `agm` writers + 1 clock tick / pause fault (tiny finite model).
- **Safety invariant:** No two active writers ever believe they hold the lock at the same commit step (`MutualExclusion`), and a write commit never overwrites an entry modified after its read snapshot.
- **Liveness property (under weak fairness):** If a holder crashes or stalls past the reclaim TTL, a waiting writer eventually acquires or exits cleanly without permanent lock starvation.
- **Verification rule:** Reproduce any TLC counterexample in an `agmag` Rust integration/DST test (e.g., slow-holder pause across the 60 s reclaim boundary) before altering lock logic.
