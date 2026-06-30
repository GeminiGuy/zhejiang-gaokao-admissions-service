from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.db import Database
from app.employment import EmploymentEvaluator
from app.interest import interest_score
from app import main as main_module
from app.main import zhejiang_detailed_history_rows
from app.models import (
    CandidateSeed,
    EmploymentEvidenceInput,
    HistoryRecord,
    OfficialAdmissionInput,
    RecommendationRequest,
)
from app.recommender import (
    Recommender,
    candidate_decision_tags,
    deduplicate_candidate_seeds,
    decision_sort_adjustment,
    effective_weights,
    eligible_candidate,
    infer_region_from_school_name,
    infer_exam_scheme,
    region_matches,
    score_line_context,
    subject_combination_error,
    tier_limits_for_request,
)


class FakeProvider:
    def __init__(
        self,
        seeds: list[CandidateSeed] | None = None,
        histories: dict[tuple[str, str], list[HistoryRecord]] | None = None,
    ) -> None:
        self.seeds = seeds or []
        self.histories = histories or {}
        self.history_calls: list[tuple[str, str]] = []

    async def rank_for_score(self, request: RecommendationRequest) -> dict:
        return {"rank": 8000, "verification_status": "fixture"}

    async def discover_candidates(
        self, request: RecommendationRequest, rank: int
    ) -> list[CandidateSeed]:
        return self.seeds

    async def history(
        self, request: RecommendationRequest, seed: CandidateSeed
    ) -> list[HistoryRecord]:
        self.history_calls.append((seed.school_name, seed.major_name))
        return self.histories.get((seed.school_name, seed.major_name), [])


def request_for(**updates) -> RecommendationRequest:
    payload = {
        "year": 2026,
        "province": "江苏",
        "exam_scheme": "3+1+2",
        "subjects": ["物理", "化学", "生物"],
        "score": 610,
        "rank": 8000,
        "interests": ["数理编程"],
    }
    payload.update(updates)
    return RecommendationRequest(**payload)


class RequestModelTests(unittest.TestCase):
    def test_default_candidate_pool_is_shaped_for_parallel_choices(self) -> None:
        self.assertEqual(request_for().per_tier, 30)
        self.assertEqual(tier_limits_for_request(request_for()), {"chong": 20, "wen": 30, "bao": 20})


def official_item(year: int, rank: int, plan: int = 10) -> OfficialAdmissionInput:
    return OfficialAdmissionInput(
        year=year,
        province="江苏",
        school_name="测试大学",
        major_name="计算机科学与技术",
        subject_type="物理类",
        batch="本科批",
        min_score=600 + year - 2021,
        min_rank=rank,
        plan_count=plan,
        admitted_count=plan - 1,
        selection_requirements="物理、化学",
        tuition=6000,
        school_nature="公办",
        school_region="江苏",
        source_url=f"https://jseea.example/{year}",
        source_title=f"江苏省教育考试院 {year} 投档数据",
    )


def zhejiang_official_item(year: int, rank: int, plan: int = 10) -> OfficialAdmissionInput:
    return official_item(year, rank, plan).model_copy(
        update={
            "province": "浙江",
            "subject_type": "综合",
            "batch": "普通类平行录取",
        }
    )


def insert_zhejiang_plan(
    db: Database,
    *,
    school_name: str = "测试大学(杭州)",
    school_base_name: str = "测试大学",
    major_name: str = "计算机科学与技术",
    degree_level: str = "本科",
    selection_requirements: str = "物理 & 化学",
    plan_count: int | None = 12,
    tuition: int | None = 6000,
) -> None:
    with db.connection() as conn:
        conn.execute(
            """
            INSERT INTO zhejiang_plans (
                year, province, school_code, school_name, school_base_name, school_name_raw,
                major_code, major_name, degree_level, selection_requirements,
                plan_count, duration, tuition, source_file, source_url,
                verification_status, data_note, created_at
            ) VALUES (
                2026, '浙江', '0001', ?, ?, ?, '001', ?, ?, ?,
                ?, '4', ?, '2026浙江招生计划（普通类）.xlsx',
                'local:data/zhejiang/raw/2026浙江招生计划（普通类）.xlsx',
                'verified_plan_xlsx', '计划人数不等同于实际录取人数', '2026-06-25T00:00:00+00:00'
            )
            """,
            (
                school_name,
                school_base_name,
                school_name,
                major_name,
                degree_level,
                selection_requirements,
                plan_count,
                tuition,
            ),
        )


def insert_zhejiang_admission(
    db: Database,
    *,
    year: int = 2025,
    school_name: str = "浙江理工大学",
    school_code: str = "0001",
    major_code: str = "001",
    major_name: str = "启新卓越实验班(先进材料创新班)",
    min_score: int = 619,
    min_rank: int = 32846,
    plan_count: int = 15,
    admitted_count: int = 15,
) -> None:
    with db.connection() as conn:
        conn.execute(
            """
            INSERT INTO zhejiang_admissions (
                year, school_code, school_name, school_name_raw, major_code, major_name,
                first_stage_plan_count, first_stage_min_score, first_stage_min_rank,
                second_stage_plan_count, second_stage_min_score, second_stage_min_rank,
                plan_count_for_trend, admitted_count, duration, avg_score,
                selection_requirements, annual_source_file, annual_page, annual_match_status,
                final_min_score, final_min_rank, source_url, source_first_url, source_second_url,
                verification_status, data_note
            ) VALUES (
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?,
                NULL, NULL, NULL,
                ?, ?, '4', NULL,
                '物理 & 化学', '浙江省普通类专业录取明细.pdf', 1, 'matched',
                ?, ?, 'zjzs.net/official', 'zjzs.net/first', 'zjzs.net/second',
                'verified', '官方年度明细'
            )
            """,
            (
                year,
                school_code,
                school_name,
                school_name,
                major_code,
                major_name,
                plan_count,
                min_score,
                min_rank,
                plan_count,
                admitted_count,
                min_score,
                min_rank,
            ),
        )


def unverified_history(year: int, rank: int, plan: int = 10) -> HistoryRecord:
    return HistoryRecord(
        year=year,
        province="江苏",
        school_name="测试大学",
        major_name="计算机科学与技术",
        subject_type="物理类",
        batch="本科批",
        min_score=600,
        min_rank=rank,
        plan_count=plan,
        source_url="https://api.lx91.com/api-docs",
        source_title="免费第三方数据",
        source_tier="free_third_party",
        verification_status="unverified",
    )


class RecommendationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tempdir.name) / "test.db")

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    async def test_verified_five_year_history_can_be_bao(self) -> None:
        self.db.add_official_admissions(
            [official_item(year, rank) for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])]
        )
        result = await Recommender(self.db, FakeProvider()).recommend(request_for())
        self.assertIn("strategy_summary", result)
        self.assertEqual(len(result["tiers"]["bao"]), 1)
        candidate = result["tiers"]["bao"][0]
        self.assertIn("decision_tags", candidate)
        self.assertIn("caution_tags", candidate)
        self.assertEqual(candidate["verification_status"], "verified")
        self.assertEqual(len(candidate["recent_history"]), 5)
        self.assertEqual(candidate["recent_history"][0]["plan_count"], 10)
        self.assertEqual(candidate["recent_history"][0]["admitted_count"], 9)

    async def test_explicit_interests_filter_zero_match_candidates_from_tiers(self) -> None:
        rows = []
        for year, computer_rank, audit_rank in zip(
            range(2021, 2026),
            [9000, 9500, 10000, 10500, 11000],
            [16000, 16500, 17000, 17500, 18000],
        ):
            rows.append(official_item(year, computer_rank))
            rows.append(
                official_item(year, audit_rank).model_copy(
                    update={
                        "major_name": "审计学",
                        "major_code": "002",
                        "selection_requirements": "不限",
                    }
                )
            )
        self.db.add_official_admissions(rows)

        result = await Recommender(self.db, FakeProvider()).recommend(
            request_for(interests=["数理编程"])
        )
        recommended = [
            candidate["major_name"]
            for candidates in result["tiers"].values()
            for candidate in candidates
        ]

        self.assertIn("计算机科学与技术", recommended)
        self.assertNotIn("审计学", recommended)
        self.assertIn("专业不匹配候选", " ".join(result["data_quality"]["warnings"]))

    async def test_empty_interests_do_not_apply_interest_filter(self) -> None:
        self.db.add_official_admissions(
            [
                official_item(year, rank).model_copy(
                    update={
                        "major_name": "审计学",
                        "major_code": "002",
                        "selection_requirements": "不限",
                    }
                )
                for year, rank in zip(range(2021, 2026), [16000, 16500, 17000, 17500, 18000])
            ]
        )

        result = await Recommender(self.db, FakeProvider()).recommend(request_for(interests=[]))
        recommended = [
            candidate["major_name"]
            for candidates in result["tiers"].values()
            for candidate in candidates
        ]

        self.assertIn("审计学", recommended)

    def test_avoid_coop_program_excludes_declared_coop_candidate(self) -> None:
        coop_seed = CandidateSeed(
            school_name="测试大学",
            major_name="软件工程(中外合作办学)",
            selection_requirements="物理、化学",
            tuition=69000,
            source_url="local:test",
        )
        high_tuition_regular_seed = CandidateSeed(
            school_name="测试大学",
            major_name="软件工程",
            selection_requirements="物理、化学",
            tuition=50000,
            source_url="local:test",
        )
        req = request_for(preferences={"coop_program": "avoid"})

        self.assertFalse(eligible_candidate(req, coop_seed)[0])
        self.assertTrue(eligible_candidate(req, high_tuition_regular_seed)[0])

    async def test_high_support_overseas_path_marks_coop_as_channel(self) -> None:
        self.db.add_official_admissions(
            [
                zhejiang_official_item(year, rank).model_copy(update={"major_name": "软件工程"})
                for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])
            ]
        )
        insert_zhejiang_plan(
            self.db,
            major_name="软件工程(中外合作办学)(要求高考外语成绩不低于100分。全英文授课)",
            tuition=60000,
        )
        result = await Recommender(self.db, FakeProvider()).recommend(
            request_for(
                province="浙江",
                exam_scheme="3+3",
                subjects=["物理", "化学", "生物"],
                preferences={
                    "family_support": "high_support",
                    "decision_mode": "overseas_path",
                    "education_goal": "overseas_grad",
                    "coop_program": "preferred",
                },
            )
        )
        candidate = result["tiers"]["bao"][0]
        self.assertIn("花钱换通道", candidate["decision_tags"])
        self.assertIn("英语与自驱力核验", candidate["caution_tags"])

    async def test_budget_sensitive_employment_first_marks_high_tuition_caution(self) -> None:
        self.db.add_official_admissions(
            [
                zhejiang_official_item(year, rank).model_copy(update={"major_name": "计算机科学与技术"})
                for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])
            ]
        )
        insert_zhejiang_plan(
            self.db,
            major_name="计算机科学与技术(中外合作办学)",
            tuition=50000,
        )
        result = await Recommender(self.db, FakeProvider()).recommend(
            request_for(
                province="浙江",
                exam_scheme="3+3",
                subjects=["物理", "化学", "生物"],
                preferences={
                    "family_support": "budget_sensitive",
                    "decision_mode": "employment_first",
                },
            )
        )
        candidate = result["tiers"]["bao"][0]
        self.assertIn("就业硬通货", candidate["decision_tags"])
        self.assertIn("高学费压力", candidate["caution_tags"])

    async def test_unverified_free_data_cannot_be_bao(self) -> None:
        seed = CandidateSeed(
            school_name="测试大学",
            major_name="计算机科学与技术",
            selection_requirements="物理、化学",
            source_url="https://api.lx91.com/api-docs",
        )
        history = [unverified_history(year, rank) for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])]
        provider = FakeProvider([seed], {(seed.school_name, seed.major_name): history})
        result = await Recommender(self.db, provider).recommend(request_for())
        self.assertEqual(result["tiers"]["bao"], [])
        self.assertEqual(result["tiers"]["wen"][0]["tier"], "wen")
        self.assertIn("已从保底降为稳妥", " ".join(result["tiers"]["wen"][0]["risks"]))

    async def test_plan_shrink_over_twenty_percent_prevents_bao(self) -> None:
        plans = {2021: 10, 2022: 10, 2023: 10, 2024: 10, 2025: 5}
        self.db.add_official_admissions(
            [official_item(year, rank, plans[year]) for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])]
        )
        result = await Recommender(self.db, FakeProvider()).recommend(request_for())
        self.assertEqual(result["tiers"]["bao"], [])
        self.assertEqual(result["tiers"]["wen"][0]["plan_trend"], "缩减")

    async def test_fewer_than_three_years_never_enters_tier(self) -> None:
        self.db.add_official_admissions([official_item(2024, 9000), official_item(2025, 9500)])
        result = await Recommender(self.db, FakeProvider()).recommend(request_for())
        self.assertFalse(any(result["tiers"].values()))

    async def test_current_year_is_not_mixed_into_historical_window(self) -> None:
        rows = [official_item(2024, 9000), official_item(2025, 9500), official_item(2026, 10000)]
        self.db.add_official_admissions(rows)
        result = await Recommender(self.db, FakeProvider()).recommend(request_for())
        self.assertFalse(any(result["tiers"].values()))

    async def test_zhejiang_2026_requires_current_year_plan(self) -> None:
        self.db.add_official_admissions(
            [zhejiang_official_item(year, rank) for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])]
        )
        result = await Recommender(self.db, FakeProvider()).recommend(
            request_for(province="浙江", exam_scheme="3+3", subjects=["物理", "化学", "地理"])
        )
        self.assertFalse(any(result["tiers"].values()))
        self.assertIn("尚未导入当年招生计划", " ".join(result["data_quality"]["warnings"]))

    async def test_zhejiang_2026_plan_hard_gate_and_hydration(self) -> None:
        self.db.add_official_admissions(
            [zhejiang_official_item(year, rank) for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])]
        )
        insert_zhejiang_plan(
            self.db,
            school_name="测试大学(杭州)",
            school_base_name="测试大学",
            major_name="计算机科学与技术[卓越工程师班]",
            plan_count=6,
        )
        result = await Recommender(self.db, FakeProvider()).recommend(
            request_for(province="浙江", exam_scheme="3+3", subjects=["物理", "化学", "地理"])
        )
        candidate = result["tiers"]["wen"][0]
        self.assertEqual(candidate["school_name"], "测试大学(杭州)")
        self.assertEqual(candidate["major_name"], "计算机科学与技术[卓越工程师班]")
        self.assertEqual(candidate["latest_plan_count"], 6)
        self.assertEqual(candidate["current_year_plan"]["plan_count"], 6)
        self.assertEqual(candidate["degree_level"], "本科")
        self.assertEqual(candidate["current_year_plan"]["degree_level"], "本科")
        self.assertEqual(candidate["school_region"], "杭州")
        self.assertEqual(candidate["current_year_plan"]["school_region"], "杭州")
        self.assertIn("已核验当年浙江招生计划", " ".join(candidate["reasons"]))
        self.assertTrue(any(source["tier"] == "official_plan" for source in candidate["sources"]))

    async def test_zhejiang_2026_plan_subject_mismatch_is_excluded(self) -> None:
        self.db.add_official_admissions(
            [zhejiang_official_item(year, rank) for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])]
        )
        insert_zhejiang_plan(self.db, selection_requirements="物理 & 化学")
        result = await Recommender(self.db, FakeProvider()).recommend(
            request_for(province="浙江", exam_scheme="3+3", subjects=["物理", "生物", "地理"])
        )
        self.assertFalse(any(result["tiers"].values()))
        self.assertIn("选科不符", " ".join(result["data_quality"]["warnings"]))

    async def test_region_preference_filters_current_year_plan_city(self) -> None:
        self.db.add_official_admissions(
            [zhejiang_official_item(year, rank) for year, rank in zip(range(2021, 2026), [9000, 9500, 10000, 10500, 11000])]
        )
        insert_zhejiang_plan(self.db, school_name="测试大学(杭州)", school_base_name="测试大学")
        result = await Recommender(self.db, FakeProvider()).recommend(
            request_for(
                province="浙江",
                exam_scheme="3+3",
                subjects=["物理", "化学", "地理"],
                preferences={"regions": ["成都"]},
            )
        )
        self.assertFalse(any(result["tiers"].values()))

    async def test_zhejiang_history_matches_decorated_current_plan_school_name(self) -> None:
        rows = [
            zhejiang_official_item(2025, 61049, 74).model_copy(
                update={
                    "school_name": "温州大学",
                    "major_name": "计算机科学与技术",
                    "min_score": 592,
                    "admitted_count": 74,
                    "selection_requirements": "物理 & 化学",
                }
            ),
            zhejiang_official_item(2024, 63224, 74).model_copy(
                update={
                    "school_name": "温州大学",
                    "major_name": "计算机科学与技术",
                    "min_score": 591,
                    "admitted_count": 74,
                    "selection_requirements": "物理 & 化学",
                }
            ),
            zhejiang_official_item(2023, 55216, 81).model_copy(
                update={
                    "school_name": "温州大学",
                    "major_name": "计算机科学与技术",
                    "min_score": 597,
                    "admitted_count": 81,
                    "selection_requirements": "物理",
                }
            ),
            zhejiang_official_item(2022, 56372, 75).model_copy(
                update={
                    "school_name": "温州大学(省市共建重点高校)",
                    "major_name": "计算机科学与技术",
                    "min_score": 592,
                }
            ),
            zhejiang_official_item(2021, 57298, 52).model_copy(
                update={
                    "school_name": "温州大学(省市共建重点高校)",
                    "major_name": "计算机科学与技术",
                    "min_score": 586,
                }
            ),
        ]
        self.db.add_official_admissions(rows)
        records = self.db.official_history(
            "浙江",
            "温州大学(省市共建重点高校)(温州)",
            "计算机科学与技术",
            2021,
        )
        by_year = {record.year: record for record in records}

        self.assertEqual(sorted(by_year, reverse=True), [2025, 2024, 2023, 2022, 2021])
        self.assertEqual(by_year[2025].min_rank, 61049)
        self.assertEqual(by_year[2024].min_rank, 63224)
        self.assertEqual(by_year[2023].min_rank, 55216)

    async def test_evidence_drawer_prefers_zhejiang_detail_for_decorated_plan_major(self) -> None:
        insert_zhejiang_admission(
            self.db,
            major_name="启新卓越实验班(数智经管创新班)",
            min_score=624,
            min_rank=28415,
            major_code="004",
        )
        insert_zhejiang_admission(
            self.db,
            major_name="启新卓越实验班(先进材料创新班)",
            min_score=619,
            min_rank=32846,
            major_code="002",
        )
        insert_zhejiang_admission(
            self.db,
            year=2024,
            major_name="启新卓越实验班",
            min_score=627,
            min_rank=27746,
            plan_count=20,
            admitted_count=20,
            major_code="001",
        )
        rows = zhejiang_detailed_history_rows(
            self.db,
            school_name="浙江理工大学(省重点建设高校)(杭州)",
            major_name="启新卓越实验班(先进材料创新班)(下沙校区。含材料科学与工程、高分子材料与工程专业,分流时在上述专业中任选)",
            current_year=2026,
        )

        self.assertEqual(rows[0]["year"], 2025)
        self.assertEqual(rows[0]["min_score"], 619)
        self.assertEqual(rows[0]["min_rank"], 32846)
        self.assertEqual(rows[0]["admitted_count"], 15)
        self.assertEqual(rows[0]["verification_status"], "verified")

    async def test_evidence_drawer_does_not_mix_base_major_when_specific_track_has_three_years(self) -> None:
        for year, score, rank, code in [
            (2025, 620, 31459, "032"),
            (2024, 625, 29055, "037"),
            (2023, 635, 21951, "040"),
        ]:
            insert_zhejiang_admission(
                self.db,
                year=year,
                school_name="浙江工商大学",
                major_name="经济统计学(拔尖人才创新班)",
                min_score=score,
                min_rank=rank,
                plan_count=20,
                admitted_count=20,
                major_code=code,
            )
        for year, score, rank in [(2022, 626, 23256), (2021, 620, 24773)]:
            insert_zhejiang_admission(
                self.db,
                year=year,
                school_name="浙江工商大学",
                major_name="经济统计学",
                min_score=score,
                min_rank=rank,
                plan_count=48,
                admitted_count=48,
                major_code="003",
            )
        rows = zhejiang_detailed_history_rows(
            self.db,
            school_name="浙江工商大学(省重点建设高校)(杭州)",
            major_name="经济统计学(拔尖人才创新班)(下沙校区)",
            current_year=2026,
        )

        self.assertEqual([row["year"] for row in rows], [2025, 2024, 2023])
        self.assertTrue(all(row["major_name"] == "经济统计学(拔尖人才创新班)" for row in rows))

    async def test_specific_track_does_not_fallback_to_base_major_history(self) -> None:
        insert_zhejiang_admission(
            self.db,
            year=2025,
            school_name="浙江大学",
            school_code="0001",
            major_code="051",
            major_name="工科试验班(智能制造与机器人创新班)",
            min_score=688,
            min_rank=650,
            plan_count=4,
            admitted_count=9,
        )
        for year, score, rank, plan in [
            (2024, 678, 2830, 404),
            (2023, 677, 2757, 394),
            (2022, 664, 3275, 394),
            (2021, 659, 4180, 533),
        ]:
            insert_zhejiang_admission(
                self.db,
                year=year,
                school_name="浙江大学",
                school_code="0001",
                major_code="010",
                major_name="工科试验班",
                min_score=score,
                min_rank=rank,
                plan_count=plan,
                admitted_count=plan,
            )
        rows = zhejiang_detailed_history_rows(
            self.db,
            school_name="浙江大学(“双一流”建设高校)(杭州)",
            major_name="工科试验班(智能制造与机器人创新班)(含机械工程专业)",
            current_year=2026,
        )

        self.assertEqual([row["year"] for row in rows], [2025])
        self.assertEqual(rows[0]["major_name"], "工科试验班(智能制造与机器人创新班)")

    async def test_refresh_evidence_replaces_cached_base_history_for_specific_track(self) -> None:
        insert_zhejiang_admission(
            self.db,
            year=2025,
            school_name="浙江大学",
            school_code="0001",
            major_code="051",
            major_name="工科试验班(智能制造与机器人创新班)",
            min_score=688,
            min_rank=650,
            plan_count=4,
            admitted_count=9,
        )
        for year, score, rank, plan in [
            (2024, 678, 2830, 404),
            (2023, 677, 2757, 394),
            (2022, 664, 3275, 394),
            (2021, 659, 4180, 533),
        ]:
            insert_zhejiang_admission(
                self.db,
                year=year,
                school_name="浙江大学",
                school_code="0001",
                major_code="010",
                major_name="工科试验班",
                min_score=score,
                min_rank=rank,
                plan_count=plan,
                admitted_count=plan,
            )
        payload = {
            "school_name": "浙江大学(“双一流”建设高校)(杭州)",
            "major_name": "工科试验班(智能制造与机器人创新班)(含机械工程专业)",
            "history_school_name": "浙江大学",
            "history_major_name": "工科试验班",
            "current_year_plan": {
                "year": 2026,
                "major_name": "工科试验班(智能制造与机器人创新班)(含机械工程专业)",
            },
            "history": [
                {"year": 2025, "min_rank": 650, "verification_status": "verified"},
                {"year": 2024, "min_rank": 2830, "verification_status": "verified"},
                {"year": 2023, "min_rank": 2757, "verification_status": "verified"},
                {"year": 2022, "min_rank": 3275, "verification_status": "verified"},
                {"year": 2021, "min_rank": 4180, "verification_status": "verified"},
            ],
            "calculation": {
                "strictest_rank": 650,
                "median_rank": 2830,
                "easiest_rank": 4180,
            },
        }
        original_database = main_module.database
        try:
            main_module.database = self.db
            self.assertTrue(main_module.refresh_evidence_history(payload))
        finally:
            main_module.database = original_database

        self.assertEqual([row["year"] for row in payload["history"]], [2025])
        self.assertEqual(payload["history"][0]["major_name"], "工科试验班(智能制造与机器人创新班)")
        self.assertEqual(payload["calculation"]["strictest_rank"], 650)
        self.assertEqual(payload["calculation"]["median_rank"], 650.0)
        self.assertEqual(payload["calculation"]["easiest_rank"], 650)

    async def test_zhejiang_recommendation_prefers_detail_history_over_lx91(self) -> None:
        for year, major_name, score, rank, plan, admitted, code in [
            (2025, "法学", 636, 18877, 150, 150, "013"),
            (2024, "法学类", 638, 19660, 167, 167, "012"),
            (2023, "法学类", 635, 22007, 157, 157, "007"),
            (2022, "法学类", 629, 21092, 161, 161, "008"),
            (2021, "法学类", 625, 20976, 154, 154, "011"),
        ]:
            insert_zhejiang_admission(
                self.db,
                year=year,
                school_name="宁波大学",
                school_code="0005",
                major_code=code,
                major_name=major_name,
                min_score=score,
                min_rank=rank,
                plan_count=plan,
                admitted_count=admitted,
            )
        insert_zhejiang_plan(
            self.db,
            school_name="宁波大学(“双一流”建设高校)(省重点建设高校)(宁波)",
            school_base_name="宁波大学",
            major_name="法学",
            selection_requirements="不限",
            plan_count=155,
        )
        seed = CandidateSeed(
            school_name="宁波大学",
            major_name="法学",
            source_url="https://api.lx91.com/api-docs",
        )
        provider = FakeProvider([seed], {(seed.school_name, seed.major_name): [unverified_history(2025, 99999)]})
        result = await Recommender(self.db, provider).recommend(
            request_for(
                province="浙江",
                exam_scheme="3+3",
                subjects=["物理", "化学", "生物"],
                rank=21293,
                interests=[],
            )
        )

        candidate = result["tiers"]["chong"][0]
        self.assertEqual(provider.history_calls, [])
        self.assertEqual(candidate["recent_history"][0]["min_rank"], 18877)
        self.assertTrue(all(source["tier"] != "free_third_party" for source in candidate["sources"]))

    async def test_zhejiang_recommendation_falls_back_to_history_major_for_campus_plan_name(self) -> None:
        for year, score, rank, plan, code in [
            (2025, 610, 41515, 119, "013"),
            (2024, 613, 40436, 90, "012"),
            (2023, 603, 49214, 88, "007"),
            (2022, 596, 52849, 88, "008"),
            (2021, 591, 51807, 91, "011"),
        ]:
            insert_zhejiang_admission(
                self.db,
                year=year,
                school_name="浙江农林大学",
                school_code="0011",
                major_code=code,
                major_name="法学",
                min_score=score,
                min_rank=rank,
                plan_count=plan,
                admitted_count=plan,
            )
        insert_zhejiang_plan(
            self.db,
            school_name="浙江农林大学(省重点建设高校)(杭州)",
            school_base_name="浙江农林大学",
            major_name="法学(衣锦校区)",
            selection_requirements="不限",
            plan_count=120,
        )
        seed = CandidateSeed(
            school_name="浙江农林大学",
            major_name="法学",
            source_url="https://api.lx91.com/api-docs",
        )
        provider = FakeProvider([seed], {(seed.school_name, seed.major_name): [unverified_history(2025, 99999)]})
        result = await Recommender(self.db, provider).recommend(
            request_for(
                province="浙江",
                exam_scheme="3+3",
                subjects=["历史", "政治", "地理"],
                rank=49901,
                interests=["法律公共事务"],
            )
        )

        candidate = result["tiers"]["chong"][0]
        evidence = self.db.candidate_evidence(candidate["candidate_id"])
        self.assertEqual(provider.history_calls, [])
        self.assertEqual(candidate["major_name"], "法学(衣锦校区)")
        self.assertEqual(evidence["history"][0]["major_name"], "法学")
        self.assertEqual(candidate["recent_history"][0]["min_rank"], 41515)
        self.assertIn("普通类专业录取明细", candidate["sources"][1]["title"])

    async def test_zhejiang_admissions_query_supports_year_range(self) -> None:
        for year, score, rank in [(2025, 636, 18877), (2024, 638, 19660), (2023, 635, 22007), (2022, 629, 21092)]:
            insert_zhejiang_admission(
                self.db,
                year=year,
                school_name="宁波大学",
                school_code="0005",
                major_code=str(year),
                major_name="法学类" if year < 2025 else "法学",
                min_score=score,
                min_rank=rank,
                plan_count=100,
                admitted_count=100,
            )

        total, rows = self.db.query_zhejiang_admissions(
            year_from=2023,
            year_to=2025,
            school_name="宁波大学",
            major_name="法学",
        )

        self.assertEqual(total, 3)
        self.assertEqual([row["year"] for row in rows], [2025, 2024, 2023])


class RuleTests(unittest.TestCase):
    def test_exam_scheme_transition_years(self) -> None:
        self.assertEqual(infer_exam_scheme("江苏", 2020), "文理")
        self.assertEqual(infer_exam_scheme("江苏", 2021), "3+1+2")
        self.assertEqual(infer_exam_scheme("北京", 2020), "3+3")
        self.assertEqual(infer_exam_scheme("河南", 2024), "文理")
        self.assertEqual(infer_exam_scheme("河南", 2025), "3+1+2")

    def test_selection_mismatch_is_excluded(self) -> None:
        seed = CandidateSeed(
            school_name="医科大学",
            major_name="临床医学",
            selection_requirements="物理、化学均须选考",
            source_url="https://example.edu",
        )
        allowed, reason = eligible_candidate(
            request_for(subjects=["物理", "生物", "地理"]), seed
        )
        self.assertFalse(allowed)
        self.assertIn("选科不符", reason or "")

    def test_complete_subject_combinations_are_required(self) -> None:
        self.assertIsNone(subject_combination_error("文理", ["理科"]))
        self.assertIsNone(subject_combination_error("3+1+2", ["物理", "化学", "生物"]))
        self.assertIsNone(subject_combination_error("3+3", ["化学", "生物", "地理"]))
        self.assertIsNotNone(subject_combination_error("文理", ["物理"]))
        self.assertIsNotNone(subject_combination_error("3+1+2", ["物理", "历史", "化学"]))
        self.assertIsNotNone(subject_combination_error("3+3", ["化学", "生物"]))

    def test_or_selection_accepts_either_subject(self) -> None:
        seed = CandidateSeed(
            school_name="测试大学",
            major_name="材料类",
            selection_requirements="物理或化学",
            source_url="https://example.edu",
        )
        allowed, _ = eligible_candidate(
            request_for(subjects=["物理", "生物", "地理"]), seed
        )
        self.assertTrue(allowed)

    def test_infer_region_from_parenthesized_school_name(self) -> None:
        self.assertEqual(infer_region_from_school_name("电子科技大学(沙河校区)(“双一流”建设高校)(成都)"), "成都")
        self.assertEqual(infer_region_from_school_name("浙江大学(“双一流”建设高校)(杭州)"), "杭州")
        self.assertEqual(infer_region_from_school_name("上海交通大学(“双一流”建设高校)(上海)"), "上海")

    def test_region_matches_city_or_school_name(self) -> None:
        seed = CandidateSeed(
            school_name="电子科技大学(“双一流”建设高校)(成都)",
            major_name="电子信息类",
            school_region="成都",
            source_url="local:test",
        )
        self.assertTrue(region_matches(seed, ["成都"]))
        self.assertFalse(region_matches(seed, ["上海"]))

    def test_public_only_excludes_private_or_independent_school_names(self) -> None:
        private_seed = CandidateSeed(
            school_name="温州商学院(温州)(民办学校)",
            major_name="新闻传播学类",
            selection_requirements="不限",
            source_url="local:test",
        )
        independent_seed = CandidateSeed(
            school_name="南京工业大学浦江学院(南京)(独立学院)",
            major_name="酒店管理",
            selection_requirements="不限",
            source_url="local:test",
        )
        public_seed = CandidateSeed(
            school_name="浙江工业大学(杭州)",
            major_name="法学",
            selection_requirements="不限",
            source_url="local:test",
        )
        req = request_for(preferences={"public_only": True})

        self.assertFalse(eligible_candidate(req, private_seed)[0])
        self.assertFalse(eligible_candidate(req, independent_seed)[0])
        self.assertTrue(eligible_candidate(req, public_seed)[0])

    def test_undergraduate_only_excludes_specialist_candidates(self) -> None:
        specialist_seed = CandidateSeed(
            school_name="浙江金融职业学院(杭州)",
            major_name="大数据与会计",
            degree_level="专科",
            selection_requirements="不限",
            source_url="local:test",
        )
        undergraduate_seed = CandidateSeed(
            school_name="浙江工业大学(杭州)",
            major_name="法学",
            degree_level="本科",
            selection_requirements="不限",
            source_url="local:test",
        )
        req = request_for(preferences={"undergraduate_only": True})

        self.assertFalse(eligible_candidate(req, specialist_seed)[0])
        self.assertTrue(eligible_candidate(req, undergraduate_seed)[0])

    def test_zhejiang_2026_score_line_context(self) -> None:
        context = score_line_context("浙江", 2026, 641)
        self.assertIsNotNone(context)
        assert context is not None
        self.assertEqual(context["first_stage"], 494)
        self.assertEqual(context["second_stage"], 266)
        self.assertEqual(context["special_type_control"], 594)
        self.assertEqual(context["distance"]["special_type_control"], 47)
        self.assertEqual(context["distance"]["first_stage"], 147)
        self.assertEqual(context["position_label"], "高于特殊类型招生控制线")

    def test_weight_degradation(self) -> None:
        self.assertEqual(effective_weights(80, 100), {"admission": 0.5, "interest": 0.25, "employment": 0.25})
        self.assertEqual(effective_weights(None, 100), {"admission": 0.65, "interest": 0.0, "employment": 0.35})
        self.assertEqual(effective_weights(80, None), {"admission": 0.67, "interest": 0.33, "employment": 0.0})
        self.assertEqual(effective_weights(None, None), {"admission": 1.0, "interest": 0.0, "employment": 0.0})

    def test_interest_no_match_scores_zero_when_interests_given(self) -> None:
        value, matches = interest_score("工商管理类", ["数理编程", "机械动手"])
        self.assertEqual(value, 0.0)
        self.assertEqual(matches, [])

    def test_electronic_information_matches_electronic_communication_interest(self) -> None:
        value, matches = interest_score("电子信息类(信息与通信)", ["数理编程", "电子通信", "机械动手"])
        self.assertGreater(value or 0, 0)
        self.assertIn("电子通信", matches)
        self.assertNotIn("机械动手", matches)

    def test_electronic_communication_interest_does_not_pull_mechanical_majors(self) -> None:
        for major_name in [
            "机械工程",
            "工程力学",
            "机械类(含机械设计制造及其自动化、车辆工程、机械电子工程专业)",
        ]:
            with self.subTest(major_name=major_name):
                value, matches = interest_score(major_name, ["数理编程", "电子通信"])
                self.assertEqual(value, 0.0)
                self.assertEqual(matches, [])

    def test_physics_remote_sensing_is_separate_from_programming_interest(self) -> None:
        value, matches = interest_score(
            "应用物理学(半导体和电子科技)(第一学年结束后可分流至应用物理学、电子科学与技术专业)",
            ["数理编程", "电子通信"],
        )
        self.assertEqual(value, 0.0)
        self.assertEqual(matches, [])

        value, matches = interest_score(
            "应用物理学(半导体和电子科技)(第一学年结束后可分流至应用物理学、电子科学与技术专业)",
            ["物理遥感"],
        )
        self.assertGreater(value or 0, 0)
        self.assertEqual(matches, ["物理遥感"])

    def test_deduplicate_candidate_seeds_keeps_first_rank_ordered_seed(self) -> None:
        first = CandidateSeed(
            school_name="华北电力大学(北京)(北京)",
            major_name="自动化",
            selection_requirements="物理 & 化学",
            school_region="北京",
            current_year_plan_year=2026,
            current_year_plan_count=5,
            current_year_plan_source_url="local:plan",
            min_rank=12113,
            source_url="local:first",
        )
        duplicate = first.model_copy(update={"min_rank": 13481, "source_url": "local:duplicate"})

        result = deduplicate_candidate_seeds([first, duplicate])

        self.assertEqual(result, [first])

    def test_interest_matching_does_not_treat_business_data_as_technical(self) -> None:
        cases = [
            "电子商务",
            "工商管理类[含工商管理(商务分析)、市场营销(大数据营销)、会计学(大数据会计)、财务管理(智能财务)专业]",
        ]
        for major_name in cases:
            with self.subTest(major_name=major_name):
                value, matches = interest_score(major_name, ["数理编程", "机械动手"])
                self.assertEqual(value, 0.0)
                self.assertEqual(matches, [])

    def test_2026_plan_core_technical_majors_match_interest_tags(self) -> None:
        cases = [
            ("计算机科学与技术", "数理编程"),
            ("软件工程", "数理编程"),
            ("人工智能", "数理编程"),
            ("数据科学与大数据技术", "数理编程"),
            ("信息安全", "数理编程"),
            ("网络工程", "数理编程"),
            ("物联网工程", "数理编程"),
            ("数字媒体技术", "数理编程"),
            ("信息与计算科学", "数理编程"),
            ("电子信息工程", "电子通信"),
            ("通信工程", "电子通信"),
            ("微电子科学与工程", "电子通信"),
            ("集成电路设计与集成系统", "电子通信"),
            ("自动化", "机械动手"),
            ("机器人工程", "机械动手"),
            ("机械设计制造及其自动化", "机械动手"),
            ("电气工程及其自动化", "机械动手"),
        ]
        for major_name, expected in cases:
            with self.subTest(major_name=major_name):
                _, matches = interest_score(major_name, ["数理编程", "电子通信", "机械动手"])
                self.assertIn(expected, matches)

    def test_2026_plan_common_majors_match_interest_tags(self) -> None:
        cases = [
            ("物联网工程", "数理编程"),
            ("网络工程(卓工超豪示范班)", "数理编程"),
            ("机电一体化技术", "机械动手"),
            ("土木工程", "机械动手"),
            ("审计学", "经济商业"),
            ("日语", "语言写作"),
            ("园林", "环境户外"),
            ("针灸推拿学", "实验医学"),
        ]
        for major_name, expected in cases:
            with self.subTest(major_name=major_name):
                _, matches = interest_score(
                    major_name,
                    ["数理编程", "机械动手", "经济商业", "语言写作", "环境户外", "实验医学"],
                )
                self.assertIn(expected, matches)

    def test_school_brand_first_adjustment_stays_as_same_tier_signal(self) -> None:
        prefs = request_for(preferences={"decision_mode": "school_brand_first"}).preferences
        strong = {"tier": "wen", "composite_score": 60, "decision_tags": ["学校层次"], "caution_tags": []}
        weak_shell = {"tier": "wen", "composite_score": 60, "decision_tags": ["学校层次"], "caution_tags": ["名校壳子风险"]}

        self.assertGreater(decision_sort_adjustment(strong, prefs), 0)
        self.assertLess(decision_sort_adjustment(weak_shell, prefs), decision_sort_adjustment(strong, prefs))
        self.assertEqual(strong["tier"], "wen")
        self.assertEqual(weak_shell["tier"], "wen")

    def test_safe_risk_preference_adds_caution_for_small_plan_and_chong(self) -> None:
        prefs = request_for(preferences={"risk_preference": "safe"}).preferences
        seed = CandidateSeed(
            school_name="测试大学(杭州)",
            major_name="电子信息工程",
            current_year_plan_count=1,
            source_url="local:test",
        )
        _, cautions = candidate_decision_tags(
            seed=seed,
            tier="chong",
            volatility="高",
            plan={"shrunk_over_20_percent": True},
            employment={"label": "证据不足", "warning": "就业证据不足"},
            matched_interests=["机械动手"],
            verified=True,
            preferences=prefs,
        )

        self.assertIn("小计划风险", cautions)
        self.assertIn("计划缩减", cautions)
        self.assertIn("高波动", cautions)
        self.assertIn("稳健策略不宜重仓", cautions)


class EmploymentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tempdir.name) / "employment.db")
        self.evaluator = EmploymentEvaluator(self.db)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def _evidence(self, url: str) -> EmploymentEvidenceInput:
        return EmploymentEvidenceInput(
            major_name="计算机科学与技术",
            year=2025,
            direction="positive",
            indicator_type="job_demand",
            scope="national",
            source_url=url,
            source_title="公开招聘年度报告",
            source_quality="recruitment_report",
            value_text="岗位需求连续增长",
        )

    def test_one_source_is_insufficient_and_not_scored(self) -> None:
        self.db.add_employment_evidence([self._evidence("https://source-a.example")])
        result = self.evaluator.evaluate("计算机科学与技术", 2026)
        self.assertEqual(result["label"], "证据不足")
        self.assertIsNone(result["score"])

    def test_two_independent_sources_can_mark_rising(self) -> None:
        self.db.add_employment_evidence(
            [self._evidence("https://source-a.example"), self._evidence("https://source-b.example")]
        )
        result = self.evaluator.evaluate("计算机科学与技术", 2026)
        self.assertEqual(result["label"], "上升")
        self.assertEqual(result["evidence_count"], 2)

    def test_query_variants_of_same_url_are_one_source(self) -> None:
        second = self._evidence("https://source-a.example/report#page=2").model_copy(
            update={"indicator_type": "salary"}
        )
        self.db.add_employment_evidence(
            [
                self._evidence("https://source-a.example/report?download=1"),
                second,
            ]
        )
        result = self.evaluator.evaluate("计算机科学与技术", 2026)
        self.assertEqual(result["label"], "证据不足")
        self.assertEqual(result["evidence_count"], 1)


if __name__ == "__main__":
    unittest.main()
