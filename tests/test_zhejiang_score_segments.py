from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.db import Database
from scripts.import_zhejiang_score_segments import parse_score_segments, validate_rows


class ZhejiangScoreSegmentTests(unittest.TestCase):
    def test_parse_2025_pdf(self) -> None:
        source = Path("data/zhejiang/raw/2025一分一段表.pdf")
        if not source.exists():
            self.skipTest(f"official source file is not bundled: {source}")
        rows = parse_score_segments(source, 2025)
        by_score = {row["score"]: row for row in rows}
        self.assertGreater(len(rows), 300)
        self.assertEqual(by_score[693]["score_label"], "693↑")
        self.assertEqual(by_score[693]["same_score_count"], 343)
        self.assertEqual(by_score[693]["cumulative_count"], 343)
        self.assertEqual(by_score[665]["same_score_count"], 284)
        self.assertEqual(by_score[665]["cumulative_count"], 5194)
        self.assertEqual(by_score[494]["cumulative_count"], 180003)
        self.assertEqual(validate_rows(rows), [])

    def test_parse_2026_pdf(self) -> None:
        source = Path("data/zhejiang/raw/2026成绩分段表.pdf")
        if not source.exists():
            self.skipTest(f"official source file is not bundled: {source}")
        rows = parse_score_segments(source, 2026)
        by_score = {row["score"]: row for row in rows}
        self.assertEqual(len(rows), 428)
        self.assertEqual(by_score[693]["score_label"], "693↑")
        self.assertEqual(by_score[693]["same_score_count"], 392)
        self.assertEqual(by_score[693]["cumulative_count"], 392)
        self.assertEqual(by_score[665]["same_score_count"], 366)
        self.assertEqual(by_score[665]["cumulative_count"], 6108)
        self.assertEqual(by_score[598]["cumulative_count"], 57020)
        self.assertEqual(by_score[533]["cumulative_count"], 137663)
        self.assertEqual(by_score[494]["cumulative_count"], 184816)
        self.assertEqual(by_score[266]["cumulative_count"], 292753)
        self.assertEqual(validate_rows(rows), [])

    def test_database_rank_lookup_uses_nearest_lower_score(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db = Database(Path(tmpdir) / "test.db")
            db.upsert_zhejiang_score_segments(
                [
                    {
                        "year": 2025,
                        "province": "浙江",
                        "category": "普通类",
                        "score": 693,
                        "score_label": "693↑",
                        "same_score_count": 343,
                        "cumulative_count": 343,
                        "source_file": "2025一分一段表.pdf",
                        "source_url": "local:data/zhejiang/raw/2025一分一段表.pdf",
                        "verification_status": "verified_pdf_text",
                    },
                    {
                        "year": 2025,
                        "province": "浙江",
                        "category": "普通类",
                        "score": 665,
                        "score_label": "665",
                        "same_score_count": 284,
                        "cumulative_count": 5194,
                        "source_file": "2025一分一段表.pdf",
                        "source_url": "local:data/zhejiang/raw/2025一分一段表.pdf",
                        "verification_status": "verified_pdf_text",
                    },
                ]
            )
            result = db.zhejiang_rank_for_score(2025, 666)
            self.assertIsNotNone(result)
            assert result is not None
            self.assertEqual(result["rank"], 5194)
            self.assertEqual(result["source_tier"], "official")


if __name__ == "__main__":
    unittest.main()
