"""Validate .agents/reviews/<ID>-<n>.md verdict, SHA, Blocker class tags, and round limits."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys


ALLOWED_CLASSES = {
    "try-except-scope",
    "try-except-in-tests",
    "silent-catch-or-bare-except",
    "dead-code-and-unused",
    "redundant-abstraction",
    "function-naming-intent",
    "function-naming-consistency",
    "lint-bypass-directives",
    "spec",
    "security",
    "scope",
    "concurrency",
    "other",
}

VERDICT_RE = re.compile(
    r"^\s*(?:[-*]\s*)?\*{0,2}verdict\*{0,2}\s*:\s*\*{0,2}(ĐẠT|CHƯA ĐẠT|CONFLICT|PASS|FAIL)\b",
    re.I,
)
SHA_LINE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?\*{0,2}(?:sha|đối tượng)\*{0,2}\s*:.*\b([0-9a-f]{7,40})\b",
    re.I,
)
CLASS_RE = re.compile(r"^\s*(?:[-*]\s*)?\*{0,2}class\*{0,2}\s*:\s*`?([a-z0-9-]+)`?", re.I)
REQUIRED_SKILLS_RE = re.compile(r"^\s*(?:[-*]\s*)?\*{0,2}required_skills\*{0,2}\s*:\s*(.*)$", re.I)
BLOCKER_ITEM_RE = re.compile(r"^\s*(?:[-*]|\d+\.)\s*(?:\*{0,2}Blocker\b|\[Blocker\])", re.I)
BLOCKER_HEADING_RE = re.compile(r"^\s*#{2,6}\s*Blocker\b", re.I)
ROUND_NAME_RE = re.compile(r"-(\d+)\.md$", re.I)

PASS_VERDICTS = {"ĐẠT", "PASS"}
FAIL_VERDICTS = {"CHƯA ĐẠT", "FAIL"}


def infer_round(path: Path, explicit_round: int | None) -> int | None:
    if explicit_round is not None:
        return explicit_round
    match = ROUND_NAME_RE.search(path.name)
    return int(match.group(1)) if match else None


def validate_review_text(
    text: str,
    *,
    expected_sha: str | None = None,
    round_num: int | None = None,
    require_pass: bool = False,
) -> list[str]:
    errors: list[str] = []
    verdict: str | None = None
    shas: list[str] = []
    blocker_count = 0
    class_tags: list[str] = []

    lines = text.splitlines()
    for idx, line in enumerate(lines):
        v_match = VERDICT_RE.match(line)
        if v_match and verdict is None:
            verdict = v_match.group(1).upper()
        s_match = SHA_LINE_RE.match(line)
        if s_match:
            shas.append(s_match.group(1).lower())
        if BLOCKER_ITEM_RE.match(line) or BLOCKER_HEADING_RE.match(line):
            blocker_count += 1
        c_match = CLASS_RE.match(line)
        if c_match:
            tag = c_match.group(1).lower()
            class_tags.append(tag)
            if tag not in ALLOWED_CLASSES:
                errors.append(f"Invalid Blocker class '{tag}'; allowed: {sorted(ALLOWED_CLASSES)}.")
        rs_match = REQUIRED_SKILLS_RE.match(line)
        if rs_match and idx + 1 < len(lines) and re.match(r"^\s+-\s+\S", lines[idx + 1]):
            errors.append("required_skills: must be a single-line CSV list, not a YAML block list.")

    if verdict is None:
        errors.append("Missing 'verdict: ĐẠT | CHƯA ĐẠT | CONFLICT | PASS | FAIL'.")
    elif require_pass and verdict not in PASS_VERDICTS:
        errors.append(f"Verdict is '{verdict}', expected ĐẠT/PASS.")

    if not shas:
        errors.append("Missing 7-40 hex SHA on 'sha:' or 'Đối tượng: HEAD <sha>' line.")
    elif expected_sha:
        prefix = expected_sha.strip().lower()[:7]
        if not any(sha.startswith(prefix) for sha in shas):
            errors.append(f"Reviewed SHA {shas} does not match expected SHA prefix '{prefix}'.")

    if blocker_count > len(class_tags):
        errors.append(
            f"Found {blocker_count} Blocker item(s) but only {len(class_tags)} 'class:' tag(s)."
        )

    if round_num is not None and round_num > 2 and verdict in FAIL_VERDICTS:
        errors.append(
            f"Round {round_num} returned '{verdict}'; max 2 failed rounds reached — escalate to Claude CEO."
        )

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path, help="Path to .agents/reviews/<ID>-<n>.md")
    parser.add_argument("--expected-sha", default=None, help="Expected reviewed commit SHA.")
    parser.add_argument("--round", type=int, default=None, help="Override inferred review round.")
    parser.add_argument("--require-pass", action="store_true", help="Fail unless verdict is ĐẠT/PASS.")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)

    try:
        text = args.review.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        if args.format == "json":
            print(json.dumps({"valid": False, "errors": [str(exc)]}, ensure_ascii=True, indent=2))
        else:
            print(f"Error reading review: {exc}", file=sys.stderr)
        return 2

    round_num = infer_round(args.review, args.round)
    errors = validate_review_text(
        text,
        expected_sha=args.expected_sha,
        round_num=round_num,
        require_pass=args.require_pass,
    )
    if args.format == "json":
        print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=True, indent=2))
    else:
        for err in errors:
            print(f"REVIEW ERROR: {err}", file=sys.stderr)
        if not errors:
            print("Review check: valid.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
