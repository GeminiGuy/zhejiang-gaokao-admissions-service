#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import xlrd
from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "zhejiang" / "raw"
NORMALIZED_DIR = ROOT / "data" / "zhejiang" / "normalized"
MANIFEST_DIR = ROOT / "data" / "zhejiang" / "manifests"
DEFAULT_DB = ROOT / "data" / "gaokao.db"
ANNUAL_PDFS = {
    2021: RAW_DIR / "zhejiang_admissions_2021.pdf",
    2022: RAW_DIR / "zhejiang_admissions_2022.pdf",
    2023: RAW_DIR / "zhejiang_admissions_2023.pdf",
    2024: RAW_DIR / "zhejiang_admissions_2024.pdf",
    2025: RAW_DIR / "2025专业录取情况.pdf",
}
ANNUAL_DOCXS = {
    2021: RAW_DIR / "2026_zhejiang" / "浙江省普通高校招生投档及专业录取情况（2021）.docx",
    2022: RAW_DIR / "2026_zhejiang" / "浙江省普通高校招生投档及专业录取情况（2022）.docx",
}
ANNUAL_REFERENCES = {
    year: (
        f"local:data/zhejiang/raw/2026_zhejiang/{ANNUAL_DOCXS[year].name}"
        if year in ANNUAL_DOCXS and ANNUAL_DOCXS[year].exists()
        else f"local:data/zhejiang/raw/{path.name}"
    )
    for year, path in ANNUAL_PDFS.items()
}
ANNUAL_OCR_CSVS = {
    2021: NORMALIZED_DIR / "zhejiang_annual_2021_ocr.csv",
    2022: NORMALIZED_DIR / "zhejiang_annual_2022_ocr.csv",
}

SOURCE_PAGES = {
    2021: {
        "first": "https://www.zjzs.net/art/2021/7/19/art_45_7191.html",
        "second": "https://www.zjzs.net/art/2021/7/30/art_45_7190.html",
        "annual": ANNUAL_REFERENCES[2021],
    },
    2022: {
        "first": "https://www.zjzs.net/art/2022/7/19/art_45_7186.html",
        "second": "https://www.zjzs.net/art/2022/7/28/art_45_7189.html",
        "annual": ANNUAL_REFERENCES[2022],
    },
    2023: {
        "first": "https://www.zjzs.net/art/2023/7/19/art_45_2052.html",
        "second": "https://www.zjzs.net/art/2023/7/28/art_45_2335.html",
        "annual": ANNUAL_REFERENCES[2023],
    },
    2024: {
        "first": "https://www.zjzs.net/art/2024/7/21/art_45_9899.html",
        "second": "https://www.zjzs.net/art/2024/7/30/art_45_10143.html",
        "annual": ANNUAL_REFERENCES[2024],
    },
    2025: {
        "first": "https://www.zjzs.net/art/2025/7/21/art_45_11467.html",
        "second": "https://www.zjzs.net/art/2025/7/30/art_45_11488.html",
        "annual": ANNUAL_REFERENCES[2025],
    },
}

CSV_FIELDS = [
    "year",
    "province",
    "school_code",
    "school_name",
    "school_name_raw",
    "major_code",
    "major_name",
    "first_stage_plan_count",
    "first_stage_min_score",
    "first_stage_min_rank",
    "second_stage_plan_count",
    "second_stage_min_score",
    "second_stage_min_rank",
    "plan_count_for_trend",
    "admitted_count",
    "duration",
    "avg_score",
    "selection_requirements",
    "annual_source_file",
    "annual_page",
    "annual_match_status",
    "final_min_score",
    "final_min_rank",
    "batch",
    "subject_type",
    "source_url",
    "source_first_url",
    "source_second_url",
    "verification_status",
    "data_note",
]

WORKBOOK_FIELDS = [
    "year",
    "school_code",
    "school_name",
    "school_name_raw",
    "major_code",
    "major_name",
    "plan_count_for_trend",
    "admitted_count",
    "duration",
    "avg_score",
    "selection_requirements",
    "annual_match_status",
    "first_stage_min_score",
    "first_stage_min_rank",
    "second_stage_min_score",
    "second_stage_min_rank",
    "final_min_score",
    "final_min_rank",
    "verification_status",
    "data_note",
    "source_url",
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


def normalize_school_name(value: str) -> str:
    result = text(value)
    removable = (
        "一流大学",
        "一流学科",
        "双一流",
        "省重点",
        "重点建设",
        "2011计划",
        "双高计划",
        "国家示范",
        "高水平学校",
    )
    pattern = re.compile(r"\(([^()]*)\)$")
    while match := pattern.search(result):
        content = match.group(1)
        if any(keyword in content for keyword in removable):
            result = result[: match.start()].strip()
        else:
            break
    return result


def normalize_major_key(value: str) -> str:
    result = unicodedata.normalize("NFKC", value)
    result = re.sub(r"\s+", "", result)
    return result.replace("，", ",").replace("︵", "(").replace("︶", ")")


def normalize_docx_selection(value: str) -> str | None:
    result = text(value).replace("／", "/").replace("、", "/").replace("&", " & ")
    result = re.sub(r"\s*/\s*", "/", result)
    result = re.sub(r"\s*&\s*", " & ", result)
    result = result.replace("政治", "思想政治") if result == "政治" else result
    return result or None


def annual_major_fuzzy_matches(row_major: str, annual_major: str) -> bool:
    row_key = normalize_major_key(row_major)
    annual_key = normalize_major_key(annual_major)
    if row_key == annual_key:
        return True
    if annual_key and row_key.startswith(annual_key[: min(len(annual_key), 18)]):
        # OCR sometimes truncates long major names at the end of a line.
        return True
    if row_key in annual_key:
        # OCR sometimes prefixes the current row with the tail of the previous
        # wrapped major. Only accept when the current major is the final segment;
        # otherwise the admitted_count may belong to the following major.
        return annual_key.endswith(row_key)
    return False


SUBJECT = r"(?:物理|化学|生物|历史|思想政治|地理|技术)"
SELECTION = rf"(?:不限|{SUBJECT}(?:\s*&\s*{SUBJECT})*)"
ANNUAL_MAJOR_RE = re.compile(
    rf"^(?P<major>.+?)\s+(?P<selection>{SELECTION})\s+"
    rf"(?P<admitted>\d+)\s+(?P<duration>\S+)\s+(?P<avg>\d{{3}})"
    rf"(?:\s+(?P<tail>.*))?$"
)
ANNUAL_SCHOOL_RE = re.compile(r"^(\d{4})\s+(.+)$")
DOCX_XML_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
DOCX_SCHOOL_RE = re.compile(r"^(?P<code>\d{4})\s*(?P<name>.+)$")
DOCX_SELECTION_RE = re.compile(
    r"(不限|(?:物理|化学|生物|历史|思想政治|政治|地理|技术)"
    r"(?:[/／&、\s]+(?:物理|化学|生物|历史|思想政治|政治|地理|技术))*)"
)


def docx_cell_text(cell: ET.Element) -> str:
    return text("".join(node.text or "" for node in cell.findall(".//w:t", DOCX_XML_NS))).replace("|", " ")


def docx_tables(path: Path) -> list[list[list[str]]]:
    with zipfile.ZipFile(path) as archive:
        document_xml = archive.read("word/document.xml")
    root = ET.fromstring(document_xml)
    tables: list[list[list[str]]] = []
    for table in root.findall(".//w:tbl", DOCX_XML_NS):
        table_rows: list[list[str]] = []
        for row in table.findall("./w:tr", DOCX_XML_NS):
            table_rows.append([docx_cell_text(cell) for cell in row.findall("./w:tc", DOCX_XML_NS)])
        tables.append(table_rows)
    return tables


def repeated_docx_row(cells: list[str]) -> str | None:
    values = [text(value).replace("|", " ") for value in cells if text(value)]
    if len(values) <= 1:
        return None
    return values[0] if len(set(values)) == 1 else None


def parse_docx_compact_line(line: str) -> dict[str, Any] | None:
    normalized = text(line).replace("|", " ")
    selection_match = DOCX_SELECTION_RE.search(normalized)
    if not selection_match:
        return None
    major_name = normalized[: selection_match.start()].strip()
    if not major_name or major_name.startswith("院校代码"):
        return None
    numbers = re.findall(r"\d+", normalized[selection_match.end() :])
    if len(numbers) < 5:
        return None
    return {
        "major_name": major_name,
        "selection_requirements": normalize_docx_selection(selection_match.group(1)),
        "admitted_count": integer(numbers[0]),
        "duration": numbers[1],
        "avg_score": integer(numbers[2]),
        "tail_numbers": [integer(numbers[3]), integer(numbers[4])],
    }


def parse_docx_data_row(cells: list[str]) -> dict[str, Any] | None:
    values = [text(value).replace("|", " ") for value in cells]
    if not values or any("院校代码" in value for value in values[:2]):
        return None
    repeated = repeated_docx_row(values)
    if repeated:
        return parse_docx_compact_line(repeated)
    if len(values) == 1:
        return parse_docx_compact_line(values[0])
    if len(values) >= 6 and all(integer(values[index]) is not None for index in (2, 3, 4)):
        tail_numbers = [int(value) for value in re.findall(r"\d+", " ".join(values[5:]))]
        if len(tail_numbers) < 2:
            return None
        return {
            "major_name": values[0],
            "selection_requirements": normalize_docx_selection(values[1]),
            "admitted_count": integer(values[2]),
            "duration": str(integer(values[3])) if integer(values[3]) is not None else values[3] or None,
            "avg_score": integer(values[4]),
            "tail_numbers": tail_numbers,
        }
    return None


def parse_annual_major_line(line: str) -> dict[str, Any] | None:
    normalized = unicodedata.normalize("NFKC", line).strip()
    match = ANNUAL_MAJOR_RE.match(normalized)
    if not match:
        return None
    tail_numbers = [int(value) for value in re.findall(r"\d+", match.group("tail") or "")]
    return {
        "major_name": re.sub(r"\s+", " ", match.group("major")).strip(),
        "major_key": normalize_major_key(match.group("major")),
        "selection_requirements": re.sub(r"\s*&\s*", " & ", match.group("selection")),
        "admitted_count": int(match.group("admitted")),
        "duration": match.group("duration"),
        "avg_score": int(match.group("avg")),
        "tail_numbers": tail_numbers,
    }


def read_annual_ocr_csv(year: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    csv_path = ANNUAL_OCR_CSVS.get(year)
    if csv_path is None:
        return [], [{"reason": "unsupported_ocr_year", "year": year}]
    if not csv_path.exists():
        return [], [{"reason": "missing_ocr_cache", "file": csv_path.name}]
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for index, row in enumerate(reader, start=1):
            try:
                rows.append(
                    {
                        "row_id": int(row["row_id"]),
                        "school_code": row["school_code"],
                        "school_name": row["school_name"],
                        "major_name": row["major_name"],
                        "major_key": row["major_key"],
                        "selection_requirements": row["selection_requirements"] or None,
                        "admitted_count": integer(row["admitted_count"]),
                        "duration": row["duration"] or None,
                        "avg_score": integer(row["avg_score"]),
                        "tail_numbers": [int(value) for value in re.findall(r"\d+", row["tail_numbers"] or "")],
                        "page": integer(row["page"]),
                    }
                )
            except (KeyError, ValueError) as exc:
                failures.append({"reason": "bad_ocr_cache_row", "row": index, "error": str(exc)})
    return rows, failures


def read_annual_docx(year: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    docx_path = ANNUAL_DOCXS.get(year)
    if docx_path is None:
        return [], [{"reason": "unsupported_docx_year", "year": year}]
    if not docx_path.exists():
        return [], [{"reason": "missing_docx", "file": docx_path.name}]
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    row_id = 0
    current_school_code: str | None = None
    current_school_name: str | None = None
    for table_index, table in enumerate(docx_tables(docx_path)):
        for row_index, cells in enumerate(table):
            repeated = repeated_docx_row(cells)
            school_text = repeated or (text(cells[0]) if len(cells) == 1 else "")
            school_match = DOCX_SCHOOL_RE.match(school_text)
            if school_match:
                current_school_code = school_match.group("code")
                current_school_name = school_match.group("name")
                continue
            parsed = parse_docx_data_row(cells)
            if not parsed:
                continue
            if current_school_code is None or current_school_name is None:
                failures.append(
                    {
                        "reason": "docx_row_without_school",
                        "table": table_index,
                        "row": row_index,
                        "cells": " | ".join(cells),
                    }
                )
                continue
            row_id += 1
            parsed.update(
                {
                    "row_id": row_id,
                    "school_code": current_school_code,
                    "school_name": current_school_name,
                    "major_key": normalize_major_key(parsed["major_name"]),
                    "page": None,
                    "docx_table": table_index,
                    "docx_row": row_index,
                }
            )
            rows.append(parsed)
    return rows, failures


def read_annual_pdf(year: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if year in ANNUAL_DOCXS and ANNUAL_DOCXS[year].exists():
        return read_annual_docx(year)
    if year in ANNUAL_OCR_CSVS:
        return read_annual_ocr_csv(year)
    pdf_path = ANNUAL_PDFS.get(year)
    if pdf_path is None:
        return [], [{"reason": "unsupported_year", "year": year}]
    if not pdf_path.exists():
        return [], [{"reason": "missing_pdf", "file": pdf_path.name}]
    reader = PdfReader(pdf_path)
    annual_rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    row_id = 0
    current_school_code: str | None = None
    current_school_name: str | None = None
    pending_school_code: str | None = None
    # 2023-2025 年普通类平行投档一、二段均从 PDF 第 12 页附近开始。
    # 结束页不同；读取至全文末尾，再通过年度投档 XLS 的学校/专业/分数/位次匹配过滤。
    for page_number in range(12, len(reader.pages) + 1):
        page_lines = (reader.pages[page_number - 1].extract_text() or "").splitlines()
        pending: list[str] = []

        def append_parsed(parsed: dict[str, Any]) -> None:
            nonlocal row_id
            row_id += 1
            parsed.update(
                {
                    "row_id": row_id,
                    "school_code": current_school_code,
                    "school_name": current_school_name,
                    "page": page_number,
                }
            )
            annual_rows.append(parsed)

        for raw_line in page_lines:
            normalized = unicodedata.normalize("NFKC", raw_line).strip()
            school_match = ANNUAL_SCHOOL_RE.match(normalized)
            if school_match:
                if pending:
                    failures.append(
                        {"page": page_number, "school_code": current_school_code, "line": "".join(pending)}
                    )
                    pending = []
                current_school_code, current_school_name = school_match.groups()
                pending_school_code = None
                continue
            if re.fullmatch(r"\d{4}", normalized):
                if pending:
                    failures.append(
                        {"page": page_number, "school_code": current_school_code, "line": "".join(pending)}
                    )
                    pending = []
                pending_school_code = normalized
                continue
            if pending_school_code and normalized and not normalized.startswith("\u3000"):
                current_school_code = pending_school_code
                current_school_name = normalized
                pending_school_code = None
                continue
            is_major_start = raw_line.startswith("\u3000")
            if is_major_start:
                if pending:
                    failures.append(
                        {"page": page_number, "school_code": current_school_code, "line": "".join(pending)}
                    )
                    pending = []
                parsed = parse_annual_major_line(normalized)
                if parsed:
                    append_parsed(parsed)
                elif current_school_code:
                    pending = [normalized]
                continue
            if pending and normalized and not normalized.startswith(("·", "院校代码", "二、")):
                pending.append(normalized)
                parsed = parse_annual_major_line("".join(pending))
                if parsed:
                    append_parsed(parsed)
                    pending = []
        if pending:
            failures.append(
                {"page": page_number, "school_code": current_school_code, "line": "".join(pending)}
            )
    return annual_rows, failures


def read_annual_2025() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return read_annual_pdf(2025)


def annual_score_rank_matches(row: dict[str, Any], annual: dict[str, Any]) -> bool:
    score = row.get("final_min_score")
    rank = row.get("final_min_rank")
    if score is None or rank is None:
        return False
    numbers = annual["tail_numbers"]
    return any(numbers[index : index + 2] == [score, rank] for index in range(len(numbers) - 1))


def plausible_admitted_count(row: dict[str, Any], admitted_count: int | None) -> int | None:
    if admitted_count is None:
        return None
    plan_count = row.get("plan_count_for_trend")
    if plan_count is None or plan_count <= 0:
        return admitted_count
    # 年度汇编实录人数可因调剂、增投等略高于投档表计划数；但扫描 OCR 会偶尔把
    # 相邻分数/位次列误读成录取人数。对明显失真的 OCR 值置空，避免把噪声当证据。
    if admitted_count > max(plan_count * 3, plan_count + 20):
        return None
    return admitted_count


def enrich_with_annual(
    year: int, rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    pdf_path = ANNUAL_PDFS.get(year)
    source_path = ANNUAL_DOCXS.get(year) if year in ANNUAL_DOCXS and ANNUAL_DOCXS[year].exists() else pdf_path
    annual_rows, parse_failures = read_annual_pdf(year)
    by_exact: dict[tuple[str, str], list[dict[str, Any]]] = {}
    by_school: dict[str, list[dict[str, Any]]] = {}
    for annual in annual_rows:
        by_exact.setdefault((annual["school_code"], annual["major_key"]), []).append(annual)
        by_school.setdefault(annual["school_code"], []).append(annual)
    used: set[int] = set()
    matched_exact = 0
    matched_score_rank = 0
    for row in rows:
        annual: dict[str, Any] | None = None
        match_status: str | None = None
        exact_candidates = [
            item
            for item in by_exact.get((row["school_code"], normalize_major_key(row["major_name"])), [])
            if item["row_id"] not in used
        ]
        exact_score_rank = [item for item in exact_candidates if annual_score_rank_matches(row, item)]
        score_rank_candidates = [
            item
            for item in by_school.get(row["school_code"], [])
            if item["row_id"] not in used and annual_score_rank_matches(row, item)
        ]
        fuzzy_candidates = [
            item
            for item in by_school.get(row["school_code"], [])
            if item["row_id"] not in used
            and item["admitted_count"] is not None
            and plausible_admitted_count(row, item["admitted_count"]) is not None
            and annual_major_fuzzy_matches(row["major_name"], item["major_name"])
            and (
                annual_score_rank_matches(row, item)
                or not item["tail_numbers"]
                or row.get("final_min_score") in item["tail_numbers"]
            )
        ]
        if exact_score_rank:
            annual = exact_score_rank[0]
            match_status = "exact_name"
            matched_exact += 1
        elif len(score_rank_candidates) == 1:
            annual = score_rank_candidates[0]
            match_status = "score_rank_inferred"
            matched_score_rank += 1
        elif len(fuzzy_candidates) == 1:
            annual = fuzzy_candidates[0]
            match_status = "ocr_fuzzy_name"
            matched_score_rank += 1
        elif exact_candidates:
            annual = exact_candidates[0]
            match_status = "exact_name"
            matched_exact += 1
        if annual:
            used.add(annual["row_id"])
            row.update(
                {
                    "admitted_count": plausible_admitted_count(row, annual["admitted_count"]),
                    "duration": annual["duration"],
                    "avg_score": annual["avg_score"],
                    "selection_requirements": annual["selection_requirements"],
                    "annual_source_file": source_path.name if source_path else None,
                    "annual_page": annual["page"],
                    "annual_match_status": match_status,
                    "verification_status": "verified_annual_docx"
                    if source_path and source_path.suffix.lower() == ".docx"
                    else "verified_annual_pdf",
                    "data_note": row["data_note"]
                    + f"；实际录取人数、学制、平均分和选科要求来自{year}年度官方汇编",
                }
            )
        else:
            row.update(
                {
                    "admitted_count": None,
                    "duration": None,
                    "avg_score": None,
                    "selection_requirements": None,
                    "annual_source_file": source_path.name if annual_rows and source_path else None,
                    "annual_page": None,
                    "annual_match_status": "unmatched",
                }
            )
    matched = matched_exact + matched_score_rank
    return rows, {
        "pdf_records": len(annual_rows),
        "parse_failures": len(parse_failures),
        "matched_records": matched,
        "matched_exact_name": matched_exact,
        "matched_score_rank_inferred": matched_score_rank,
        "unmatched_stage_records": len(rows) - matched,
        "unused_pdf_records": len(annual_rows) - len(used),
        "pdf_pages": len(PdfReader(pdf_path).pages) if source_path == pdf_path and pdf_path and pdf_path.exists() else None,
        "sha256": sha256(source_path) if source_path and source_path.exists() else None,
        "ocr_cache": None if source_path and source_path.suffix.lower() == ".docx" else ANNUAL_OCR_CSVS.get(year).name if year in ANNUAL_OCR_CSVS else None,
        "docx_source": source_path.name if source_path and source_path.suffix.lower() == ".docx" else None,
    }


def enrich_2025_with_annual(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    return enrich_with_annual(2025, rows)


def read_stage(year: int, stage: str) -> dict[tuple[str, str, str, str], dict[str, Any]]:
    path = RAW_DIR / f"zhejiang_{stage}_stage_{year}.xls"
    if not path.exists():
        raise FileNotFoundError(path)
    sheet = xlrd.open_workbook(path).sheet_by_index(0)
    headers = [text(value) for value in sheet.row_values(0)]
    expected = ["学校代号", "学校名称", "专业代号", "专业名称", "计划数", "分数线", "位次"]
    if headers[:7] != expected:
        raise ValueError(f"{path.name} 表头变化: {headers[:7]}")
    records: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row_index in range(1, sheet.nrows):
        values = sheet.row_values(row_index)
        school_code = code(values[0], 4)
        school_raw = text(values[1])
        major_code = code(values[2], 3)
        major_name = text(values[3])
        if not school_code or not school_raw or not major_code or not major_name:
            continue
        school_name = normalize_school_name(school_raw)
        key = (school_code, major_code, school_name, major_name)
        records[key] = {
            "school_code": school_code,
            "school_name": school_name,
            "school_name_raw": school_raw,
            "major_code": major_code,
            "major_name": major_name,
            "plan_count": integer(values[4]),
            "min_score": integer(values[5]),
            "min_rank": integer(values[6]),
            "source_file": path.name,
        }
    return records


def merge_year(year: int) -> list[dict[str, Any]]:
    first = read_stage(year, "first")
    second = read_stage(year, "second")
    merged: list[dict[str, Any]] = []
    for key in sorted(first.keys() | second.keys()):
        first_row = first.get(key)
        second_row = second.get(key)
        candidates = [row for row in (first_row, second_row) if row and row["min_score"] is not None]
        final_row = min(candidates, key=lambda row: row["min_score"]) if candidates else None
        final_rank = final_row["min_rank"] if final_row else None
        source_stage = "second" if final_row is second_row else "first"
        base = first_row or second_row
        assert base is not None
        note_parts = ["计划数来自分段投档表，不等同于高校最终实际录取人数"]
        if second_row:
            note_parts.append("该专业进入第二段投档")
        if final_row and final_row["min_rank"] is None:
            note_parts.append("官方表未给出最终位次，推荐模型不得使用该行位次")
        merged.append(
            {
                "year": year,
                "province": "浙江",
                "school_code": base["school_code"],
                "school_name": base["school_name"],
                "school_name_raw": base["school_name_raw"],
                "major_code": base["major_code"],
                "major_name": base["major_name"],
                "first_stage_plan_count": first_row["plan_count"] if first_row else None,
                "first_stage_min_score": first_row["min_score"] if first_row else None,
                "first_stage_min_rank": first_row["min_rank"] if first_row else None,
                "second_stage_plan_count": second_row["plan_count"] if second_row else None,
                "second_stage_min_score": second_row["min_score"] if second_row else None,
                "second_stage_min_rank": second_row["min_rank"] if second_row else None,
                "plan_count_for_trend": first_row["plan_count"] if first_row else second_row["plan_count"],
                "admitted_count": None,
                "duration": None,
                "avg_score": None,
                "selection_requirements": None,
                "annual_source_file": None,
                "annual_page": None,
                "annual_match_status": "not_available",
                "final_min_score": final_row["min_score"] if final_row else None,
                "final_min_rank": final_rank,
                "batch": "普通类平行录取",
                "subject_type": "综合",
                "source_url": SOURCE_PAGES[year][source_stage],
                "source_first_url": SOURCE_PAGES[year]["first"],
                "source_second_url": SOURCE_PAGES[year]["second"],
                "verification_status": "verified",
                "data_note": "；".join(note_parts),
            }
        )
    return merged


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_csv(
    rows: list[dict[str, Any]], path: Path, fields: list[str] | None = None
) -> None:
    fields = fields or CSV_FIELDS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def ensure_database(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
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
        )
        """
    )
    conn.executescript(
        """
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


def import_database(rows: list[dict[str, Any]], path: Path) -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(path) as conn:
        ensure_database(conn)
        for row in rows:
            conn.execute(
                """
                INSERT INTO zhejiang_admissions (
                    year, school_code, school_name, school_name_raw, major_code, major_name,
                    first_stage_plan_count, first_stage_min_score, first_stage_min_rank,
                    second_stage_plan_count, second_stage_min_score, second_stage_min_rank,
                    plan_count_for_trend, admitted_count, duration, avg_score,
                    selection_requirements, annual_source_file, annual_page, annual_match_status,
                    final_min_score, final_min_rank,
                    source_url, source_first_url, source_second_url,
                    verification_status, data_note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(year, school_code, major_code, school_name, major_name)
                DO UPDATE SET
                    school_name_raw=excluded.school_name_raw,
                    first_stage_plan_count=excluded.first_stage_plan_count,
                    first_stage_min_score=excluded.first_stage_min_score,
                    first_stage_min_rank=excluded.first_stage_min_rank,
                    second_stage_plan_count=excluded.second_stage_plan_count,
                    second_stage_min_score=excluded.second_stage_min_score,
                    second_stage_min_rank=excluded.second_stage_min_rank,
                    plan_count_for_trend=excluded.plan_count_for_trend,
                    admitted_count=excluded.admitted_count,
                    duration=excluded.duration,
                    avg_score=excluded.avg_score,
                    selection_requirements=excluded.selection_requirements,
                    annual_source_file=excluded.annual_source_file,
                    annual_page=excluded.annual_page,
                    annual_match_status=excluded.annual_match_status,
                    final_min_score=excluded.final_min_score,
                    final_min_rank=excluded.final_min_rank,
                    source_url=excluded.source_url,
                    source_first_url=excluded.source_first_url,
                    source_second_url=excluded.source_second_url,
                    verification_status=excluded.verification_status,
                    data_note=excluded.data_note
                """,
                tuple(row[field] for field in CSV_FIELDS if field not in {"province", "batch", "subject_type"}),
            )
            payload = {
                "year": row["year"],
                "province": "浙江",
                "school_name": row["school_name"],
                "major_name": row["major_name"],
                "subject_type": "综合",
                "batch": "普通类平行录取",
                "min_score": row["final_min_score"],
                "avg_score": row["avg_score"],
                "max_score": None,
                "min_rank": row["final_min_rank"],
                "plan_count": row["plan_count_for_trend"],
                "admitted_count": row["admitted_count"],
                "selection_requirements": row["selection_requirements"],
                "tuition": None,
                "school_nature": "民办" if "民办" in row["school_name_raw"] else None,
                "school_level": None,
                "school_region": None,
                "source_url": row["source_url"],
                "source_title": f"浙江省教育考试院 {row['year']}年普通类平行投档分数线",
                "published_at": None,
            }
            conn.execute(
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
                    row["year"],
                    "浙江",
                    row["school_name"],
                    row["major_name"],
                    "综合",
                    "普通类平行录取",
                    json.dumps(payload, ensure_ascii=False),
                    row["source_url"],
                    payload["source_title"],
                    now,
                ),
            )
        count = conn.execute(
            "SELECT COUNT(*) FROM official_admissions WHERE province = '浙江' AND year BETWEEN 2021 AND 2025"
        ).fetchone()[0]
        detailed_count = conn.execute("SELECT COUNT(*) FROM zhejiang_admissions").fetchone()[0]
    if detailed_count != len(rows):
        raise RuntimeError(f"浙江明细表写入数量不一致: {detailed_count} != {len(rows)}")
    return int(count), int(detailed_count)


def build_manifest(
    rows: list[dict[str, Any]], db_count: int, detailed_db_count: int, annual_stats: dict[int, dict[str, Any]]
) -> dict[str, Any]:
    raw_files = sorted(
        path for path in RAW_DIR.iterdir() if path.is_file() and path.suffix.lower() in {".xls", ".pdf", ".rar"}
    )
    by_year: dict[str, Any] = {}
    for year in range(2021, 2026):
        year_rows = [row for row in rows if row["year"] == year]
        by_year[str(year)] = {
            "records": len(year_rows),
            "schools": len({row["school_name"] for row in year_rows}),
            "rank_complete": sum(row["final_min_rank"] is not None for row in year_rows),
            "entered_second_stage": sum(row["second_stage_min_score"] is not None for row in year_rows),
            "annual_enriched": sum(row["admitted_count"] is not None for row in year_rows),
            "source_pages": SOURCE_PAGES[year],
        }
    return {
        "dataset": "浙江省普通高校招生普通类平行投档数据",
        "scope": "全国高校在浙江省的普通类专业平行投档，2021-2025",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "records": len(rows),
        "database_records": db_count,
        "detailed_database_records": detailed_db_count,
        "schools": len({row["school_name"] for row in rows}),
        "years": by_year,
        "annual": {str(year): stats for year, stats in sorted(annual_stats.items())},
        "raw_files": [
            {"file": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)}
            for path in raw_files
        ],
        "limitations": [
            "当前结构化主表来自一、二段投档XLS，不包含提前批、艺术、体育、强基、三位一体等类型",
            "计划数来自分段投档XLS；实际录取人数仅在成功匹配年度官方汇编时填充，两者不混用",
            "2021-2022年实录人数、学制、平均分和选科要求优先来自用户提供的WPS转换Word；2023-2025年来自PDF文本层解析",
            "Word转换件中与一、二段投档XLS主表无法唯一匹配或明显异常的记录已单独输出到异常CSV，未强行回填",
            "学费、学校性质和校区仍需从当年招生计划或高校章程补充",
        ],
    }


def write_docx_anomalies(rows: list[dict[str, Any]], years: set[int]) -> Path | None:
    anomaly_rows: list[dict[str, Any]] = []
    by_year_school: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for row in rows:
        if row["year"] in years:
            by_year_school.setdefault((row["year"], row["school_code"]), []).append(row)

    for year in sorted(years):
        annual_rows, parse_failures = read_annual_pdf(year)
        for failure in parse_failures:
            anomaly_rows.append(
                {
                    "year": year,
                    "reason": failure.get("reason", "parse_failure"),
                    "school_code": failure.get("school_code"),
                    "docx_school_name": failure.get("school_name"),
                    "docx_major_name": failure.get("line") or failure.get("cells"),
                    "docx_admitted_count": None,
                    "docx_min_score": None,
                    "docx_min_rank": None,
                    "matched_school_name": None,
                    "matched_major_name": None,
                    "matched_plan_count": None,
                    "matched_admitted_count": None,
                    "note": json.dumps(failure, ensure_ascii=False),
                }
            )
        for annual in annual_rows:
            candidates = [
                row
                for row in by_year_school.get((year, annual["school_code"]), [])
                if annual_score_rank_matches(row, annual)
            ]
            reason: str | None = None
            matched: dict[str, Any] | None = None
            note = ""
            if not candidates:
                reason = "no_score_rank_match"
                note = "Word记录的最低分/位次在当前一、二段投档XLS主表中没有唯一对应记录"
            elif len(candidates) > 1:
                reason = "ambiguous_score_rank_match"
                note = f"同一院校内有{len(candidates)}条主表记录与Word最低分/位次相同"
                matched = candidates[0]
            else:
                matched = candidates[0]
                if plausible_admitted_count(matched, annual["admitted_count"]) is None:
                    reason = "implausible_admitted_count"
                    note = "Word实录人数相对投档计划数明显偏大，按OCR/转换异常处理，未用于回填"
                elif normalize_major_key(matched["major_name"]) != normalize_major_key(
                    annual["major_name"]
                ) and not annual_major_fuzzy_matches(matched["major_name"], annual["major_name"]):
                    reason = "name_mismatch_score_rank_match"
                    note = "最低分/位次可定位，但Word专业名与投档XLS专业名差异较大，可能是Word OCR误字或口径差异"
            if reason:
                anomaly_rows.append(
                    {
                        "year": year,
                        "reason": reason,
                        "school_code": annual["school_code"],
                        "docx_school_name": annual["school_name"],
                        "docx_major_name": annual["major_name"],
                        "docx_admitted_count": annual["admitted_count"],
                        "docx_min_score": annual["tail_numbers"][0] if annual["tail_numbers"] else None,
                        "docx_min_rank": annual["tail_numbers"][1] if len(annual["tail_numbers"]) > 1 else None,
                        "matched_school_name": matched["school_name"] if matched else None,
                        "matched_major_name": matched["major_name"] if matched else None,
                        "matched_plan_count": matched["plan_count_for_trend"] if matched else None,
                        "matched_admitted_count": matched["admitted_count"] if matched else None,
                        "note": note,
                    }
                )
    if not anomaly_rows:
        return None
    path = NORMALIZED_DIR / "zhejiang_annual_docx_anomalies_2021_2022.csv"
    write_csv(
        anomaly_rows,
        path,
        [
            "year",
            "reason",
            "school_code",
            "docx_school_name",
            "docx_major_name",
            "docx_admitted_count",
            "docx_min_score",
            "docx_min_rank",
            "matched_school_name",
            "matched_major_name",
            "matched_plan_count",
            "matched_admitted_count",
            "note",
        ],
    )
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="整理浙江省2021-2025普通类专业投档数据")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--no-db", action="store_true")
    args = parser.parse_args()

    rows: list[dict[str, Any]] = []
    annual_stats: dict[int, dict[str, Any]] = {}
    for year in range(2021, 2026):
        year_rows = merge_year(year)
        if year in ANNUAL_PDFS:
            year_rows, annual_stats[year] = enrich_with_annual(year, year_rows)
        rows.extend(year_rows)
    csv_path = NORMALIZED_DIR / "zhejiang_admissions_2021_2025.csv"
    write_csv(rows, csv_path)
    for year in range(2021, 2026):
        write_csv(
            [row for row in rows if row["year"] == year],
            NORMALIZED_DIR / f"zhejiang_admissions_{year}_workbook.csv",
            WORKBOOK_FIELDS,
        )
    db_count, detailed_db_count = (0, 0) if args.no_db else import_database(rows, args.db)
    anomaly_path = write_docx_anomalies(rows, set(ANNUAL_DOCXS))
    manifest = build_manifest(rows, db_count, detailed_db_count, annual_stats)
    if anomaly_path:
        manifest["annual_docx_anomalies"] = str(anomaly_path)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MANIFEST_DIR / "zhejiang_admissions_2021_2025.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"csv": str(csv_path), "manifest": str(manifest_path), **manifest}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
