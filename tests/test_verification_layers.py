"""Tests for verification layers, ratchet budget, template checks, contract mutations, and Markdown fuzzing."""

import copy
import random
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from harness_markdown import parse_document
from harness_routing import (
    CODE_HYGIENE,
    CONTRACTS,
    ENFORCEMENT,
    RESIDUAL_BUDGET,
    check_contracts,
)
from lint_harness import REQUIRED, check_templates, lint


def render_table(name: str, rows: dict[str, str]) -> str:
    body = "\n".join(f"| `{key}` | `{value}` | Scope |" for key, value in rows.items())
    return (
        f"<!-- harness:{name}:start -->\n"
        "| Rule | Value | Scope |\n|---|---|---|\n"
        f"{body}\n"
        f"<!-- harness:{name}:end -->\n"
    )


class VerificationLayerTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix="harness-layers-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        for path in REQUIRED:
            self.write(path, "# Doc\n")
        for filename, blocks in CONTRACTS.items():
            text = "# Policy\n\n" + "\n".join(render_table(name, rows) for name, rows in blocks.items())
            self.write("docs/" + filename, text)
        self.write("scripts/check_guardrails.py", "# stub\n")
        self.write(
            "templates/AGENTS.md",
            "# Template\nAGENTS-TUTORIAL.md VERIFICATION-LAYERS.md ESLINT-CI-GUARDRAILS.md "
            "decisions.md invariants.md gotchas.md\n",
        )

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_enforcement_map_matches_code_hygiene_and_budget(self):
        self.assertEqual(ENFORCEMENT.keys(), CODE_HYGIENE.keys())
        self.assertEqual(RESIDUAL_BUDGET, 2)
        self.assertEqual(ENFORCEMENT["try-except-scope"], "script:check_guardrails.py")
        review_count = sum(1 for value in ENFORCEMENT.values() if value == "review")
        self.assertEqual(review_count, RESIDUAL_BUDGET)
        self.assertEqual(lint(self.root).issues, [])

    def test_policy009_fails_when_review_count_exceeds_residual_budget(self):
        mutated = {**ENFORCEMENT, "silent-catch-or-bare-except": "review"}
        self.write(
            "docs/VERIFICATION-LAYERS.md",
            "# Layers\n" + render_table("enforcement-map", mutated) + render_table("verification", CONTRACTS["VERIFICATION-LAYERS.md"]["verification"]),
        )
        codes = {issue.code for issue in lint(self.root).issues}
        self.assertIn("POLICY009", codes)

    def test_policy010_fails_when_referenced_script_is_missing(self):
        (self.root / "scripts/check_guardrails.py").unlink()
        codes = {issue.code for issue in lint(self.root).issues}
        self.assertIn("POLICY010", codes)

    def test_tpl001_rejects_oversized_or_incomplete_template(self):
        self.write("templates/AGENTS.md", "# H1\n" + "line\n" * 85)
        codes = {issue.code for issue in check_templates(self.root)}
        self.assertIn("TPL001", codes)

        self.write("templates/AGENTS.md", "# H1\nMissing refs.\n")
        codes = {issue.code for issue in check_templates(self.root)}
        self.assertIn("TPL001", codes)

    def test_generated_mutation_sweep_over_every_contract_and_key(self):
        baseline_docs: dict[str, object] = {}
        for filename, blocks in CONTRACTS.items():
            path = "docs/" + filename
            text = "# Policy\n\n" + "\n".join(render_table(name, rows) for name, rows in blocks.items())
            baseline_docs[path] = parse_document(path, text)

        for filename, blocks in CONTRACTS.items():
            path = "docs/" + filename
            for name, rows in blocks.items():
                # Fenced contract block must fail with POLICY001
                with self.subTest(filename=filename, contract=name, mutation="fenced"):
                    docs = copy.copy(baseline_docs)
                    fenced = "\n".join(
                        f"````\n{render_table(b, r)}````" if b == name else render_table(b, r)
                        for b, r in blocks.items()
                    )
                    docs[path] = parse_document(path, "# Policy\n\n" + fenced)
                    issues = check_contracts(docs, root=self.root)
                    codes = {i.code for i in issues} | {i.code for d in docs.values() for i in d.issues}
                    self.assertIn("POLICY001", codes)

                for key in rows:
                    with self.subTest(filename=filename, contract=name, key=key, mutation="drop"):
                        docs = copy.copy(baseline_docs)
                        dropped = {k: v for k, v in rows.items() if k != key}
                        body = "\n".join(
                            render_table(b, dropped if b == name else r) for b, r in blocks.items()
                        )
                        docs[path] = parse_document(path, "# Policy\n\n" + body)
                        issues = check_contracts(docs, root=self.root)
                        codes = {i.code for i in issues} | {i.code for d in docs.values() for i in d.issues}
                        self.assertIn("POLICY005", codes)

                    with self.subTest(filename=filename, contract=name, key=key, mutation="weaken"):
                        docs = copy.copy(baseline_docs)
                        weakened = {**rows, key: "mutated-invalid-value"}
                        body = "\n".join(
                            render_table(b, weakened if b == name else r) for b, r in blocks.items()
                        )
                        docs[path] = parse_document(path, "# Policy\n\n" + body)
                        issues = check_contracts(docs, root=self.root)
                        codes = {i.code for i in issues} | {i.code for d in docs.values() for i in d.issues}
                        self.assertIn("POLICY004", codes)

                    with self.subTest(filename=filename, contract=name, key=key, mutation="duplicate"):
                        docs = copy.copy(baseline_docs)
                        table = render_table(name, rows).replace(
                            f"<!-- harness:{name}:end -->",
                            f"| `{key}` | `{rows[key]}` | dup |\n<!-- harness:{name}:end -->",
                        )
                        body = "\n".join(
                            table if b == name else render_table(b, r) for b, r in blocks.items()
                        )
                        docs[path] = parse_document(path, "# Policy\n\n" + body)
                        issues = check_contracts(docs, root=self.root)
                        codes = {i.code for i in issues} | {i.code for d in docs.values() for i in d.issues}
                        self.assertIn("POLICY003", codes)

    def test_markdown_parser_seeded_fuzz_is_crash_free_and_deterministic(self):
        rng = random.Random(20261208)
        fragments = [
            "# Title", "## Sub", "#### Jump", "```bash", "~~~", "| a | b |", "|---|---|",
            "| x |", "[link](a.md#frag)", "[ref][id]", "[id]: target.md", "plain text ",
            "`inline`", "<a id=\"x\"></a>", "<<<<<<< HEAD", "\ufeffbom", "\x00", "",
        ]
        for idx in range(300):
            lines = [rng.choice(fragments) for _ in range(rng.randint(1, 20))]
            text = "\n".join(lines) + ("\n" if rng.random() > 0.2 else "")
            first = parse_document(f"docs/fuzz-{idx}.md", text)
            second = parse_document(f"docs/fuzz-{idx}.md", text)
            self.assertEqual(first.issues, second.issues)


if __name__ == "__main__":
    unittest.main()
