"""Deterministic multi-language diff, config, scope, and test-AST guardrail checker."""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

TS_JS_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"}
PY_EXTS = {".py", ".pyi"}
RS_EXTS = {".rs"}

TS_JS_BYPASS = re.compile(r"(?:eslint-disable|@ts-ignore|@ts-nocheck)")
PY_BYPASS = re.compile(r"#\s*(?:noqa|ruff:\s*noqa|type:\s*ignore|pyright:\s*ignore)\b")
RUST_BYPASS = re.compile(
    r"#!?\[\s*(?:(?:allow|expect)\s*\(|cfg_attr\s*\([^]]*\ballow\s*\()",
    re.DOTALL,
)
# `let _ = name;` (also `&name`, `&mut name`, `r#name`) exists only to silence an unused-binding warning; discarding a call's result is fine.
RUST_UNDERSCORE_BINDING = re.compile(r"^\s*let\s+_\s*=\s*(?:&\s*(?:mut\s+)?)?(?:r#)?[A-Za-z_][A-Za-z0-9_]*\s*;")

STATIC_CONFIG_PATTERNS = (
    re.compile(r"(^|/)(?:eslint\.config\.[^/]+|\.eslintrc[^/]*|\.eslintignore)$"),
    re.compile(
        r"(^|/)(?:tsconfig(?:\.[^/]+)?\.json|ruff\.toml|\.ruff\.toml|"
        r"clippy\.toml|\.clippy\.toml|rustfmt\.toml|\.rustfmt\.toml|"
        r"pyrightconfig\.json|mypy\.ini|\.mypy\.ini)$"
    ),
    re.compile(r"(^|/)\.github/workflows/[^/]+\.ya?ml$"),
    re.compile(r"(^|/)scripts/check_guardrails\.py$"),
)

PROTECTED_PREFIXES = (".agents/memory/published/", ".ua/")
TEST_FILE_RE = re.compile(r"(?:^|/)tests?/.*\.py$|(?:^|/)(?:test_.*|.*_test)\.py$")
DOMAIN_FILE_RE = re.compile(r"(?:^|/)domain/.*\.py$")
TRY_BOUNDARY_RE = re.compile(r"#\s*boundary:\s*(io|parse|orchestration|process|ui)\b")
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

VERIFY_SCRIPT_EXACT = {"lint", "typecheck", "check", "test", "verify", "ci"}
VERIFY_SCRIPT_PREFIXES = ("lint:", "test:", "check:", "verify:", "typecheck:")


@dataclass(frozen=True, order=True)
class Finding:
    path: str
    line: int
    code: str
    message: str


class GitError(RuntimeError):
    """Raised when git invocation or revision resolution fails."""


def run_git(repo: Path, *args: str) -> bytes:
    """Execute git safely with raw path output and fail-closed error handling."""
    result = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=repo,
        capture_output=True,
        check=False,
        timeout=30,
    )
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(stderr or f"git {' '.join(args)} exited with {result.returncode}")
    return result.stdout


def resolve_commit(repo: Path, rev: str) -> str:
    """Resolve a revision to a commit SHA, raising GitError if invalid."""
    out = run_git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}")
    return out.decode("utf-8", errors="strict").strip()


def diff_range(base: str, head: str, range_mode: str) -> str:
    sep = "..." if range_mode == "three-dot" else ".."
    return f"{base}{sep}{head}"


def parse_name_status(repo: Path, rev_range: str) -> list[tuple[str, str, str | None]]:
    """Return list of (status, new_or_path, old_path_if_rename_or_copy)."""
    raw = run_git(repo, "diff", "--no-ext-diff", "--name-status", "-z", rev_range)
    tokens = [tok.decode("utf-8", errors="surrogateescape") for tok in raw.split(b"\x00") if tok]
    entries: list[tuple[str, str, str | None]] = []
    idx = 0
    while idx < len(tokens):
        status = tokens[idx]
        idx += 1
        code = status[0]
        if code in {"R", "C"}:
            if idx + 1 >= len(tokens):
                raise GitError("Malformed git diff --name-status -z output.")
            old_path = tokens[idx]
            new_path = tokens[idx + 1]
            idx += 2
            entries.append((status, new_path, old_path))
        else:
            if idx >= len(tokens):
                raise GitError("Malformed git diff --name-status -z output.")
            path = tokens[idx]
            idx += 1
            entries.append((status, path, None))
    return entries


def git_show_text(repo: Path, rev: str, path: str) -> str | None:
    """Return file UTF-8 text at revision, or None if missing at that revision."""
    result = subprocess.run(
        ["git", "-c", "core.quotepath=false", "show", f"{rev}:{path}"],
        cwd=repo,
        capture_output=True,
        check=False,
        timeout=30,
    )
    if result.returncode != 0:
        return None
    return result.stdout.decode("utf-8", errors="replace")


def check_bypasses(repo: Path, rev_range: str) -> list[Finding]:
    """Scan added lines in unified=0 diff for language-specific suppressions."""
    raw = run_git(repo, "diff", "--no-ext-diff", "--no-color", "-U0", rev_range)
    text = raw.decode("utf-8", errors="replace")
    findings: list[Finding] = []
    current_path: str | None = None
    next_line = 0
    rust_block: list[tuple[int, str]] = []

    def flush_rust_block() -> None:
        if not rust_block or current_path is None:
            return
        joined = "\n".join(line for _, line in rust_block)
        start_line = rust_block[0][0]
        for match in RUST_BYPASS.finditer(joined):
            offset = joined[: match.start()].count("\n")
            findings.append(
                Finding(
                    current_path,
                    start_line + offset,
                    "GUARD001",
                    "Added Rust lint suppression attribute (#[allow]/#[expect]/cfg_attr allow).",
                )
            )
        rust_block.clear()

    for line in text.splitlines():
        if line.startswith("diff --git "):
            flush_rust_block()
            current_path = None
            next_line = 0
            continue
        if line.startswith("+++ "):
            flush_rust_block()
            target = line[4:]
            current_path = target[2:] if target.startswith("b/") else None
            continue
        if line.startswith(("--- ", "index ")) or current_path is None:
            continue
        hunk = HUNK_RE.match(line)
        if hunk:
            flush_rust_block()
            next_line = int(hunk.group(1))
            continue
        if line.startswith("+"):
            content = line[1:]
            ext = Path(current_path).suffix.lower()
            if ext in TS_JS_EXTS:
                if TS_JS_BYPASS.search(content):
                    findings.append(
                        Finding(
                            current_path,
                            next_line,
                            "GUARD001",
                            "Added TS/JS lint or type suppression directive.",
                        )
                    )
            elif ext in PY_EXTS:
                if PY_BYPASS.search(content):
                    findings.append(
                        Finding(
                            current_path,
                            next_line,
                            "GUARD001",
                            "Added Python lint or type suppression comment.",
                        )
                    )
            elif ext in RS_EXTS:
                rust_block.append((next_line, content))
                if RUST_UNDERSCORE_BINDING.match(content):
                    findings.append(
                        Finding(
                            current_path,
                            next_line,
                            "GUARD001",
                            "Added `let _ = <name>;` that only silences an unused binding: delete the unused "
                            "variable, or rename it `_name` where it must exist (e.g. a trait parameter).",
                        )
                    )
            next_line += 1
        elif line.startswith("\\"):
            continue
        else:
            flush_rust_block()
            if line.startswith(" "):
                next_line += 1

    flush_rust_block()
    return findings


def is_verify_script_key(name: str) -> bool:
    return name in VERIFY_SCRIPT_EXACT or name.startswith(VERIFY_SCRIPT_PREFIXES)


def check_package_json(repo: Path, base: str, head: str, status: str, path: str, old_path: str | None) -> list[Finding]:
    if status.startswith("D"):
        return [Finding(path, 1, "GUARD002", "Deleting package.json is blocked without config approval.")]
    head_text = git_show_text(repo, head, path)
    if head_text is None:
        return [Finding(path, 1, "GUARD002", "Cannot read package.json at head revision.")]
    try:
        head_data = json.loads(head_text)
    except json.JSONDecodeError:
        return [Finding(path, 1, "GUARD002", "Invalid JSON in package.json.")]
    if not isinstance(head_data, dict):
        return [Finding(path, 1, "GUARD002", "package.json root must be a JSON object.")]
    if status.startswith("A"):
        return []
    base_text = git_show_text(repo, base, old_path or path)
    if base_text is None:
        return []
    try:
        base_data = json.loads(base_text)
    except json.JSONDecodeError:
        return [Finding(path, 1, "GUARD002", "Invalid JSON in base package.json.")]
    base_scripts = base_data.get("scripts") if isinstance(base_data.get("scripts"), dict) else {}
    head_scripts = head_data.get("scripts") if isinstance(head_data.get("scripts"), dict) else {}
    keys = {k for k in (*base_scripts.keys(), *head_scripts.keys()) if is_verify_script_key(str(k))}
    for key in sorted(keys):
        if base_scripts.get(key) != head_scripts.get(key):
            return [
                Finding(
                    path,
                    1,
                    "GUARD002",
                    f"Modified or removed verification script '{key}' in package.json.",
                )
            ]
    return []


def check_pyproject_toml(repo: Path, base: str, head: str, status: str, path: str, old_path: str | None) -> list[Finding]:
    if status.startswith("D"):
        return [Finding(path, 1, "GUARD002", "Deleting pyproject.toml is blocked without config approval.")]
    head_text = git_show_text(repo, head, path)
    if head_text is None:
        return [Finding(path, 1, "GUARD002", "Cannot read pyproject.toml at head revision.")]
    try:
        head_data = tomllib.loads(head_text)
    except tomllib.TOMLDecodeError:
        return [Finding(path, 1, "GUARD002", "Invalid TOML in pyproject.toml.")]
    if status.startswith("A"):
        return []
    base_text = git_show_text(repo, base, old_path or path)
    if base_text is None:
        return []
    try:
        base_data = tomllib.loads(base_text)
    except tomllib.TOMLDecodeError:
        return [Finding(path, 1, "GUARD002", "Invalid TOML in base pyproject.toml.")]
    base_tool = base_data.get("tool") if isinstance(base_data.get("tool"), dict) else {}
    head_tool = head_data.get("tool") if isinstance(head_data.get("tool"), dict) else {}
    for section in ("ruff", "mypy", "pyright", "pytest"):
        if base_tool.get(section) != head_tool.get(section):
            return [
                Finding(
                    path,
                    1,
                    "GUARD002",
                    f"Modified [tool.{section}] in pyproject.toml without config approval.",
                )
            ]
    return []


def check_cargo_toml(repo: Path, base: str, head: str, status: str, path: str, old_path: str | None) -> list[Finding]:
    if status.startswith("D"):
        return [Finding(path, 1, "GUARD002", "Deleting Cargo.toml is blocked without config approval.")]
    head_text = git_show_text(repo, head, path)
    if head_text is None:
        return [Finding(path, 1, "GUARD002", "Cannot read Cargo.toml at head revision.")]
    try:
        head_data = tomllib.loads(head_text)
    except tomllib.TOMLDecodeError:
        return [Finding(path, 1, "GUARD002", "Invalid TOML in Cargo.toml.")]
    if status.startswith("A"):
        return []
    base_text = git_show_text(repo, base, old_path or path)
    if base_text is None:
        return []
    try:
        base_data = tomllib.loads(base_text)
    except tomllib.TOMLDecodeError:
        return [Finding(path, 1, "GUARD002", "Invalid TOML in base Cargo.toml.")]
    if base_data.get("lints") != head_data.get("lints"):
        return [Finding(path, 1, "GUARD002", "Modified [lints] in Cargo.toml without config approval.")]
    base_ws = base_data.get("workspace") if isinstance(base_data.get("workspace"), dict) else {}
    head_ws = head_data.get("workspace") if isinstance(head_data.get("workspace"), dict) else {}
    if base_ws.get("lints") != head_ws.get("lints"):
        return [Finding(path, 1, "GUARD002", "Modified [workspace.lints] in Cargo.toml without config approval.")]
    return []


def check_configs(
    repo: Path,
    base: str,
    head: str,
    entries: list[tuple[str, str, str | None]],
) -> list[Finding]:
    findings: list[Finding] = []
    for status, path, old_path in entries:
        candidates = [path] + ([old_path] if old_path else [])
        matched_static = False
        for candidate in candidates:
            if any(pattern.search(candidate) for pattern in STATIC_CONFIG_PATTERNS):
                findings.append(
                    Finding(
                        candidate,
                        1,
                        "GUARD002",
                        "Unauthorized modification, deletion, or rename of lint/type/CI configuration.",
                    )
                )
                matched_static = True
                break
        if matched_static:
            continue
        name = Path(path).name
        if name == "package.json":
            findings.extend(check_package_json(repo, base, head, status, path, old_path))
        elif name == "pyproject.toml":
            findings.extend(check_pyproject_toml(repo, base, head, status, path, old_path))
        elif name == "Cargo.toml":
            findings.extend(check_cargo_toml(repo, base, head, status, path, old_path))
    return findings


def check_protected_paths(entries: list[tuple[str, str, str | None]]) -> list[Finding]:
    findings: list[Finding] = []
    for _, path, old_path in entries:
        for candidate in [path] + ([old_path] if old_path else []):
            if candidate.startswith(PROTECTED_PREFIXES):
                findings.append(
                    Finding(
                        candidate,
                        1,
                        "GUARD003",
                        "Non-CEO branch cannot modify .agents/memory/published/ or .ua/.",
                    )
                )
                break
    return findings


def normalize_rel(raw: str) -> str:
    value = raw.strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    return value


def load_allowed_files(repo: Path, spec: str) -> set[str]:
    """Parse either a Task Brief markdown file or a comma-separated path list."""
    candidate = Path(spec)
    if not candidate.is_absolute():
        candidate = repo / candidate
    if candidate.is_file() and candidate.suffix.lower() == ".md":
        text = candidate.read_text(encoding="utf-8")
        allowed: set[str] = set()
        task_id: str | None = None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("files_allowed:"):
                raw_csv = stripped.split(":", 1)[1]
                for item in raw_csv.split(","):
                    norm = normalize_rel(item)
                    if norm:
                        allowed.add(norm)
            elif stripped.startswith("task_id:"):
                val = stripped.split(":", 1)[1].strip()
                if val:
                    task_id = val
        if task_id:
            allowed.add(f".agents/log/{task_id}.md")
        return allowed
    return {normalize_rel(item) for item in spec.split(",") if normalize_rel(item)}


def check_scope(entries: list[tuple[str, str, str | None]], allowed: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    for _, path, old_path in entries:
        for candidate in [path] + ([old_path] if old_path else []):
            norm = normalize_rel(candidate)
            if norm not in allowed:
                findings.append(
                    Finding(
                        norm,
                        1,
                        "GUARD004",
                        "Changed path is outside approved files_allowed scope.",
                    )
                )
                break
    return findings


def check_commit_prefix(repo: Path, base: str, head: str, prefix: str) -> list[Finding]:
    raw = run_git(repo, "log", "--format=%H%x00%s", "-z", f"{base}..{head}")
    tokens = [tok.decode("utf-8", errors="replace") for tok in raw.split(b"\x00") if tok]
    findings: list[Finding] = []
    idx = 0
    while idx + 1 < len(tokens):
        sha = tokens[idx]
        subject = tokens[idx + 1]
        idx += 2
        if not subject.startswith(prefix):
            findings.append(
                Finding(
                    ".git",
                    1,
                    "GUARD005",
                    f"Commit {sha[:12]} subject does not start with required prefix '{prefix}'.",
                )
            )
    return findings


def check_python_test_try(
    repo: Path,
    head: str,
    entries: list[tuple[str, str, str | None]],
) -> list[Finding]:
    findings: list[Finding] = []
    try_nodes = (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
    for status, path, _ in entries:
        if status.startswith("D") or not TEST_FILE_RE.search(path):
            continue
        text = git_show_text(repo, head, path)
        if text is None:
            continue
        lines = text.splitlines()
        try:
            tree = ast.parse(text, filename=path)
        except SyntaxError as exc:
            findings.append(
                Finding(path, exc.lineno or 1, "GUARD006", "SyntaxError while inspecting Python test file.")
            )
            continue
        for node in ast.walk(tree):
            if isinstance(node, try_nodes):
                line_no = getattr(node, "lineno", 1)
                source_line = lines[line_no - 1] if 0 < line_no <= len(lines) else ""
                if "# allow-test-try:" in source_line:
                    continue
                findings.append(
                    Finding(
                        path,
                        line_no,
                        "GUARD006",
                        "try/except is forbidden in Python tests; use pytest.raises/assertRaises or '# allow-test-try:'.",
                    )
                )
    return findings


def check_python_try_boundary(
    repo: Path,
    head: str,
    entries: list[tuple[str, str, str | None]],
) -> list[Finding]:
    """Enforce marked try/except boundaries and ban try/except in domain/** modules."""
    findings: list[Finding] = []
    try_nodes = (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
    for status, path, _ in entries:
        if status.startswith("D") or Path(path).suffix.lower() not in PY_EXTS or TEST_FILE_RE.search(path):
            continue
        text = git_show_text(repo, head, path)
        if text is None:
            continue
        lines = text.splitlines()
        try:
            tree = ast.parse(text, filename=path)
        except SyntaxError as exc:
            findings.append(
                Finding(
                    path,
                    exc.lineno or 1,
                    "GUARD007",
                    "SyntaxError while inspecting Python file for try/except boundaries.",
                )
            )
            continue
        in_domain = bool(DOMAIN_FILE_RE.search(path))
        for node in ast.walk(tree):
            if not isinstance(node, try_nodes) or not node.handlers:
                continue
            line_no = getattr(node, "lineno", 1)
            source_line = lines[line_no - 1] if 0 < line_no <= len(lines) else ""
            if in_domain:
                findings.append(
                    Finding(
                        path,
                        line_no,
                        "GUARD007",
                        "try/except is forbidden in pure domain/** modules; handle errors at an io/parse/orchestration/process/ui boundary.",
                    )
                )
            elif not TRY_BOUNDARY_RE.search(source_line):
                findings.append(
                    Finding(
                        path,
                        line_no,
                        "GUARD007",
                        "try/except requires '# boundary: io|parse|orchestration|process|ui' on the try line.",
                    )
                )
    return findings


def run_checks(args: argparse.Namespace) -> list[Finding]:
    repo = args.repo.resolve()
    base = resolve_commit(repo, args.base)
    head = resolve_commit(repo, args.head)
    rev_range = diff_range(base, head, args.range_mode)
    entries = parse_name_status(repo, rev_range)

    findings = check_bypasses(repo, rev_range)
    if not args.allow_config_change:
        findings.extend(check_configs(repo, base, head, entries))
    if not args.allow_protected_paths:
        findings.extend(check_protected_paths(entries))
    if args.files_allowed is not None:
        allowed = load_allowed_files(repo, args.files_allowed)
        findings.extend(check_scope(entries, allowed))
    if args.commit_prefix is not None:
        findings.extend(check_commit_prefix(repo, base, head, args.commit_prefix))
    if args.check_test_try:
        findings.extend(check_python_test_try(repo, head, entries))
    if args.check_try_boundary:
        findings.extend(check_python_try_boundary(repo, head, entries))
    return sorted(set(findings))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Explicit base commit/ref.")
    parser.add_argument("--head", default="HEAD", help="Target head commit/ref (default: HEAD).")
    parser.add_argument(
        "--range-mode",
        choices=("three-dot", "two-dot"),
        default="three-dot",
        help="Use base...head (PR merge-base) or base..head (push range).",
    )
    parser.add_argument("--repo", type=Path, default=Path("."), help="Repository path.")
    parser.add_argument(
        "--files-allowed",
        default=None,
        help="Comma-separated allowed paths or Task Brief .md file.",
    )
    parser.add_argument("--commit-prefix", default=None, help="Required commit subject prefix.")
    parser.add_argument("--allow-config-change", action="store_true")
    parser.add_argument("--allow-protected-paths", action="store_true")
    parser.add_argument("--check-test-try", action="store_true")
    parser.add_argument("--check-try-boundary", action="store_true")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        findings = run_checks(args)
    except (GitError, OSError, ValueError) as exc:
        if args.format == "json":
            print(json.dumps({"error": str(exc), "findings": []}, ensure_ascii=True, indent=2))
        else:
            print(f"CI GATE ERROR: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps({"findings": [asdict(item) for item in findings]}, ensure_ascii=True, indent=2))
    else:
        for item in findings:
            print(f"CI GATE ERROR: {item.path}:{item.line}: {item.code} {item.message}", file=sys.stderr)
        if not findings:
            print("Guardrail check: 0 violations.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
