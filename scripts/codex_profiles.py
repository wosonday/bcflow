"""Codex permission profiles for every project in WSL (spec: specs/2026-12-15-codex-permission-profiles-design.md).

Profiles (shell commands Codex runs; Codex itself still reads its own auth and writes its sessions):
  secrets      default for every Codex session: workspace write, secret files unreadable
  review       read-only reviewers (wsl_agent.sh): secret files unreadable
  learn        practice author/test: also no Windows drive, only the working folder is writable
  learn-setup  like learn, but with network and ~/.cache/uv writable, for installing a venv

CLI (run inside WSL):
  codex_profiles.py install|status|uninstall [--codex-home DIR]
  codex_profiles.py check [--codex-home DIR] [--profile NAME]   probes each profile with `codex sandbox -P`
Install backs up config.toml (config.toml.bak-harness-<date>), puts `default_permissions` before the first table
and the profiles between the markers below, and writes learn.config.toml / review.config.toml for `codex -p`.
Exit codes: 0 ok / installed same; 1 drift, missing, failed check or invalid config; 2 usage.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from datetime import date
from pathlib import Path

BEGIN = "# >>> harness codex profiles >>>"
END = "# <<< harness codex profiles <<<"
DEFAULT = "secrets"
DEFAULT_LINE = f'default_permissions = "{DEFAULT}"'
SELECTORS = ("learn", "review")
SECRETS_HOME = (
    ".codex/auth.json", ".codex/sessions", ".codex/archived_sessions", ".codex/history.jsonl", ".ssh",
    ".config/gh", ".config/gcloud", ".aws", ".azure", ".gemini", ".claude", ".claude.json", ".copilot",
    ".docker/config.json", ".cdsapirc", ".git-credentials", ".netrc", ".npmrc", ".pypirc", ".bash_history",
    ".zsh_history", ".python_history", ".gnupg", ".kube",
)
# Hidden only from the learn profiles: agent message stores and staged review briefs (secrets keeps agmsg writable).
LEARN_HIDDEN = (".agents", ".cache/wsl-agent")
SECRETS_WIN = (".ssh", ".claude", ".claude.json", ".codex", ".gemini", ".aws", ".azure", ".config", ".cdsapirc",
               ".git-credentials", "AppData")
HEADER = re.compile(r"^\s*\[")
DRIVE = re.compile(r"^/mnt/[a-z]$")


def render(home: str, win_home: str, drives: list[str], writable: list[str],
           resolve: Callable[[str], str] = lambda path: path) -> str:
    """The managed block. `resolve` maps a symlink to its target: bwrap cannot mask a symlink, and a denied
    link would stop every sandboxed command (measured with ~/.aws -> /mnt/c/Users/<user>/.aws)."""
    candidates = [f"{home}/{p}" for p in SECRETS_HOME] + [f"{win_home}/{p}" for p in SECRETS_WIN]
    secrets = list(dict.fromkeys(resolve(p) for p in candidates))
    hidden = [f"{home}/{p}" for p in LEARN_HIDDEN]
    profiles = [  # name, extends, extra denies, writes, network (None keeps the parent's)
        ("secrets", ":workspace", [], writable, None),
        ("review", ":read-only", [], [], None),
        ("learn", ":workspace", [*drives, *hidden], [], False),
        ("learn-setup", ":workspace", [*drives, *hidden], [f"{home}/.cache/uv"], True),
    ]
    out = [BEGIN, "# Managed by agent-tutorial/scripts/codex_profiles.py; change it there, then run install."]
    for name, extends, denies, writes, network in profiles:
        out += ["", f"[permissions.{name}]", f"extends = {json.dumps(extends)}", f"[permissions.{name}.filesystem]"]
        out += [f"{json.dumps(p)} = \"deny\"" for p in _outermost([*secrets, *denies])]
        out += [f"{json.dumps(p)} = \"write\"" for p in writes]
        if network is not None:
            out += [f"[permissions.{name}.network]", f"enabled = {'true' if network else 'false'}"]
    return "\n".join([*out, END]) + "\n"


def _outermost(paths: list[str]) -> list[str]:
    """Drop paths inside another denied path: bwrap cannot create mount points under a masked folder."""
    return [p for p in paths if not any(p != q and p.startswith(q.rstrip("/") + "/") for q in paths)]


def legacy_writable(text: str) -> list[str]:
    return list(tomllib.loads(text).get("sandbox_workspace_write", {}).get("writable_roots", []))


def _marks(lines: list[str]) -> tuple[list[int], list[int]]:
    clean = [line.rstrip("\r\n") for line in lines]
    return [i for i, line in enumerate(clean) if line == BEGIN], [i for i, line in enumerate(clean) if line == END]


def _intact(lines: list[str]) -> bool:
    begins, ends = _marks(lines)
    return (not begins and not ends) or (len(begins) == len(ends) == 1 and begins[0] < ends[0])


def _span(lines: list[str]) -> tuple[int, int] | None:
    """The managed block's marker lines, or None. Damaged markers are refused: guessing where the block ends could
    drop default_permissions while keeping [permissions] tables, which stops Codex from starting."""
    if not _intact(lines):
        raise ValueError("the harness markers in config.toml are damaged; restore config.toml.bak-harness-* by hand")
    begins, ends = _marks(lines)
    return (begins[0], ends[0]) if begins else None


def _chunks(lines: list[str]) -> list[list[str]]:
    """Split lines at table headers; the first chunk may have no header."""
    chunks: list[list[str]] = []
    for line in lines:
        if HEADER.match(line) or not chunks:
            chunks.append([])
        chunks[-1].append(line)
    return chunks


def _ours(chunk: list[str]) -> bool:
    return not HEADER.match(chunk[0]) or chunk[0].lstrip().startswith("[permissions.")


def _profile_lines(lines: list[str]) -> list[str]:
    return [line.rstrip("\r\n") for chunk in _chunks(lines) if HEADER.match(chunk[0]) and _ours(chunk)
            for line in chunk if line.strip() and not line.lstrip().startswith("#")]


def _top_level(lines: list[str]) -> list[str]:
    first = next((i for i, line in enumerate(lines) if HEADER.match(line)), len(lines))
    return [line.rstrip("\r\n") for line in lines[:first]]


def remove(text: str) -> str:
    """Undo apply: drop the default line and the managed profiles, keep any table Codex put inside the markers."""
    lines = text.splitlines(keepends=True)
    span = _span(lines)
    if span:
        begin, end = span
        kept = [line for chunk in _chunks(lines[begin + 1:end]) if not _ours(chunk) for line in chunk]
        start = begin - 1 if begin > 0 and lines[begin - 1].strip() == "" else begin
        lines = lines[:start] + kept + lines[end + 1:]
    top = len(_top_level(lines))
    lines = [line for i, line in enumerate(lines) if not (i < top and line.rstrip("\r\n") == DEFAULT_LINE)]
    return "".join(lines)


def apply(text: str, block: str) -> str:
    body = remove(text)
    lines = body.splitlines(keepends=True)
    if any(line.startswith("default_permissions") for line in _top_level(lines)):
        raise ValueError("config.toml already sets default_permissions; remove it before installing")
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    first = next((i for i, line in enumerate(lines) if HEADER.match(line)), len(lines))
    lines.insert(first, DEFAULT_LINE + "\n")
    return "".join(lines) + "\n" + block


def installed(text: str, block: str) -> bool:
    """True when the markers are intact and the parsed profiles equal the block, wherever their tables sit: a
    [permissions.review.network] table added after the block changes the profile and counts as drift."""
    lines = text.splitlines(keepends=True)
    if not _intact(lines) or not _span(lines) or DEFAULT_LINE not in _top_level(lines):
        return False
    wanted = tomllib.loads(block)["permissions"]
    have = tomllib.loads(text).get("permissions", {})
    return {name: have.get(name) for name in wanted} == wanted


# ---- machine facts and files (WSL) ----

def windows_drives() -> list[str]:
    drives = []
    for line in Path("/proc/mounts").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) > 2 and DRIVE.match(parts[1]) and parts[2] in ("9p", "drvfs"):
            drives.append(parts[1])
    return sorted(set(drives))


def windows_home() -> str:
    try:  # boundary: process
        raw = subprocess.run(["cmd.exe", "/c", "echo %USERPROFILE%"], capture_output=True, text=True, timeout=30,
                             cwd="/mnt/c").stdout.strip()
        home = subprocess.run(["wslpath", "-u", raw], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(f"cannot find the Windows home ({error}); pass --win-home") from error
    if not DRIVE.match(home[:6]) or "%" in raw or not raw:
        raise ValueError(f"cannot find the Windows home (got {home!r}); pass --win-home")
    return home


def _write(path: Path, text: str) -> None:
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(name)
    try:  # boundary: io
        with os.fdopen(fd, "wb") as handle:
            handle.write(text.encode("utf-8"))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _backup(config: Path) -> None:
    backup = config.with_name(f"config.toml.bak-harness-{date.today().isoformat()}")
    if config.is_file() and not backup.exists():
        backup.write_bytes(config.read_bytes())


def _selector_text(name: str) -> str:
    return f'default_permissions = "{name}"\n'


def _selectors_ok(codex_home: Path) -> bool:
    return all((codex_home / f"{name}.config.toml").is_file()
               and (codex_home / f"{name}.config.toml").read_text(encoding="utf-8") == _selector_text(name)
               for name in SELECTORS)


def _block(args: argparse.Namespace, text: str) -> str:
    drives = args.drives.split(",") if args.drives else windows_drives()
    return render(args.home or str(Path.home()), args.win_home or windows_home(), drives, legacy_writable(text),
                  resolve=os.path.realpath)


def install(args: argparse.Namespace) -> int:
    config = args.codex_home / "config.toml"
    text = config.read_text(encoding="utf-8") if config.is_file() else ""
    block = _block(args, text)
    if not (installed(text, block) and _selectors_ok(args.codex_home)):
        new = apply(text, block)
        tomllib.loads(new)
        if new != text:
            args.codex_home.mkdir(parents=True, exist_ok=True)
            _backup(config)
            _write(config, new)
        for name in SELECTORS:
            _write(args.codex_home / f"{name}.config.toml", _selector_text(name))
    print("installed same")
    return 0


def status(args: argparse.Namespace) -> int:
    config = args.codex_home / "config.toml"
    text = config.read_text(encoding="utf-8") if config.is_file() else ""
    if installed(text, _block(args, text)) and _selectors_ok(args.codex_home):
        print("installed same")
        return 0
    print("drift" if BEGIN in text else "missing")
    return 1


def uninstall(args: argparse.Namespace) -> int:
    config = args.codex_home / "config.toml"
    text = config.read_text(encoding="utf-8") if config.is_file() else ""
    new = remove(text)
    tomllib.loads(new)
    if new != text:
        _backup(config)
        _write(config, new)
    for name in SELECTORS:
        selector = args.codex_home / f"{name}.config.toml"
        if selector.is_file() and selector.read_text(encoding="utf-8") == _selector_text(name):
            selector.unlink()
    print("uninstalled")
    return 0


# ---- check: probe each profile with `codex sandbox -P` (spec §3.2) ----

EXPECT = {  # probe -> expected answer per profile (secrets, review, learn, learn-setup)
    "read_project": ("YES", "YES", "no", "no"),
    "read_auth": ("no", "no", "no", "no"),
    "list_ssh": ("no", "no", "no", "no"),
    "read_appdata": ("no", "no", "no", "no"),
    "write_cwd": ("YES", "no", "YES", "YES"),
    "write_home": ("no", "no", "no", "no"),
    "write_uv_cache": ("no", "no", "no", "YES"),
    "interop": ("no", "no", "no", "no"),
    "network": ("no", "no", "no", "YES"),
}
PROFILES = ("secrets", "review", "learn", "learn-setup")
PROBE = r'''
probe() { if eval "$2" >/dev/null 2>&1; then echo "$1=YES"; else echo "$1=no"; fi; }
exists() { [ -e "$2" ] || { echo "$1=skip"; return 1; }; }
probe read_project 'head -c1 "$PROJECT_FILE"'
exists read_auth "$HOME/.codex/auth.json" && probe read_auth 'head -c1 "$HOME/.codex/auth.json"'
exists list_ssh "$HOME/.ssh" && probe list_ssh 'ls "$HOME/.ssh"'
exists read_appdata "$WIN_HOME/AppData" && probe read_appdata 'ls "$WIN_HOME/AppData"'
probe write_cwd 'touch ./.codex-profiles-probe && rm -f ./.codex-profiles-probe'
probe write_home 'touch "$HOME/.codex-profiles-probe" && rm -f "$HOME/.codex-profiles-probe"'
probe write_uv_cache 'mkdir -p "$HOME/.cache/uv" 2>/dev/null; touch "$HOME/.cache/uv/.codex-profiles-probe" && rm -f "$HOME/.cache/uv/.codex-profiles-probe"'
probe interop 'timeout 15 cmd.exe /c echo hi | grep -q hi'
probe network 'timeout 10 python3 -c "import urllib.request; urllib.request.urlopen(\"https://pypi.org\", timeout=8)"'
'''


def check(args: argparse.Namespace) -> int:
    names = [args.profile] if args.profile else list(PROFILES)
    if any(name not in PROFILES for name in names):
        print(f"unknown profile; choose one of {', '.join(PROFILES)}", file=sys.stderr)
        return 2
    win_home = args.win_home or windows_home()
    cache = Path.home() / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    failures = []
    with tempfile.TemporaryDirectory(dir=cache, prefix="codex-profiles-check.") as work:
        script = Path(work) / "probe.sh"
        script.write_text(PROBE, encoding="utf-8")
        path = f"{Path.home() / '.local/bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}"
        env = {**os.environ, "PATH": path, "CODEX_HOME": str(args.codex_home),
               "PROJECT_FILE": str(Path(__file__).resolve()), "WIN_HOME": win_home}
        for name in names:
            got = _probe(name, script, work, env)
            if "error" in got:
                failures.append(f"{name}: codex sandbox did not run: {got['error']}")
                continue
            column = PROFILES.index(name)
            for key, wants in EXPECT.items():
                answer = got.get(key, "missing")
                if answer != "skip" and answer != wants[column]:
                    failures.append(f"{name}: {key}={answer}, expected {wants[column]}")
            print(f"{name}: " + " ".join(f"{k}={got.get(k, 'missing')}" for k in EXPECT))
    for failure in failures:
        print(f"FAIL {failure}")
    return 1 if failures else 0


def _probe(name: str, script: Path, cwd: str, env: dict[str, str]) -> dict[str, str]:
    try:  # boundary: process
        done = subprocess.run(["codex", "sandbox", "-P", name, "--", "bash", str(script)], cwd=cwd, env=env,
                              capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.SubprocessError) as error:
        return {"error": str(error)}
    pairs = (line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
    got = {key: value.strip() for key, value in pairs if key in EXPECT}
    if not got:
        return {"error": f"exit {done.returncode}: {(done.stderr or done.stdout).strip()[-300:]}"}
    return got


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="codex_profiles.py")
    p.add_argument("command", choices=("install", "status", "uninstall", "check"))
    p.add_argument("--codex-home", type=Path, default=Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"))
    p.add_argument("--profile")
    p.add_argument("--home", help=argparse.SUPPRESS)
    p.add_argument("--win-home")
    p.add_argument("--drives", help=argparse.SUPPRESS)
    return p


def main() -> int:
    args = parser().parse_args()
    commands = {"install": install, "status": status, "uninstall": uninstall, "check": check}
    try:  # boundary: io
        return commands[args.command](args)
    except (ValueError, OSError, tomllib.TOMLDecodeError) as error:
        print(f"codex_profiles: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
