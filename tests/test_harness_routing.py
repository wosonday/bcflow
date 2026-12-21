import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from harness_markdown import parse_document
from harness_routing import (
    ACCOUNT_LANES,
    AGY_HIGH,
    AGY_MEDIUM,
    BACKGROUND,
    CODE_HYGIENE,
    CODEX_MODEL,
    CODEX_SOL,
    CONTRACTS,
    FREE_FLASH,
    SAFETY,
    check_contracts,
    check_model_ids,
    contract,
)
from lint_harness import REQUIRED, lint


def block(name: str, rows: dict[str, str]) -> str:
    contents = "\n".join(f"| `{key}` | `{value}` | Scope |" for key, value in rows.items())
    return (
        f"<!-- harness:{name}:start -->\n"
        f"| Role | Model | Scope |\n|---|---|---|\n{contents}\n"
        f"<!-- harness:{name}:end -->\n"
    )


class ModelTests(unittest.TestCase):
    def codes(self, text: str, path: str = "docs/a.md") -> set[str]:
        doc = parse_document(path, "# T\n" + text + "\n")
        check_model_ids(doc)
        return {issue.code for issue in doc.issues}

    def test_confirmed_models(self):
        self.assertEqual(
            self.codes("\n".join([FREE_FLASH, CODEX_MODEL, CODEX_SOL, AGY_MEDIUM, AGY_HIGH, *BACKGROUND.values()])),
            set(),
        )

    def test_approved_variant(self):
        self.assertEqual(self.codes(BACKGROUND["background-kimi"] + "#high"), set())

    def test_wrong_variant(self):
        self.assertIn("MODEL003", self.codes(BACKGROUND["background-kimi"] + "#max"))
        self.assertIn("MODEL003", self.codes(FREE_FLASH + "#low"))

    def test_retired_opencode_go_models_rejected(self):
        for retired in ("opencode-go/deepseek-v4.1-flash", "opencode-go/deepseek-v4-pro"):
            with self.subTest(retired=retired):
                self.assertIn("MODEL002", self.codes(retired))

    def test_free_route_requires_the_verified_provider_and_slug(self):
        self.assertEqual(self.codes("opencode/deepseek-v4.1-flash-free"), set())
        self.assertIn("MODEL001", self.codes("deepseek-v4.1-flash-free"))
        self.assertIn("MODEL002", self.codes("opencode-go/deepseek-v4.1-flash-free"))
        self.assertIn("MODEL002", self.codes("opencode/deepseek-v4.1-flash"))

    def test_personal_api_is_not_go(self):
        self.assertIn("MODEL002", self.codes("opencode/deepseek-v4-pro"))

    def test_unknown_nvidia_alias_or_model(self):
        for value in ("nvidia-kimi/moonshotai/kimi-typo", "nvidia-other/nvidia/nemotron"):
            self.assertIn("MODEL002", self.codes(value))

    def test_model_ids_are_case_sensitive(self):
        for value in (FREE_FLASH.upper(), BACKGROUND["background-kimi"].upper()):
            self.assertIn("MODEL002", self.codes(value))

    def test_explanatory_namespace_wildcard(self):
        self.assertEqual(self.codes("Not a silent fallback: `opencode/deepseek-*`."), set())

    def test_namespace_wildcard_is_not_runnable(self):
        for selection in (
            "opencode run --model opencode/deepseek-*",
            "model: opencode/deepseek-*",
        ):
            self.assertIn("MODEL004", self.codes(selection))

    def test_archived_retired_id_allowed(self):
        for archived in ("archive/superpowers/specs/a.md", "docs/superpowers/specs/a.md"):
            with self.subTest(archived=archived):
                self.assertEqual(
                    self.codes("Historical: opencode/deepseek-v4-flash-free", archived),
                    set(),
                )

    def test_credentials_rejected_even_in_archive_without_echoing_value(self):
        fake = "nvapi-" + "x" * 30
        for archived in ("archive/superpowers/specs/a.md", "docs/superpowers/specs/a.md"):
            with self.subTest(archived=archived):
                doc = parse_document(archived, f"# T\n{fake}\n")
                check_model_ids(doc)
                self.assertIn("SEC001", {issue.code for issue in doc.issues})
                self.assertNotIn(fake, str(doc.issues))

    def test_google_api_key_rejected_and_redacted(self):
        fake = "AIza" + "X" * 35
        doc = parse_document("docs/a.md", f"# T\n{fake}\n")
        check_model_ids(doc)
        self.assertIn("SEC001", {issue.code for issue in doc.issues})
        self.assertNotIn(fake, str(doc.issues))

    def test_extra_catalog_valid_and_invalid_ids(self):
        for valid in (
            "gemini-4-hydrogen-high",
            "gemini-4-neon-xhigh",
            "gemini-4-hydrogen",
            "gemini-pro-orchestrator-argon",
            "claude-opus-5-5-high",
            "claude-fable-5-2",
            "openai/gpt-6.1-sol",
            "openai/gpt-6.2-sol",
            "openai/gpt-6.2-astra",
            "openai/gpt-6.3-astra",
        ):
            with self.subTest(valid=valid):
                self.assertEqual(self.codes(valid), set())
        for invalid in (
            "gemini-4-fake-high",
            "gemini-pro-orchestrator-unknown",
            "claude-opus-9-9",
            "openai/gpt-9.9-bad",
        ):
            with self.subTest(invalid=invalid):
                self.assertIn("MODEL005", self.codes(invalid))
                self.assertEqual(self.codes(invalid, "docs/superpowers/specs/old.md"), set())

    def test_historical_review_records_exempt_retired_model_ids_but_operational_docs_fail(self):
        for archived_path in ("docs/reviews/argon-v1.md", "docs/reviews/sub/argon-v1-recheck.md"):
            for retired in ("gemini-4-argon-high", "opencode/deepseek-v4-flash-free"):
                with self.subTest(archived_path=archived_path, retired=retired):
                    self.assertEqual(self.codes(retired, archived_path), set())
        for live_path in ("README.md", "docs/a.md", "docs/reviews.md", "docs/review/argon-v1.md"):
            with self.subTest(live_path=live_path):
                self.assertIn("MODEL005", self.codes("gemini-4-argon-high", live_path))
        fake = "nvapi-" + "x" * 30
        doc = parse_document("docs/reviews/argon-v1.md", f"# T\n{fake}\n")
        check_model_ids(doc)
        self.assertIn("SEC001", {issue.code for issue in doc.issues})
        self.assertNotIn(fake, str(doc.issues))


class ContractTests(unittest.TestCase):
    def parse(self, text: str, expected=None):
        doc = parse_document("docs/a.md", "# T\n" + text)
        rows = contract(doc, "safety", SAFETY if expected is None else expected)
        return rows, {issue.code for issue in doc.issues}

    def test_valid_safety_contract(self):
        rows, codes = self.parse(block("safety", SAFETY))
        self.assertEqual(rows, SAFETY)
        self.assertEqual(codes, set())

    def test_missing_rule(self):
        rows = {key: value for key, value in SAFETY.items() if key != "writes"}
        self.assertIn("POLICY005", self.parse(block("safety", rows))[1])

    def test_wrong_and_extra_rule(self):
        rows = {**SAFETY, "writes": "all", "invented": "yes"}
        self.assertIn("POLICY004", self.parse(block("safety", rows))[1])

    def test_duplicate_rule(self):
        text = block("safety", SAFETY).replace(
            "<!-- harness:safety:end -->", "| `writes` | `none` | duplicate |\n<!-- harness:safety:end -->"
        )
        self.assertIn("POLICY003", self.parse(text)[1])

    def test_duplicate_blocks(self):
        self.assertIn("POLICY001", self.parse(block("safety", SAFETY) * 2)[1])

    def test_markers_in_example_do_not_count(self):
        self.assertIn("POLICY001", self.parse("````\n" + block("safety", SAFETY) + "````\n")[1])

    def test_reversed_markers(self):
        self.assertIn("POLICY001", self.parse("<!-- harness:safety:end -->\n<!-- harness:safety:start -->\n")[1])

    def test_missing_header_is_not_accepted(self):
        text = block("safety", SAFETY).replace("| Role | Model | Scope |\n|---|---|---|\n", "")
        self.assertIn("POLICY008", self.parse(text)[1])

    def test_malformed_table(self):
        text = block("safety", SAFETY).replace("| `writes` | `none` | Scope |", "| `writes` |")
        self.assertIn("POLICY002", self.parse(text)[1])

    def test_missing_policy_files_fails_closed(self):
        self.assertIn("POLICY006", {issue.code for issue in check_contracts({})})


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix="harness-lint-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        for path in REQUIRED:
            self.write(path, "# Document\n")
        for filename, blocks in CONTRACTS.items():
            text = "# Policy\n\n" + "\n".join(block(name, rows) for name, rows in blocks.items())
            self.write("docs/" + filename, text)
        self.write("scripts/check_guardrails.py", "# stub\n")
        self.write(
            "templates/AGENTS.md",
            "# Template\nAGENTS-TUTORIAL.md VERIFICATION-LAYERS.md ESLINT-CI-GUARDRAILS.md "
            "decisions.md invariants.md gotchas.md\n",
        )

    def write(self, relative: str, text: str):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def codes(self):
        return {issue.code for issue in lint(self.root).issues}

    def test_complete_fixture_passes(self):
        self.assertEqual(lint(self.root).issues, [])

    def test_free_agy_medium_codex_routing_contract(self):
        guide = self.root / "docs/OPENCODE-WORKERS-REVIEWER.md"
        text = guide.read_text(encoding="utf-8")
        for role, current, wrong in (
            ("explore", FREE_FLASH, CODEX_MODEL),
            ("worker", FREE_FLASH, CODEX_MODEL),
            ("worker-fast", FREE_FLASH, AGY_MEDIUM),
            ("worker-mid", AGY_MEDIUM, FREE_FLASH),
            ("worker-strong", CODEX_MODEL, FREE_FLASH),
            ("reviewer", AGY_HIGH, FREE_FLASH),
        ):
            with self.subTest(role=role):
                row = f"| `{role}` | `{current}`"
                self.assertIn(row, text)
                guide.write_text(text.replace(row, f"| `{role}` | `{wrong}`"), encoding="utf-8")
                self.assertIn("POLICY004", self.codes())

    def test_empty_root_does_not_pass(self):
        with TemporaryDirectory(prefix="harness-empty-") as root:
            self.assertIn("IO005", {issue.code for issue in lint(Path(root)).issues})

    def test_nonexistent_root(self):
        self.assertIn("IO004", {issue.code for issue in lint(self.root / "missing").issues})

    def test_deleted_required_doc(self):
        (self.root / "AGENTS-TUTORIAL.md").unlink()
        self.assertIn("IO005", self.codes())

    def test_invalid_utf8(self):
        (self.root / "docs/README.md").write_bytes(b"\xff")
        self.assertTrue({"IO003", "IO005"} <= self.codes())

    def test_traversal_error_is_not_silently_ignored(self):
        def failed_walk(root, *, onerror, followlinks):
            onerror(PermissionError(13, "denied", str(root)))
            return iter(())
        with patch("lint_harness.os.walk", side_effect=failed_walk):
            self.assertIn("IO001", self.codes())

    def test_secret_in_bad_link_is_redacted_from_all_diagnostics(self):
        fake = "nvapi-" + "x" * 30
        self.write("docs/secret.md", f"# T\n[x]({fake}.md)\n")
        report = lint(self.root)
        self.assertIn("SEC001", {issue.code for issue in report.issues})
        self.assertNotIn(fake, str(report.issues))

    def test_verification_contract_drift(self):
        path = self.root / "docs/VERIFICATION-LAYERS.md"
        text = path.read_text(encoding="utf-8").replace("`fail`", "`skip`")
        path.write_text(text, encoding="utf-8")
        self.assertIn("POLICY004", self.codes())

    def test_missing_policy_document(self):
        (self.root / "docs/WINDOWS-AGENT-RUNTIME.md").unlink()
        self.assertIn("POLICY006", self.codes())

    def test_nvidia_cannot_be_routed_as_worker(self):
        path = self.root / "docs/OPENCODE-WORKERS-REVIEWER.md"
        text = path.read_text(encoding="utf-8").replace(
            f"| `worker-fast` | `{FREE_FLASH}`", f"| `worker-fast` | `{BACKGROUND['background-kimi']}`"
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("POLICY004", self.codes())

    def test_optional_nvidia_doc_not_required_for_pass(self):
        self.assertFalse((self.root / "docs/NVIDIA-BACKGROUND.md").exists())
        self.assertEqual(self.codes(), set())

    def test_ignored_worktree_content(self):
        self.write(".wt/other/broken.md", "not markdown")
        self.assertEqual(self.codes(), set())

    def test_opencode_agent_prompts_are_not_harness_docs(self):
        self.write(".opencode/agent/worker.md", "---\nmodel: x\n---\nNo heading here.\n")
        self.assertEqual(self.codes(), set())

    def test_ua_graph_directory_is_ignored(self):
        self.write(".ua/notes.md", "No H1 heading; local Understand-Anything data.\n")
        self.assertEqual(self.codes(), set())

    def test_obsidian_settings_are_ignored_but_vault_notes_are_checked(self):
        self.write(".obsidian/plugins/example/README.md", "[broken](missing.md)\n")
        self.write("notes/decision.md", "# Decision\n[broken](missing.md)\n")
        issues = lint(self.root).issues
        self.assertEqual({issue.path for issue in issues}, {"notes/decision.md"})

    def test_venv_windows_and_outputs_are_ignored(self):
        self.write(".venv-windows/Lib/LICENSE.md", "No H1 heading here.\n")
        self.write("outputs/run_1/notes.md", "[broken](missing.md)\n")
        self.write("target/package/agmag/README.md", "[broken](missing.md)\n")
        self.assertEqual(self.codes(), set())

    def test_weakening_code_hygiene_contract_fails(self):
        path = self.root / "docs/ESLINT-CI-GUARDRAILS.md"
        text = path.read_text(encoding="utf-8").replace(
            "`core-boundaries-only`", "`anywhere`"
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("POLICY004", self.codes())

    def test_deleting_code_hygiene_rule_fails(self):
        path = self.root / "docs/ESLINT-CI-GUARDRAILS.md"
        lines = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if "`dead-code-and-unused`" not in line
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertIn("POLICY005", self.codes())

    def test_code_hygiene_contract_matches_canonical_dict(self):
        doc = parse_document("docs/ESLINT-CI-GUARDRAILS.md", "# T\n" + block("code-hygiene", CODE_HYGIENE))
        rows = contract(doc, "code-hygiene", CODE_HYGIENE)
        self.assertEqual(rows, CODE_HYGIENE)
        self.assertEqual(doc.issues, [])

    def test_weakening_function_naming_intent_fails(self):
        path = self.root / "docs/ESLINT-CI-GUARDRAILS.md"
        text = path.read_text(encoding="utf-8").replace(
            "`english-verb-first-no-vague-abbreviations`", "`any-name`"
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("POLICY004", self.codes())

    def test_deleting_function_naming_consistency_fails(self):
        path = self.root / "docs/ESLINT-CI-GUARDRAILS.md"
        lines = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if "`function-naming-consistency`" not in line
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertIn("POLICY005", self.codes())

    def test_account_lanes_contract_matches_canonical_dict(self):
        doc = parse_document("docs/WINDOWS-AGENT-RUNTIME.md", "# T\n" + block("account-lanes", ACCOUNT_LANES))
        rows = contract(doc, "account-lanes", ACCOUNT_LANES)
        self.assertEqual(rows, ACCOUNT_LANES)
        self.assertEqual(doc.issues, [])

    def test_weakening_account_lanes_review_or_branches_lock_fails(self):
        path = self.root / "docs/WINDOWS-AGENT-RUNTIME.md"
        original = path.read_text(encoding="utf-8")
        for old, bad in (
            ("`model-family-not-account`", "`account-is-enough`"),
            ("`win-lane-only`", "`both-lanes`"),
            ("`active-claude-pool-win-wsl`", "`win-only-fallback`"),
            ("`interactive-coordinator-co-arch-dev`", "`worker-only`"),
            ("`integrate-verify-optional-coord`", "`publish-everywhere`"),
        ):
            with self.subTest(bad=bad):
                path.write_text(original.replace(old, bad), encoding="utf-8")
                self.assertIn("POLICY004", self.codes())

    def test_deleting_cross_account_fallback_rule_fails(self):
        path = self.root / "docs/WINDOWS-AGENT-RUNTIME.md"
        lines = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if "`cross-account-fallback`" not in line
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertIn("POLICY005", self.codes())

    def test_external_url_is_not_requested(self):
        self.write("docs/a.md", "# T\n[x](https://invalid.example/no-network)\n")
        self.assertEqual(self.codes(), set())

    def test_cli_json_and_exit_codes(self):
        script = Path(__file__).resolve().parents[1] / "scripts/lint_harness.py"
        args = [sys.executable, "-B", str(script), "--root", str(self.root), "--format", "json"]
        good = subprocess.run(args, capture_output=True, text=True, check=False)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertEqual(json.loads(good.stdout)["issues"], [])
        self.write("docs/broken.md", "# Broken\n[x](missing.md)\n")
        bad = subprocess.run(args, capture_output=True, text=True, check=False)
        self.assertEqual(bad.returncode, 1, bad.stderr)
        self.assertIn("LINK007", {issue["code"] for issue in json.loads(bad.stdout)["issues"]})

    def test_live_docs_forbid_wsl_sandbox_override_and_opencode_go(self):
        repo_root = Path(__file__).resolve().parents[1]
        for rel in ("AGENTS-TUTORIAL.md", "docs/AGM-TEAM.md", "docs/CODEX-ENGINEERING.md"):
            text = (repo_root / rel).read_text(encoding="utf-8")
            self.assertNotIn("codex exec --sandbox workspace-write", text, rel)
        opencode_doc = (repo_root / "docs/OPENCODE-WORKERS-REVIEWER.md").read_text(encoding="utf-8")
        self.assertNotIn("opencode-go/", opencode_doc)

    def test_oss_prior_art_rule_synced_across_core_guides(self):
        repo_root = Path(__file__).resolve().parents[1]
        for rel in (
            "AGENTS-TUTORIAL.md",
            "BOT-CEO.md",
            "docs/SKILL-ROUTING.md",
            "docs/CLAUDE-ARCHITECT-CEO.md",
            "templates/AGENTS.md",
        ):
            text = (repo_root / rel).read_text(encoding="utf-8")
            self.assertIn("GitHub", text, rel)


if __name__ == "__main__":
    unittest.main()
