from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


InterestTag = Literal[
    "数理编程",
    "物理遥感",
    "实验医学",
    "电子通信",
    "机械动手",
    "语言写作",
    "经济商业",
    "法律公共事务",
    "艺术设计",
    "教育助人",
    "环境户外",
]

DecisionMode = Literal[
    "employment_first",
    "balanced",
    "school_brand_first",
    "city_first",
    "overseas_path",
]
FamilySupport = Literal["budget_sensitive", "standard", "high_support"]
EducationGoal = Literal["bachelor_job", "domestic_grad", "overseas_grad", "flexible"]
CoopProgramPreference = Literal["avoid", "acceptable", "preferred"]
RiskPreference = Literal["safe", "balanced", "aggressive"]


class Preferences(BaseModel):
    regions: list[str] = Field(default_factory=list)
    public_only: bool = False
    undergraduate_only: bool = False
    tuition_max: int | None = Field(default=None, ge=0)
    career_goal: str | None = None
    excluded_majors: list[str] = Field(default_factory=list)
    excluded_regions: list[str] = Field(default_factory=list)
    school_level: str | None = None
    decision_mode: DecisionMode = "balanced"
    family_support: FamilySupport = "standard"
    education_goal: EducationGoal = "flexible"
    coop_program: CoopProgramPreference = "acceptable"
    risk_preference: RiskPreference = "balanced"


class TierLimits(BaseModel):
    chong: int = Field(default=20, ge=1, le=50)
    wen: int = Field(default=30, ge=1, le=50)
    bao: int = Field(default=20, ge=1, le=50)


class RecommendationRequest(BaseModel):
    year: int = Field(ge=2018, le=2100)
    province: str = Field(min_length=2)
    city: str | None = None
    exam_scheme: Literal["文理", "3+1+2", "3+3"] | None = None
    subjects: list[str] = Field(min_length=1)
    score: int = Field(gt=0, le=1000)
    rank: int | None = Field(default=None, gt=0)
    interests: list[InterestTag] = Field(default_factory=list)
    preferences: Preferences = Field(default_factory=Preferences)
    per_tier: int = Field(default=30, ge=1, le=50)
    tier_limits: TierLimits = Field(default_factory=TierLimits)

    @field_validator("province")
    @classmethod
    def trim_province(cls, value: str) -> str:
        return value.strip().removesuffix("省").removesuffix("市")

    @field_validator("subjects")
    @classmethod
    def normalize_subjects(cls, value: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(item.strip() for item in value if item.strip()))
        if not normalized:
            raise ValueError("至少提供一个科类或选考科目")
        return normalized
class EmploymentEvidenceInput(BaseModel):
    major_name: str
    year: int = Field(ge=2018, le=2100)
    direction: Literal["positive", "neutral", "negative"]
    indicator_type: Literal[
        "employment_outcome",
        "job_demand",
        "salary",
        "major_layout",
        "industry_policy",
    ]
    scope: Literal["national", "province", "school", "major"]
    source_url: str
    source_title: str
    source_quality: Literal["official", "research", "recruitment_report"]
    value_text: str
    published_at: date | None = None
    metric_name: str | None = None


class OfficialAdmissionInput(BaseModel):
    year: int = Field(ge=2018, le=2100)
    province: str
    school_name: str
    major_name: str
    subject_type: str
    batch: str
    min_score: int | None = Field(default=None, ge=0)
    avg_score: float | None = Field(default=None, ge=0)
    max_score: int | None = Field(default=None, ge=0)
    min_rank: int | None = Field(default=None, gt=0)
    plan_count: int | None = Field(default=None, ge=0)
    admitted_count: int | None = Field(default=None, ge=0)
    selection_requirements: str | None = None
    tuition: int | None = Field(default=None, ge=0)
    school_nature: str | None = None
    school_level: str | None = None
    school_region: str | None = None
    source_url: str
    source_title: str
    published_at: date | None = None


class HistoryRecord(BaseModel):
    year: int
    province: str
    school_name: str
    major_name: str
    subject_type: str | None = None
    batch: str | None = None
    min_score: int | None = None
    avg_score: float | None = None
    max_score: int | None = None
    min_rank: int | None = None
    plan_count: int | None = None
    admitted_count: int | None = None
    selection_requirements: str | None = None
    tuition: int | None = None
    school_nature: str | None = None
    school_level: str | None = None
    school_region: str | None = None
    source_url: str
    source_title: str
    source_tier: Literal["official", "free_third_party"]
    verification_status: Literal["verified", "unverified", "conflict", "invalid"]
    fetched_at: datetime = Field(default_factory=datetime.now)
    warnings: list[str] = Field(default_factory=list)


class CandidateSeed(BaseModel):
    school_name: str
    major_name: str
    history_school_name: str | None = None
    history_major_name: str | None = None
    subject_type: str | None = None
    batch: str | None = None
    selection_requirements: str | None = None
    plan_count: int | None = None
    current_year_plan_count: int | None = None
    current_year_plan_year: int | None = None
    current_year_plan_source_url: str | None = None
    current_year_plan_source_title: str | None = None
    current_year_plan_verification_status: str | None = None
    degree_level: str | None = None
    min_score: int | None = None
    min_rank: int | None = None
    tuition: int | None = None
    school_nature: str | None = None
    school_level: str | None = None
    school_region: str | None = None
    source_url: str
    source_tier: Literal["official", "free_third_party"] = "free_third_party"
