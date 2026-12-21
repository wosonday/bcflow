"""`wsl_agent.sh codex-impl`: headless Codex that may write the project, with the known `codex exec` traps closed
(docs/CODEX-ENGINEERING.md §8). A fake `codex` on PATH records how it was called."""

import functools
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/wsl_agent.sh"
NATIVE = sys.platform.startswith("linux")
REQUIRE_TOOLS = os.environ.get("HARNESS_REQUIRE_TOOLS") == "1"
MARKER = "Khuyến nghị: xong"
APP_ERROR = "2026-12-16T12:15:21.050383Z ERROR codex_app_server::bespoke_event_handling: client approval request failed"
TOOL_ERROR = (r'2026-12-16T12:15:21.052677Z ERROR codex_core::tools::router: error=exec_command failed: '
              r'CreateProcess { message: "Rejected(\"approval request failed\")" }')
USAGE_LIMIT = "ERROR: You've hit your usage limit. Upgrade to Pro or try again later."

FAKE_CODEX = r"""#!/bin/bash
# Record argv one per line, and where stdin points, then write the final report given by -o.
log="$FAKE_LOG"; : > "$log"
for a in "$@"; do printf '%s\n' "$a" >> "$log"; done
printf 'stdin=%s\n' "$(readlink /proc/self/fd/0)" >> "$log"
while [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift 2;; *) shift;; esac; done
[ -n "${FAKE_STDERR:-}" ] && echo "$FAKE_STDERR" >&2
printf '%s\n%s\n' "$(printf 'report line %.0s' {1..30})" "${FAKE_REPORT_END-Khuyến nghị: xong}" > "$out"
exit "${FAKE_EXIT:-0}"
"""


def wsl(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    prefix = [] if NATIVE else ["wsl", "-d", "Ubuntu-D", "--exec"]
    return subprocess.run([*prefix, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def lin(path: Path) -> str:
    if NATIVE:
        return str(path)
    return wsl("wslpath", "-u", str(path)).stdout.strip()


@functools.cache
def runner_ready() -> bool:
    """Linux runs the script natively. On Windows wsl.exe alone is not enough: it can be installed with no
    distribution (a CI runner, say), and then every `wsl -d Ubuntu-D` call exits 127 instead of skipping."""
    if NATIVE:
        return True
    if shutil.which("wsl") is None:
        return False
    return subprocess.run(["wsl", "-d", "Ubuntu-D", "--exec", "true"], capture_output=True,
                          timeout=60).returncode == 0


class CodexImplCase(unittest.TestCase):
    """Fixture only: a workdir, a brief, a fake codex and a runner. Holds no tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not runner_ready():
            if REQUIRE_TOOLS:
                raise cls.failureException("HARNESS_REQUIRE_TOOLS=1 requires Linux or WSL Ubuntu-D")
            raise unittest.SkipTest("needs Linux or WSL Ubuntu-D")

    def setUp(self):
        self.tmp = TemporaryDirectory()
        root = Path(self.tmp.name)
        self.work, self.extra, self.bin = root / "work", root / "specs", root / "bin"
        for d in (self.work, self.extra, self.bin):
            d.mkdir()
        self.brief = self.extra / "brief.md"
        self.brief.write_text("do it\n", encoding="utf-8")
        self.report = root / "out" / "report.md"
        self.argv_log = root / "argv.txt"
        (self.bin / "codex").write_bytes(FAKE_CODEX.encode())

    def tearDown(self):
        self.tmp.cleanup()

    def run_impl(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        extra_env = [f"{k}={v}" for k, v in env.items()]
        # WSL_AGENT_CODEX points at the fake: the script puts ~/.local/bin (the real codex) first on PATH.
        fake = f"{lin(self.bin)}/codex"
        cmd = f'chmod +x "{fake}" && exec bash "$0" "$@"'
        return wsl("env", f"FAKE_LOG={lin(self.argv_log)}", f"WSL_AGENT_CODEX={fake}", "AGM_TASK=", *extra_env,
                   "bash", "-c", cmd, lin(SCRIPT), "codex-impl", *args)

    def argv(self) -> list[str]:
        return self.argv_log.read_text(encoding="utf-8").splitlines()


class CodexImplTests(CodexImplCase):
    def test_impl_passes_workdir_add_dirs_and_closed_stdin(self):
        done = self.run_impl(str(self.work), str(self.brief), str(self.report), "model-x", str(self.extra))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        argv = self.argv()
        self.assertEqual(argv[0], "exec")
        self.assertEqual(argv[argv.index("-C") + 1], lin(self.work))
        self.assertEqual(argv[argv.index("--add-dir") + 1], lin(self.extra))
        self.assertEqual(argv[argv.index("-m") + 1], "model-x")
        self.assertIn("--skip-git-repo-check", argv)
        self.assertIn(lin(self.brief), " ".join(argv))
        self.assertIn("stdin=/dev/null", argv)
        self.assertIn(MARKER, self.report.read_text(encoding="utf-8"))

    def test_impl_never_uses_profile_or_sandbox_flags(self):
        # The default permission profile (`secrets`) applies; `-p` or `--sandbox` would replace or weaken it.
        done = self.run_impl(str(self.work), str(self.brief), str(self.report))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        argv = self.argv()
        for flag in ("-p", "--profile", "--sandbox", "-s", "--dangerously-bypass-approvals-and-sandbox"):
            self.assertNotIn(flag, argv)
        self.assertNotIn("-m", argv)

    def test_impl_refuses_home_as_workdir(self):
        home = wsl("bash", "-c", "printf %s \"$HOME\"").stdout.strip()
        done = self.run_impl(home, str(self.brief), str(self.report))
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("HOME", done.stderr)
        self.assertFalse(self.argv_log.exists())

    def test_impl_refuses_missing_brief(self):
        done = self.run_impl(str(self.work), str(self.extra / "nope.md"), str(self.report))
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertFalse(self.argv_log.exists())

    def test_impl_ignores_approval_text_in_cat_output(self):
        log = ("exec\n/bin/bash -lc 'cat report.md' in /work\n succeeded in 3ms:\n"
               "ERROR: approval request failed\n" + APP_ERROR + "\n" + TOOL_ERROR)
        done = self.run_impl(str(self.work), str(self.brief), str(self.report),
                             FAKE_STDERR=log)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("codex-impl: OK", done.stdout)
        self.assertNotIn("INCOMPLETE", done.stdout)

    def test_impl_detects_rejection_after_cat_and_new_block(self):
        for idx, header in enumerate(("user", "exec", "codex", "thinking", "tokens used", "file update",
                                      "apply patch", "apply_patch", "patch: completed", "web search: query",
                                      "tool server.action({})")):
            with self.subTest(header=header):
                report = Path(self.tmp.name) / f"out-{idx}" / "report.md"
                log = ("exec\n/bin/bash -lc 'cat report.md' in /work\n succeeded in 3ms:\n"
                       f"nội dung\n{header}\n{APP_ERROR}")
                done = self.run_impl(str(self.work), str(self.brief), str(report), FAKE_STDERR=log)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("INCOMPLETE", done.stdout)
                self.assertNotIn("codex-impl: OK", done.stdout)

    def test_impl_rejected_approval_is_incomplete_even_on_exit_zero(self):
        for idx, error in enumerate((APP_ERROR, " exited 1:\n" + TOOL_ERROR)):
            with self.subTest(error=error):
                report = Path(self.tmp.name) / f"rej-{idx}" / "report.md"
                log = "exec\n/bin/bash -lc 'make test' in /work\n" + error
                done = self.run_impl(str(self.work), str(self.brief), str(report), FAKE_STDERR=log)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("INCOMPLETE", done.stdout)
                self.assertNotIn("codex-impl: OK", done.stdout)
                self.assertIn("--add-dir", done.stdout)

    def test_impl_strips_openai_prefix_from_model(self):
        done = self.run_impl(str(self.work), str(self.brief), str(self.report), "openai/gpt-6.3-astra")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        argv = self.argv()
        self.assertEqual(argv[argv.index("-m") + 1], "gpt-6.3-astra")

    def test_impl_refuses_preexisting_output_file(self):
        self.report.parent.mkdir(parents=True, exist_ok=True)
        self.report.write_text("stale verdict\nKhuyến nghị: ok\n", encoding="utf-8")
        done = self.run_impl(str(self.work), str(self.brief), str(self.report))
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("already exists", done.stderr)
        self.assertFalse(self.argv_log.exists())

    def test_impl_agm_finish_records_failed_on_incomplete(self):
        agm_log = Path(self.tmp.name) / "agm.txt"
        fake_agm = self.bin / "agm.exe"
        fake_agm.write_bytes(

                b"#!/bin/bash\n"
                b'printf "%s\\n" "$*" >> "$FAKE_AGM_LOG"\n'
                b'if [ "$1" = "run" ] && [ "$2" = "start" ]; then echo \'{"id":42}\'; fi\n'

        )
        done = wsl(
            "env", f"FAKE_LOG={lin(self.argv_log)}", f"FAKE_AGM_LOG={lin(agm_log)}",
            f"WSL_AGENT_CODEX={lin(self.bin)}/codex", f"AGM_EXE={lin(fake_agm)}", "AGM_TASK=t-1",
            f"FAKE_STDERR={APP_ERROR}",
            "bash", "-c", f'chmod +x "{lin(self.bin)}/codex" "{lin(fake_agm)}" && exec bash "$0" "$@"',
            lin(SCRIPT), "codex-impl", str(self.work), str(self.brief), str(self.report),
        )
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertNotIn("codex-impl: OK", done.stdout)
        lines = agm_log.read_text(encoding="utf-8").splitlines()
        self.assertTrue(any("--status failed --reason exit --exit 1 42" in line for line in lines), lines)

    def test_impl_fails_without_final_recommendation(self):
        done = self.run_impl(str(self.work), str(self.brief), str(self.report), FAKE_REPORT_END="")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_impl_reports_codex_exit_code(self):
        done = self.run_impl(str(self.work), str(self.brief), str(self.report), FAKE_EXIT="7")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("exit=7", done.stdout)


class CodexImplFrictionTests(CodexImplCase):
    """A failed codex-impl run appends one `friction:` line so templates/ratchet_report.py --logs can count
    recurring Codex runtime failures (Downward Ratchet). Destination, first match wins: WSL_AGENT_TASK_LOG,
    an existing <workdir>/.agents/log/<AGM_TASK>.md folder, else <report dir>/friction.log. Never creates
    folders in the workdir (it may be a public repository)."""

    LINE_RE = r"^- friction: {slug} exit={exit} model={model} brief=brief\.md ts=\d{{4}}-\d\d-\d\dT\d\d:\d\d:\d\dZ$"

    def setUp(self):
        super().setUp()
        self.task_log = self.work / ".agents" / "log" / "t-1.md"
        self.task_log.parent.mkdir(parents=True)

    def run_task(self, report: Path, *extra: str, task: str = "t-1", **env: str) -> subprocess.CompletedProcess:
        # AGM_EXE points nowhere so agm_run.sh never records a real run.
        return self.run_impl(str(self.work), str(self.brief), str(report), *extra, AGM_TASK=task,
                             AGM_EXE="/nonexistent/agm.exe", **env)

    @staticmethod
    def frictions(path: Path) -> list[str]:
        if not path.exists():
            return []
        return [line for line in path.read_text(encoding="utf-8").splitlines() if "friction:" in line]

    def test_each_failed_outcome_records_its_slug(self):
        cases = {
            "codex-approval-rejected": ("0", {"FAKE_STDERR": APP_ERROR}),
            "codex-timeout": ("124", {"FAKE_EXIT": "124"}),
            "codex-usage-limit": ("1", {"FAKE_EXIT": "1", "FAKE_STDERR": USAGE_LIMIT}),
            "codex-exit-nonzero": ("7", {"FAKE_EXIT": "7"}),
            "codex-no-verdict": ("0", {"FAKE_REPORT_END": ""}),
        }
        for idx, (slug, (code, env)) in enumerate(cases.items()):
            with self.subTest(slug=slug):
                self.task_log.write_text("# t-1\n", encoding="utf-8")
                done = self.run_task(Path(self.tmp.name) / f"fr-{idx}" / "report.md", "model-x", **env)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                lines = self.frictions(self.task_log)
                self.assertEqual(len(lines), 1, lines)
                self.assertRegex(lines[0], self.LINE_RE.format(slug=slug, exit=code, model="model-x"))

    def test_friction_line_omits_raw_output(self):
        self.task_log.write_text("# t-1\n", encoding="utf-8")
        self.run_task(self.report, FAKE_EXIT="7", FAKE_STDERR="token=SECRET123 /home/u/.codex/auth.json")
        text = self.task_log.read_text(encoding="utf-8")
        self.assertNotIn("SECRET123", text)
        self.assertRegex(self.frictions(self.task_log)[0],
                         self.LINE_RE.format(slug="codex-exit-nonzero", exit="7", model="default"))

    def test_success_records_no_friction(self):
        self.task_log.write_text("# t-1\n", encoding="utf-8")
        done = self.run_task(self.report)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.task_log.read_text(encoding="utf-8"), "# t-1\n")
        self.assertFalse((self.report.parent / "friction.log").exists())

    def test_friction_appends_and_keeps_existing_log(self):
        self.task_log.write_text("# t-1\n- skills_applied: none\n", encoding="utf-8")
        self.run_task(self.report, FAKE_EXIT="7")
        text = self.task_log.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# t-1\n- skills_applied: none\n"), text)
        self.assertEqual(len(self.frictions(self.task_log)), 1)

    def test_explicit_task_log_wins_over_agents_log(self):
        # str(target) is a Windows path when the suite runs on Windows: the script must convert it.
        for idx, form in enumerate((lin, str)):
            with self.subTest(form=form.__name__):
                target = Path(self.tmp.name) / f"elsewhere-{idx}" / "frictions.md"
                target.parent.mkdir()
                self.run_task(Path(self.tmp.name) / f"ex-{idx}" / "report.md", FAKE_EXIT="7",
                              WSL_AGENT_TASK_LOG=form(target))
                self.assertEqual(len(self.frictions(target)), 1)
                self.assertFalse(self.task_log.exists())

    def test_usage_limit_needs_nonzero_exit_and_loses_to_timeout(self):
        cases = (("codex-timeout", {"FAKE_EXIT": "124", "FAKE_STDERR": USAGE_LIMIT}),
                 ("codex-approval-rejected", {"FAKE_STDERR": USAGE_LIMIT + "\n" + APP_ERROR}))
        for idx, (slug, env) in enumerate(cases):
            with self.subTest(slug=slug):
                self.task_log.write_text("# t-1\n", encoding="utf-8")
                self.run_task(Path(self.tmp.name) / f"ul-{idx}" / "report.md", **env)
                self.assertRegex(self.frictions(self.task_log)[0], rf"^- friction: {slug} ")
        self.task_log.write_text("# t-1\n", encoding="utf-8")
        done = self.run_task(Path(self.tmp.name) / "ul-ok" / "report.md", FAKE_STDERR=USAGE_LIMIT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.frictions(self.task_log), [])

    def test_usage_limit_text_in_earlier_output_is_not_a_usage_limit(self):
        # Codex printed a file holding the phrase, worked on, then failed for another reason.
        log = "exec\ncat notes.md\n succeeded in 3ms:\n" + USAGE_LIMIT + "\n" + "\n".join(
            f"codex\nstep {n}" for n in range(10))
        self.run_task(self.report, FAKE_EXIT="7", FAKE_STDERR=log)
        self.assertRegex(self.frictions(self.task_log)[0], r"^- friction: codex-exit-nonzero ")

    def test_unwritable_destination_warns_and_still_fails_the_run(self):
        done = self.run_task(self.report, FAKE_EXIT="7",
                             WSL_AGENT_TASK_LOG=lin(Path(self.tmp.name) / "missing" / "log.md"))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("cannot record friction codex-exit-nonzero", done.stderr)

    def test_recorded_model_drops_openai_prefix(self):
        self.run_task(self.report, "openai/model-x", FAKE_EXIT="7")
        self.assertRegex(self.frictions(self.task_log)[0],
                         self.LINE_RE.format(slug="codex-exit-nonzero", exit="7", model="model-x"))

    def test_log_without_final_newline_still_gets_its_own_line(self):
        self.task_log.write_text("# t-1\n- skills_applied: none", encoding="utf-8")
        self.run_task(self.report, FAKE_EXIT="7")
        lines = self.task_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[1], "- skills_applied: none")
        self.assertRegex(lines[2], r"^- friction: codex-exit-nonzero ")

    def test_existing_agents_log_wins_over_report_dir(self):
        self.run_task(self.report, FAKE_EXIT="7")
        self.assertEqual(len(self.frictions(self.task_log)), 1)
        self.assertFalse((self.report.parent / "friction.log").exists())

    def test_report_dir_fallback_without_task_or_agents_log(self):
        for idx, (task, drop_agents) in enumerate((("", False), ("t-1", True))):
            with self.subTest(task=task, drop_agents=drop_agents):
                if drop_agents:
                    shutil.rmtree(self.work / ".agents")
                report = Path(self.tmp.name) / f"fb-{idx}" / "report.md"
                done = self.run_task(report, task=task, FAKE_EXIT="7")
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertEqual(len(self.frictions(report.parent / "friction.log")), 1)
                self.assertFalse(self.task_log.exists())
        # The workdir gains no folder: it may be a public repository.
        self.assertFalse((self.work / ".agents").exists())

    def test_ratchet_report_counts_recorded_friction(self):
        sys.path.insert(0, str(SCRIPT.parents[1] / "templates"))
        from ratchet_report import scan_logs
        for idx in range(2):
            self.run_task(Path(self.tmp.name) / f"rr-{idx}" / "report.md", FAKE_STDERR=APP_ERROR)
        result = scan_logs(self.task_log.parent, threshold=2)
        self.assertEqual([(f["friction"], f["count"]) for f in result["frictions"]],
                         [("codex-approval-rejected", 2)])
        self.assertEqual(len(result["friction_candidates"]), 1)


if __name__ == "__main__":
    unittest.main()
