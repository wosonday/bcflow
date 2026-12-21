"""Tests for starter templates/AGENTS.md, check_brief.py, check_review.py, and ratchet_report.py."""

import io
import json
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "templates"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_brief import get_tier as brief_get_tier
from check_brief import validate_brief_text
from check_review import ALLOWED_CLASSES, infer_round, validate_review_text
from harness_routing import CODE_HYGIENE
from harness_routing import get_tier as routing_get_tier
from ratchet_report import main as ratchet_main
from ratchet_report import scan_experience, scan_logs, scan_reviews

ROOT = Path(__file__).resolve().parents[1]


class TemplateStarterTests(unittest.TestCase):
    def test_starter_agents_template_is_within_80_lines(self):
        lines = (ROOT / "templates" / "AGENTS.md").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lines), 80)
        self.assertGreaterEqual(len(lines), 15)


class CheckBriefTests(unittest.TestCase):
    VALID_FEATURE = (
        "task_id: add-total\n"
        "owner: worker-mid\n"
        "tier: vừa\n"
        "snc: 1/1/1\n"
        "phase: feature\n"
        "work_type: feature\n"
        "ponytail: compact\n"
        "skills: test-driven-development, rust-best-practices\n"
        "skill_refs: skill://tdd/SKILL.md, skill://rust/SKILL.md\n"
        "files_allowed: src/total.rs, tests/total.rs\n"
        "goal: Return documented total.\n"
        "out_of_scope: Changing storage.\n"
        "verify: cargo test --offline\n"
    )

    def test_valid_feature_and_mechanical_briefs_pass(self):
        self.assertEqual(validate_brief_text(self.VALID_FEATURE), [])
        mech = (
            "task_id: rename-label\nowner: worker-fast\ntier: nhanh\nsnc: 0/0/0\n"
            "phase: mechanical\nwork_type: mechanical\nponytail: compact\nskills:\n"
            "skill_refs: none\nfiles_allowed: docs/a.md\ngoal: Rename.\n"
            "out_of_scope: Code.\nverify: python -B scripts/lint_harness.py\n"
        )
        self.assertEqual(validate_brief_text(mech), [])

    def test_invalid_brief_conditions_rejected(self):
        # Wrong tier for SNC C=2
        bad_tier = self.VALID_FEATURE.replace("tier: vừa", "tier: nhanh").replace("snc: 1/1/1", "snc: 0/0/2")
        self.assertTrue(validate_brief_text(bad_tier))
        # Multiline YAML list for skills
        yaml_skills = self.VALID_FEATURE.replace(
            "skills: test-driven-development, rust-best-practices",
            "skills:\n  - test-driven-development",
        )
        self.assertTrue(validate_brief_text(yaml_skills))
        # Mechanical with non-empty skills
        bad_mech = self.VALID_FEATURE.replace("work_type: feature", "work_type: mechanical")
        self.assertTrue(validate_brief_text(bad_mech))
        # Missing verify
        missing_verify = self.VALID_FEATURE.replace("verify: cargo test --offline\n", "")
        self.assertTrue(validate_brief_text(missing_verify))
        # Unresolved placeholder in skill_refs
        placeholder_refs = self.VALID_FEATURE.replace(
            "skill_refs: skill://tdd/SKILL.md, skill://rust/SKILL.md",
            "skill_refs: resolve and record both installed references before dispatch",
        )
        self.assertTrue(validate_brief_text(placeholder_refs))
        # Too few skill_refs for declared skills
        fewer_refs = self.VALID_FEATURE.replace(
            "skill_refs: skill://tdd/SKILL.md, skill://rust/SKILL.md",
            "skill_refs: skill://tdd/SKILL.md",
        )
        self.assertTrue(validate_brief_text(fewer_refs))
        # Empty/none skill_refs when skills is non-empty
        none_refs = self.VALID_FEATURE.replace(
            "skill_refs: skill://tdd/SKILL.md, skill://rust/SKILL.md",
            "skill_refs: none",
        )
        self.assertTrue(validate_brief_text(none_refs))

    def test_valid_local_path_and_runtime_skill_refs_pass(self):
        local_refs = self.VALID_FEATURE.replace(
            "skill_refs: skill://tdd/SKILL.md, skill://rust/SKILL.md",
            "skill_refs: /mnt/d/.harnessing/.skill/tdd/SKILL.md, superpowers:rust",
        )
        self.assertEqual(validate_brief_text(local_refs), [])

    def test_brief_get_tier_matches_harness_routing_get_tier(self):
        for s in range(3):
            for n in range(3):
                for c in range(3):
                    for hotspot in (False, True):
                        self.assertEqual(
                            brief_get_tier(s, n, c, touches_hotspot=hotspot),
                            routing_get_tier(s, n, c, touches_hotspot=hotspot),
                        )


class CheckReviewTests(unittest.TestCase):
    def test_valid_pass_review_passes(self):
        text = "Đối tượng: HEAD abc1234def56\nverdict: ĐẠT\n- 0 blockers\n"
        self.assertEqual(validate_review_text(text, expected_sha="abc1234def56", round_num=1, require_pass=True), [])

    def test_mismatched_sha_invalid_class_and_round_3_fail(self):
        text = "sha: deadbeef1234\nverdict: CHƯA ĐẠT\n- Blocker: bad catch\n  class: try-except-in-tests\n"
        self.assertTrue(validate_review_text(text, expected_sha="abc1234", round_num=1))
        self.assertTrue(validate_review_text(text, expected_sha="deadbeef", round_num=1, require_pass=True))
        self.assertEqual(validate_review_text(text, expected_sha="deadbeef", round_num=2), [])
        self.assertTrue(validate_review_text(text, expected_sha="deadbeef", round_num=3))

        bad_class = text.replace("try-except-in-tests", "invented-tag")
        self.assertTrue(validate_review_text(bad_class, expected_sha="deadbeef", round_num=1))

        missing_class = "sha: deadbeef\nverdict: CHƯA ĐẠT\n- Blocker: untagged blocker\n"
        self.assertTrue(validate_review_text(missing_class, expected_sha="deadbeef", round_num=1))
        self.assertEqual(infer_round(Path("feat-1-2.md"), None), 2)

    def test_required_skills_csv_passes_and_yaml_list_rejected(self):
        ok_review = (
            "sha: deadbeef1234\n"
            "verdict: CHƯA ĐẠT\n"
            "required_skills: receiving-code-review, systematic-debugging\n"
            "- Blocker: race condition\n"
            "  class: concurrency\n"
        )
        self.assertEqual(validate_review_text(ok_review, expected_sha="deadbeef", round_num=1), [])
        bad_review = ok_review.replace(
            "required_skills: receiving-code-review, systematic-debugging",
            "required_skills:\n  - receiving-code-review",
        )
        self.assertTrue(validate_review_text(bad_review, expected_sha="deadbeef", round_num=1))

    def test_allowed_classes_covers_code_hygiene_contract(self):
        self.assertTrue(set(CODE_HYGIENE.keys()) <= ALLOWED_CLASSES)


class RatchetReportTests(unittest.TestCase):
    def test_aggregates_counts_and_flags_pushdown_candidates(self):
        with TemporaryDirectory(prefix="harness-ratchet-") as tmp:
            reviews = Path(tmp)
            (reviews / "a-1.md").write_text("class: try-except-in-tests\n", encoding="utf-8")
            (reviews / "b-1.md").write_text("class: try-except-in-tests\n", encoding="utf-8")
            (reviews / "c-1.md").write_text("class: security\nseverity: high\n", encoding="utf-8")
            (reviews / "d-1.md").write_text("class: other\n", encoding="utf-8")
            report = scan_reviews(reviews, threshold=2)
            flagged = {entry["class"] for entry in report["pushdown_candidates"]}
            self.assertEqual(flagged, {"try-except-in-tests", "security"})

    def test_scan_logs_aggregates_friction_and_rework(self):
        with TemporaryDirectory(prefix="harness-ratchet-logs-") as tmp:
            logs = Path(tmp)
            (logs / "t1.md").write_text("friction: brief-ambiguous\nrework: 2\n", encoding="utf-8")
            (logs / "t2.md").write_text("friction: brief-ambiguous\nretries: 1\n", encoding="utf-8")
            (logs / "t3.md").write_text("friction: wrong-tier\nrework: 0\n", encoding="utf-8")
            report = scan_logs(logs, threshold=2)
            self.assertEqual(report["logs_scanned"], 3)
            self.assertEqual(report["total_rework_rounds"], 3)
            self.assertEqual(len(report["rework_tasks"]), 2)
            flagged = [entry["friction"] for entry in report["friction_candidates"]]
            self.assertEqual(flagged, ["brief-ambiguous"])

    def test_scan_experience_flags_stale_open_entries_only(self):
        with TemporaryDirectory(prefix="harness-ratchet-exp-") as tmp:
            exp = Path(tmp) / "experience.md"
            exp.write_text(
                "\n".join([
                    "- EXP-001 · checked: 2026-12-01 · status: open · fresh open",
                    "- EXP-002 · checked: 2026-10-01 · status: open · old open",
                    "- EXP-003 · checked: bad-date · status: open · invalid date",
                    "- EXP-004 · status: open · missing date",
                    "- EXP-005 · checked: 2026-09-01 · status: pushed-down(script) · already automated",
                ]) + "\n",
                encoding="utf-8",
            )
            report = scan_experience(exp, ttl_days=30, today=date(2026, 12, 15))
            self.assertEqual(report["entries_scanned"], 5)
            self.assertEqual(report["open_count"], 4)
            self.assertEqual(report["pushed_down_count"], 1)
            stale_ids = [item["id"] for item in report["stale_entries"]]
            self.assertEqual(stale_ids, ["EXP-002", "EXP-003", "EXP-004"])

    def test_cli_optional_logs_and_experience_json(self):
        with TemporaryDirectory(prefix="harness-ratchet-cli-") as tmp:
            base = Path(tmp)
            reviews = base / "reviews"
            logs = base / "logs"
            reviews.mkdir()
            logs.mkdir()
            (reviews / "a-1.md").write_text("class: other\n", encoding="utf-8")
            (logs / "t1.md").write_text("friction: missing-ref\nrework: 1\n", encoding="utf-8")
            exp = base / "experience.md"
            exp.write_text("- EXP-001 · checked: 2026-01-01 · status: open · stale\n", encoding="utf-8")

            out_default = io.StringIO()
            with patch("sys.stdout", out_default):
                rc = ratchet_main([str(reviews), "--format", "json"])
            self.assertEqual(rc, 0)
            default_data = json.loads(out_default.getvalue())
            self.assertNotIn("log_friction", default_data)
            self.assertNotIn("experience", default_data)

            out_full = io.StringIO()
            with patch("sys.stdout", out_full):
                rc = ratchet_main([
                    str(reviews), "--logs", str(logs), "--experience", str(exp), "--format", "json"
                ])
            self.assertEqual(rc, 0)
            full_data = json.loads(out_full.getvalue())
            self.assertIn("log_friction", full_data)
            self.assertIn("experience", full_data)
            self.assertEqual(full_data["log_friction"]["total_rework_rounds"], 1)
            self.assertEqual(full_data["experience"]["stale_entries"][0]["id"], "EXP-001")


if __name__ == "__main__":
    unittest.main()
