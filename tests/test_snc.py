"""Exhaustive verification of all 54 SNC inputs against docs/SKILL-ROUTING.md."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from harness_routing import get_tier

SKILL_ROUTING_DOC = Path(__file__).resolve().parents[1] / "docs" / "SKILL-ROUTING.md"


class SncRoutingTests(unittest.TestCase):
    def test_all_54_inputs_match_invariants_and_doc_table(self):
        text = SKILL_ROUTING_DOC.read_text(encoding="utf-8")
        # Confirm the documented SNC guard table mentions the canonical boundaries.
        self.assertRegex(text, r"\*\*0-1\*\* \(with `C = 0`\)\s*\|\s*`nhanh`")
        self.assertRegex(text, r"\*\*2-3\*\* \(with `C <= 1`\)\s*\|\s*`vừa`")
        self.assertRegex(text, r"\*\*4-6\*\*, `C = 2`, or `touches_hotspot: true`\s*\|\s*`mạnh`")

        counts = {"nhanh": 0, "vừa": 0, "mạnh": 0}
        for spread in (0, 1, 2):
            for novelty in (0, 1, 2):
                for centrality in (0, 1, 2):
                    for hotspot in (False, True):
                        tier = get_tier(spread, novelty, centrality, hotspot)
                        counts[tier] += 1
                        total = spread + novelty + centrality
                        if centrality == 2 or hotspot or total >= 4:
                            self.assertEqual(tier, "mạnh")
                        elif total <= 1 and centrality == 0:
                            self.assertEqual(tier, "nhanh")
                        else:
                            self.assertEqual(tier, "vừa")

        self.assertEqual(sum(counts.values()), 54)
        self.assertGreater(counts["nhanh"], 0)
        self.assertGreater(counts["vừa"], 0)
        self.assertGreater(counts["mạnh"], 0)


if __name__ == "__main__":
    unittest.main()
