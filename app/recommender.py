from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import datetime, timezone
from statistics import median
from typing import Any, Protocol

from .db import Database
from .employment import EmploymentEvaluator
from .interest import interest_score, major_directions
from .models import CandidateSeed, HistoryRecord, RecommendationRequest
from .providers.lx91 import ProviderError


class RecommendationProvider(Protocol):
    async def rank_for_score(self, request: RecommendationRequest) -> dict[str, Any]: ...

    async def discover_candidates(
        self, request: RecommendationRequest, rank: int
    ) -> list[CandidateSeed]: ...

    async def history(
        self, request: RecommendationRequest, seed: CandidateSeed
    ) -> list[HistoryRecord]: ...


class Recommender:
    def __init__(self, database: Database, provider: RecommendationProvider) -> None:
        self.database = database
        self.provider = provider
        self.employment = EmploymentEvaluator(database)

    async def recommend(self, request: RecommendationRequest) -> dict[str, Any]:
        warnings: list[str] = []
        scheme = request.exam_scheme or infer_exam_scheme(request.province, request.year)
        normalized_request = request.model_copy(update={"exam_scheme": scheme})
        subject_error = subject_combination_error(scheme, request.subjects)
        if subject_error:
            profile = {
                "year": request.year,
                "province": request.province,
                "city": request.city,
                "exam_scheme": scheme,
                "subjects": request.subjects,
                "score": request.score,
                "rank": request.rank,
                "score_lines": score_line_context(request.province, request.year, request.score),
                "interests": request.interests,
                "preferences": request.preferences.model_dump(),
            }
            return {
                "profile": profile,
                "rank_result": {"rank": request.rank},
                "major_directions": major_directions(request.interests),
                "strategy_summary": strategy_summary(
                    normalized_request,
                    {"rank": request.rank},
                    {"chong": [], "wen": [], "bao": []},
                    [subject_error],
                ),
                "tiers": {"chong": [], "wen": [], "bao": []},
                "data_quality": {
                    "status": "blocked",
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "warnings": [subject_error],
                },
                "checklist": checklist(),
                "disclaimer": disclaimer(),
            }

        rank_result: dict[str, Any]
        if request.rank:
            rank_result = {
                "rank": request.rank,
                "total_candidates": None,
                "percentile": None,
                "source_tier": "user_provided",
                "verification_status": "user_provided",
            }
        else:
            rank_result = self.database.zhejiang_rank_for_score(
                request.year, request.score, province=request.province
            )
            if rank_result:
                warnings.append("已使用本地官方一分一段表将分数换算为位次")
            else:
                try:
                    rank_result = await self.provider.rank_for_score(normalized_request)
                except ProviderError as exc:
                    rank_result = {"rank": None, "error": str(exc)}
                    warnings.append("无法把分数换算为位次；提供本人位次后才能生成冲稳保清单")

        rank = rank_result.get("rank")
        profile = {
            "year": request.year,
            "province": request.province,
            "city": request.city,
            "exam_scheme": scheme,
            "subjects": request.subjects,
            "score": request.score,
            "rank": rank,
            "score_lines": score_line_context(request.province, request.year, request.score),
            "interests": request.interests,
            "preferences": request.preferences.model_dump(),
        }
        base_response = {
            "profile": profile,
            "rank_result": rank_result,
            "major_directions": major_directions(request.interests),
        }
        if not rank:
            empty_tiers: dict[str, list[dict[str, Any]]] = {"chong": [], "wen": [], "bao": []}
            return {
                **base_response,
                "strategy_summary": strategy_summary(normalized_request, rank_result, empty_tiers, warnings),
                "tiers": empty_tiers,
                "data_quality": {
                    "status": "blocked",
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "warnings": warnings,
                },
                "checklist": checklist(),
                "disclaimer": disclaimer(),
            }

        official_seeds = self.database.official_seeds(request.province, request.year - 5)
        try:
            provider_seeds = await self.provider.discover_candidates(normalized_request, rank)
        except ProviderError as exc:
            provider_seeds = []
            warnings.append(str(exc))
        seeds = _merge_seeds(official_seeds, provider_seeds)
        plan_gate = CurrentYearPlanGate.for_request(self.database, normalized_request)
        if plan_gate.required:
            seeds, gate_warnings = plan_gate.apply(seeds)
            warnings.extend(gate_warnings)
        eligible: list[CandidateSeed] = []
        exclusion_reasons: dict[str, int] = {}
        exclusion_examples: dict[str, list[str]] = {}
        for seed in seeds:
            allowed, reason = eligible_candidate(normalized_request, seed)
            if allowed:
                eligible.append(seed)
            elif reason:
                key = exclusion_reason_key(reason)
                exclusion_reasons[key] = exclusion_reasons.get(key, 0) + 1
                exclusion_examples.setdefault(key, [])
                if len(exclusion_examples[key]) < 3:
                    example = reason.removeprefix("已排除选科不符专业：")
                    example = example.removeprefix("已按中外合作态度排除中外合作候选：")
                    exclusion_examples[key].append(example)
        warnings.extend(format_exclusion_warnings(exclusion_reasons, exclusion_examples))

        eligible = sorted(
            eligible,
            key=lambda item: abs((item.min_rank or rank) - rank) if item.min_rank else 10**9,
        )
        eligible = deduplicate_candidate_seeds(eligible)
        tier_limits = tier_limits_for_request(normalized_request)
        limit = min(max(max(tier_limits.values()) * 20, 120), 600)
        eligible = eligible[:limit]
        semaphore = asyncio.Semaphore(6)

        async def evaluate(seed: CandidateSeed) -> dict[str, Any] | None:
            async with semaphore:
                return await self._evaluate_candidate(normalized_request, rank, seed)

        evaluated = await asyncio.gather(*(evaluate(seed) for seed in eligible))
        evaluated_candidates = [candidate for candidate in evaluated if candidate]
        if normalized_request.interests:
            mismatched_count = sum(
                1 for candidate in evaluated_candidates if explicit_interest_mismatch(candidate)
            )
            if mismatched_count:
                warnings.append(
                    f"已按兴趣方向排除{mismatched_count}个专业不匹配候选，未为凑满名额放宽专业匹配"
                )
            evaluated_candidates = [
                candidate
                for candidate in evaluated_candidates
                if not explicit_interest_mismatch(candidate)
            ]
        tiers: dict[str, list[dict[str, Any]]] = {"chong": [], "wen": [], "bao": []}
        for candidate in evaluated_candidates:
            if candidate["tier"] in tiers:
                tiers[candidate["tier"]].append(candidate)
        for key in tiers:
            tiers[key] = sorted(
                tiers[key],
                key=lambda item: (
                    item["composite_score"] + decision_sort_adjustment(item, normalized_request.preferences),
                    item["composite_score"],
                ),
                reverse=True,
            )[: tier_limits[key]]

        counts = {key: len(value) for key, value in tiers.items()}
        verified_candidates = sum(
            candidate["verification_status"] == "verified"
            for candidates in tiers.values()
            for candidate in candidates
        )
        if counts["bao"] == 0:
            warnings.append("没有满足官方核验和安全边际要求的保底项，请补充官方录取记录后复算")

        return {
            **base_response,
            "strategy_summary": strategy_summary(normalized_request, rank_result, tiers, warnings),
            "tiers": tiers,
            "data_quality": {
                "status": "ready" if any(counts.values()) and verified_candidates else "partial",
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "candidate_seeds": len(seeds),
                "eligible_candidates": len(eligible),
                "tier_counts": counts,
                "tier_limits": tier_limits,
                "verified_candidates": verified_candidates,
                "official_seed_count": len(official_seeds),
                "current_year_plan_gate": plan_gate.summary(),
                "warnings": list(dict.fromkeys(warnings))[:30],
            },
            "checklist": checklist(),
            "disclaimer": disclaimer(),
        }

    async def _evaluate_candidate(
        self, request: RecommendationRequest, rank: int, seed: CandidateSeed
    ) -> dict[str, Any] | None:
        official = self.database.official_history(
            request.province,
            seed.history_school_name or seed.school_name,
            seed.history_major_name or seed.major_name,
            request.year - 5,
        )
        zhejiang_detail = zhejiang_detailed_history_records(
            self.database,
            school_name=seed.history_school_name or seed.school_name,
            major_name=seed.major_name,
            current_year=request.year,
        ) if request.province == "浙江" else []
        if request.province == "浙江" and not zhejiang_detail and seed.history_major_name:
            zhejiang_detail = zhejiang_detailed_history_records(
                self.database,
                school_name=seed.history_school_name or seed.school_name,
                major_name=seed.history_major_name,
                current_year=request.year,
            )
        if zhejiang_detail:
            history = zhejiang_detail
        else:
            try:
                external = await self.provider.history(request, seed)
            except ProviderError:
                external = []
            history = merge_history(official, external)
        history = [
            record
            for record in history
            if request.year - 5 <= record.year < request.year
        ]
        valid = [record for record in history if record.min_rank and record.verification_status != "invalid"]
        if len({record.year for record in valid}) < 3:
            return None

        ranks = [record.min_rank for record in valid if record.min_rank]
        strictest = min(ranks)
        middle = float(median(ranks))
        easiest = max(ranks)
        plan = plan_trend(
            valid,
            current_year=request.year if seed.current_year_plan_count is not None else None,
            current_plan_count=seed.current_year_plan_count,
        )
        verified = any(is_verified_history(record) for record in valid)

        if rank <= strictest * 0.95 and not plan["shrunk_over_20_percent"]:
            tier = "bao"
        elif rank < middle:
            tier = "wen"
        elif rank <= min(easiest * 1.05, middle * 1.10):
            tier = "chong"
        else:
            return None
        tier_warning = None
        if tier == "bao" and not verified:
            tier = "wen"
            tier_warning = "仅有未核验免费数据，已从保底降为稳妥"

        volatility_ratio = (easiest - strictest) / middle if middle else 1.0
        volatility = "低" if volatility_ratio <= 0.10 else "中" if volatility_ratio <= 0.25 else "高"
        admission_score = clamp(50.0 + ((middle - rank) / middle) * 220.0)
        interest_value, matched_interests = interest_score(seed.major_name, request.interests)
        employment = self.employment.evaluate(seed.major_name, request.year)
        weights = effective_weights(interest_value, employment["score"])
        composite = admission_score * weights["admission"]
        if interest_value is not None:
            composite += interest_value * weights["interest"]
        if employment["score"] is not None:
            composite += employment["score"] * weights["employment"]

        risks: list[str] = []
        if tier_warning:
            risks.append(tier_warning)
        if volatility == "高":
            risks.append("近五年最低位次波动较大")
        if plan["shrunk_over_20_percent"]:
            risks.append("最新计划较此前中位数缩减超过20%")
        if employment["warning"]:
            risks.append(employment["warning"])
        if not verified:
            risks.append("录取数据尚未由省考试院或高校官网核验")
        if seed.tuition is None:
            risks.append("学费缺失，填报前需查招生章程")
        if seed.current_year_plan_count is not None:
            risks.append("2026计划人数仅表示招生计划，不等同于实际录取人数")

        reasons = [f"当前位次与近五年专业最低位次形成{tier_label(tier)}匹配"]
        if seed.current_year_plan_count is not None:
            reasons.append(f"已核验当年浙江招生计划：{seed.current_year_plan_count}人")
        if matched_interests:
            reasons.append("匹配兴趣：" + "、".join(matched_interests))
        if employment["label"] != "证据不足":
            reasons.append(f"专业就业证据趋势为{employment['label']}")
        decision_tags, caution_tags = candidate_decision_tags(
            seed=seed,
            tier=tier,
            volatility=volatility,
            plan=plan,
            employment=employment,
            matched_interests=matched_interests,
            verified=verified,
            preferences=request.preferences,
        )

        candidate_payload = {
            "school_name": seed.school_name,
            "major_name": seed.major_name,
            "history_school_name": seed.history_school_name or seed.school_name,
            "history_major_name": seed.history_major_name or seed.major_name,
            "tier": tier,
            "current_rank": rank,
            "current_year_plan": current_year_plan_payload(seed),
            "history": [record.model_dump(mode="json") for record in history],
            "employment": employment,
            "decision_tags": decision_tags,
            "caution_tags": caution_tags,
            "calculation": {
                "strictest_rank": strictest,
                "median_rank": middle,
                "easiest_rank": easiest,
                "admission_score": round(admission_score, 2),
                "interest_score": interest_value,
                "employment_score": employment["score"],
                "weights": weights,
                "plan_trend": plan,
            },
        }
        candidate_id = hashlib.sha256(
            json.dumps(candidate_payload, ensure_ascii=False, sort_keys=True, default=str).encode()
        ).hexdigest()[:20]
        self.database.save_candidate_evidence(candidate_id, candidate_payload)

        return {
            "candidate_id": candidate_id,
            "school_name": seed.school_name,
            "major_name": seed.major_name,
            "tier": tier,
            "tier_label": tier_label(tier),
            "batch": seed.batch,
            "selection_requirements": seed.selection_requirements,
            "school_region": seed.school_region,
            "school_nature": seed.school_nature,
            "school_level": seed.school_level,
            "degree_level": seed.degree_level,
            "tuition": seed.tuition,
            "latest_plan_count": plan["latest"],
            "plan_trend": plan["label"],
            "current_year_plan": current_year_plan_payload(seed),
            "history_summary": {
                "years": sorted({record.year for record in valid}, reverse=True),
                "strictest_min_rank": strictest,
                "median_min_rank": round(middle),
                "easiest_min_rank": easiest,
                "volatility": volatility,
            },
            "recent_history": [
                {
                    "year": record.year,
                    "min_score": record.min_score,
                    "min_rank": record.min_rank,
                    "plan_count": record.plan_count,
                    "admitted_count": record.admitted_count,
                    "verification_status": record.verification_status,
                }
                for record in history
            ],
            "employment_heat": {
                "label": employment["label"],
                "evidence_count": employment["evidence_count"],
            },
            "interest_match": matched_interests,
            "composite_score": round(composite, 2),
            "score_breakdown": {
                "admission": round(admission_score, 2),
                "interest": interest_value,
                "employment": employment["score"],
                "weights": weights,
            },
            "decision_tags": decision_tags,
            "caution_tags": caution_tags,
            "decision_mode": request.preferences.decision_mode,
            "reasons": reasons,
            "risks": list(dict.fromkeys(risks)),
            "verification_status": "verified" if verified else "unverified",
            "sources": unique_sources(history, employment["evidence"], current_year_plan_payload(seed)),
        }


HARD_MAJOR_KEYWORDS = (
    "计算机",
    "软件",
    "人工智能",
    "数据",
    "信息安全",
    "网络",
    "电子",
    "通信",
    "微电子",
    "集成电路",
    "电气",
    "自动化",
    "机器",
    "智能制造",
    "控制",
    "光电",
)
WEAK_EMPLOYMENT_KEYWORDS = (
    "新闻",
    "传播",
    "管理",
    "旅游",
    "工商",
    "市场营销",
    "社会学",
    "哲学",
    "历史",
)
CORE_CITY_TERMS = ("杭州", "上海", "南京", "苏州", "深圳", "广州", "北京", "宁波", "成都", "武汉")


def strategy_summary(
    request: RecommendationRequest,
    rank_result: dict[str, Any],
    tiers: dict[str, list[dict[str, Any]]],
    warnings: list[str],
) -> dict[str, Any]:
    prefs = request.preferences
    rank = rank_result.get("rank") or request.rank
    total = sum(len(candidates) for candidates in tiers.values())
    position = f"{request.province}{request.year}年，{request.score}分"
    if rank:
        position += f"，参考位次约第{int(rank):,}名"
    position += "。"

    if prefs.family_support == "high_support":
        family_line = "家庭托举能力强，排序不必只盯学费，重点看专业平台、城市机会和读研/出国通道。"
    elif prefs.family_support == "budget_sensitive":
        family_line = "预算敏感，优先保就业确定性、低学费和足够安全边际。"
    else:
        family_line = "家庭支持处于常规区间，建议在专业硬度、学校层次和保底完整性之间做平衡。"

    mode_line = {
        "employment_first": "本轮按就业倒推优先：先看专业硬度，再看学校和城市。",
        "balanced": "本轮按均衡策略：专业、学校层次、城市和风险一起看。",
        "school_brand_first": "本轮偏学校层次：可以看名头，但不能为了壳子牺牲明显弱就业专业。",
        "city_first": "本轮偏城市机会：优先把实习、产业和长期发展城市放进排序。",
        "overseas_path": "本轮偏升学/出国通道：中外合作和全英文项目可以进入主线，但要核验英语和自驱力。",
    }[prefs.decision_mode]

    priority_order = priority_order_for_preferences(prefs)
    avoidance = avoidance_advice_for_preferences(prefs, tiers, warnings)
    checks = [
        "逐项核对省考试院系统中的专业代码、计划人数、选科要求和校区。",
        "阅读高校招生章程，确认单科成绩、外语语种、身体条件和中外合作说明。",
        "把保底项单独复核，不要把历史匹配当作录取承诺。",
    ]
    if prefs.coop_program != "avoid" or prefs.decision_mode == "overseas_path":
        checks.append("中外合作或全英文项目要额外核验学费、授课语言、出国比例和学位证书。")
    if prefs.education_goal in {"domestic_grad", "overseas_grad"}:
        checks.append("读研取向要补查学院培养方案、推免政策、竞赛科研资源和往届升学去向。")

    headline = "先补齐位次和候选数据，再做就业倒推判断。"
    if total:
        if prefs.family_support == "high_support" and prefs.decision_mode in {"overseas_path", "city_first"}:
            headline = "这轮重点不是省钱，是用家庭托举换专业平台、城市机会和后续通道。"
        elif prefs.decision_mode == "employment_first" or prefs.family_support == "budget_sensitive":
            headline = "这轮先保就业确定性，别为了学校名头牺牲专业硬度和安全边际。"
        elif prefs.decision_mode == "school_brand_first":
            headline = "学校层次可以冲，但弱就业专业和小计划波动要单独排雷。"
        else:
            headline = "按就业倒推看，先守住专业硬度，再在学校层次和城市之间取舍。"

    return {
        "headline": headline,
        "positioning": [position, family_line, mode_line],
        "priority_order": priority_order,
        "avoidance_advice": avoidance,
        "next_checks": checks,
    }


def priority_order_for_preferences(prefs: Any) -> list[str]:
    if prefs.decision_mode == "employment_first":
        return ["专业硬度和岗位不可替代性", "保底安全边际", "城市产业机会", "学校层次", "学费与家庭负担"]
    if prefs.decision_mode == "school_brand_first":
        return ["学校层次和平台", "专业是否明显拖后腿", "历史位次安全边际", "城市机会", "学费与项目限制"]
    if prefs.decision_mode == "city_first":
        return ["城市产业和实习机会", "专业硬度", "历史位次安全边际", "学校层次", "通勤与长期发展"]
    if prefs.decision_mode == "overseas_path":
        return ["授课语言和出国/升学通道", "专业硬度", "家庭资金承受力", "学校平台", "历史位次安全边际"]
    if prefs.family_support == "budget_sensitive":
        return ["保底安全边际", "专业硬度", "低学费和公办属性", "城市机会", "学校层次"]
    return ["专业硬度", "历史位次安全边际", "学校层次", "城市机会", "学费和项目限制"]


def avoidance_advice_for_preferences(
    prefs: Any,
    tiers: dict[str, list[dict[str, Any]]],
    warnings: list[str],
) -> list[str]:
    advice: list[str] = []
    if not tiers.get("bao"):
        advice.append("保底项不足时先补保底，不要把稳妥项当保底使用。")
    if prefs.family_support == "budget_sensitive":
        advice.append("预算敏感家庭慎选高学费、中外合作和出口不清的项目。")
    if prefs.family_support == "high_support":
        advice.append("高托举家庭也不要把钱花成任性，中外合作必须核验英语、自驱力和出口。")
    if prefs.decision_mode == "school_brand_first":
        advice.append("冲学校层次可以，但遇到弱就业专业要降权，不要只买学校壳子。")
    if prefs.risk_preference == "safe":
        advice.append("稳健策略下，小计划、计划缩减和高波动候选不要放在关键保底位置。")
    if any("计划" in warning for warning in warnings):
        advice.append("当年计划和历史录取口径不同，正式填报前要逐项复核。")
    return list(dict.fromkeys(advice))[:5]


def candidate_decision_tags(
    *,
    seed: CandidateSeed,
    tier: str,
    volatility: str,
    plan: dict[str, Any],
    employment: dict[str, Any],
    matched_interests: list[str],
    verified: bool,
    preferences: Any,
) -> tuple[list[str], list[str]]:
    tags: list[str] = []
    cautions: list[str] = []
    major = seed.major_name
    school = seed.school_name
    region = seed.school_region or infer_region_from_school_name(school) or ""
    tuition = seed.tuition or 0
    coop = is_coop_program(seed)
    hard_major = is_hard_major(major)
    brand = is_brand_school(school, seed.school_level)

    if hard_major:
        tags.append("就业硬通货")
        if preferences.decision_mode in {"employment_first", "balanced"}:
            tags.append("专业优先")
    if matched_interests:
        tags.append("兴趣命中")
    if region and any(city in region or city in school for city in CORE_CITY_TERMS):
        tags.append("城市红利")
    if brand:
        tags.append("学校层次")
    if tier == "bao":
        tags.append("安全边际")
    if coop and (
        preferences.family_support == "high_support"
        or preferences.coop_program == "preferred"
        or preferences.decision_mode == "overseas_path"
        or preferences.education_goal == "overseas_grad"
    ):
        tags.append("花钱换通道")
    if preferences.education_goal in {"domestic_grad", "overseas_grad"} and brand:
        tags.append("升学平台")

    if seed.current_year_plan_count is not None and seed.current_year_plan_count <= 2:
        cautions.append("小计划风险")
    if plan.get("shrunk_over_20_percent"):
        cautions.append("计划缩减")
    if volatility == "高":
        cautions.append("高波动")
    if employment.get("warning") or employment.get("label") == "证据不足":
        cautions.append("就业证据待补")
    if not verified:
        cautions.append("数据待核验")
    if coop and preferences.coop_program == "avoid":
        cautions.append("中外合作不匹配")
    if tuition >= 30000 and preferences.family_support == "budget_sensitive":
        cautions.append("高学费压力")
    if coop and ("全英文" in major or "英语" in major):
        cautions.append("英语与自驱力核验")
    if preferences.decision_mode == "school_brand_first" and brand and not hard_major:
        cautions.append("名校壳子风险")
    if any(keyword in major for keyword in WEAK_EMPLOYMENT_KEYWORDS) and not hard_major:
        cautions.append("弱就业专业慎选")
    if preferences.risk_preference == "safe" and tier == "chong":
        cautions.append("稳健策略不宜重仓")

    return list(dict.fromkeys(tags))[:5], list(dict.fromkeys(cautions))[:5]


def decision_sort_adjustment(candidate: dict[str, Any], prefs: Any) -> float:
    adjustment = 0.0
    tags = set(candidate.get("decision_tags") or [])
    cautions = set(candidate.get("caution_tags") or [])
    if prefs.decision_mode == "employment_first":
        if "就业硬通货" in tags:
            adjustment += 6
        if "专业优先" in tags:
            adjustment += 3
    elif prefs.decision_mode == "school_brand_first":
        if "学校层次" in tags:
            adjustment += 5
        if "名校壳子风险" in cautions:
            adjustment -= 4
    elif prefs.decision_mode == "city_first":
        if "城市红利" in tags:
            adjustment += 6
    elif prefs.decision_mode == "overseas_path":
        if "花钱换通道" in tags:
            adjustment += 6
        if "英语与自驱力核验" in cautions:
            adjustment -= 1
    if prefs.family_support == "budget_sensitive" and "高学费压力" in cautions:
        adjustment -= 8
    if prefs.risk_preference == "safe":
        if "小计划风险" in cautions:
            adjustment -= 4
        if "计划缩减" in cautions:
            adjustment -= 4
        if "高波动" in cautions:
            adjustment -= 3
    if prefs.risk_preference == "aggressive" and candidate.get("tier") == "chong":
        adjustment += 2
    return adjustment


def is_hard_major(major_name: str) -> bool:
    return any(keyword in major_name for keyword in HARD_MAJOR_KEYWORDS)


def is_brand_school(school_name: str, school_level: str | None) -> bool:
    haystack = f"{school_name} {school_level or ''}"
    return any(term in haystack for term in ("双一流", "985", "211"))


def is_coop_program(seed: CandidateSeed) -> bool:
    haystack = " ".join(
        item
        for item in (seed.school_name, seed.major_name, seed.batch)
        if item
    )
    return "中外合作" in haystack or "合作办学" in haystack or (seed.tuition or 0) >= 30000


def is_declared_coop_program(seed: CandidateSeed) -> bool:
    haystack = " ".join(
        item
        for item in (seed.school_name, seed.major_name, seed.batch, seed.selection_requirements)
        if item
    )
    return "中外合作" in haystack or "合作办学" in haystack


def infer_exam_scheme(province: str, year: int) -> str:
    three_plus_three_start = {
        "上海": 2017,
        "浙江": 2017,
        "北京": 2020,
        "天津": 2020,
        "山东": 2020,
        "海南": 2020,
    }
    if year >= three_plus_three_start.get(province, 9999):
        return "3+3"
    three_plus_one_plus_two_start = {
        "河北": 2021,
        "辽宁": 2021,
        "江苏": 2021,
        "福建": 2021,
        "湖北": 2021,
        "湖南": 2021,
        "广东": 2021,
        "重庆": 2021,
        "吉林": 2024,
        "黑龙江": 2024,
        "安徽": 2024,
        "江西": 2024,
        "广西": 2024,
        "贵州": 2024,
        "甘肃": 2024,
        "山西": 2025,
        "河南": 2025,
        "陕西": 2025,
        "内蒙古": 2025,
        "四川": 2025,
        "云南": 2025,
        "宁夏": 2025,
        "青海": 2025,
    }
    if year >= three_plus_one_plus_two_start.get(province, 9999):
        return "3+1+2"
    return "文理"


ZHEJIANG_SCORE_LINES: dict[int, dict[str, Any]] = {
    2026: {
        "province": "浙江",
        "category": "普通类",
        "first_stage": 494,
        "second_stage": 266,
        "special_type_control": 594,
        "published_at": "2026-06-25 13:22",
        "source_title": "2026年浙江省普通高校招生各类别分数线",
        "source_url": "user-provided:image:codex-clipboard-783a5203-773c-42af-a91d-a45b6b85c5d0.png",
        "verification_status": "user_provided_official_screenshot",
        "notes": [
            "特殊类型招生控制线用于强基计划、军校等提前录取或特殊类型招生录取",
            "第二段录取完成后，将根据缺额计划和生源情况决定是否适当扩大比例征求志愿",
        ],
    }
}


def score_line_context(province: str, year: int, score: int | None = None) -> dict[str, Any] | None:
    if province != "浙江":
        return None
    line = ZHEJIANG_SCORE_LINES.get(year)
    if not line:
        return None
    result = dict(line)
    if score is not None:
        result["distance"] = {
            "special_type_control": score - line["special_type_control"],
            "first_stage": score - line["first_stage"],
            "second_stage": score - line["second_stage"],
        }
        if score >= line["special_type_control"]:
            result["position_label"] = "高于特殊类型招生控制线"
        elif score >= line["first_stage"]:
            result["position_label"] = "高于普通类第一段线"
        elif score >= line["second_stage"]:
            result["position_label"] = "高于普通类第二段线"
        else:
            result["position_label"] = "低于普通类第二段线"
    return result


def subject_combination_error(scheme: str, subjects: list[str]) -> str | None:
    if scheme == "文理":
        if len(subjects) != 1 or subjects[0] not in {"文科", "理科"}:
            return "旧文理模式请只提供“文科”或“理科”"
        return None
    allowed = {"物理", "化学", "生物", "历史", "政治", "地理", "技术"}
    if len(subjects) != 3 or any(subject not in allowed for subject in subjects):
        return f"{scheme} 模式请提供三个完整选考科目"
    if scheme == "3+1+2" and len({"物理", "历史"}.intersection(subjects)) != 1:
        return "3+1+2 模式必须在物理和历史中选择且只选择一门"
    return None


def eligible_candidate(request: RecommendationRequest, seed: CandidateSeed) -> tuple[bool, str | None]:
    prefs = request.preferences
    if seed.batch and any(term in seed.batch for term in ("艺术", "体育", "强基", "军", "警")):
        return False, None
    if any(term in seed.major_name for term in prefs.excluded_majors):
        return False, None
    if seed.school_region and seed.school_region in prefs.excluded_regions:
        return False, None
    if prefs.regions and not region_matches(seed, prefs.regions):
        return False, None
    if prefs.public_only and not is_public_school_candidate(seed):
        return False, None
    if prefs.undergraduate_only and not is_undergraduate_candidate(seed):
        return False, None
    if prefs.school_level:
        if not seed.school_level or prefs.school_level not in seed.school_level:
            return False, None
    if prefs.tuition_max is not None and seed.tuition is not None and seed.tuition > prefs.tuition_max:
        return False, None
    if prefs.coop_program == "avoid" and is_declared_coop_program(seed):
        return False, f"已按中外合作态度排除中外合作候选：{seed.school_name} {seed.major_name}"
    requirements = seed.selection_requirements or ""
    if request.exam_scheme != "文理" and not selection_requirements_satisfied(
        requirements, request.subjects
    ):
        return False, f"已排除选科不符专业：{seed.school_name} {seed.major_name}"
    if request.exam_scheme == "文理" and seed.subject_type:
        stream = "理" if any("理" in item for item in request.subjects) else "文"
        if ("理" in seed.subject_type and stream != "理") or ("文" in seed.subject_type and stream != "文"):
            return False, None
    return True, None


def region_matches(seed: CandidateSeed, regions: list[str]) -> bool:
    if not regions:
        return True
    haystacks = [seed.school_region or "", seed.school_name or ""]
    for region in regions:
        normalized = region.strip().removesuffix("市").removesuffix("省")
        if not normalized:
            continue
        if any(normalized in item for item in haystacks if item):
            return True
    return False


PRIVATE_SCHOOL_TERMS = ("民办", "独立学院")
PUBLIC_SCHOOL_TERMS = ("公办",)


def is_public_school_candidate(seed: CandidateSeed) -> bool:
    """Return False for rows explicitly marked as private/independent.

    Zhejiang 2026 plan rows often encode nature in school_name, e.g.
    温州商学院(温州)(民办学校) or 南京工业大学浦江学院(南京)(独立学院),
    while school_nature can be empty. The public-only filter must inspect both.
    """

    haystack = " ".join(
        item
        for item in (seed.school_nature, seed.school_name, seed.history_school_name)
        if item
    )
    if any(term in haystack for term in PRIVATE_SCHOOL_TERMS):
        return False
    if seed.school_nature and any(term in seed.school_nature for term in PUBLIC_SCHOOL_TERMS):
        return True
    # Keep unknown nature rows unless they are explicitly private/independent.
    return True


def is_undergraduate_candidate(seed: CandidateSeed) -> bool:
    degree = seed.degree_level or ""
    if degree:
        return "本科" in degree
    batch = seed.batch or ""
    if "专科" in batch or "高职" in batch:
        return False
    if "本科" in batch:
        return True
    # Non-Zhejiang/provider rows may not carry degree_level; avoid over-filtering.
    return True


def exclusion_reason_key(reason: str) -> str:
    if reason.startswith("已排除选科不符专业："):
        return "subject_mismatch"
    if reason.startswith("已按中外合作态度排除中外合作候选："):
        return "coop_avoid"
    return reason


def format_exclusion_warnings(
    counts: dict[str, int], examples: dict[str, list[str]]
) -> list[str]:
    warnings: list[str] = []
    for key, count in counts.items():
        if key == "subject_mismatch":
            sample = "；".join(examples.get(key, []))
            suffix = f"，例如：{sample}" if sample else ""
            warnings.append(f"已按2026选科要求排除{count}个选科不符候选{suffix}")
        elif key == "coop_avoid":
            sample = "；".join(examples.get(key, []))
            suffix = f"，例如：{sample}" if sample else ""
            warnings.append(f"已按中外合作态度排除{count}个中外合作候选{suffix}")
        else:
            warnings.append(key if count == 1 else f"{key}（{count}项）")
    return warnings


def selection_requirements_satisfied(requirements: str, subjects: list[str]) -> bool:
    if not requirements or "不限" in requirements:
        return True
    canonical = ("物理", "化学", "生物", "历史", "政治", "地理")
    mentioned = [subject for subject in canonical if subject in requirements]
    if not mentioned:
        aliases = {
            "物": "物理",
            "化": "化学",
            "生": "生物",
            "史": "历史",
            "政": "政治",
            "地": "地理",
        }
        compact = requirements.replace(" ", "").replace("、", "")
        mentioned = [full for short, full in aliases.items() if short in compact]
    if not mentioned:
        return True
    selected = set(subjects)
    if "或" in requirements and not any(term in requirements for term in ("均须", "都须", "同时")):
        return any(subject in selected for subject in mentioned)
    return all(subject in selected for subject in mentioned)


def merge_history(official: list[HistoryRecord], external: list[HistoryRecord]) -> list[HistoryRecord]:
    merged: dict[int, HistoryRecord] = {record.year: record for record in external}
    for record in official:
        prior = merged.get(record.year)
        if prior and prior.min_rank and record.min_rank and prior.min_rank != record.min_rank:
            record.warnings.append("同年第三方最低位次与官方记录冲突，已采用官方值")
        merged[record.year] = record
    return sorted(merged.values(), key=lambda record: record.year, reverse=True)


def zhejiang_detailed_history_records(
    database: Database,
    *,
    school_name: str,
    major_name: str,
    current_year: int,
) -> list[HistoryRecord]:
    strict_rows: dict[int, dict[str, Any]] = {}
    broad_rows: dict[int, dict[str, Any]] = {}
    for school_query in school_history_queries(school_name):
        for major_query in major_history_queries(major_name):
            _, rows = database.query_zhejiang_admissions(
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
                bucket = strict_rows if zhejiang_history_row_is_strict(row, major_name) else broad_rows
                previous = bucket.get(year)
                if previous is None or zhejiang_history_specificity(row, major_name) > zhejiang_history_specificity(previous, major_name):
                    bucket[year] = row
    rows_by_year = strict_rows if specific_major_name(major_name) else {**broad_rows, **strict_rows}
    return [zhejiang_admission_row_to_history(rows_by_year[year]) for year in sorted(rows_by_year, reverse=True)]


def school_history_queries(value: str) -> list[str]:
    return unique_nonempty([value, base_school_name(value)])


def major_history_queries(value: str) -> list[str]:
    normalized = normalize_lookup_name(value)
    first_paren = specific_major_name(normalized)
    base = re.sub(r"[\(（\[].*?$", "", value).strip()
    return unique_nonempty([value, normalized, first_paren, base])


def zhejiang_history_row_matches(row: dict[str, Any], school_name: str, major_name: str) -> bool:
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


def zhejiang_history_row_is_strict(row: dict[str, Any], major_name: str) -> bool:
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


def zhejiang_admission_row_to_history(row: dict[str, Any]) -> HistoryRecord:
    year = int(row["year"])
    raw_status = str(row.get("verification_status") or "verified")
    verification_status = "verified" if raw_status.startswith("verified") else raw_status
    return HistoryRecord(
        year=year,
        province="浙江",
        school_name=str(row.get("school_name") or ""),
        major_name=str(row.get("major_name") or ""),
        subject_type="综合",
        batch="普通类平行录取",
        min_score=row.get("min_score"),
        min_rank=row.get("min_rank"),
        plan_count=row.get("plan_count"),
        admitted_count=row.get("admitted_count"),
        avg_score=row.get("avg_score"),
        selection_requirements=row.get("selection_requirements"),
        source_url=row.get("source_url") or row.get("source_first_url") or "local:data/zhejiang",
        source_title=f"浙江省教育考试院 {year}年普通类专业录取明细",
        source_tier="official",
        verification_status=verification_status,
        fetched_at=datetime.now(timezone.utc),
        warnings=[],
    )


def normalize_lookup_name(value: str) -> str:
    normalized = value.replace("（", "(").replace("）", ")").replace("【", "[").replace("】", "]")
    normalized = re.sub(r"\s+", "", normalized)
    return normalized.replace("[", "(").replace("]", ")")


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


def zhejiang_history_specificity(row: dict[str, Any], target_major_name: str) -> int:
    row_major = normalize_lookup_name(str(row.get("major_name") or ""))
    target = normalize_lookup_name(target_major_name)
    if row_major == target:
        return 10_000
    if target.startswith(row_major):
        return len(row_major)
    if row_major.startswith(target):
        return len(target)
    return 0


def is_verified_history(record: HistoryRecord) -> bool:
    return record.source_tier == "official" or record.verification_status.startswith("verified")


class CurrentYearPlanGate:
    def __init__(self, required: bool, plans: list[dict[str, Any]]) -> None:
        self.required = required
        self.plans = plans
        self.by_school: dict[str, list[dict[str, Any]]] = {}
        for plan in plans:
            for key in {
                str(plan.get("school_name") or ""),
                str(plan.get("school_name_raw") or ""),
                str(plan.get("school_base_name") or ""),
                base_school_name(str(plan.get("school_name") or "")),
            }:
                if key:
                    self.by_school.setdefault(key, []).append(plan)
        self.enabled = required and bool(plans)
        self.matched = 0
        self.excluded_no_plan = 0
        self.excluded_no_positive_plan = 0
        self.excluded_subject_mismatch = 0

    @classmethod
    def for_request(
        cls, database: Database, request: RecommendationRequest
    ) -> "CurrentYearPlanGate":
        required = request.province == "浙江" and request.year >= 2026
        plans = database.zhejiang_plans_for_recommendation(request.year) if required else []
        return cls(required, plans)

    def apply(self, seeds: list[CandidateSeed]) -> tuple[list[CandidateSeed], list[str]]:
        if not self.required:
            return seeds, []
        if not self.plans:
            return [], ["已启用2026浙江招生计划硬过滤，但尚未导入当年招生计划，无法生成候选"]
        hydrated: list[CandidateSeed] = []
        for seed in seeds:
            plan = self.best_plan(seed)
            if plan is None:
                self.excluded_no_plan += 1
                continue
            if not plan.get("plan_count") or int(plan["plan_count"]) <= 0:
                self.excluded_no_positive_plan += 1
                continue
            if seed.selection_requirements and not selection_requirements_satisfied(
                str(plan.get("selection_requirements") or ""), _subjects_from_seed(seed)
            ):
                # This branch is intentionally conservative only for provider-created
                # seeds without the full request. The request-level check below remains
                # the source of truth after hydration.
                pass
            hydrated.append(hydrate_seed_with_plan(seed, plan))
            self.matched += 1
        warnings = [
            "已启用2026浙江招生计划硬过滤：仅保留当年在浙江普通类招生、计划人数大于0的候选"
        ]
        if self.excluded_no_plan:
            warnings.append(f"已排除{self.excluded_no_plan}个未匹配到2026浙江招生计划的历史候选")
        if self.excluded_no_positive_plan:
            warnings.append(f"已排除{self.excluded_no_positive_plan}个计划人数缺失或为0的候选")
        return hydrated, warnings

    def best_plan(self, seed: CandidateSeed) -> dict[str, Any] | None:
        candidates: list[tuple[int, dict[str, Any]]] = []
        seed_school = seed.school_name
        seed_major = seed.major_name
        seed_school_base = base_school_name(seed_school)
        plan_pool: dict[int, dict[str, Any]] = {}
        for key in (seed_school, seed_school_base):
            for plan in self.by_school.get(key, []):
                plan_pool[int(plan["id"])] = plan
        for plan in plan_pool.values():
            school_score = school_match_score(seed_school, seed_school_base, plan)
            if school_score is None:
                continue
            major_score = major_match_score(seed_major, str(plan.get("major_name") or ""))
            if major_score is None:
                continue
            candidates.append((school_score + major_score, plan))
        if not candidates:
            return None
        candidates.sort(key=lambda item: (item[0], str(item[1].get("school_name")), str(item[1].get("major_name"))))
        return candidates[0][1]

    def summary(self) -> dict[str, Any]:
        return {
            "required": self.required,
            "enabled": self.enabled,
            "plan_records": len(self.plans),
            "matched_candidates": self.matched,
            "excluded_no_current_plan": self.excluded_no_plan,
            "excluded_no_positive_plan": self.excluded_no_positive_plan,
        }


def hydrate_seed_with_plan(seed: CandidateSeed, plan: dict[str, Any]) -> CandidateSeed:
    plan_region = infer_region_from_school_name(str(plan.get("school_name") or ""))
    return seed.model_copy(
        update={
            "school_name": plan["school_name"],
            "major_name": plan["major_name"],
            "history_school_name": seed.history_school_name or seed.school_name,
            "history_major_name": seed.history_major_name or seed.major_name,
            "selection_requirements": plan.get("selection_requirements") or seed.selection_requirements,
            "plan_count": plan.get("plan_count"),
            "current_year_plan_count": plan.get("plan_count"),
            "current_year_plan_year": plan.get("year"),
            "current_year_plan_source_url": plan.get("source_url"),
            "current_year_plan_source_title": f"浙江省{plan.get('year')}年普通高校招生计划（普通类）",
            "current_year_plan_verification_status": plan.get("verification_status"),
            "degree_level": plan.get("degree_level"),
            "tuition": plan.get("tuition") if plan.get("tuition") is not None else seed.tuition,
            "school_region": plan_region or seed.school_region,
            "source_url": plan.get("source_url") or seed.source_url,
            "source_tier": "official",
        }
    )


def current_year_plan_payload(seed: CandidateSeed) -> dict[str, Any] | None:
    if seed.current_year_plan_count is None:
        return None
    return {
        "year": seed.current_year_plan_year,
        "school_name": seed.school_name,
        "major_name": seed.major_name,
        "plan_count": seed.current_year_plan_count,
        "selection_requirements": seed.selection_requirements,
        "degree_level": seed.degree_level,
        "tuition": seed.tuition,
        "school_region": seed.school_region,
        "source_url": seed.current_year_plan_source_url,
        "source_title": seed.current_year_plan_source_title,
        "verification_status": seed.current_year_plan_verification_status,
        "data_note": "当年招生计划人数不等同于实际录取人数",
    }


def school_match_score(seed_school: str, seed_school_base: str, plan: dict[str, Any]) -> int | None:
    plan_school = str(plan.get("school_name") or "")
    plan_raw = str(plan.get("school_name_raw") or plan_school)
    plan_base = str(plan.get("school_base_name") or base_school_name(plan_school))
    if plan_school == seed_school or plan_raw == seed_school:
        return 0
    if plan_school.startswith(f"{seed_school}(") or plan_school.startswith(f"{seed_school}（"):
        return 1
    if seed_school.startswith(f"{plan_school}(") or seed_school.startswith(f"{plan_school}（"):
        return 1
    if plan_base == seed_school:
        return 3
    if plan_base == seed_school_base:
        return 4
    return None


def major_match_score(seed_major: str, plan_major: str) -> int | None:
    if plan_major == seed_major:
        return 0
    compact_seed = compact_major_name(seed_major)
    compact_plan = compact_major_name(plan_major)
    if compact_seed == compact_plan:
        return 1
    if compact_plan.startswith(compact_seed):
        return 2
    if compact_seed.startswith(compact_plan):
        return 3
    return None


def compact_major_name(value: str) -> str:
    value = value.strip()
    value = re.sub(r"[［\[].*?[］\]]", "", value)
    value = value.replace("（", "(").replace("）", ")")
    return re.sub(r"\s+", "", value)


def base_school_name(value: str) -> str:
    return re.sub(r"[\(（].*?$", "", value.strip()).strip() or value.strip()


def infer_region_from_school_name(value: str) -> str | None:
    parts = re.findall(r"[\(（]([^()（）]+)[\)）]", value)
    ignored_terms = ("双一流", "民办", "独立学院", "校区", "中外合作", "高收费", "合作办学")
    for part in reversed(parts):
        cleaned = part.strip()
        if not cleaned or any(term in cleaned for term in ignored_terms):
            continue
        if len(cleaned) <= 8:
            return cleaned.removesuffix("市")
    return None


def _subjects_from_seed(seed: CandidateSeed) -> list[str]:
    requirements = seed.selection_requirements or ""
    return [subject for subject in ("物理", "化学", "生物", "历史", "政治", "地理") if subject in requirements]


def _merge_seeds(official: list[CandidateSeed], external: list[CandidateSeed]) -> list[CandidateSeed]:
    merged: dict[tuple[str, str], CandidateSeed] = {
        (seed.school_name, seed.major_name): seed for seed in external
    }
    for seed in official:
        merged[(seed.school_name, seed.major_name)] = seed
    return list(merged.values())


def deduplicate_candidate_seeds(seeds: list[CandidateSeed]) -> list[CandidateSeed]:
    unique: dict[tuple[Any, ...], CandidateSeed] = {}
    for seed in seeds:
        key = (
            seed.school_name,
            seed.major_name,
            seed.selection_requirements,
            seed.school_region,
            seed.current_year_plan_year,
            seed.current_year_plan_count,
            seed.current_year_plan_source_url,
        )
        unique.setdefault(key, seed)
    return list(unique.values())


def plan_trend(
    history: list[HistoryRecord],
    current_year: int | None = None,
    current_plan_count: int | None = None,
) -> dict[str, Any]:
    plans = sorted(
        [(record.year, record.plan_count) for record in history if record.plan_count is not None],
        reverse=True,
    )
    if current_year is not None and current_plan_count is not None:
        historical_values = [value for _, value in plans if value is not None]
        baseline = float(median(historical_values)) if historical_values else None
        if baseline and current_plan_count < baseline * 0.8:
            label = "缩减"
            shrunk = True
        elif baseline and current_plan_count > baseline * 1.1:
            label = "增长"
            shrunk = False
        elif baseline:
            label = "稳定"
            shrunk = False
        else:
            label = "数据不足"
            shrunk = False
        return {
            "label": label,
            "latest": current_plan_count,
            "latest_year": current_year,
            "previous_median": baseline,
            "shrunk_over_20_percent": shrunk,
        }
    if not plans:
        return {"label": "数据不足", "latest": None, "shrunk_over_20_percent": False}
    latest = plans[0][1]
    previous = [value for _, value in plans[1:] if value is not None]
    if not previous:
        return {"label": "数据不足", "latest": latest, "shrunk_over_20_percent": False}
    baseline = float(median(previous))
    if baseline and latest < baseline * 0.8:
        label = "缩减"
        shrunk = True
    elif baseline and latest > baseline * 1.1:
        label = "增长"
        shrunk = False
    else:
        label = "稳定"
        shrunk = False
    return {
        "label": label,
        "latest": latest,
        "previous_median": baseline,
        "shrunk_over_20_percent": shrunk,
    }


def effective_weights(interest: float | None, employment: float | None) -> dict[str, float]:
    if interest is not None and employment is not None:
        return {"admission": 0.50, "interest": 0.25, "employment": 0.25}
    if interest is None and employment is not None:
        return {"admission": 0.65, "interest": 0.0, "employment": 0.35}
    if interest is not None and employment is None:
        return {"admission": 0.67, "interest": 0.33, "employment": 0.0}
    return {"admission": 1.0, "interest": 0.0, "employment": 0.0}


def explicit_interest_mismatch(candidate: dict[str, Any]) -> bool:
    interest = candidate.get("score_breakdown", {}).get("interest")
    return interest == 0 and not candidate.get("interest_match")


def unique_sources(
    history: list[HistoryRecord],
    employment: list[dict[str, Any]],
    current_year_plan: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    sources: dict[str, dict[str, Any]] = {}
    if current_year_plan and current_year_plan.get("source_url"):
        sources[current_year_plan["source_url"]] = {
            "title": current_year_plan.get("source_title") or current_year_plan["source_url"],
            "url": current_year_plan["source_url"],
            "tier": "official_plan",
            "verification_status": current_year_plan.get("verification_status") or "verified_plan",
            "updated_at": None,
        }
    for record in history:
        sources[record.source_url] = {
            "title": record.source_title,
            "url": record.source_url,
            "tier": record.source_tier,
            "verification_status": record.verification_status,
            "updated_at": record.fetched_at.isoformat(),
        }
    for item in employment:
        sources[item["source_url"]] = {
            "title": item["source_title"],
            "url": item["source_url"],
            "tier": item["source_quality"],
            "verification_status": "evidence",
            "updated_at": item.get("published_at") or item.get("created_at"),
        }
    return list(sources.values())


def clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def tier_label(value: str) -> str:
    return {"chong": "冲刺", "wen": "稳妥", "bao": "保底"}[value]


def tier_limits_for_request(request: RecommendationRequest) -> dict[str, int]:
    return {
        "chong": request.tier_limits.chong,
        "wen": request.tier_limits.wen,
        "bao": request.tier_limits.bao,
    }


def checklist() -> list[str]:
    return [
        "到省级考试院核对当年招生计划、专业组代码和填报时间",
        "阅读高校招生章程，核对身体条件、单科成绩、语种和校区限制",
        "确认学费、住宿费、中外合作或定向培养条件",
        "不要把历史位次匹配理解为录取承诺",
        "正式提交前由考生本人逐项复核志愿顺序和专业服从选项",
    ]


def disclaimer() -> str:
    return "本结果依据公开历史数据生成，仅供志愿决策参考，不构成录取承诺，也不代替省考试院和高校招生章程。"
