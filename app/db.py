from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .models import CandidateSeed, EmploymentEvidenceInput, HistoryRecord, OfficialAdmissionInput


def base_school_name(value: str) -> str:
    return re.sub(r"[\(（].*?$", "", value.strip()).strip() or value.strip()


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _initialize(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS employment_evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    major_name TEXT NOT NULL,
                    year INTEGER NOT NULL,
                    direction TEXT NOT NULL,
                    indicator_type TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    source_title TEXT NOT NULL,
                    source_quality TEXT NOT NULL,
                    value_text TEXT NOT NULL,
                    published_at TEXT,
                    metric_name TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(major_name, year, indicator_type, source_url)
                );

                CREATE TABLE IF NOT EXISTS official_admissions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    year INTEGER NOT NULL,
                    province TEXT NOT NULL,
                    school_name TEXT NOT NULL,
                    major_name TEXT NOT NULL,
                    subject_type TEXT NOT NULL,
                    batch TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    source_title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(year, province, school_name, major_name, subject_type, batch)
                );

                CREATE TABLE IF NOT EXISTS candidate_evidence (
                    candidate_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    expires_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS zhejiang_admissions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    year INTEGER NOT NULL,
                    school_code TEXT NOT NULL,
                    school_name TEXT NOT NULL,
                    school_name_raw TEXT NOT NULL,
                    major_code TEXT NOT NULL,
                    major_name TEXT NOT NULL,
                    first_stage_plan_count INTEGER,
                    first_stage_min_score INTEGER,
                    first_stage_min_rank INTEGER,
                    second_stage_plan_count INTEGER,
                    second_stage_min_score INTEGER,
                    second_stage_min_rank INTEGER,
                    plan_count_for_trend INTEGER,
                    admitted_count INTEGER,
                    duration TEXT,
                    avg_score INTEGER,
                    selection_requirements TEXT,
                    annual_source_file TEXT,
                    annual_page INTEGER,
                    annual_match_status TEXT NOT NULL DEFAULT 'not_available',
                    final_min_score INTEGER,
                    final_min_rank INTEGER,
                    source_url TEXT NOT NULL,
                    source_first_url TEXT NOT NULL,
                    source_second_url TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    data_note TEXT NOT NULL,
                    UNIQUE(year, school_code, major_code, school_name, major_name)
                );

                CREATE INDEX IF NOT EXISTS idx_zhejiang_year_school
                ON zhejiang_admissions(year, school_name);

                CREATE INDEX IF NOT EXISTS idx_zhejiang_major
                ON zhejiang_admissions(major_name);

                CREATE TABLE IF NOT EXISTS zhejiang_plans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    year INTEGER NOT NULL,
                    province TEXT NOT NULL,
                    school_code TEXT NOT NULL,
                    school_name TEXT NOT NULL,
                    school_base_name TEXT NOT NULL,
                    school_name_raw TEXT NOT NULL,
                    major_code TEXT NOT NULL,
                    major_name TEXT NOT NULL,
                    degree_level TEXT NOT NULL,
                    selection_requirements TEXT,
                    plan_count INTEGER,
                    duration TEXT,
                    tuition INTEGER,
                    source_file TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    data_note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(year, province, school_code, major_code, school_name_raw, major_name)
                );

                CREATE INDEX IF NOT EXISTS idx_zhejiang_plans_year_school
                ON zhejiang_plans(year, school_name);

                CREATE INDEX IF NOT EXISTS idx_zhejiang_plans_base_school
                ON zhejiang_plans(year, school_base_name);

                CREATE INDEX IF NOT EXISTS idx_zhejiang_plans_major
                ON zhejiang_plans(major_name);

                CREATE TABLE IF NOT EXISTS zhejiang_score_segments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    year INTEGER NOT NULL,
                    province TEXT NOT NULL,
                    category TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    score_label TEXT NOT NULL,
                    same_score_count INTEGER,
                    cumulative_count INTEGER NOT NULL,
                    source_file TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(year, province, category, score)
                );

                CREATE INDEX IF NOT EXISTS idx_zhejiang_score_segments_lookup
                ON zhejiang_score_segments(year, province, category, score);
                """
            )
            existing_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(zhejiang_admissions)").fetchall()
            }
            for name, definition in (
                ("admitted_count", "INTEGER"),
                ("duration", "TEXT"),
                ("avg_score", "INTEGER"),
                ("selection_requirements", "TEXT"),
                ("annual_source_file", "TEXT"),
                ("annual_page", "INTEGER"),
                ("annual_match_status", "TEXT NOT NULL DEFAULT 'not_available'"),
            ):
                if name not in existing_columns:
                    conn.execute(f"ALTER TABLE zhejiang_admissions ADD COLUMN {name} {definition}")
            plan_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(zhejiang_plans)").fetchall()
            }
            if "school_base_name" not in plan_columns:
                conn.execute("ALTER TABLE zhejiang_plans ADD COLUMN school_base_name TEXT NOT NULL DEFAULT ''")

    def upsert_zhejiang_score_segments(self, rows: list[dict[str, Any]]) -> int:
        now = datetime.now(timezone.utc).isoformat()
        count = 0
        with self.connection() as conn:
            for row in rows:
                result = conn.execute(
                    """
                    INSERT INTO zhejiang_score_segments (
                        year, province, category, score, score_label,
                        same_score_count, cumulative_count, source_file,
                        source_url, verification_status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(year, province, category, score)
                    DO UPDATE SET score_label=excluded.score_label,
                                  same_score_count=excluded.same_score_count,
                                  cumulative_count=excluded.cumulative_count,
                                  source_file=excluded.source_file,
                                  source_url=excluded.source_url,
                                  verification_status=excluded.verification_status,
                                  created_at=excluded.created_at
                    """,
                    (
                        row["year"],
                        row["province"],
                        row["category"],
                        row["score"],
                        row["score_label"],
                        row.get("same_score_count"),
                        row["cumulative_count"],
                        row["source_file"],
                        row["source_url"],
                        row["verification_status"],
                        now,
                    ),
                )
                count += max(result.rowcount, 0)
        return count

    def zhejiang_rank_for_score(
        self, year: int, score: int, province: str = "浙江", category: str = "普通类"
    ) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT *
                FROM zhejiang_score_segments
                WHERE year = ? AND province = ? AND category = ? AND score <= ?
                ORDER BY score DESC
                LIMIT 1
                """,
                (year, province, category, score),
            ).fetchone()
            total = conn.execute(
                """
                SELECT MAX(cumulative_count)
                FROM zhejiang_score_segments
                WHERE year = ? AND province = ? AND category = ?
                """,
                (year, province, category),
            ).fetchone()[0]
        if row is None:
            return None
        data = dict(row)
        rank = int(data["cumulative_count"])
        return {
            "rank": rank,
            "same_score_count": data["same_score_count"],
            "score_label": data["score_label"],
            "total_candidates": int(total) if total else None,
            "percentile": rank / int(total) if total else None,
            "source_url": data["source_url"],
            "source_title": f"{year}年浙江省普通高校招生成绩分数段表",
            "source_tier": "official",
            "verification_status": data["verification_status"],
        }

    def zhejiang_score_segment_coverage(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT year, province, category,
                       COUNT(*) AS records,
                       MAX(score) AS max_score,
                       MIN(score) AS min_score,
                       MAX(cumulative_count) AS total_candidates
                FROM zhejiang_score_segments
                GROUP BY year, province, category
                ORDER BY province, year DESC, category
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def add_employment_evidence(self, items: list[EmploymentEvidenceInput]) -> int:
        now = datetime.now(timezone.utc).isoformat()
        count = 0
        with self.connection() as conn:
            for item in items:
                result = conn.execute(
                    """
                    INSERT INTO employment_evidence (
                        major_name, year, direction, indicator_type, scope,
                        source_url, source_title, source_quality, value_text,
                        published_at, metric_name, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(major_name, year, indicator_type, source_url)
                    DO UPDATE SET direction=excluded.direction,
                                  scope=excluded.scope,
                                  source_title=excluded.source_title,
                                  source_quality=excluded.source_quality,
                                  value_text=excluded.value_text,
                                  published_at=excluded.published_at,
                                  metric_name=excluded.metric_name
                    """,
                    (
                        item.major_name,
                        item.year,
                        item.direction,
                        item.indicator_type,
                        item.scope,
                        item.source_url,
                        item.source_title,
                        item.source_quality,
                        item.value_text,
                        item.published_at.isoformat() if item.published_at else None,
                        item.metric_name,
                        now,
                    ),
                )
                count += max(result.rowcount, 0)
        return count

    def employment_evidence(self, major_name: str, since_year: int) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM employment_evidence
                WHERE year >= ? AND (major_name = ? OR ? LIKE '%' || major_name || '%'
                                     OR major_name LIKE '%' || ? || '%')
                ORDER BY year DESC, source_quality ASC
                """,
                (since_year, major_name, major_name, major_name),
            ).fetchall()
        return [dict(row) for row in rows]

    def zhejiang_plan_coverage(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT year, COUNT(*) AS records,
                       COUNT(DISTINCT school_code) AS schools,
                       SUM(CASE WHEN plan_count IS NOT NULL THEN 1 ELSE 0 END) AS plan_complete,
                       SUM(CASE WHEN selection_requirements IS NOT NULL THEN 1 ELSE 0 END) AS selection_complete,
                       SUM(CASE WHEN tuition IS NOT NULL THEN 1 ELSE 0 END) AS tuition_complete
                FROM zhejiang_plans
                GROUP BY year
                ORDER BY year DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def query_zhejiang_plans(
        self,
        year: int | None = None,
        school_name: str | None = None,
        major_name: str | None = None,
        school_code: str | None = None,
        major_code: str | None = None,
        degree_level: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[int, list[dict[str, Any]]]:
        clauses: list[str] = []
        params: list[Any] = []
        for column, value in (
            ("year", year),
            ("school_code", school_code),
            ("major_code", major_code),
            ("degree_level", degree_level),
        ):
            if value is not None:
                clauses.append(f"{column} = ?")
                params.append(value)
        if school_name:
            if school_name.endswith(("大学", "学院", "学校")):
                clauses.append(
                    "(school_base_name = ? OR school_name = ? OR school_name LIKE ? OR school_name_raw LIKE ?)"
                )
                params.extend([school_name, school_name, f"{school_name}(%", f"{school_name}(%"])
            else:
                clauses.append("(school_name LIKE ? OR school_name_raw LIKE ? OR school_base_name LIKE ?)")
                params.extend([f"%{school_name}%", f"%{school_name}%", f"%{school_name}%"])
        if major_name:
            clauses.append("major_name LIKE ?")
            params.append(f"%{major_name}%")
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.connection() as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM zhejiang_plans" + where, params
            ).fetchone()[0]
            rows = conn.execute(
                "SELECT * FROM zhejiang_plans"
                + where
                + " ORDER BY year DESC, school_code, major_code LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return int(total), [dict(row) for row in rows]

    def zhejiang_plans_for_recommendation(self, year: int) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM zhejiang_plans
                WHERE year = ?
                ORDER BY school_code, major_code
                """,
                (year,),
            ).fetchall()
        return [dict(row) for row in rows]

    def add_official_admissions(self, items: list[OfficialAdmissionInput]) -> int:
        now = datetime.now(timezone.utc).isoformat()
        count = 0
        with self.connection() as conn:
            for item in items:
                payload = item.model_dump(mode="json")
                result = conn.execute(
                    """
                    INSERT INTO official_admissions (
                        year, province, school_name, major_name, subject_type,
                        batch, payload, source_url, source_title, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(year, province, school_name, major_name, subject_type, batch)
                    DO UPDATE SET payload=excluded.payload,
                                  source_url=excluded.source_url,
                                  source_title=excluded.source_title,
                                  created_at=excluded.created_at
                    """,
                    (
                        item.year,
                        item.province,
                        item.school_name,
                        item.major_name,
                        item.subject_type,
                        item.batch,
                        json.dumps(payload, ensure_ascii=False),
                        item.source_url,
                        item.source_title,
                        now,
                    ),
                )
                count += max(result.rowcount, 0)
        return count

    def official_history(
        self,
        province: str,
        school_name: str | None = None,
        major_name: str | None = None,
        since_year: int | None = None,
    ) -> list[HistoryRecord]:
        clauses = ["province = ?"]
        params: list[Any] = [province]
        if school_name:
            if province == "浙江":
                base_name = base_school_name(school_name)
                clauses.append("(school_name = ? OR school_name = ? OR school_name LIKE ?)")
                params.extend([school_name, base_name, f"{base_name}(%"])
            else:
                clauses.append("school_name = ?")
                params.append(school_name)
        if major_name:
            clauses.append("major_name = ?")
            params.append(major_name)
        if since_year:
            clauses.append("year >= ?")
            params.append(since_year)
        sql = "SELECT payload FROM official_admissions WHERE " + " AND ".join(clauses)
        sql += " ORDER BY year DESC"
        with self.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        records: list[HistoryRecord] = []
        for row in rows:
            data = json.loads(row["payload"])
            records.append(
                HistoryRecord(
                    **data,
                    source_tier="official",
                    verification_status="verified",
                    warnings=[],
                )
            )
        return records

    def coverage(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT province, year, COUNT(*) AS records
                FROM official_admissions
                GROUP BY province, year
                ORDER BY province, year DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def zhejiang_coverage(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT year, COUNT(*) AS records,
                       COUNT(DISTINCT school_code) AS schools,
                       SUM(CASE WHEN final_min_rank IS NOT NULL THEN 1 ELSE 0 END) AS rank_complete,
                       SUM(CASE WHEN admitted_count IS NOT NULL THEN 1 ELSE 0 END) AS annual_enriched
                FROM zhejiang_admissions
                GROUP BY year
                ORDER BY year DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def query_zhejiang_admissions(
        self,
        year: int | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        school_name: str | None = None,
        major_name: str | None = None,
        school_code: str | None = None,
        major_code: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[int, list[dict[str, Any]]]:
        clauses: list[str] = []
        params: list[Any] = []
        for column, value in (
            ("year", year),
            ("school_code", school_code),
            ("major_code", major_code),
        ):
            if value is not None:
                clauses.append(f"{column} = ?")
                params.append(value)
        if year is None:
            if year_from is not None:
                clauses.append("year >= ?")
                params.append(year_from)
            if year_to is not None:
                clauses.append("year <= ?")
                params.append(year_to)
        if school_name:
            if school_name.endswith(("大学", "学院", "学校")):
                clauses.append("(school_name = ? OR school_name LIKE ?)")
                params.extend([school_name, f"{school_name}(%"])
            else:
                clauses.append("school_name LIKE ?")
                params.append(f"%{school_name}%")
        if major_name:
            clauses.append("major_name LIKE ?")
            params.append(f"%{major_name}%")
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.connection() as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM zhejiang_admissions" + where, params
            ).fetchone()[0]
            rows = conn.execute(
                """
                SELECT *,
                       final_min_score AS min_score,
                       final_min_rank AS min_rank,
                       plan_count_for_trend AS plan_count
                FROM zhejiang_admissions
                """
                + where
                + " ORDER BY year DESC, final_min_rank ASC, school_code, major_code LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return int(total), [dict(row) for row in rows]

    def official_seeds(self, province: str, since_year: int) -> list[CandidateSeed]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT payload FROM official_admissions
                WHERE province = ? AND year >= ?
                ORDER BY year DESC
                """,
                (province, since_year),
            ).fetchall()
        seeds: dict[tuple[str, str], CandidateSeed] = {}
        for row in rows:
            data = json.loads(row["payload"])
            key = (data["school_name"], data["major_name"])
            if key in seeds:
                continue
            seeds[key] = CandidateSeed(
                school_name=data["school_name"],
                major_name=data["major_name"],
                subject_type=data.get("subject_type"),
                batch=data.get("batch"),
                selection_requirements=data.get("selection_requirements"),
                plan_count=data.get("plan_count"),
                min_score=data.get("min_score"),
                min_rank=data.get("min_rank"),
                tuition=data.get("tuition"),
                school_nature=data.get("school_nature"),
                school_level=data.get("school_level"),
                school_region=data.get("school_region"),
                source_url=data["source_url"],
                source_tier="official",
            )
        return list(seeds.values())

    def save_candidate_evidence(self, candidate_id: str, payload: dict[str, Any]) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO candidate_evidence(candidate_id, payload, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(candidate_id) DO UPDATE SET payload=excluded.payload,
                                                        created_at=excluded.created_at
                """,
                (
                    candidate_id,
                    json.dumps(payload, ensure_ascii=False, default=str),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def candidate_evidence(self, candidate_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT payload FROM candidate_evidence WHERE candidate_id = ?",
                (candidate_id,),
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def cache_get(self, key: str, now_timestamp: float) -> Any | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT payload, expires_at FROM response_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
            if not row or row["expires_at"] <= now_timestamp:
                if row:
                    conn.execute("DELETE FROM response_cache WHERE cache_key = ?", (key,))
                return None
        return json.loads(row["payload"])

    def cache_set(self, key: str, payload: Any, expires_at: float) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO response_cache(cache_key, payload, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET payload=excluded.payload,
                                                     expires_at=excluded.expires_at
                """,
                (key, json.dumps(payload, ensure_ascii=False), expires_at),
            )
