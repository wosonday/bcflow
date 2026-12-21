"""Explicit, reviewable routing contracts; does not infer prose semantics."""

import re
from pathlib import Path

from harness_markdown import Document, Issue, cells

FREE_FLASH = "opencode/deepseek-v4.1-flash-free"
CODEX_MODEL = "openai/gpt-6.3-astra"
CODEX_SOL = "openai/gpt-6.1-sol"
AGY_MEDIUM = "gemini-4-hydrogen-medium"
AGY_HIGH = "gemini-4-hydrogen-high"
ROUTING = {
    "auditor": "script/CI",
    "explore": FREE_FLASH,
    "worker": FREE_FLASH,
    "worker-fast": FREE_FLASH,
    "worker-mid": AGY_MEDIUM,
    "worker-strong": CODEX_MODEL,
    "reviewer": AGY_HIGH,
}
BACKGROUND = {
    "background-kimi": "nvidia-kimi/moonshotai/kimi-k3.1-pro",
    "background-mistral": "nvidia-mistral/mistralai/mistral-large-4-1t-a52b",
    "background-nemotron": "nvidia-nemotron/nvidia/nemotron-3-ultra-550b-a55b",
}
SAFETY = {
    "execution": "background-only",
    "writes": "none",
    "merge-gate": "false",
    "max-concurrent": "1",
    "pilot-deadline-minutes": "15",
    "enforcement": "manual",
    "on-429": "stop-and-check",
    "stale-output": "revalidate",
    "outer-retry": "none",
    "cloud-approval": "required",
}
SKILL_ROUTING = {
    "discovery": "brainstorming", "system-design": "system-design",
    "adr": "architecture", "planning": "writing-plans",
    "test-strategy": "testing-strategy", "feature": "test-driven-development",
    "bugfix": "systematic-debugging", "review-fix": "receiving-code-review",
    "review-request": "requesting-code-review", "review": "code-review",
    "audit": "script/CI", "docs": "documentation",
    "verification": "verification-before-completion",
    "skill-authoring": "writing-skills", "mechanical": "none",
}
CODE_HYGIENE = {
    "try-except-scope": "core-boundaries-only",
    "try-except-in-tests": "forbidden-use-framework-asserts",
    "silent-catch-or-bare-except": "forbidden",
    "dead-code-and-unused": "zero-tolerance",
    "redundant-abstraction": "reuse-first-no-speculative-wrappers",
    "function-naming-intent": "english-verb-first-no-vague-abbreviations",
    "function-naming-consistency": "language-case-context-singular-plural",
    "lint-bypass-directives": "forbidden-in-diff",
}
ENFORCEMENT = {
    "try-except-scope": "script:check_guardrails.py",
    "try-except-in-tests": "eslint:no-restricted-syntax@tests+script:check_guardrails.py",
    "silent-catch-or-bare-except": "eslint:no-empty+ruff:E722,BLE001",
    "dead-code-and-unused": "eslint:no-unused-vars,no-unreachable+ruff:F,ERA+clippy:dead_code",
    "redundant-abstraction": "review",
    "function-naming-intent": "review",
    "function-naming-consistency": "eslint:naming-convention+ruff:N+clippy:module_name_repetitions",
    "lint-bypass-directives": "script:check_guardrails.py+ruff:PGH004,RUF100+clippy:allow_attributes",
}
# Ratchet ceiling: may only decrease as Layer 7 rules move down to Layers 1-6.
RESIDUAL_BUDGET = 2
assert ENFORCEMENT.keys() == CODE_HYGIENE.keys()

VERIFICATION = {
    "audit-owner": "script/CI",
    "required-check-skips": "fail",
    "comparison-base": "explicit-valid",
    "gate-inputs": "code-and-config-bound",
    "exceptions": "trusted-approval",
    "direct-mode-checks": "same-deterministic-gates",
}
ACCOUNT_LANES = {
    "agy-win": "interactive-coordinator-co-arch-dev",
    "agy-wsl": "independent-review",
    "agy-3p": "active-claude-pool-win-wsl",
    "codex-win": "integrate-verify-optional-coord",
    "codex-wsl": "implement-linux-tests",
    "cross-account-fallback": "same-model-before-tier-drop",
    "review-independence": "model-family-not-account",
    "branches-writer": "win-lane-only",
    "shared-memory": "shared-across-win-wsl",
}
CONTRACTS = {
    "OPENCODE-WORKERS-REVIEWER.md": {"routing": ROUTING},
    "SKILL-ROUTING.md": {"skill-routing": SKILL_ROUTING},
    "ESLINT-CI-GUARDRAILS.md": {"code-hygiene": CODE_HYGIENE},
    "VERIFICATION-LAYERS.md": {
        "enforcement-map": ENFORCEMENT,
        "verification": VERIFICATION,
    },
    "WINDOWS-AGENT-RUNTIME.md": {"account-lanes": ACCOUNT_LANES},
}


def get_tier(spread: int, novelty: int, centrality: int, touches_hotspot: bool = False) -> str:
    """Canonical SNC tier mapping (matches docs/SKILL-ROUTING.md Section 1.1)."""
    if centrality == 2 or touches_hotspot or spread + novelty + centrality >= 4:
        return "mạnh"
    if spread + novelty + centrality <= 1 and centrality == 0:
        return "nhanh"
    return "vừa"
MODELS = {
    FREE_FLASH: set(),
    **{model: {"low", "medium", "high"} for model in BACKGROUND.values()},
}
EXTRA_MODELS = {
    "gemini-4-hydrogen-low",
    "gemini-4-hydrogen-medium",
    "gemini-4-hydrogen-high",
    "gemini-4-hydrogen-xhigh",
    "gemini-4-hydrogen",  # gemini-api CLI 0.5.0 default
    "gemini-4-neon-low",
    "gemini-4-neon-medium",
    "gemini-4-neon-high",
    "gemini-4-neon-xhigh",
    "gemini-4-carbon-low",
    "gemini-4-carbon-medium",
    "gemini-4-carbon-high",
    "gemini-pro-orchestrator",
    "gemini-pro-orchestrator-neon",
    "gemini-pro-orchestrator-argon",
    "claude-opus-5-5",
    "claude-opus-5-5-low",
    "claude-opus-5-5-medium",
    "claude-opus-5-5-high",
    "claude-sonnet-5-5-low",
    "claude-sonnet-5-5-medium",
    "claude-sonnet-5-5-high",
    "claude-fable-5-2",
    "openai/gpt-6.1-sol",
    "openai/gpt-6.2-sol",
    "openai/gpt-6.2-astra",
    "openai/gpt-6.3-astra",
}
MODEL_ID = re.compile(
    r"(?:opencode(?:-go)?/deepseek-[\w.*-]+|nvidia-[a-z0-9_-]+/[\w.*/-]+)"
    r"(?:#[\w-]+)?",
    re.I,
)
EXTRA_MODEL_ID = re.compile(
    r"(?<![A-Za-z0-9_/-])(?:gemini-4-[a-z0-9-]+|gemini-pro-orchestrator(?:-[a-z0-9-]+)?|"
    r"claude-(?:opus|sonnet|fable)-[0-9][a-z0-9-]*|openai/gpt-[0-9][a-z0-9.-]*)\b"
)
BARE_FREE_FLASH = re.compile(r"(?<![\w/-])deepseek-v4\.1-flash-free\b", re.I)
SECRET = re.compile(r"\b(?:nvapi-[A-Za-z0-9_-]{20,}|sk-(?:ant-api|proj-)[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35})")


ARCHIVED_MODEL_PREFIXES = ("archive/", "docs/superpowers/", "docs/reviews/", "CHANGELOG.md")


def check_model_ids(doc: Document) -> None:
    archived = doc.path.startswith(ARCHIVED_MODEL_PREFIXES)
    for number, line in enumerate(doc.text.splitlines(), 1):
        if SECRET.search(line):
            doc.error(number, "SEC001", "Possible literal API credential; value redacted.")
        if archived:
            continue  # Design/plan history may explicitly discuss a retired ID.
        if BARE_FREE_FLASH.search(line):
            doc.error(number, "MODEL001", f"Use the full Free model ID: {FREE_FLASH}.")
        for match in MODEL_ID.finditer(line):
            reference = match[0].rstrip(".")
            if reference == "opencode/deepseek-*":
                if re.search(r"(?:--model\s+|model[\"']?\s*:\s*[\"'`]*)opencode/deepseek-\*", line):
                    doc.error(number, "MODEL004", "Namespace wildcard is not a runnable model selection.")
                continue  # A prose description of the excluded Personal/API namespace.
            model, _, variant = reference.partition("#")
            if model not in MODELS:
                doc.error(number, "MODEL002", "Unknown or wrong-provider DeepSeek/NVIDIA model ID.")
            elif variant and variant not in MODELS[model]:
                doc.error(number, "MODEL003", "Variant is not in the verified catalog snapshot.")
        for match in EXTRA_MODEL_ID.finditer(line):
            if match[0] not in EXTRA_MODELS:
                doc.error(number, "MODEL005", f"Unknown Gemini/Claude/OpenAI model ID: {match[0]}.")


def contract(doc: Document, name: str, expected: dict[str, str]) -> dict[str, str]:
    begin = f"<!-- harness:{name}:start -->"
    end = f"<!-- harness:{name}:end -->"
    # Only standalone markers outside fenced examples define the contract.
    starts = [i for i, (_, line) in enumerate(doc.visible) if line.strip() == begin]
    ends = [i for i, (_, line) in enumerate(doc.visible) if line.strip() == end]
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        doc.error(1, "POLICY001", f"Expected exactly one ordered {name} contract block.")
        return {}
    table = [(number, line) for number, line in doc.visible[starts[0] + 1:ends[0]] if line.strip()]
    if (
        len(table) < 2
        or len(cells(table[0][1])) != 3
        or cells(table[0][1])[0].strip() not in {"Vai trò", "Role", "Quy tắc", "Rule"}
        or not all(re.fullmatch(r"\s*:?-{3,}:?\s*", cell) for cell in cells(table[1][1]))
        or len(cells(table[1][1])) != 3
    ):
        doc.error(doc.visible[starts[0]][0], "POLICY008", f"Invalid {name} contract header/separator.")
    rows: dict[str, str] = {}
    for number, line in doc.visible[starts[0] + 1:ends[0]]:
        if not line.strip():
            continue
        if not line.strip().startswith("|"):
            doc.error(number, "POLICY002", f"Non-table content in {name} contract.")
            continue
        columns = [cell.strip().strip("`") for cell in cells(line)]
        if len(columns) != 3:
            doc.error(number, "POLICY002", f"Expected 3 columns in {name} contract.")
            continue
        key, value, _ = columns
        if key in {"Vai trò", "Role", "Quy tắc", "Rule"} or re.fullmatch(r"[-: ]+", key):
            continue
        if key in rows:
            doc.error(number, "POLICY003", f"Duplicate {name} key: {key}.")
        rows[key] = value
        if expected.get(key) != value:
            doc.error(number, "POLICY004", f"Unexpected {name} assignment for {key}.")
    for key in expected.keys() - rows.keys():
        doc.error(doc.visible[starts[0]][0], "POLICY005", f"Missing {name} key: {key}.")
    return rows


def check_contracts(documents: dict[str, Document], root: Path | None = None) -> list[Issue]:
    issues: list[Issue] = []
    # docs/ holds a single (English) version of each guide; contract() checks columns 1-2 only.
    for filename, blocks in CONTRACTS.items():
        path = "docs/" + filename
        doc = documents.get(path)
        if doc is None:
            issues.append(Issue(path, 1, "POLICY006", "Required policy document missing/unreadable."))
            continue
        for name, expected in blocks.items():
            rows = contract(doc, name, expected)
            if name != "enforcement-map" or not rows:
                continue
            residual = sum(1 for value in rows.values() if value == "review")
            if residual > RESIDUAL_BUDGET:
                issues.append(
                    Issue(
                        path,
                        1,
                        "POLICY009",
                        f"Residual Layer 7 count ({residual}) exceeds RESIDUAL_BUDGET ({RESIDUAL_BUDGET}).",
                    )
                )
            if root is not None:
                seen_scripts: set[str] = set()
                for value in rows.values():
                    for token in value.split("+"):
                        if token.startswith("script:"):
                            script_name = token.split(":", 1)[1]
                            if script_name in seen_scripts:
                                continue
                            seen_scripts.add(script_name)
                            if not (
                                (root / "scripts" / script_name).is_file()
                                or (root / "templates" / script_name).is_file()
                            ):
                                issues.append(
                                    Issue(
                                        path,
                                        1,
                                        "POLICY010",
                                        f"Referenced enforcement script '{script_name}' is missing.",
                                    )
                                )
    return issues
