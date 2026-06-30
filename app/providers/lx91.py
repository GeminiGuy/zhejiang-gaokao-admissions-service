from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime
from typing import Any

import httpx

from ..db import Database
from ..models import CandidateSeed, HistoryRecord, RecommendationRequest


class ProviderError(RuntimeError):
    pass


class LX91Provider:
    """Free, unverified discovery provider.

    Provider-defined admission probabilities and employment metrics are never read.
    """

    source_url = "https://api.lx91.com/api-docs"

    def __init__(
        self,
        database: Database,
        base_url: str = "https://api.lx91.com",
        timeout: float = 12.0,
        cache_ttl: int = 86400,
    ) -> None:
        self.database = database
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.cache_ttl = cache_ttl

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        raw_key = json.dumps([path, payload], ensure_ascii=False, sort_keys=True)
        cache_key = hashlib.sha256(raw_key.encode()).hexdigest()
        cached = self.database.cache_get(cache_key, time.time())
        if cached is not None:
            return cached
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                response = await client.post(
                    f"{self.base_url}{path}",
                    json=payload,
                    headers={"User-Agent": "gaokao-volunteer-advisor/0.1"},
                )
                response.raise_for_status()
                result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"免费数据接口不可用: {exc}") from exc
        if result.get("code") != 200:
            raise ProviderError(result.get("message") or "免费数据接口返回失败")
        self.database.cache_set(cache_key, result, time.time() + self.cache_ttl)
        return result

    @staticmethod
    def _subject_type(request: RecommendationRequest) -> str:
        first = request.subjects[0]
        if first == "综合":
            return "综合"
        if request.exam_scheme == "文理":
            return "理科" if "理" in first else "文科"
        if request.exam_scheme == "3+3":
            return "综合"
        return "物理" if "物理" in request.subjects else "历史"

    async def rank_for_score(self, request: RecommendationRequest) -> dict[str, Any]:
        subject = self._subject_type(request)
        result = await self._post(
            "/api/v1/seating/list",
            {"province": request.province, "year": str(request.year), "km": subject},
        )
        data = result.get("data", {})
        rows = data.get("list", [])
        matched_rank = None
        for row in rows:
            score_text = str(row.get("score", ""))
            numbers = [int(value) for value in re.findall(r"\d+", score_text)]
            matches = score_text == str(request.score)
            if len(numbers) >= 2:
                low, high = min(numbers), max(numbers)
                matches = low <= request.score <= high
            if matches:
                matched_rank = _positive_int(row.get("total"))
                break
        total_candidates = max((_positive_int(row.get("total")) or 0 for row in rows), default=0)
        return {
            "rank": matched_rank,
            "total_candidates": total_candidates or None,
            "percentile": matched_rank / total_candidates if matched_rank and total_candidates else None,
            "source_url": self.source_url,
            "source_tier": "free_third_party",
            "verification_status": "unverified",
        }

    async def discover_candidates(self, request: RecommendationRequest, rank: int) -> list[CandidateSeed]:
        subject = self._subject_type(request)
        batch = "本科批"
        payload = {
            "province": request.province,
            "batch": batch,
            "rank_year": request.year - 1,
            "rank": rank,
            "score": request.score,
            "type": 1,
            "subject": subject,
            "xuanke": ",".join(request.subjects),
            "token": "",
        }
        try:
            result = await self._post("/api/v1/volunteer/smart-match", payload)
            groups = result.get("data", {}).get("zyb_data", {}).get("zybData", {})
            seeds = self._flatten_smart_match(groups)
            if seeds:
                return seeds
        except ProviderError:
            pass
        return await self._fallback_plans(request, subject, rank)

    def _flatten_smart_match(self, groups: dict[str, Any]) -> list[CandidateSeed]:
        seeds: dict[tuple[str, str], CandidateSeed] = {}
        for provider_tier in ("chong", "wen", "bao"):
            for school in groups.get(provider_tier, []) or []:
                for major in school.get("zyList", []) or []:
                    # Explicitly discard luqu_rate and provider_tier. Both are provider
                    # presentation fields, not evidence used by this service.
                    seed = CandidateSeed(
                        school_name=str(school.get("schoolName") or "").strip(),
                        major_name=str(major.get("zyName") or "").strip(),
                        batch="本科批",
                        selection_requirements=str(major.get("sg_name") or "") or None,
                        plan_count=_nonnegative_int(major.get("num")),
                        min_score=_positive_int(major.get("min")),
                        min_rank=_positive_int(major.get("min_section")),
                        school_nature=str(school.get("nature_name") or "") or None,
                        school_level=_school_level(school),
                        source_url=self.source_url,
                    )
                    if seed.school_name and seed.major_name:
                        seeds[(seed.school_name, seed.major_name)] = seed
        return list(seeds.values())

    async def _fallback_plans(
        self, request: RecommendationRequest, subject: str, rank: int
    ) -> list[CandidateSeed]:
        result = await self._post(
            "/api/v1/get-school-plan",
            {
                "year": str(request.year - 1),
                "province": request.province,
                "batch": "本科批",
                "page": 1,
                "limit": 100,
            },
        )
        rows = result.get("data", {}).get("list", [])
        seeds: list[CandidateSeed] = []
        for row in rows:
            min_score, min_rank, warning = _sanitize_score_rank(
                row.get("min"), row.get("average"), row.get("minSection")
            )
            if min_rank and not (rank * 0.4 <= min_rank <= rank * 2.0):
                continue
            if warning:
                min_rank = None
            seeds.append(
                CandidateSeed(
                    school_name=str(row.get("schoolName") or "").strip(),
                    major_name=str(row.get("spname") or "").strip(),
                    subject_type=str(row.get("kemu") or subject),
                    batch=str(row.get("batchName") or "本科批"),
                    selection_requirements=str(row.get("sgInfos") or "") or None,
                    plan_count=_nonnegative_int(row.get("num")),
                    min_score=min_score,
                    min_rank=min_rank,
                    tuition=_nonnegative_int(row.get("tuition")),
                    school_nature=str(row.get("natureName") or "") or None,
                    school_level=_school_level(row),
                    school_region=str(row.get("city") or "") or None,
                    source_url=self.source_url,
                )
            )
        return [seed for seed in seeds if seed.school_name and seed.major_name]

    async def history(
        self, request: RecommendationRequest, seed: CandidateSeed
    ) -> list[HistoryRecord]:
        subject = self._subject_type(request)
        result = await self._post(
            "/api/v1/historical-scores-list",
            {
                "year": "近五年",
                "province": request.province,
                "subject_type": subject,
                "keyword": seed.major_name,
                "school_name": seed.school_name,
                "page": 1,
                "limit": 50,
            },
        )
        rows = result.get("data", {}).get("list", [])
        records: list[HistoryRecord] = []
        for row in rows:
            year = _positive_int(row.get("year"))
            if year is None:
                continue
            min_score, min_rank, warning = _sanitize_score_rank(
                row.get("min"), row.get("average"), row.get("min_section")
            )
            warnings = [warning] if warning else []
            records.append(
                HistoryRecord(
                    year=year,
                    province=request.province,
                    school_name=str(row.get("school_name") or seed.school_name),
                    major_name=str(row.get("spname") or seed.major_name),
                    subject_type=str(row.get("subject_type") or subject),
                    batch=str(row.get("batch") or seed.batch or ""),
                    min_score=min_score,
                    avg_score=_positive_float(row.get("average")),
                    min_rank=None if warning else min_rank,
                    plan_count=_nonnegative_int(row.get("plan_num")),
                    admitted_count=None,
                    selection_requirements=str(row.get("sg_infos") or "") or None,
                    source_url=self.source_url,
                    source_title="LX91 免费高考数据接口",
                    source_tier="free_third_party",
                    verification_status="invalid" if warning else "unverified",
                    fetched_at=datetime.now(),
                    warnings=warnings,
                )
            )
        if not records and seed.min_rank:
            records.append(
                HistoryRecord(
                    year=request.year - 1,
                    province=request.province,
                    school_name=seed.school_name,
                    major_name=seed.major_name,
                    subject_type=subject,
                    batch=seed.batch,
                    min_score=seed.min_score,
                    min_rank=seed.min_rank,
                    plan_count=seed.plan_count,
                    admitted_count=None,
                    selection_requirements=seed.selection_requirements,
                    source_url=self.source_url,
                    source_title="LX91 免费高考数据接口",
                    source_tier="free_third_party",
                    verification_status="unverified",
                )
            )
        return records


def _positive_int(value: Any) -> int | None:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _nonnegative_int(value: Any) -> int | None:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _positive_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _sanitize_score_rank(min_value: Any, average_value: Any, rank_value: Any) -> tuple[int | None, int | None, str | None]:
    min_score = _positive_int(min_value)
    avg_score = _positive_float(average_value)
    rank = _positive_int(rank_value)
    if min_score is None and avg_score is not None and rank is not None:
        return None, None, "免费接口出现分数与位次疑似错列，已隔离该记录"
    if min_score and avg_score and avg_score < min_score:
        return None, None, "免费接口最低分高于平均分，已隔离该记录"
    return min_score, rank, None


def _school_level(row: dict[str, Any]) -> str | None:
    labels: list[str] = []
    explicit = row.get("schoolLevel") or row.get("level_name") or row.get("levelName")
    if explicit:
        labels.append(str(explicit))
    for keys, label in (
        (("f985", "is985"), "985"),
        (("f211", "is211"), "211"),
        (("dual_class", "dualClass", "is_double_first"), "双一流"),
    ):
        if any(str(row.get(key, "")).lower() in {"1", "true", "yes"} for key in keys):
            labels.append(label)
    return "、".join(dict.fromkeys(labels)) or None
