#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "zhejiang" / "raw"
NORMALIZED_DIR = ROOT / "data" / "zhejiang" / "normalized"
MANIFEST_DIR = ROOT / "data" / "zhejiang" / "manifests"
DEFAULT_DB = ROOT / "data" / "gaokao.db"
DEFAULT_SOURCE = RAW_DIR / "2025一分一段表.pdf"

FIELDS = [
    "year",
    "province",
    "category",
    "score",
    "score_label",
    "same_score_count",
    "cumulative_count",
    "source_file",
    "source_url",
    "verification_status",
]


def parse_score_segments(path: Path, year: int) -> list[dict[str, Any]]:
    reader = PdfReader(path)
    rows: dict[int, dict[str, Any]] = {}
    line_re = re.compile(r"^(?P<label>\d{3})(?P<plus>[↑+]?)\s+(?P<count>\d+)(?:\s+(?P<cumulative>\d+))?$")
    for page in reader.pages:
        for raw_line in (page.extract_text() or "").splitlines():
            line = raw_line.strip().replace(",", "")
            match = line_re.match(line)
            if not match:
                continue
            score = int(match.group("label"))
            count = int(match.group("count"))
            cumulative = int(match.group("cumulative") or count)
            score_label = f"{score}{match.group('plus')}" if match.group("plus") else str(score)
            rows[score] = {
                "year": year,
                "province": "浙江",
                "category": "普通类",
                "score": score,
                "score_label": score_label,
                "same_score_count": count,
                "cumulative_count": cumulative,
                "source_file": path.name,
                "source_url": f"local:data/zhejiang/raw/{path.name}",
                "verification_status": "verified_pdf_text",
            }
    return [rows[score] for score in sorted(rows, reverse=True)]


def validate_rows(rows: list[dict[str, Any]]) -> list[str]:
    warnings: list[str] = []
    if not rows:
        return ["未解析到任何分数段记录"]
    scores = [row["score"] for row in rows]
    if len(scores) != len(set(scores)):
        warnings.append("存在重复分数行")
    ordered = sorted(rows, key=lambda row: row["score"], reverse=True)
    prior_cumulative = 0
    for row in ordered:
        cumulative = int(row["cumulative_count"])
        count = int(row["same_score_count"] or 0)
        if cumulative < prior_cumulative:
            warnings.append(f"{row['score']} 分累计人数小于上一档累计人数")
        if prior_cumulative and cumulative - prior_cumulative != count:
            warnings.append(
                f"{row['score']} 分人数与累计差不一致：人数 {count}，累计差 {cumulative - prior_cumulative}"
            )
        prior_cumulative = cumulative
    return warnings


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def ensure_table(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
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


def import_database(rows: list[dict[str, Any]], db_path: Path) -> int:
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        ensure_table(conn)
        count = 0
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
                tuple(row[field] for field in FIELDS) + (now,),
            )
            count += max(result.rowcount, 0)
    return count


def build_manifest(rows: list[dict[str, Any]], source: Path, warnings: list[str]) -> dict[str, Any]:
    return {
        "dataset": "浙江省普通高校招生成绩分数段表",
        "scope": "浙江省普通类总分一分一段",
        "source_file": f"local:data/zhejiang/raw/{source.name}",
        "records": len(rows),
        "years": sorted({row["year"] for row in rows}),
        "score_range": {
            "max": max(row["score"] for row in rows) if rows else None,
            "min": min(row["score"] for row in rows) if rows else None,
        },
        "total_candidates": max(row["cumulative_count"] for row in rows) if rows else None,
        "verification_status": "verified_pdf_text",
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="导入浙江普通类一分一段表")
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--no-db", action="store_true")
    args = parser.parse_args()

    if not args.source.exists():
        raise FileNotFoundError(args.source)
    rows = parse_score_segments(args.source, args.year)
    warnings = validate_rows(rows)
    csv_path = NORMALIZED_DIR / f"zhejiang_score_segments_{args.year}.csv"
    write_csv(rows, csv_path)
    db_count = 0 if args.no_db else import_database(rows, args.db)
    manifest = build_manifest(rows, args.source, warnings)
    manifest["database_upserts"] = db_count
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MANIFEST_DIR / f"zhejiang_score_segments_{args.year}.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"csv": str(csv_path), "manifest": str(manifest_path), **manifest}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
