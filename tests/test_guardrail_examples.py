"""Execute the documented Bash/CI guards and check_guardrails.py in isolated Git fixtures."""

import os
import re
import shutil
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CHECK_GUARDRAILS = ROOT / "scripts" / "check_guardrails.py"
GIT_BASH = Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Git/bin/bash.exe"
BASH = str(GIT_BASH) if os.name == "nt" and GIT_BASH.is_file() else shutil.which("bash")
GIT = shutil.which("git")
REQUIRE_TOOLS = os.environ.get("HARNESS_REQUIRE_TOOLS") == "1"


def examples() -> list[tuple[str, str]]:
    scripts = []
    for relative in ("docs/ESLINT-CI-GUARDRAILS.md",):
        text = (ROOT / relative).read_text(encoding="utf-8")
        bash = re.findall(r"```bash\n(.*?)\n```", text, re.S)
        if len(bash) != 1:
            raise AssertionError(f"{relative}: expected one Bash bypass guard")
        scripts.append((relative + ":bash", bash[0]))
        after_run = text.split("        run: |\n", 1)[1]
        ci = re.split(r"\n      - (?:name|uses):", after_run, maxsplit=1)[0]
        lines = textwrap.dedent(ci).splitlines()
        if not lines[0].startswith("BASE_REF="):
            raise AssertionError(f"{relative}: expected CI base assignment")
        scripts.append((relative + ":ci", "\n".join(['BASE_REF="$1"', *lines[1:]])))
    return scripts


class GitFixtureMixin:
    def init_git_fixture(self) -> None:
        if not GIT:
            if REQUIRE_TOOLS:
                self.fail("HARNESS_REQUIRE_TOOLS=1 requires Git on PATH")
            self.skipTest("Git is needed to run guardrail fixtures")
        self.temp = TemporaryDirectory(prefix="harness-guard-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Harness Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Harness Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CONFIG", "GIT_CONFIG_COUNT"):
            self.env.pop(name, None)
        self.git("init", "--quiet", "--initial-branch=main")
        self.write("README.txt", "fixture\n")
        self.write("scripts/check_guardrails.py", CHECK_GUARDRAILS.read_text(encoding="utf-8"))
        self.commit()
        self.base = self.git("rev-parse", "HEAD").stdout.strip()

    def git(self, *args: str) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [
                GIT,
                "-c",
                "core.hooksPath=" + str(self.root / "no-hooks"),
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.autocrlf=false",
                *args,
            ],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message: str = "feat-1: fixture") -> str:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", message)
        return self.git("rev-parse", "HEAD").stdout.strip()


class GuardrailExampleTests(GitFixtureMixin, unittest.TestCase):
    def setUp(self) -> None:
        if not (BASH and GIT):
            if REQUIRE_TOOLS:
                self.fail("HARNESS_REQUIRE_TOOLS=1 requires both Git and Bash")
            self.skipTest("Git and Bash are needed to run the documented shell examples")
        self.init_git_fixture()

    def check(self, expected: int, *, base: str | None = None, ci_only: bool = False) -> None:
        for name, script in examples():
            if ci_only and not name.endswith(":ci"):
                continue
            with self.subTest(example=name):
                result = subprocess.run(
                    [BASH, "-c", script, "guard-fixture", base or self.base],
                    cwd=self.root,
                    env=self.env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                    timeout=20,
                )
                if expected == 0:
                    self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                elif base is not None:
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertIn("fatal:", result.stderr)
                else:
                    self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
                    self.assertRegex(
                        result.stdout + result.stderr,
                        r"CI GATE ERROR|LỖI CỔNG CI|::error::",
                    )

    def test_clean_diff_passes(self):
        self.check(0)

    def test_normal_code_change_passes(self):
        self.write("src/normal.ts", "export const count = 1;\n")
        self.commit()
        self.check(0)

    def test_invalid_base_fails_closed(self):
        self.check(1, base="nonexistent-base")

    def test_typescript_bypass_rejected(self):
        self.write("src/bad.ts", "// @ts-ignore\nexport const n = 1;\n")
        self.commit()
        self.check(1)

    def test_mjs_bypass_rejected(self):
        self.write("src/bad.mjs", "/* eslint-disable */\nexport const n = 1;\n")
        self.commit()
        self.check(1)

    def test_mts_bypass_rejected(self):
        self.write("src/bad.mts", "// @ts-nocheck\nexport const n = 1;\n")
        self.commit()
        self.check(1)

    def test_cts_bypass_rejected(self):
        self.write("src/bad.cts", "// @ts-ignore\nexport const n = 1;\n")
        self.commit()
        self.check(1)

    def test_python_and_rust_bypasses_rejected(self):
        for rel, content in (
            ("src/bad.py", "x = 1  # noqa: F401\n"),
            ("src/bad_type.py", "x = 1  # type: ignore\n"),
            ("src/bad.rs", "#[allow(dead_code)]\nfn f() {}\n"),
        ):
            with self.subTest(rel=rel):
                self.setUp()
                self.write(rel, content)
                self.commit()
                self.check(1)

    def test_nested_eslint_config_change_rejected_by_ci(self):
        self.write("packages/web/eslint.config.mjs", "export default [];\n")
        self.commit()
        self.check(1, ci_only=True)

    def test_nested_legacy_eslint_config_rejected_by_ci(self):
        self.write("packages/web/.eslintrc.json", "{}\n")
        self.commit()
        self.check(1, ci_only=True)

    def test_bypass_keyword_in_filename_not_false_positive(self):
        self.write("src/eslint-disable.ts", "export const n = 1;\n")
        self.commit()
        self.check(0)

    def run_skill_dispatch(self, selected_skills: str) -> subprocess.CompletedProcess[str]:
        text = (ROOT / "HERDR-CORE-BOT.md").read_text(encoding="utf-8")
        section = text.split("### 1.5.", 1)[1]
        script = re.search(r"```bash\n(.*?)\n```", section, re.S)[1]
        self.write(".agents/bot/dispatch.sh", script)
        self.write(
            ".agents/bot.env",
            f'PROJECT_DIR="{self.root.as_posix()}"\nWT_DIR=.wt\nBASE_BRANCH=main\nMANAGER=fixture\n',
        )
        self.write(".agents/tasks/skill-test.md", f"tier: nhanh\nskills: {selected_skills}\n")
        (self.root / ".wt/skill-test").mkdir(parents=True)
        # Intercept only the external agent launcher; execute the documented script.
        invocation = 'agm() { printf "%s\\n" "$@"; }; export -f agm; bash .agents/bot/dispatch.sh skill-test'
        return subprocess.run(
            [BASH, "-c", invocation],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
        )

    def test_dispatch_accepts_explicit_third_required_skill(self):
        selected = "systematic-debugging, rust-best-practices, verification-before-completion"
        result = self.run_skill_dispatch(selected)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for skill in selected.split(", "):
            self.assertIn(skill, result.stdout)

    def test_dispatch_allows_mechanical_task_without_workflow_skills(self):
        result = self.run_skill_dispatch("")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("--task", result.stdout)

    def test_dispatch_accepts_explicit_four_skill_phase_exception(self):
        selected = "receiving-code-review, systematic-debugging, rust-best-practices, verification-before-completion"
        result = self.run_skill_dispatch(selected)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for skill in selected.split(", "):
            self.assertIn(skill, result.stdout)


class CheckGuardrailsScriptTests(GitFixtureMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.init_git_fixture()

    def run_guard(self, *extra_args: str, base: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                "-B",
                str(CHECK_GUARDRAILS),
                "--repo",
                str(self.root),
                "--base",
                base or self.base,
                "--head",
                "HEAD",
                *extra_args,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=20,
        )

    def test_clean_change_passes_and_invalid_base_fails_closed(self):
        self.write("src/app.py", "def add(a: int, b: int) -> int:\n    return a + b\n")
        self.commit()
        self.assertEqual(self.run_guard().returncode, 0)
        bad = self.run_guard(base="nonexistent-ref")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("fatal:", bad.stderr)

    def test_multiline_rust_suppressions_rejected(self):
        for body in (
            "#[allow(\n  clippy::all\n)]\nfn f() {}\n",
            "#![allow(\n  dead_code\n)]\n",
            "#[cfg_attr(\n  test,\n  allow(dead_code)\n)]\nfn g() {}\n",
            "#[expect(unused_variables)]\nfn h() {}\n",
        ):
            with self.subTest(body=body):
                self.setUp()
                self.write("src/lib.rs", body)
                self.commit()
                res = self.run_guard()
                self.assertEqual(res.returncode, 1, res.stderr)
                self.assertIn("GUARD001", res.stderr)

    def test_rust_underscore_binding_of_a_name_rejected(self):
        # `let _ = name;` only silences an unused-binding warning (seen in codex-quota-stale review).
        for body in ("fn f() {\n    let snap_val = 1;\n    let _ = snap_val;\n}\n",
                     "fn g(guard: u8) {\n    let _ = &guard;\n}\n",
                     "fn g(guard: u8) {\n    let _ = &mut guard ; // keep\n}\n",
                     "fn g(r#type: u8) {\n    let _ = r#type;\n}\n"):
            with self.subTest(body=body):
                self.setUp()
                self.write("src/lib.rs", body)
                self.commit()
                res = self.run_guard()
                self.assertEqual(res.returncode, 1, res.stderr)
                self.assertIn("GUARD001", res.stderr)
                self.assertIn("src/lib.rs:3" if "snap_val" in body else "src/lib.rs:2", res.stderr)

    def test_rust_discarded_results_and_named_underscores_allowed(self):
        self.write("src/lib.rs", "fn f() {\n    let _ = tx.send(1);\n    let _ = run()?;\n"
                                 "    let _guard = lock();\n    let _ = Foo { a: 1 };\n}\n")
        self.commit()
        res = self.run_guard()
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_python_suppressions_rejected(self):
        for line in (
            "x = 1  # ruff: noqa: F401\n",
            "x = 1  # pyright: ignore[reportGeneralTypeIssues]\n",
        ):
            with self.subTest(line=line):
                self.setUp()
                self.write("src/mod.py", line)
                self.commit()
                res = self.run_guard()
                self.assertEqual(res.returncode, 1)
                self.assertIn("GUARD001", res.stderr)

    def test_config_file_modifications_deletions_and_renames_rejected(self):
        for rel in (
            "ruff.toml",
            "clippy.toml",
            "tsconfig.json",
            ".github/workflows/ci.yml",
            "scripts/check_guardrails.py",
        ):
            with self.subTest(rel=rel):
                self.setUp()
                self.write(rel, "# modified\n")
                self.commit()
                res = self.run_guard()
                self.assertEqual(res.returncode, 1)
                self.assertIn("GUARD002", res.stderr)

    def test_package_json_verify_scripts_protected_but_dependencies_allowed(self):
        self.write(
            "package.json",
            '{"name":"demo","version":"1.0.0","scripts":{"lint":"eslint .","test":"vitest","build":"tsc"}}\n',
        )
        base = self.commit()
        self.write(
            "package.json",
            '{"name":"demo","version":"1.0.1","scripts":{"lint":"eslint .","test":"vitest","build":"vite build"}}\n',
        )
        self.commit()
        self.assertEqual(self.run_guard(base=base).returncode, 0)

        self.write(
            "package.json",
            '{"name":"demo","version":"1.0.1","scripts":{"lint":"true","test":"vitest","build":"vite build"}}\n',
        )
        self.commit()
        res = self.run_guard(base=base)
        self.assertEqual(res.returncode, 1)
        self.assertIn("GUARD002", res.stderr)

    def test_pyproject_and_cargo_lint_sections_protected_but_unrelated_allowed(self):
        self.write("pyproject.toml", '[project]\nname="x"\nversion="0.1.0"\n[tool.ruff.lint]\nselect=["F"]\n')
        self.write("Cargo.toml", '[package]\nname="x"\nversion="0.1.0"\n[lints.clippy]\nall="deny"\n')
        base = self.commit()

        self.write("pyproject.toml", '[project]\nname="x"\nversion="0.2.0"\n[tool.ruff.lint]\nselect=["F"]\n')
        self.write(
            "Cargo.toml",
            '[package]\nname="x"\nversion="0.1.0"\n[dependencies]\nserde="1"\n[lints.clippy]\nall="deny"\n',
        )
        self.commit()
        self.assertEqual(self.run_guard(base=base).returncode, 0)

        self.write("pyproject.toml", '[project]\nname="x"\nversion="0.2.0"\n[tool.ruff.lint]\nselect=[]\n')
        self.commit()
        res = self.run_guard(base=base)
        self.assertEqual(res.returncode, 1)
        self.assertIn("GUARD002", res.stderr)

    def test_two_dot_catches_earlier_commit_in_multi_commit_push(self):
        self.write("src/first.py", "x = 1  # noqa\n")
        self.commit("feat-1: first")
        self.write("src/second.py", "y = 2\n")
        self.commit("feat-1: second")
        res = self.run_guard("--range-mode", "two-dot")
        self.assertEqual(res.returncode, 1)
        self.assertIn("GUARD001", res.stderr)

    def test_protected_paths_and_scope_and_commit_prefix(self):
        self.write(".agents/memory/published/decisions.md", "# Decision\n")
        self.commit("bad-prefix: touch published")
        res = self.run_guard("--commit-prefix", "feat-1:")
        self.assertEqual(res.returncode, 1)
        self.assertIn("GUARD003", res.stderr)
        self.assertIn("GUARD005", res.stderr)
        self.assertEqual(self.run_guard("--allow-protected-paths").returncode, 0)

        self.setUp()
        self.write(".agents/tasks/feat-1.md", "task_id: feat-1\nfiles_allowed: src/ok.py\n")
        self.write("src/ok.py", "ok = 1\n")
        self.write(".agents/log/feat-1.md", "# log\n")
        base = self.commit("feat-1: ok change")
        self.assertEqual(
            self.run_guard("--files-allowed", ".agents/tasks/feat-1.md", "--commit-prefix", "feat-1:").returncode,
            1,  # because .agents/tasks/feat-1.md itself is not in files_allowed
        )
        self.write("src/ok.py", "ok = 2\n")
        self.write(".agents/log/feat-1.md", "# updated log\n")
        self.commit("feat-1: update allowed")
        self.assertEqual(
            self.run_guard(
                "--files-allowed", ".agents/tasks/feat-1.md", "--commit-prefix", "feat-1:", base=base
            ).returncode,
            0,
        )

    def test_python_test_try_except_ast_check(self):
        self.write("tests/test_sample.py", "def test_bad():\n    try:\n        pass\n    except ValueError:\n        pass\n")
        self.commit()
        res = self.run_guard("--check-test-try")
        self.assertEqual(res.returncode, 1)
        self.assertIn("GUARD006", res.stderr)

        self.write(
            "tests/test_sample.py",
            "def test_ok():\n    try:  # allow-test-try: subprocess probe\n        pass\n    except OSError:\n        pass\n",
        )
        self.commit()
        self.assertEqual(self.run_guard("--check-test-try").returncode, 0)

    def test_python_try_boundary_ast_check(self):
        # Negative: unmarked try/except in service module
        self.write("src/service.py", "def load():\n    try:\n        return 1\n    except OSError:\n        return 0\n")
        self.commit()
        res = self.run_guard("--check-try-boundary")
        self.assertEqual(res.returncode, 1)
        self.assertIn("GUARD007", res.stderr)

        # Negative: invalid boundary label
        self.write("src/service.py", "def load():\n    try:  # boundary: magic\n        return 1\n    except OSError:\n        return 0\n")
        self.commit()
        res = self.run_guard("--check-try-boundary")
        self.assertEqual(res.returncode, 1)
        self.assertIn("GUARD007", res.stderr)

        # Positive: all five allowed boundary tags and try/finally without except pass
        for tag in ("io", "parse", "orchestration", "process", "ui"):
            with self.subTest(tag=tag):
                self.write(
                    "src/service.py",
                    f"def load():\n    try:  # boundary: {tag}\n        return 1\n    except OSError:\n        return 0\n"
                    "def cleanup():\n    try:\n        x = 1\n    finally:\n        x = 2\n",
                )
                self.commit()
                self.assertEqual(self.run_guard("--check-try-boundary").returncode, 0)

        # Positive: test files are left to --check-test-try, not flagged by --check-try-boundary alone
        self.write("tests/test_sample.py", "def test_raw():\n    try:\n        pass\n    except ValueError:\n        pass\n")
        self.commit()
        self.assertEqual(self.run_guard("--check-try-boundary").returncode, 0)

        # Negative: try/except inside domain/** is forbidden even with # boundary: io
        self.write("src/domain/calc.py", "def compute():\n    try:  # boundary: io\n        return 1\n    except ValueError:\n        return 0\n")
        self.commit()
        res = self.run_guard("--check-try-boundary")
        self.assertEqual(res.returncode, 1)
        self.assertIn("GUARD007", res.stderr)

    def test_json_output_does_not_echo_secret_source_lines(self):
        secret = "sk-proj-" + "A" * 28
        self.write("src/leak.py", f'KEY = "{secret}"  # noqa\n')
        self.commit()
        res = self.run_guard("--format", "json")
        self.assertEqual(res.returncode, 1)
        self.assertNotIn(secret, res.stdout)


if __name__ == "__main__":
    unittest.main()
