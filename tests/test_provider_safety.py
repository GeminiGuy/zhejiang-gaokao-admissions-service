from __future__ import annotations

import unittest

from app.providers.lx91 import _sanitize_score_rank


class ProviderSafetyTests(unittest.TestCase):
    def test_suspected_shifted_fields_are_quarantined(self) -> None:
        min_score, rank, warning = _sanitize_score_rank(0, 6500, 865)
        self.assertIsNone(min_score)
        self.assertIsNone(rank)
        self.assertIn("疑似错列", warning or "")

    def test_average_below_minimum_is_quarantined(self) -> None:
        min_score, rank, warning = _sanitize_score_rank(610, 600, 10000)
        self.assertIsNone(min_score)
        self.assertIsNone(rank)
        self.assertIn("最低分高于平均分", warning or "")


if __name__ == "__main__":
    unittest.main()
