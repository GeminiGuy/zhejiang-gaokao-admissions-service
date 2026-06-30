#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="调用本地高考志愿参考服务")
    result.add_argument("--service-url", default="http://127.0.0.1:8765")
    result.add_argument("--input", type=Path, help="完整请求 JSON 文件")
    result.add_argument("--year", type=int)
    result.add_argument("--province")
    result.add_argument("--city")
    result.add_argument("--scheme", choices=["文理", "3+1+2", "3+3"])
    result.add_argument("--subjects", nargs="+")
    result.add_argument("--score", type=int)
    result.add_argument("--rank", type=int)
    result.add_argument("--interests", nargs="*", default=[])
    result.add_argument("--regions", nargs="*", default=[])
    result.add_argument("--public-only", action="store_true")
    result.add_argument("--tuition-max", type=int)
    result.add_argument("--career-goal")
    result.add_argument("--school-level")
    result.add_argument("--excluded-majors", nargs="*", default=[])
    result.add_argument("--excluded-regions", nargs="*", default=[])
    result.add_argument("--per-tier", type=int, default=8)
    result.add_argument("--dry-run", action="store_true")
    return result


def build_payload(args: argparse.Namespace) -> dict:
    if args.input:
        return json.loads(args.input.read_text(encoding="utf-8"))
    missing = [
        name
        for name, value in {
            "--year": args.year,
            "--province": args.province,
            "--subjects": args.subjects,
            "--score": args.score,
        }.items()
        if value is None
    ]
    if missing:
        raise ValueError("缺少必填参数：" + "、".join(missing))
    return {
        "year": args.year,
        "province": args.province,
        "city": args.city,
        "exam_scheme": args.scheme,
        "subjects": args.subjects,
        "score": args.score,
        "rank": args.rank,
        "interests": args.interests,
        "preferences": {
            "regions": args.regions,
            "public_only": args.public_only,
            "tuition_max": args.tuition_max,
            "career_goal": args.career_goal,
            "school_level": args.school_level,
            "excluded_majors": args.excluded_majors,
            "excluded_regions": args.excluded_regions,
        },
        "per_tier": args.per_tier,
    }


def main() -> int:
    args = parser().parse_args()
    try:
        payload = build_payload(args)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"请求无效：{exc}", file=sys.stderr)
        return 2
    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        args.service_url.rstrip("/") + "/v1/recommendations",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=90) as response:
            result = json.load(response)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"服务返回 HTTP {exc.code}: {detail}", file=sys.stderr)
        return 1
    except URLError as exc:
        print(f"无法连接本地推荐服务：{exc.reason}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
