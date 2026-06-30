export type InterestTag =
  | '数理编程'
  | '物理遥感'
  | '实验医学'
  | '电子通信'
  | '机械动手'
  | '语言写作'
  | '经济商业'
  | '法律公共事务'
  | '艺术设计'
  | '教育助人'
  | '环境户外'

export type DecisionMode = 'employment_first' | 'balanced' | 'school_brand_first' | 'city_first' | 'overseas_path'
export type FamilySupport = 'budget_sensitive' | 'standard' | 'high_support'
export type EducationGoal = 'bachelor_job' | 'domestic_grad' | 'overseas_grad' | 'flexible'
export type CoopProgramPreference = 'avoid' | 'acceptable' | 'preferred'
export type RiskPreference = 'safe' | 'balanced' | 'aggressive'

export type RecommendationRequest = {
  year: number
  province: string
  city?: string | null
  exam_scheme: '文理' | '3+1+2' | '3+3'
  subjects: string[]
  score: number
  rank?: number | null
  interests: InterestTag[]
  preferences: {
    regions: string[]
    public_only: boolean
    undergraduate_only?: boolean
    tuition_max?: number | null
    career_goal?: string | null
    excluded_majors: string[]
    excluded_regions: string[]
    school_level?: string | null
    decision_mode?: DecisionMode
    family_support?: FamilySupport
    education_goal?: EducationGoal
    coop_program?: CoopProgramPreference
    risk_preference?: RiskPreference
  }
  per_tier: number
  tier_limits?: {
    chong: number
    wen: number
    bao: number
  }
}

export type HistoryItem = {
  year: number
  min_score: number | null
  min_rank: number | null
  plan_count: number | null
  admitted_count: number | null
  verification_status: string
}

export type Candidate = {
  candidate_id: string
  school_name: string
  major_name: string
  tier: 'chong' | 'wen' | 'bao'
  tier_label: string
  batch: string | null
  selection_requirements: string | null
  school_region: string | null
  school_nature: string | null
  school_level: string | null
  degree_level: string | null
  tuition: number | null
  latest_plan_count: number | null
  plan_trend: string
  current_year_plan?: CurrentYearPlan | null
  history_summary: {
    years: number[]
    strictest_min_rank: number
    median_min_rank: number
    easiest_min_rank: number
    volatility: string
  }
  recent_history: HistoryItem[]
  employment_heat: {
    label: string
    evidence_count: number
  }
  interest_match: string[]
  decision_tags?: string[]
  caution_tags?: string[]
  decision_mode?: DecisionMode
  composite_score: number
  score_breakdown: {
    admission: number
    interest: number | null
    employment: number | null
    weights: Record<string, number>
  }
  reasons: string[]
  risks: string[]
  verification_status: string
  sources: SourceItem[]
}

export type CurrentYearPlan = {
  year: number | null
  school_name: string
  major_name: string
  plan_count: number | null
  selection_requirements: string | null
  degree_level?: string | null
  tuition: number | null
  school_region?: string | null
  source_url?: string | null
  source_title?: string | null
  verification_status?: string | null
  data_note?: string | null
}

export type SourceItem = {
  title: string
  url: string
  tier: string
  verification_status: string
  updated_at?: string | null
}

export type RecommendationResponse = {
  profile: RecommendationProfile
  rank_result: Record<string, unknown>
  major_directions: Array<{
    tag?: string
    interest?: string
    direction: string
    keywords: string[]
  }>
  strategy_summary?: StrategySummary
  tiers: {
    chong: Candidate[]
    wen: Candidate[]
    bao: Candidate[]
  }
  data_quality: {
    status: string
    generated_at: string
    candidate_seeds?: number
    eligible_candidates?: number
    tier_counts?: Record<string, number>
    tier_limits?: Record<string, number>
    verified_candidates?: number
    official_seed_count?: number
    current_year_plan_gate?: Record<string, unknown>
    warnings?: string[]
  }
  checklist: string[]
  disclaimer: string
}

export type StrategySummary = {
  headline: string
  positioning: string[]
  priority_order: string[]
  avoidance_advice: string[]
  next_checks: string[]
}

export type RecommendationProfile = {
  year?: number
  province?: string
  city?: string | null
  exam_scheme?: string
  subjects?: string[]
  score?: number
  rank?: number | null
  score_lines?: ScoreLineContext | null
  interests?: string[]
  preferences?: Record<string, unknown>
  [key: string]: unknown
}

export type ScoreLineContext = {
  province: string
  category: string
  first_stage: number
  second_stage: number
  special_type_control: number
  published_at?: string
  source_title?: string
  source_url?: string
  verification_status?: string
  position_label?: string
  distance?: {
    special_type_control: number
    first_stage: number
    second_stage: number
  }
  notes?: string[]
}

export type EvidencePayload = {
  school_name: string
  major_name: string
  tier: string
  current_rank: number
  current_year_plan?: CurrentYearPlan | null
  history: Array<HistoryItem & {
    province?: string
    school_name?: string
    major_name?: string
    subject_type?: string | null
    batch?: string | null
    avg_score?: number | null
    max_score?: number | null
    selection_requirements?: string | null
    source_url?: string
    source_title?: string
    source_tier?: string
    warnings?: string[]
  }>
  employment: {
    label: string
    score: number | null
    evidence_count: number
    warning?: string | null
    evidence?: SourceItem[]
  }
  calculation: {
    strictest_rank: number
    median_rank: number
    easiest_rank: number
    admission_score: number
    interest_score: number | null
    employment_score: number | null
    weights: Record<string, number>
    plan_trend: Record<string, unknown>
  }
}

export type CoverageResponse = {
  official_records: unknown
  zhejiang_detailed_records: unknown
}

export type ZhejiangAdmissionRecord = {
  year: number
  school_code?: string | null
  school_name: string
  major_code?: string | null
  major_name: string
  min_score?: number | null
  min_rank?: number | null
  plan_count?: number | null
  admitted_count?: number | null
  selection_requirements?: string | null
  source_url?: string | null
  verification_status?: string | null
}

export type ZhejiangAdmissionsResponse = {
  total: number
  records: ZhejiangAdmissionRecord[]
  limit: number
  offset: number
}
