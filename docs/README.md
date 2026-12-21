# Model-Specific Usage Guides


This directory specifies startup commands, permission boundaries, `agm`/`hc` usage, and quota-saving practices for each model/CLI in [AGENTS-TUTORIAL.md](../AGENTS-TUTORIAL.md), [BOT-CEO.md](../BOT-CEO.md), and [HERDR-CORE-BOT.md](../HERDR-CORE-BOT.md).

In `bias-correction`, start here for a role guide or open [AGENTS-TUTORIAL.md](../AGENTS-TUTORIAL.md) for the shared rules. Approved project decisions live in that project's `.agents/memory/published/`. The dated plans and specs under `superpowers/` record earlier design choices.

## Index

bcflow release notes: [CHANGELOG.md](../CHANGELOG.md).

Start with the [four-role Windows and Ubuntu-D workflow](AGM-TEAM.md) for parallel work, independent review and branch-specific pushes.

| Document | Model / Tool | Primary Role |
|---|---|---|
| [AGM-TEAM.md](AGM-TEAM.md) | Opus / `agy` Orchestrator, Codex Win/WSL, Agy WSL/medium, OpenCode Free | Default four-role Windows and Ubuntu-D parallel workflow, balanced multi-pool quota, independent review, and branch-specific pushes (Vietnamese) |
| [DIRECT-MODE.md](DIRECT-MODE.md) | User, `agy`, `gemini-api` | Opt-in reduced profile for small or learning projects without multi-agent orchestration |
| [SKILL-ROUTING.md](SKILL-ROUTING.md) | Claude, Codex, agy, OpenCode workers and Copilot | Canonical workflow/domain selection by phase, Ponytail composition, availability checks and Task Brief examples |
| [CONTEXT-ROTATION.md](CONTEXT-ROTATION.md) | Claude CEO and Codex High | Proactive rotation at 50%, safe handoff through 55%, earlier targets for context-heavy tasks and the AGM shared-threshold boundary |
| [CLAUDE-ARCHITECT-CEO.md](CLAUDE-ARCHITECT-CEO.md) | Claude Code (`claude-opus-5-5`, `claude-fable-5-2`) | Architect / BOT-CEO, lane budget allocation, high-risk escalations |
| [CODEX-ENGINEERING.md](CODEX-ENGINEERING.md) | Codex CLI / `openai/gpt-6.3-astra` | Hard engineering, fixes after 2 failed attempts, complex cross-reviews, native WSL/Win execution (no `openai/*` via OpenCode), parallel `win`/`wsl` lanes, and [known `codex exec` errors on WSL](CODEX-ENGINEERING.md#8-known-codex-exec-errors-on-wsl-ubuntu-d) |
| [AGY-GEMINI-OPUS.md](AGY-GEMINI-OPUS.md) | Antigravity CLI `agy` (`agy-gemini`, `agy-3p`, `agy-argon` on `win`/`wsl`) | User-selected Opus / `agy` Orchestrator (`gemini-pro-orchestrator-*`) coordination + `agy-gemini` (Hydrogen/Neon) + **`agy-3p`** (`claude-sonnet-5-5-medium`/`-high`, `claude-opus-5-5-medium`/`-high` on `win` and `wsl`). Check IDs with `agy models`. |
| [GEMINI-API-CLI.md](GEMINI-API-CLI.md) | `gemini-api` (`google-gemini/gemini-api-cli` via `GEMINI_API_KEY`) | Separate-quota stateless CLI for PDF/screenshot/log analysis (`analyze`), crawl+extract summarization, media/transcription (`image`, `transcribe`), and background `deep-research` |
| [OPENCODE-WORKERS-REVIEWER.md](OPENCODE-WORKERS-REVIEWER.md) | OpenCode Free, Agy medium, Codex, scripts/CI | OpenCode Free for `explore` and leaf `worker-fast`; Agy effort `medium` and Codex for `worker-mid`/`worker-strong`; Agy/Codex for independent review; strict Brief-only worker skill locking |
| [NVIDIA-BACKGROUND.md](NVIDIA-BACKGROUND.md) | NVIDIA Kimi, Mistral, Nemotron | **Optional appendix:** read-only background synthesis experiment (prefer `gemini-api` for routine log/doc offloading) |
| [HARNESS-LINT.md](HARNESS-LINT.md) | Python 3.11+, standard library only | Links/anchors, Markdown structure, model IDs, routing and verification contracts |
| [AGM-0.4.0-GUIDE.md](AGM-0.4.0-GUIDE.md) | `agm` 0.12.0 (current) | Concise `agm 0.12.0` operational guide (Vietnamese): daemon, OS file lock, `--role`/`--skills` MCP, workflows, `agm gate run`, `agm ratchet report`; older release notes archived in `superpowers/agm-release-history.md` |
| [COPILOT-GIT.md](COPILOT-GIT.md) | GitHub Copilot CLI (`copilot`) | **Multi-Lane opt-in (`BOT-CEO.md`):** sequential SHA-verified merger on `main` (not required in default 4-role mode) |
| [ESLINT-CI-GUARDRAILS.md](ESLINT-CI-GUARDRAILS.md) | ESLint (`--max-warnings 0`), Ruff + `pyright`/`mypy`, Clippy & `scripts/check_guardrails.py` | **Layer 2 SSOT:** locks `harness:code-hygiene`, blocks TS/Python/Rust suppressions and config tampering before CI install, enforces module boundaries, and checks test `try/except` via AST |
| [VERIFICATION-LAYERS.md](VERIFICATION-LAYERS.md) | Layers 1–7: Lint, **Bombadil**, **TLA+/TLC**, **Lean 4**, Ratchet | **Verification & rule-formalization SSOT:** maps `harness:enforcement-map` (`RESIDUAL_BUDGET`), `harness:verification`, `agm` vs Python tooling ownership, and clear playbooks for Lint, Bombadil UI property fuzzing, TLA+/TLC, and Lean 4 |
| [WINDOWS-AGENT-RUNTIME.md](WINDOWS-AGENT-RUNTIME.md) | `hc`, `opencode run`, `agy -p`, `copilot -p`, WSL lanes | Verified runtime lessons: argv spawning, non-interactive permissions, default-deny read-only agents, headless reviews, Copilot permission rules, parallel-branch merges, worker-completion tracking, merge trials, quota-exhaustion fallback, Understand-Anything worktree builds, and `win`/`wsl` parallel lanes |

## Shared Context, Memory & Ponytail (v4.0)

- **Code lookup:** start from source, callers and tests at the reviewed SHA. Use [Understand-Anything](https://github.com/Egonex-AI/Understand-Anything) for unfamiliar flows if the repository maintains a graph. Workers receive scoped paths, never a full graph dump. Only the CEO refreshes a shared graph on `main`.
- **Shared Memory & Handoff:** Pass short task reports instead of raw chat history. Approved decisions, invariants and gotchas live in `.agents/memory/published/`; the handoff file is `.agents/memory/HANDOFF.md`. **Claude CEO** publishes decisions; **Codex** proposes and records task findings; **Agy** proposes, reviews and flags conflicts; **workers** write task logs.
- **Ponytail ([DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail)):** design/planning uses `off` / `lite`; Codex/agy implementation and review use `full`; workers use compact rules; **no `ultra` by default**. Keep it separate from [workflow/domain skill selection](SKILL-ROUTING.md): normally one workflow + one domain, justified phase additions allowed, final verification retained.

## Quick Quota Check Before Dispatch

The coordinator follows the [shared budget policy](../AGENTS-TUTORIAL.md#311-điều-phối-kinh-phí-ai). `agm 0.12.0` reads Claude, Codex, and `agy` across `win` and `wsl` via `agm quota --refresh`; keep Extra Usage / pay-as-you-go disabled in the OpenCode console:

```powershell
agm quota --account wsl --refresh
agm cost --by account
agm quota --refresh           # % LEFT of plan windows (Claude, Codex, agy)
agm cost --by source          # token share across claude / codex / opencode / agy
agm cost --by model           # per model (OpenCode as provider/id) with USD at list API prices and a bold SUM row
```

Health before dispatch: `agm sys --check` exits 0 (warnings included) or 7 when RAM/disk is over the spawn threshold. Long tasks can run through `agm workflow submit|ls|show|resume|cancel`; skills resolve via `agm skills ls|resolve` or MCP `skill://` resources (`agm mcp --role worker --skills <csv>` for workers).

| Situation | Load-balancing action |
|---|---|
| `codex` 7d under 20–30% left | Reserve `openai/gpt-6.3-astra` for genuine blockers (<20%); below 30% shift new work to the other Codex lane (`win` ↔ `wsl` if separate account/budget), `agy-gemini` (`gemini-4-hydrogen-medium` / `gemini-4-neon-medium`), or **`agy-3p`** (`claude-sonnet-5-5-medium` / `claude-opus-5-5-medium`); never route `openai/*` via OpenCode ([Codex Guide §2–3](CODEX-ENGINEERING.md#2-two-ways-to-run-native-codex)); routine review uses `agy-gemini@wsl` or `agy-3p@wsl` cross-family |
| `claude` 5h/7d rising fast or exhausted | Open an interactive `agy` `win` session (`agy-3p` `claude-opus-5-5-high` keeping `conversation_id` for prompt cache, or `gemini-4-neon-high` / `gemini-pro-orchestrator-argon` if `agy-3p` is also exhausted) to offload design/task splitting or take over as **substitute CEO** via `HANDOFF.md` (inheriting `BRANCHES.md` on `win` and `published/` approval rights); hard-case review goes to `agy-3p@wsl` (`claude-opus-5-5-high`) or `agy-gemini@wsl` (`gemini-4-neon-high`) cross-family, never open Claude Code for routine reviews |
| `agy-3p` or `agy-3p@wsl` has spare headroom (> 50% left) | Proactively route `worker-mid`/`worker-strong` edits (`claude-sonnet-5-5-medium` / `claude-opus-5-5-medium`) and cross-family reviews of Gemini/Codex code (`claude-sonnet-5-5-high` / `claude-opus-5-5-high`) across `win` and `wsl` so neither `agy-3p` 5h/weekly window goes unused (never let `agy-3p` review Claude-authored code) |
| OpenCode Free returns `429` or is unavailable | Stop the attempt, check the diff, and move the task to `agy` effort `medium` (`gemini-4-hydrogen-medium`) or Codex within allocation, or mark blocked; never drop `-free` or enable pay-as-you-go. |
| NVIDIA `429`, timeout or late output | Do not rotate aliases to bypass quota or layer retries; the CEO checks the previous task/deadline and SHA/snapshot before use |
| `agy` or `codex` quota tight for research, docs/log summaries, or media | Offload PDF/screenshot/log analysis, crawl+extract summarization, transcription, and external `deep-research` to `gemini-api` (`GEMINI_API_KEY`, separate pool from `agy`; see [GEMINI-API-CLI.md](GEMINI-API-CLI.md)); keep `Reviewer` and `Audit` gates intact |

Pin `opencode/deepseek-v4.1-flash-free` for Free-Only `explore` and leaf `worker-fast` (OpenCode Go cancelled; never route `openai/*` through OpenCode). Route `worker-mid`/`worker-strong` to `agy` effort `medium` (`gemini-4-hydrogen-medium` / `gemini-4-neon-medium` / `claude-sonnet-5-5-medium`) and native Codex (`openai/gpt-6.3-astra`). See [Free dispatch and routing](OPENCODE-WORKERS-REVIEWER.md#dispatch-with-opencode-free) before transferring work between sources.

## Verify Documents Before Handoff

```powershell
python -B scripts/lint_harness.py
python -B -m unittest discover -s tests -v
```

Run from the `agent-tutorial` root. Lint needs only Python; the full test suite also uses Git and Bash for isolated guardrail fixtures. Neither command needs an API key. See [lint coverage and limitations](HARNESS-LINT.md).
