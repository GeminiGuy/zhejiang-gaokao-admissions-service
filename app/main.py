from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from statistics import median
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import Database, base_school_name
from .employment import EmploymentEvaluator
from .models import (
    CandidateSeed,
    EmploymentEvidenceInput,
    OfficialAdmissionInput,
    RecommendationRequest,
)
from .providers.lx91 import LX91Provider, ProviderError
from .recommender import Recommender


ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("GAOKAO_DB_PATH", ROOT / "data" / "gaokao.db"))
FRONTEND_DIST = ROOT / "frontend" / "dist"
database = Database(DB_PATH)
provider = LX91Provider(database, base_url=os.getenv("LX91_BASE_URL", "https://api.lx91.com"))
recommender = Recommender(database, provider)
employment = EmploymentEvaluator(database)

app = FastAPI(
    title="高考志愿参考服务",
    version="0.1.0",
    description="零付费、证据可追溯的高考志愿参考接口",
)

if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def web_app_index():
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return {
        "message": "前端尚未构建。请进入 frontend 执行 npm install && npm run build，或开发时访问 Vite 服务 http://127.0.0.1:5173/。"
    }


@app.post("/v1/recommendations")
async def recommendations(request: RecommendationRequest) -> dict:
    return await recommender.recommend(request)


@app.get("/v1/admissions")
async def admissions(
    province: str,
    school_name: str,
    major_name: str,
    year: int = Query(default=2026, ge=2018),
    subject: str = "综合",
) -> dict:
    official = database.official_history(province, school_name, major_name, year - 5)
    seed = CandidateSeed(
        school_name=school_name,
        major_name=major_name,
        source_url=provider.source_url,
    )
    request = RecommendationRequest(
        year=year,
        province=province,
        exam_scheme="3+3" if subject == "综合" else None,
        subjects=[subject],
        score=1,
        rank=1,
    )
    try:
        external = await provider.history(request, seed)
    except ProviderError as exc:
        external = []
        provider_warning = str(exc)
    else:
        provider_warning = None
    by_year = {
        record.year: record
        for record in external
        if year - 5 <= record.year < year
    }
    for record in official:
        if year - 5 <= record.year < year:
            by_year[record.year] = record
    return {
        "records": [record.model_dump(mode="json") for record in sorted(by_year.values(), key=lambda x: x.year, reverse=True)],
        "warning": provider_warning,
    }


@app.get("/v1/enrollment")
async def enrollment(
    province: str,
    school_name: str,
    major_name: str,
    year: int = Query(default=2026, ge=2018),
    subject: str = "综合",
) -> dict:
    result = await admissions(province, school_name, major_name, year, subject)
    return {
        "records": [
            {
                "year": record["year"],
                "plan_count": record["plan_count"],
                "admitted_count": record["admitted_count"],
                "source_url": record["source_url"],
                "verification_status": record["verification_status"],
            }
            for record in result["records"]
        ],
        "warning": result["warning"],
    }


@app.get("/v1/major-trends")
def major_trends(major_name: str, year: int = Query(default=2026, ge=2018)) -> dict:
    return employment.evaluate(major_name, year)


@app.get("/v1/evidence/{candidate_id}")
def evidence(candidate_id: str) -> dict:
    payload = database.candidate_evidence(candidate_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="未找到该候选项的证据快照")
    if refresh_evidence_history(payload):
        database.save_candidate_evidence(candidate_id, payload)
    return payload


def refresh_evidence_history(payload: dict) -> bool:
    """Refresh cached evidence with the latest official history rows.

    Candidate evidence is intentionally cached because it contains a full
    explainability snapshot.  Zhejiang annual PDF imports can later improve
    historical rows, so the drawer should prefer current official records over
    an older snapshot when it is opened.
    """

    school_name = payload.get("history_school_name") or payload.get("school_name")
    major_name = payload.get("history_major_name") or payload.get("major_name")
    if not school_name or not major_name:
        return False

    current_year_plan = payload.get("current_year_plan") or {}
    plan_major_name = current_year_plan.get("major_name")
    current_year = current_year_plan.get("year")
    if not isinstance(current_year, int):
        years = [item.get("year") for item in payload.get("history", []) if isinstance(item.get("year"), int)]
        current_year = max(years, default=2026) + 1

    official = database.official_history("浙江", school_name, major_name, current_year - 5)
    zhejiang_official: list[dict] = []
    detail_major_names = unique_nonempty([
        plan_major_name if isinstance(plan_major_name, str) else "",
        major_name,
    ])
    for detail_major_name in detail_major_names:
        zhejiang_official = zhejiang_detailed_history_rows(
            database,
            school_name=school_name,
            major_name=detail_major_name,
            current_year=current_year,
        )
        if zhejiang_official:
            break
    if not official and not zhejiang_official:
        return False

    if zhejiang_official:
        existing = {row["year"]: row for row in zhejiang_official}
    else:
        existing = {
            item.get("year"): item
            for item in payload.get("history", [])
            if isinstance(item, dict) and isinstance(item.get("year"), int)
        }
        for record in official:
            existing[record.year] = record.model_dump(mode="json")
    refreshed = [
        item
        for item in sorted(existing.values(), key=lambda row: row.get("year", 0), reverse=True)
        if current_year - 5 <= item.get("year", 0) < current_year
    ]
    payload["history"] = refreshed

    ranks = [
        item["min_rank"]
        for item in refreshed
        if item.get("min_rank") and item.get("verification_status") != "invalid"
    ]
    if ranks and isinstance(payload.get("calculation"), dict):
        payload["calculation"]["strictest_rank"] = min(ranks)
        payload["calculation"]["median_rank"] = float(median(ranks))
        payload["calculation"]["easiest_rank"] = max(ranks)
    return True


def zhejiang_detailed_history_rows(
    db: Database,
    *,
    school_name: str,
    major_name: str,
    current_year: int,
) -> list[dict]:
    """Return official Zhejiang annual-detail rows matching a cached candidate.

    Recommendation snapshots may store decorated 2026 plan names, while the
    annual录取明细 often stores a shorter historical major name.  Use guarded
    fuzzy queries, then keep only rows whose normalized school and major names
    still match the cached candidate.
    """

    strict_rows_by_year: dict[int, dict] = {}
    broad_rows_by_year: dict[int, dict] = {}
    for school_query in school_history_queries(school_name):
        for major_query in major_history_queries(major_name):
            _, rows = db.query_zhejiang_admissions(
                school_name=school_query,
                major_name=major_query,
                limit=1000,
            )
            for row in rows:
                year = row.get("year")
                if not isinstance(year, int) or not (current_year - 5 <= year < current_year):
                    continue
                if not zhejiang_history_row_matches(row, school_name, major_name):
                    continue
                converted = zhejiang_admission_row_to_history(row)
                bucket = strict_rows_by_year if zhejiang_history_row_is_strict(row, major_name) else broad_rows_by_year
                previous = bucket.get(year)
                if previous is None or history_specificity(converted, major_name) > history_specificity(previous, major_name):
                    bucket[year] = converted
    rows_by_year = strict_rows_by_year if specific_major_name(major_name) else {**broad_rows_by_year, **strict_rows_by_year}
    return [rows_by_year[year] for year in sorted(rows_by_year, reverse=True)]


def school_history_queries(value: str) -> list[str]:
    return unique_nonempty([value, base_school_name(value)])


def major_history_queries(value: str) -> list[str]:
    normalized = normalize_lookup_name(value)
    first_paren = specific_major_name(normalized)
    base = re.sub(r"[\(（\[].*?$", "", value).strip()
    return unique_nonempty([value, normalized, first_paren, base])


def zhejiang_history_row_matches(row: dict, school_name: str, major_name: str) -> bool:
    row_school = base_school_name(str(row.get("school_name") or ""))
    target_school = base_school_name(school_name)
    if row_school != target_school:
        return False

    row_major = normalize_lookup_name(str(row.get("major_name") or ""))
    target_major = normalize_lookup_name(major_name)
    strict_target = specific_major_name(target_major)
    if strict_target:
        return bool(row_major and row_major == strict_target)
    return bool(
        row_major
        and target_major
        and (row_major == target_major or target_major.startswith(row_major) or row_major.startswith(target_major))
    )


def zhejiang_history_row_is_strict(row: dict, major_name: str) -> bool:
    row_major = normalize_lookup_name(str(row.get("major_name") or ""))
    target_major = normalize_lookup_name(major_name)
    strict_target = specific_major_name(target_major)
    return bool(
        row_major
        and strict_target
        and (
            row_major == strict_target
            or (target_major.startswith(row_major) and row_major.count("(") >= strict_target.count("("))
        )
    )


def zhejiang_admission_row_to_history(row: dict) -> dict:
    year = row.get("year")
    return {
        "year": year,
        "province": "浙江",
        "school_name": row.get("school_name"),
        "major_name": row.get("major_name"),
        "subject_type": "综合",
        "batch": "普通类平行录取",
        "min_score": row.get("min_score"),
        "min_rank": row.get("min_rank"),
        "plan_count": row.get("plan_count"),
        "admitted_count": row.get("admitted_count"),
        "avg_score": row.get("avg_score"),
        "max_score": None,
        "selection_requirements": row.get("selection_requirements"),
        "tuition": None,
        "source_url": row.get("source_url") or row.get("source_first_url") or "local:data/zhejiang",
        "source_title": f"浙江省教育考试院 {year}年普通类专业录取明细",
        "source_tier": "official",
        "verification_status": row.get("verification_status") or "verified",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "warnings": [],
    }


def normalize_lookup_name(value: str) -> str:
    normalized = value.replace("（", "(").replace("）", ")").replace("【", "[").replace("】", "]")
    normalized = re.sub(r"\s+", "", normalized)
    normalized = normalized.replace("[", "(").replace("]", ")")
    return normalized


def specific_major_name(value: str) -> str:
    normalized = normalize_lookup_name(value)
    match = re.match(r"^([^()]+\(.*?\))", normalized)
    return match.group(1) if match else ""


def unique_nonempty(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        item = value.strip()
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def history_specificity(row: dict, target_major_name: str) -> int:
    row_major = normalize_lookup_name(str(row.get("major_name") or ""))
    target = normalize_lookup_name(target_major_name)
    if row_major == target:
        return 10_000
    if target.startswith(row_major):
        return len(row_major)
    if row_major.startswith(target):
        return len(target)
    return 0


@app.get("/v1/coverage")
def coverage() -> dict:
    return {
        "official_records": database.coverage(),
        "zhejiang_detailed_records": database.zhejiang_coverage(),
        "zhejiang_plan_records": database.zhejiang_plan_coverage(),
        "zhejiang_score_segments": database.zhejiang_score_segment_coverage(),
    }


@app.get("/v1/zhejiang-admissions")
def zhejiang_admissions(
    year: int | None = Query(default=None, ge=2021, le=2025),
    year_from: int | None = Query(default=None, ge=2021, le=2025),
    year_to: int | None = Query(default=None, ge=2021, le=2025),
    school_name: str | None = None,
    major_name: str | None = None,
    school_code: str | None = None,
    major_code: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> dict:
    if year is not None and (year_from is not None or year_to is not None):
        raise HTTPException(status_code=400, detail="year 与 year_from/year_to 不能同时使用")
    if year_from is not None and year_to is not None and year_from > year_to:
        raise HTTPException(status_code=400, detail="year_from 不能大于 year_to")
    total, records = database.query_zhejiang_admissions(
        year=year,
        year_from=year_from,
        year_to=year_to,
        school_name=school_name,
        major_name=major_name,
        school_code=school_code,
        major_code=major_code,
        limit=limit,
        offset=offset,
    )
    return {"total": total, "records": records, "limit": limit, "offset": offset}


@app.get("/v1/zhejiang-plans")
def zhejiang_plans(
    year: int | None = Query(default=None, ge=2021, le=2100),
    school_name: str | None = None,
    major_name: str | None = None,
    school_code: str | None = None,
    major_code: str | None = None,
    degree_level: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> dict:
    total, records = database.query_zhejiang_plans(
        year=year,
        school_name=school_name,
        major_name=major_name,
        school_code=school_code,
        major_code=major_code,
        degree_level=degree_level,
        limit=limit,
        offset=offset,
    )
    return {"total": total, "records": records, "limit": limit, "offset": offset}


@app.post("/v1/employment-evidence")
def add_employment_evidence(items: list[EmploymentEvidenceInput]) -> dict:
    return {"accepted": database.add_employment_evidence(items)}


@app.post("/v1/official-admissions")
def add_official_admissions(items: list[OfficialAdmissionInput]) -> dict:
    return {"accepted": database.add_official_admissions(items)}


@app.get("/{full_path:path}", include_in_schema=False)
def web_app_fallback(full_path: str):
    reserved_roots = ("v1/", "docs", "redoc", "openapi.json", "health")
    if full_path.startswith(reserved_roots):
        raise HTTPException(status_code=404, detail="Not found")
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="前端尚未构建")
