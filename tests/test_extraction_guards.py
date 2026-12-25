import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import extract  # noqa: E402
import to_template  # noqa: E402


with open(os.path.join(HERE, "fixtures", "rab5_rab7_sentence.txt"), encoding="utf-8") as f:
    RAB_SENTENCE = f.read().strip()


def finding(readout, directness_class=1, directness_strength=3, effect="d = 2.8", p_value="0.02"):
    return {
        "description": f"RAB{readout} endosome marker levels in APOE4 versus APOE3 microglia",
        "quote": RAB_SENTENCE,
        "summary": f"(APOE4 genotype) -> (RAB{readout} endosome marker levels)",
        "direction": "neutral",
        "relevance": 0.7,
        "experimental_system": "primary mouse microglia",
        "directness_class": directness_class,
        "directness_strength": directness_strength,
        "effect_size": {"value": effect, "quote": RAB_SENTENCE},
        "p_value": {"value": p_value, "quote": RAB_SENTENCE},
        "sample_size": {"value": None, "quote": None},
    }


class MultiReadout(unittest.TestCase):
    def test_keeps_only_the_named_readout_segment(self):
        c = extract.clean_finding(finding("7"), RAB_SENTENCE)
        self.assertEqual(c["effect_size"]["value"], "d = 2.8")
        self.assertEqual(c["p_value"]["value"], "0.02")
        self.assertTrue(c["effect_size"]["quote"].startswith("RAB7:"))
        self.assertNotIn("RAB5:", c["effect_size"]["quote"])
        self.assertFalse(c["physician_review"])

    def test_rejects_neighbor_readout_numbers_and_marks_review(self):
        c = extract.clean_finding(finding("5"), RAB_SENTENCE)
        self.assertIsNone(c["effect_size"]["value"])  # 2.8 is t, not d, in RAB5
        self.assertIsNone(c["p_value"]["value"])      # p = 0.02 belongs to RAB7
        self.assertTrue(c["physician_review"])
        self.assertIn("readout_stat_mismatch", c["physician_review_reasons"])

    def test_unmatched_readout_drops_numbers_and_marks_review(self):
        f = finding("7")
        f["description"] = "Endosome markers changed in APOE4 versus APOE3 microglia"
        f["summary"] = "(APOE4 genotype) -> (changed endosome markers)"
        c = extract.clean_finding(f, RAB_SENTENCE)
        self.assertIsNone(c["effect_size"]["value"])
        self.assertIsNone(c["p_value"]["value"])
        self.assertTrue(c["physician_review"])
        self.assertIn("ambiguous_readout", c["physician_review_reasons"])
        row = to_template.build_rows("HYP", [{"pmid": "35031484", "findings": [c]}])[3]
        self.assertTrue(row[5].startswith(to_template.REVIEW_MARKER))

    def test_numerically_equivalent_but_not_verbatim_is_refused(self):
        self.assertIsNone(extract.verify_stat("effect_size", "d = 2.80", "RAB7: d = 2.8", RAB_SENTENCE))
        self.assertIsNone(extract.verify_stat("p_value", "0.020", "RAB7: p = 0.02", RAB_SENTENCE))


class DirectnessPair(unittest.TestCase):
    def test_class_one_weak_strength_is_flagged_and_visible_in_template(self):
        c = extract.clean_finding(finding("7", directness_class=1, directness_strength=4), RAB_SENTENCE)
        self.assertTrue(c["physician_review"])
        self.assertIn("inconsistent_directness_pair", c["physician_review_reasons"])
        paper = {"pmid": "35031484", "findings": [c]}
        row = to_template.build_rows("HYP", [paper])[3]
        self.assertTrue(row[5].startswith(to_template.REVIEW_MARKER))
        self.assertEqual(row[17:19], ["1", "4 weak"])
        # Export also catches the bad pair in older JSON without the new flag.
        legacy = dict(c)
        legacy.pop("physician_review")
        row = to_template.build_rows("HYP", [{"pmid": "35031484", "findings": [legacy]}])[3]
        self.assertTrue(row[5].startswith(to_template.REVIEW_MARKER))

    def test_class_four_cannot_be_marked_strongest_without_review(self):
        c = extract.clean_finding(finding("7", directness_class=4, directness_strength=2), RAB_SENTENCE)
        self.assertTrue(c["physician_review"])
        self.assertIn("inconsistent_directness_pair", c["physician_review_reasons"])


class FeedbackGateUpgrades(unittest.TestCase):
    def test_scientific_notation_p_value_verified(self):
        q = "demonstrating TFN uptake (1.5-fold higher; ****P = 6.8 × 10−5, Student's t test; n = 3)."
        self.assertEqual(extract.verify_stat("p_value", "6.8e-5", q, q), "6.8e-5")
        q_uni = "****p ≤ 0.0001 by ANOVA."
        self.assertEqual(extract.verify_stat("p_value", "<=0.0001", q_uni, q_uni, provenance="visual_only"), "<=0.0001")
        q_dot = "Significant difference (p < .05)."
        self.assertEqual(extract.verify_stat("p_value", "<0.05", q_dot, q_dot), "<0.05")
        q_bad_dot = "Not valid (p = 2.05)."
        self.assertIsNone(extract.verify_stat("p_value", "0.05", q_bad_dot, q_bad_dot))

    def test_spelled_out_sample_size_verified(self):
        q = "Averaged surface Apoer2 levels from four independent experiments are shown."
        self.assertEqual(extract.verify_stat("sample_size", "4", q, q), "4")
        q2 = "quantification of biological triplicates showing 50% reduction."
        self.assertEqual(extract.verify_stat("sample_size", "3", q2, q2), "3")
        q3 = "(N = 3, 30 to 40 cells quantified)."
        self.assertEqual(extract.verify_stat("sample_size", "30-40", q3, q3), "30-40")

    def test_cross_block_figure_legend_stats_verified(self):
        blocks = [
            {"loc": "Results", "kind": "text", "text": "ApoE4 strongly reduced surface Apoer2 expression (Fig. 1B)."},
            {"loc": "Fig. 1 legend", "kind": "legend", "text": "(B) Averaged surface Apoer2 levels from four independent experiments are shown. **P < 0.01."},
        ]
        f = {
            "description": "ApoE4 reduces surface Apoer2 in neurons.",
            "quote": "ApoE4 strongly reduced surface Apoer2 expression (Fig. 1B).",
            "summary": "(APOE4) -> (reduced surface Apoer2)",
            "direction": "supports",
            "relevance": 0.9,
            "experimental_system": "primary mouse neurons",
            "directness_class": 1,
            "directness_strength": 2,
            "effect_size": {"value": "qualitative", "quote": "strongly reduced surface Apoer2", "provenance": "printed_in_text"},
            "p_value": {"value": "<0.01", "quote": "**P < 0.01", "provenance": "visual_only"},
            "sample_size": {"value": "4", "quote": "four independent experiments", "provenance": "printed_in_text"},
        }
        c = extract.clean_ft_finding(f, blocks)
        self.assertIsNotNone(c)
        self.assertEqual(c["sample_size"]["value"], "4")
        self.assertEqual(c["p_value"]["value"], "<0.01")

    def test_adversarial_astra_regressions(self):
        # 1. Fail-closed: untagged Results quote cannot pull stats from an arbitrary legend
        blocks = [
            {"loc": "Results", "kind": "text", "text": "ApoE4 strongly reduced surface Apoer2 expression in neurons."},
            {"loc": "Fig. 1 legend", "kind": "legend", "text": "Averaged surface levels from four independent experiments (n = 4)."},
        ]
        f = {
            "description": "ApoE4 reduces surface Apoer2.",
            "quote": "ApoE4 strongly reduced surface Apoer2 expression in neurons.",
            "summary": "(APOE4) -> (reduced Apoer2)",
            "direction": "supports",
            "relevance": 0.8,
            "experimental_system": "mouse neurons",
            "directness_class": 2,
            "directness_strength": 3,
            "effect_size": {"value": "qualitative", "quote": "strongly reduced surface Apoer2", "provenance": "printed_in_text"},
            "p_value": {"value": None, "quote": None},
            "sample_size": {"value": "4", "quote": "n = 4", "provenance": "printed_in_text"},
        }
        c = extract.clean_ft_finding(f, blocks)
        self.assertIsNone(c["sample_size"]["value"])

        # 2. Fail-closed: Fig 3 finding cannot pull stats from Fig 4 legend
        blocks2 = [
            {"loc": "Results", "kind": "text", "text": "ApoE4 altered endosomes (Fig. 3B)."},
            {"loc": "Fig. 4 legend", "kind": "legend", "text": "Shown are n = 6 mice, P = 0.002."},
        ]
        f2 = dict(f, quote="ApoE4 altered endosomes (Fig. 3B).", location="Fig 3B",
                  effect_size={"value": "qualitative", "quote": "altered endosomes", "provenance": "printed_in_text"},
                  p_value={"value": "0.002", "quote": "P = 0.002", "provenance": "printed_in_text"},
                  sample_size={"value": "6", "quote": "n = 6", "provenance": "printed_in_text"})
        c2 = extract.clean_ft_finding(f2, blocks2)
        self.assertIsNone(c2["p_value"]["value"])
        self.assertIsNone(c2["sample_size"]["value"])

        # 3. Plain decimal p_value must NOT match scientific notation mantissa or percentage
        q_sci = "Difference was significant (P = 0.05 × 10^-3)."
        self.assertIsNone(extract.verify_stat("p_value", "0.05", q_sci, q_sci))
        q_pct = "Probability was P = 0.05% in the cohort."
        self.assertIsNone(extract.verify_stat("p_value", "0.05", q_pct, q_pct))
        q_gt1 = "Value P = 1.50 in test."
        self.assertIsNone(extract.verify_stat("p_value", "1.50", q_gt1, q_gt1))

        # 4. Scalar sample_size '3' must NOT match 'n = 3-5', 'n = 3,000', 'n = 3/4', or 'n = 3 × 10^3'
        q_rng = "Tested across n = 3-5 animals."
        self.assertIsNone(extract.verify_stat("sample_size", "3", q_rng, q_rng))
        q_sci_n = "Analyzed n = 3 × 10^3 cells."
        self.assertIsNone(extract.verify_stat("sample_size", "3", q_sci_n, q_sci_n))
        q_commas = "Analyzed n = 3,000 cells."
        self.assertIsNone(extract.verify_stat("sample_size", "3", q_commas, q_commas))
        q_slash = "Assayed n = 3/4 replicates."
        self.assertIsNone(extract.verify_stat("sample_size", "3", q_slash, q_slash))
        q_ext_rng = "Across n = 3-5-7 cohorts."
        self.assertIsNone(extract.verify_stat("sample_size", "3-5", q_ext_rng, q_ext_rng))
        q_suf_rng = "Quantified n = 3-5-7 cells."
        self.assertIsNone(extract.verify_stat("sample_size", "5-7", q_suf_rng, q_suf_rng))


if __name__ == "__main__":
    unittest.main()
