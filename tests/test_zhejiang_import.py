from __future__ import annotations

import unittest

from scripts.import_zhejiang_admissions import (
    annual_score_rank_matches,
    normalize_major_key,
    parse_annual_major_line,
    plausible_admitted_count,
)


class ZhejiangAnnualImportTests(unittest.TestCase):
    def test_parse_annual_major_line(self) -> None:
        parsed = parse_annual_major_line(
            "理科试验班（ 生命、环境、化学与地学） 物理 ＆ 化学 １３７ ４ ６６９ ６６７ ４６０１"
        )
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["admitted_count"], 137)
        self.assertEqual(parsed["duration"], "4")
        self.assertEqual(parsed["avg_score"], 669)
        self.assertEqual(parsed["selection_requirements"], "物理 & 化学")
        self.assertEqual(parsed["tail_numbers"], [667, 4601])

    def test_parse_technical_subject_combination(self) -> None:
        parsed = parse_annual_major_line("数字经济 物理 & 地理 & 技术 1 4 529 529 138191")
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["selection_requirements"], "物理 & 地理 & 技术")

    def test_score_rank_match_is_pair_based(self) -> None:
        row = {"final_min_score": 670, "final_min_rank": 3526}
        annual = {"tail_numbers": [670, 3526]}
        self.assertTrue(annual_score_rank_matches(row, annual))
        annual["tail_numbers"] = [670, 9999, 3526]
        self.assertFalse(annual_score_rank_matches(row, annual))

    def test_major_key_normalizes_pdf_spacing(self) -> None:
        self.assertEqual(
            normalize_major_key("法学（ 双学士学位项目）"),
            normalize_major_key("法学(双学士学位项目)"),
        )

    def test_implausible_ocr_admitted_count_is_dropped(self) -> None:
        row = {"plan_count_for_trend": 3}
        self.assertEqual(plausible_admitted_count(row, 7), 7)
        self.assertIsNone(plausible_admitted_count(row, 28))


if __name__ == "__main__":
    unittest.main()
