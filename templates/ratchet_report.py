"""Aggregate Blocker class tags across .agents/reviews/*.md for the downward ratchet loop."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date
import json
from pathlib import Path
import re
import sys


CLASS_RE = re.compile(r"^\s*(?:[-*]\s*)?\*{0,2}class\*{0,2}\s*:\s*`?([a-z0-9-]+)`?", re.I)
SEVERITY_RE = re.compile(r"^\s*(?:[-*]\s*)?\*{0,2}severity\*{0,2}\s*:\s*`?(high|critical)`?", re.I)
FRICTION_RE = re.compile(r"^\s*(?:[-*]\s*)?\*{0,2}friction\*{0,2}\s*:\s*`?([a-z0-9-]+)`?", re.I)
REWORK_RE = re.compile(r"^\s*(?:[-*]\s*)?\*{0,2}(?:rework|retries)\*{0,2}\s*:\s*(\d+)\b", re.I)
EXP_ENTRY_RE = re.compile(r"^\s*-\s*(EXP-\d+)\b(.*)$")
CHECKED_RE = re.compile(r"\bchecked\s*:\s*(\d{4}-\d{2}-\d{2})\b")
STATUS_RE = re.compile(r"\bstatus\s*:\s*(open|pushed-down(?:\([^)]*\))?)\b", re.I)


def scan_reviews(reviews_dir: Path, threshold: int = 2) -> dict[str, object]:
    if not reviews_dir.is_dir():
        raise FileNotFoundError(f"Reviews directory does not exist: {reviews_dir}")

    counts: dict[str, int] = defaultdict(int)
    high_counts: dict[str, int] = defaultdict(int)
    files_by_class: dict[str, list[str]] = defaultdict(list)

    review_files = sorted(p for p in reviews_dir.glob("*.md") if p.is_file())
    for path in review_files:
        lines = path.read_text(encoding="utf-8").splitlines()
        last_class: str | None = None
        for line in lines:
            c_match = CLASS_RE.match(line)
            if c_match:
                cls = c_match.group(1).lower()
                counts[cls] += 1
                if path.name not in files_by_class[cls]:
                    files_by_class[cls].append(path.name)
                last_class = cls
                continue
            s_match = SEVERITY_RE.match(line)
            if s_match and last_class is not None:
                high_counts[last_class] += 1
            elif not line.strip():
                last_class = None

    classes = []
    for cls in sorted(counts):
        count = counts[cls]
        high = high_counts[cls]
        classes.append(
            {
                "class": cls,
                "count": count,
                "high_severity": high,
                "reviews": files_by_class[cls],
                "pushdown_candidate": count >= threshold or high > 0,
            }
        )

    candidates = [entry for entry in classes if entry["pushdown_candidate"]]
    return {
        "reviews_scanned": len(review_files),
        "threshold": threshold,
        "classes": classes,
        "pushdown_candidates": candidates,
    }


def scan_logs(logs_dir: Path, threshold: int = 2) -> dict[str, object]:
    """Aggregate friction tags and rework counts across .agents/log/*.md."""
    if not logs_dir.is_dir():
        raise FileNotFoundError(f"Logs directory does not exist: {logs_dir}")

    counts: dict[str, int] = defaultdict(int)
    files_by_friction: dict[str, list[str]] = defaultdict(list)
    rework_tasks: list[dict[str, object]] = []
    total_rework_rounds = 0

    log_files = sorted(p for p in logs_dir.glob("*.md") if p.is_file())
    for path in log_files:
        lines = path.read_text(encoding="utf-8").splitlines()
        task_rework = 0
        for line in lines:
            f_match = FRICTION_RE.match(line)
            if f_match:
                slug = f_match.group(1).lower()
                counts[slug] += 1
                if path.name not in files_by_friction[slug]:
                    files_by_friction[slug].append(path.name)
                continue
            r_match = REWORK_RE.match(line)
            if r_match:
                task_rework = max(task_rework, int(r_match.group(1)))
        if task_rework >= 1:
            total_rework_rounds += task_rework
            rework_tasks.append({"file": path.name, "rework": task_rework})

    frictions = [
        {
            "friction": slug,
            "count": counts[slug],
            "logs": files_by_friction[slug],
            "pushdown_candidate": counts[slug] >= threshold,
        }
        for slug in sorted(counts)
    ]
    friction_candidates = [entry for entry in frictions if entry["pushdown_candidate"]]
    return {
        "logs_scanned": len(log_files),
        "threshold": threshold,
        "total_rework_rounds": total_rework_rounds,
        "rework_tasks": rework_tasks,
        "frictions": frictions,
        "friction_candidates": friction_candidates,
    }


def scan_experience(exp_path: Path, ttl_days: int = 30, today: date | None = None) -> dict[str, object]:
    """Check published/experience.md entries and flag open items older than ttl_days."""
    if not exp_path.is_file():
        raise FileNotFoundError(f"Experience file does not exist: {exp_path}")

    ref_today = today or date.today()
    entries_scanned = 0
    open_count = 0
    pushed_down_count = 0
    stale_entries: list[dict[str, object]] = []

    for line in exp_path.read_text(encoding="utf-8").splitlines():
        e_match = EXP_ENTRY_RE.match(line)
        if not e_match:
            continue
        entries_scanned += 1
        entry_id, rest = e_match.group(1), e_match.group(2)
        s_match = STATUS_RE.search(rest)
        status = s_match.group(1).lower() if s_match else "open"
        if status.startswith("pushed-down"):
            pushed_down_count += 1
            continue
        open_count += 1
        c_match = CHECKED_RE.search(rest)
        if not c_match:
            stale_entries.append({"id": entry_id, "checked": None, "reason": "missing checked date"})
            continue
        raw_date = c_match.group(1)
        try:  # boundary: parse
            checked_date = date.fromisoformat(raw_date)
        except ValueError:
            stale_entries.append({"id": entry_id, "checked": raw_date, "reason": "invalid checked date"})
            continue
        age_days = (ref_today - checked_date).days
        if age_days > ttl_days:
            stale_entries.append({"id": entry_id, "checked": raw_date, "reason": f"older than {ttl_days}d ({age_days}d)"})

    return {
        "file": exp_path.name,
        "ttl_days": ttl_days,
        "entries_scanned": entries_scanned,
        "open_count": open_count,
        "pushed_down_count": pushed_down_count,
        "stale_entries": stale_entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviews_dir", type=Path, help="Path to .agents/reviews directory.")
    parser.add_argument("--threshold", type=int, default=2, help="Occurrences before proposing pushdown.")
    parser.add_argument("--logs", type=Path, default=None, help="Optional .agents/log directory for friction/rework scan.")
    parser.add_argument("--experience", type=Path, default=None, help="Optional published/experience.md file for TTL check.")
    parser.add_argument("--ttl-days", type=int, default=30, help="Staleness threshold in days for open experience entries.")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)

    try:  # boundary: io
        report: dict[str, object] = scan_reviews(args.reviews_dir, threshold=args.threshold)
        if args.logs is not None:
            report["log_friction"] = scan_logs(args.logs, threshold=args.threshold)
        if args.experience is not None:
            report["experience"] = scan_experience(args.experience, ttl_days=args.ttl_days)
    except (OSError, UnicodeError) as exc:
        if args.format == "json":
            print(json.dumps({"error": str(exc)}, ensure_ascii=True, indent=2))
        else:
            print(f"Error scanning reviews: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        print(f"Scanned {report['reviews_scanned']} review file(s) (threshold={args.threshold}):")
        for entry in report["classes"]:  # type: ignore[attr-defined]
            flag = " [PUSHDOWN]" if entry["pushdown_candidate"] else ""
            print(
                f"  - {entry['class']}: count={entry['count']}, "
                f"high={entry['high_severity']}, reviews={','.join(entry['reviews'])}{flag}"
            )
        if "log_friction" in report:
            lf = report["log_friction"]
            print(f"Scanned {lf['logs_scanned']} log file(s) (rework_rounds={lf['total_rework_rounds']}):")  # type: ignore[index]
            for entry in lf["frictions"]:  # type: ignore[index]
                flag = " [PUSHDOWN]" if entry["pushdown_candidate"] else ""
                print(
                    f"  - {entry['friction']}: count={entry['count']}, "
                    f"logs={','.join(entry['logs'])}{flag}"
                )
        if "experience" in report:
            exp = report["experience"]
            print(
                f"Experience {exp['file']}: {exp['entries_scanned']} entries "  # type: ignore[index]
                f"(open={exp['open_count']}, pushed_down={exp['pushed_down_count']}, "  # type: ignore[index]
                f"stale={len(exp['stale_entries'])})"  # type: ignore[index]
            )
            for item in exp["stale_entries"]:  # type: ignore[index]
                print(f"  - {item['id']} ({item['checked']}): {item['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
