"""Validate .agents/tasks/<ID>.md Task Brief structure and SNC tier alignment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys


REQUIRED_FIELDS = (
    "task_id",
    "owner",
    "tier",
    "phase",
    "work_type",
    "ponytail",
    "skills",
    "skill_refs",
    "files_allowed",
    "goal",
    "out_of_scope",
    "verify",
)

VALID_TIERS = {"nhanh", "vừa", "mạnh"}
VALID_PHASES = {
    "discovery",
    "system-design",
    "adr",
    "planning",
    "test-strategy",
    "implementation",
    "feature",
    "bugfix",
    "review-fix",
    "review-request",
    "review",
    "audit",
    "docs",
    "verification",
    "skill-authoring",
    "mechanical",
}

TASK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
FIELD_RE = re.compile(r"^([a-z_][a-z0-9_]*):(?:\s*(.*))?$")
SNC_SLASH_RE = re.compile(r"^\s*([0-2])\s*/\s*([0-2])\s*/\s*([0-2])(?:\s|$)")
SNC_KV_RE = re.compile(r"S\s*=\s*([0-2]).*N\s*=\s*([0-2]).*C\s*=\s*([0-2])", re.I)


def get_tier(spread: int, novelty: int, centrality: int, touches_hotspot: bool = False) -> str:
    """Canonical SNC rubric mapping (matches scripts/harness_routing.py)."""
    if centrality == 2 or touches_hotspot or spread + novelty + centrality >= 4:
        return "mạnh"
    if spread + novelty + centrality <= 1 and centrality == 0:
        return "nhanh"
    return "vừa"


def parse_snc(raw: str) -> tuple[int, int, int] | None:
    match = SNC_SLASH_RE.match(raw) or SNC_KV_RE.search(raw)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def parse_csv(raw: str) -> list[str]:
    stripped = raw.strip()
    if not stripped or stripped.lower() == "none":
        return []
    return [item.strip() for item in stripped.split(",") if item.strip()]


def is_valid_skill_ref(ref: str) -> bool:
    low = ref.lower()
    if low.startswith("skill://"):
        return len(ref) > len("skill://") and not any(ch.isspace() for ch in ref)
    if low.endswith("skill.md") or low.endswith(".md"):
        return True
    return ":" in ref and not any(ch.isspace() for ch in ref)


def validate_brief_text(text: str) -> list[str]:
    errors: list[str] = []
    fields: dict[str, str] = {}
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            continue
        match = FIELD_RE.match(stripped)
        if not match:
            continue
        key = match.group(1)
        val = (match.group(2) or "").strip()
        if key == "skills" and idx + 1 < len(lines) and re.match(r"^\s+-\s+\S", lines[idx + 1]):
            errors.append("skills: must be a single-line CSV field, not a YAML block list.")
        if key not in fields:
            fields[key] = val

    for req in REQUIRED_FIELDS:
        if req not in fields:
            errors.append(f"Missing required field '{req}:'.")

    task_id = fields.get("task_id", "")
    if task_id and not TASK_ID_RE.match(task_id):
        errors.append("task_id must match ^[a-z0-9][a-z0-9_-]{0,31}$.")
    elif "task_id" in fields and not task_id:
        errors.append("task_id cannot be empty.")

    tier = fields.get("tier", "")
    if "tier" in fields and tier not in VALID_TIERS:
        errors.append(f"tier must be one of {sorted(VALID_TIERS)}, got '{tier}'.")

    phase = fields.get("phase", "")
    if "phase" in fields and phase not in VALID_PHASES:
        errors.append(f"phase '{phase}' is not in recognized workflow phases.")

    work_type = fields.get("work_type", "")
    skills = fields.get("skills", "")
    skill_items = parse_csv(skills)
    if work_type == "mechanical" and skill_items:
        errors.append("work_type: mechanical must have an empty skills: field.")

    if "skill_refs" in fields and skill_items:
        ref_items = parse_csv(fields["skill_refs"])
        if not ref_items:
            errors.append("skill_refs: must resolve every skill listed in skills: (cannot be empty or 'none').")
        else:
            if len(ref_items) < len(skill_items):
                errors.append(
                    f"skill_refs: has {len(ref_items)} reference(s) for {len(skill_items)} skill(s) in skills:."
                )
            for ref in ref_items:
                if not is_valid_skill_ref(ref):
                    errors.append(
                        f"skill_refs: invalid or unresolved ref '{ref}'; "
                        "use resolved SKILL.md paths, skill://<name>/SKILL.md URIs, or runtime IDs."
                    )

    if "verify" in fields and not fields["verify"]:
        errors.append("verify: cannot be empty.")
    if "files_allowed" in fields and not fields["files_allowed"]:
        errors.append("files_allowed: cannot be empty.")
    if "goal" in fields and not fields["goal"]:
        errors.append("goal: cannot be empty.")

    if "snc" in fields:
        parsed = parse_snc(fields["snc"])
        if parsed is None:
            errors.append("snc: must be formatted as S/N/C (e.g. 1/1/2) or S=1, N=1, C=2 with 0..2 values.")
        elif tier in VALID_TIERS:
            hotspot = fields.get("touches_hotspot", "").lower() in {"true", "yes", "1"}
            expected = get_tier(*parsed, touches_hotspot=hotspot)
            if tier != expected:
                errors.append(f"tier '{tier}' mismatches SNC {parsed} (hotspot={hotspot}) -> expected '{expected}'.")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", type=Path, help="Path to .agents/tasks/<ID>.md")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)

    try:
        text = args.brief.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        if args.format == "json":
            print(json.dumps({"valid": False, "errors": [str(exc)]}, ensure_ascii=True, indent=2))
        else:
            print(f"Error reading brief: {exc}", file=sys.stderr)
        return 2

    errors = validate_brief_text(text)
    if args.format == "json":
        print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=True, indent=2))
    else:
        for err in errors:
            print(f"BRIEF ERROR: {err}", file=sys.stderr)
        if not errors:
            print("Brief check: valid.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
