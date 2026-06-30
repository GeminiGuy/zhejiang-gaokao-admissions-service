#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import openpyxl


ROOT = Path(__file__).resolve().parent.parent
RAW_FILE = ROOT / "data" / "zhejiang" / "raw" / "2026浙江招生计划（普通类）.xlsx"
NORMALIZED_DIR = ROOT / "data" / "zhejiang" / "normalized"
MANIFEST_DIR = ROOT / "data" / "zhejiang" / "manifests"
DEFAULT_DB = ROOT / "data" / "gaokao.db"
SOURCE_URL = "local:data/zhejiang/raw/2026浙江招生计划（普通类）.xlsx"

FIELDS = [
    "year",
    "province",
    "school_code",
    "school_name",
    "school_base_name",
    "school_name_raw",
    "major_code",
    "major_name",
    "degree_level",
    "selection_requirements",
    "plan_count",
    "duration",
    "tuition",
    "source_file",
    "source_url",
    "verification_status",
    "data_note",
]


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return unicodedata.normalize("NFKC", str(value)).strip()


def code(value: Any, width: int) -> str:
    raw = text(value)
    if not raw:
        return ""
    if re.fullmatch(r"\d+", raw):
        return raw.zfill(width)
    return raw


def integer(value: Any) -> int | None:
    raw = text(value).replace(",", "")
    if not raw or raw in {"-", "—", "/"}:
        return None
    try:
        return int(float(raw))
    except ValueError:
        return None


def normalize_selection(value: str) -> str | None:
    raw = text(value).replace("＋", "+").replace("＆", "&")
    if not raw:
        return None
    raw = raw.replace("思想政治", "政治")
    if raw == "不限":
        return "不限"
    subjects = []
    for subject in ("物理", "化学", "生物", "历史", "政治", "地理", "技术"):
        if subject in raw:
            subjects.append(subject)
    if subjects:
        # 浙江 2026 普通类计划中的多科要求一般表示同时选考。
        return " & ".join(subjects)
    return raw


def base_school_name(value: str) -> str:
    """Return a query-friendly base name while preserving raw/display names elsewhere.

    Examples:
    - 浙江大学(“双一流”建设高校)(杭州) -> 浙江大学
    - 电子科技大学(沙河校区) -> 电子科技大学

    The raw parenthetical remarks are kept in school_name_raw/school_name so rows
    remain distinguishable when the same institution has campus or cooperation notes.
    """

    raw = text(value)
    return re.sub(r"[\(（].*?$", "", raw).strip() or raw


def read_plans(path: Path = RAW_FILE) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    headers = [text(cell) for cell in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]
    expected = ["院校代码", "院校名称", "专业代码", "专业名称", "本科/专科", "选科要求", "计划人数", "学制", "学费"]
    if headers[: len(expected)] != expected:
        raise ValueError(f"{path.name} 表头变化: {headers}")
    rows: list[dict[str, Any]] = []
    for index, values in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        school_code = code(values[0], 4)
        school_name_raw = text(values[1])
        major_code = code(values[2], 3)
        major_name = text(values[3])
        if not school_code or not school_name_raw or not major_code or not major_name:
            continue
        plan_count = integer(values[6])
        rows.append(
            {
                "year": 2026,
                "province": "浙江",
                "school_code": school_code,
                "school_name": school_name_raw,
                "school_base_name": base_school_name(school_name_raw),
                "school_name_raw": school_name_raw,
                "major_code": major_code,
                "major_name": major_name,
                "degree_level": text(values[4]),
                "selection_requirements": normalize_selection(text(values[5])),
                "plan_count": plan_count,
                "duration": text(values[7]) or None,
                "tuition": integer(values[8]),
                "source_file": path.name,
                "source_url": SOURCE_URL,
                "verification_status": "verified_plan_xlsx",
                "data_note": "2026招生计划来自用户提供的浙江普通类招生计划XLSX；计划人数不等同于实际录取人数",
            }
        )
    return rows


def ensure_database(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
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
        """
    )
    columns = {row[1] for row in conn.execute("PRAGMA table_info(zhejiang_plans)").fetchall()}
    if "school_base_name" not in columns:
        conn.execute("ALTER TABLE zhejiang_plans ADD COLUMN school_base_name TEXT NOT NULL DEFAULT ''")


def import_database(rows: list[dict[str, Any]], path: Path = DEFAULT_DB) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(path) as conn:
        ensure_database(conn)
        for row in rows:
            conn.execute(
                """
                INSERT INTO zhejiang_plans (
                    year, province, school_code, school_name, school_base_name, school_name_raw,
                    major_code, major_name, degree_level, selection_requirements,
                    plan_count, duration, tuition, source_file, source_url,
                    verification_status, data_note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(year, province, school_code, major_code, school_name_raw, major_name)
                DO UPDATE SET
                    school_name=excluded.school_name,
                    school_base_name=excluded.school_base_name,
                    degree_level=excluded.degree_level,
                    selection_requirements=excluded.selection_requirements,
                    plan_count=excluded.plan_count,
                    duration=excluded.duration,
                    tuition=excluded.tuition,
                    source_file=excluded.source_file,
                    source_url=excluded.source_url,
                    verification_status=excluded.verification_status,
                    data_note=excluded.data_note,
                    created_at=excluded.created_at
                """,
                (
                    row["year"],
                    row["province"],
                    row["school_code"],
                    row["school_name"],
                    row["school_base_name"],
                    row["school_name_raw"],
                    row["major_code"],
                    row["major_name"],
                    row["degree_level"],
                    row["selection_requirements"],
                    row["plan_count"],
                    row["duration"],
                    row["tuition"],
                    row["source_file"],
                    row["source_url"],
                    row["verification_status"],
                    row["data_note"],
                    now,
                ),
            )
        count = conn.execute("SELECT COUNT(*) FROM zhejiang_plans WHERE year = 2026").fetchone()[0]
    return int(count)


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(rows: list[dict[str, Any]], db_count: int, path: Path = RAW_FILE) -> dict[str, Any]:
    return {
        "dataset": "浙江省2026年普通高校招生计划（普通类）",
        "scope": "全国高校在浙江省2026年普通类招生计划",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "records": len(rows),
        "database_records": db_count,
        "schools_by_code": len({row["school_code"] for row in rows}),
        "school_display_names": len({row["school_name"] for row in rows}),
        "school_base_names": len({row["school_base_name"] for row in rows}),
        "degree_levels": sorted({row["degree_level"] for row in rows if row["degree_level"]}),
        "plan_total": sum(row["plan_count"] or 0 for row in rows),
        "selection_complete": sum(row["selection_requirements"] is not None for row in rows),
        "tuition_complete": sum(row["tuition"] is not None for row in rows),
        "raw_file": {"file": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)},
        "limitations": [
            "院校名称保留原始括号备注；另生成基础院校名仅用于搜索，不用于替代原始名称",
            "计划人数来自2026招生计划，不等同于实际录取人数",
            "该文件不包含2026实际投档最低分、最低位次或录取人数",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="导入浙江省2026普通类招生计划")
    parser.add_argument("--input", type=Path, default=RAW_FILE)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--no-db", action="store_true")
    args = parser.parse_args()
    rows = read_plans(args.input)
    csv_path = NORMALIZED_DIR / "zhejiang_plans_2026.csv"
    write_csv(rows, csv_path)
    db_count = 0 if args.no_db else import_database(rows, args.db)
    manifest = build_manifest(rows, db_count, args.input)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MANIFEST_DIR / "zhejiang_plans_2026.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"csv": str(csv_path), "manifest": str(manifest_path), **manifest}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
