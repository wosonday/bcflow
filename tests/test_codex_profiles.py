import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import codex_profiles  # noqa: E402
from codex_profiles import apply, installed, legacy_writable, remove, render  # noqa: E402

CONFIG = '''model = "gpt-x"
model_reasoning_effort = "high"

[projects."/mnt/d/Project/x"]
trust_level = "trusted"

[sandbox_workspace_write]
writable_roots = ["/h/.agents/skills/agmsg/db", "/h/.agents/skills/agmsg/run"]

[tui]
notifications = true
'''
BLOCK = render("/h", "/mnt/c/Users/u", ["/mnt/c", "/mnt/d"], ["/h/agmsg"])


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(SCRIPTS / "codex_profiles.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


class RenderTests(unittest.TestCase):
    def test_render_has_four_profiles_and_secrets(self):
        perms = tomllib.loads(BLOCK)["permissions"]
        self.assertEqual(set(perms), {"secrets", "review", "learn", "learn-setup"})
        self.assertEqual(perms["secrets"]["extends"], ":workspace")
        self.assertEqual(perms["review"]["extends"], ":read-only")
        for name, profile in perms.items():
            self.assertEqual(profile["filesystem"]["/h/.codex/auth.json"], "deny", name)
            self.assertEqual(profile["filesystem"]["/h/.ssh"], "deny", name)
            covered = "/mnt/c" if name.startswith("learn") else "/mnt/c/Users/u/AppData"  # learn denies the drive
            self.assertEqual(profile["filesystem"][covered], "deny", name)
        for name in ("learn", "learn-setup"):
            self.assertEqual(perms[name]["filesystem"]["/mnt/d"], "deny", name)
        for name in ("secrets", "review"):
            self.assertNotIn("/mnt/d", perms[name]["filesystem"], name)
        self.assertEqual(perms["secrets"]["filesystem"]["/h/agmsg"], "write")
        self.assertIs(perms["learn-setup"]["network"]["enabled"], True)
        self.assertIs(perms["learn"]["network"]["enabled"], False)
        self.assertEqual(perms["learn-setup"]["filesystem"]["/h/.cache/uv"], "write")

    def test_render_denies_symlink_targets_not_links(self):
        links = {"/h/.aws": "/mnt/c/Users/u/.aws", "/h/.azure": "/elsewhere/azure"}
        block = render("/h", "/mnt/c/Users/u", ["/mnt/c"], [], resolve=lambda p: links.get(p, p))
        fs = tomllib.loads(block)["permissions"]["secrets"]["filesystem"]
        self.assertNotIn("/h/.aws", fs)
        self.assertNotIn("/h/.azure", fs)
        self.assertEqual(fs["/mnt/c/Users/u/.aws"], "deny")
        self.assertEqual(fs["/elsewhere/azure"], "deny")
        self.assertEqual(block.count('"/mnt/c/Users/u/.aws" = "deny"'), 2)  # learn profiles deny all of /mnt/c

    def test_render_drops_denies_nested_under_a_denied_drive(self):
        perms = tomllib.loads(render("/h", "/mnt/c/Users/u", ["/mnt/c"], []))["permissions"]
        for name in ("learn", "learn-setup"):
            nested = [k for k, v in perms[name]["filesystem"].items() if v == "deny" and k.startswith("/mnt/c/")]
            self.assertEqual(nested, [], name)
            self.assertEqual(perms[name]["filesystem"]["/mnt/c"], "deny")
        self.assertEqual(perms["secrets"]["filesystem"]["/mnt/c/Users/u/AppData"], "deny")

    def test_legacy_writable(self):
        self.assertEqual(legacy_writable(CONFIG), ["/h/.agents/skills/agmsg/db", "/h/.agents/skills/agmsg/run"])
        self.assertEqual(legacy_writable('model = "x"\n'), [])


class ApplyTests(unittest.TestCase):
    def test_apply_puts_default_before_first_table(self):
        text = apply(CONFIG, BLOCK)
        lines = text.splitlines()
        self.assertLess(lines.index('default_permissions = "secrets"'), lines.index('[projects."/mnt/d/Project/x"]'))
        data = tomllib.loads(text)
        self.assertEqual(data["default_permissions"], "secrets")
        self.assertTrue(data["tui"]["notifications"])
        self.assertIn("sandbox_workspace_write", data)
        self.assertIn("secrets", data["permissions"])

    def test_apply_on_empty_config(self):
        data = tomllib.loads(apply("", BLOCK))
        self.assertEqual(data["default_permissions"], "secrets")

    def test_apply_then_remove_round_trips(self):
        self.assertEqual(remove(apply(CONFIG, BLOCK)), CONFIG)
        self.assertEqual(remove(CONFIG), CONFIG)
        self.assertEqual(apply(apply(CONFIG, BLOCK), BLOCK), apply(CONFIG, BLOCK))

    def test_status_ignores_tables_codex_appends(self):
        text = apply(CONFIG, BLOCK) + '\n[projects."/new"]\ntrust_level = "trusted"\n'
        self.assertTrue(installed(text, BLOCK))
        self.assertFalse(installed(CONFIG, BLOCK))
        self.assertFalse(installed(apply(CONFIG, BLOCK).replace('"deny"', '"read"', 1), BLOCK))
        self.assertFalse(installed(apply(CONFIG, BLOCK).replace('default_permissions = "secrets"\n', ""), BLOCK))

    def test_remove_keeps_tables_codex_inserted_inside_the_markers(self):
        text = apply(CONFIG, BLOCK).replace("[permissions.review]", '[projects."/new"]\ntrust_level = "trusted"\n\n[permissions.review]')
        self.assertTrue(installed(text, BLOCK))
        cleaned = remove(text)
        self.assertIn('[projects."/new"]', cleaned)
        self.assertNotIn("permissions", cleaned)
        tomllib.loads(cleaned)

class CliTests(unittest.TestCase):
    def test_install_idempotent_and_uninstall_noop(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / "config.toml"
            config.write_bytes(CONFIG.encode("utf-8"))
            common = [f"--codex-home={home}", "--home=/h", "--win-home=/mnt/c/Users/u", "--drives=/mnt/c,/mnt/d"]
            self.assertEqual(run_cli("status", *common).stdout.strip(), "missing")
            first = run_cli("install", *common)
            self.assertEqual(first.returncode, 0, first.stderr)
            after = config.read_bytes()
            backups = sorted(p.name for p in home.glob("config.toml.bak-harness-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual((home / backups[0]).read_bytes(), CONFIG.encode("utf-8"))
            self.assertEqual((home / "learn.config.toml").read_text(encoding="utf-8"), 'default_permissions = "learn"\n')
            self.assertEqual((home / "review.config.toml").read_text(encoding="utf-8"), 'default_permissions = "review"\n')
            self.assertIn('"/h/.agents/skills/agmsg/db" = "write"', after.decode("utf-8"))
            self.assertEqual(run_cli("install", *common).returncode, 0)
            self.assertEqual(config.read_bytes(), after)
            self.assertEqual(len(list(home.glob("config.toml.bak-harness-*"))), 1)
            status = run_cli("status", *common)
            self.assertEqual((status.returncode, status.stdout.strip()), (0, "installed same"))
            self.assertEqual(run_cli("uninstall", *common).returncode, 0)
            self.assertEqual(config.read_bytes(), CONFIG.encode("utf-8"))
            self.assertFalse((home / "learn.config.toml").exists())
            self.assertEqual(run_cli("uninstall", *common).returncode, 0)
            self.assertEqual(config.read_bytes(), CONFIG.encode("utf-8"))

    def test_status_drift(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            common = [f"--codex-home={home}", "--home=/h", "--win-home=/mnt/c/Users/u", "--drives=/mnt/c,/mnt/d"]
            self.assertEqual(run_cli("install", *common).returncode, 0)
            drifted = run_cli("status", f"--codex-home={home}", "--home=/h", "--win-home=/mnt/c/Users/u", "--drives=/mnt/c")
            self.assertEqual((drifted.returncode, drifted.stdout.strip()), (1, "drift"))


class ReviewFixTests(unittest.TestCase):
    def test_learn_profiles_hide_agent_state_and_more_secrets(self):
        perms = tomllib.loads(BLOCK)["permissions"]
        for name in ("learn", "learn-setup"):
            fs = perms[name]["filesystem"]
            self.assertEqual(fs["/h/.agents"], "deny", name)
            self.assertEqual(fs["/h/.cache/wsl-agent"], "deny", name)
        self.assertNotIn("/h/.agents", perms["secrets"]["filesystem"])
        for secret in ("/h/.gnupg", "/h/.kube", "/h/.zsh_history", "/h/.python_history"):
            self.assertEqual(perms["secrets"]["filesystem"][secret], "deny", secret)

    def test_status_sees_a_profile_table_added_after_the_block(self):
        text = apply(CONFIG, BLOCK) + "\n[permissions.review.network]\nenabled = true\n"
        self.assertFalse(installed(text, BLOCK))

    def test_damaged_markers_are_refused(self):
        broken = apply(CONFIG, BLOCK).replace(codex_profiles.END + "\n", "")
        with pytest.raises(ValueError, match="markers in config.toml are damaged"):
            remove(broken)
        with pytest.raises(ValueError, match="markers in config.toml are damaged"):
            apply(broken, BLOCK)
        with TemporaryDirectory() as tmp:
            (Path(tmp) / "config.toml").write_bytes(broken.encode("utf-8"))
            done = run_cli("uninstall", f"--codex-home={tmp}")
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual((Path(tmp) / "config.toml").read_text(encoding="utf-8"), broken)

    def test_windows_home_must_be_a_drive_path(self):
        real = codex_profiles.subprocess.run
        codex_profiles.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout="", stderr="")
        try:
            with pytest.raises(ValueError, match="cannot find the Windows home"):
                codex_profiles.windows_home()
        finally:
            codex_profiles.subprocess.run = real


if __name__ == "__main__":
    unittest.main()
