import { useEffect, useMemo, useState } from 'react'
import AdmissionsSearch from './components/AdmissionsSearch'
import CandidateForm, { buildRecommendationRequest, defaultFormState, type FormState } from './components/CandidateForm'
import Checklist from './components/Checklist'
import CoveragePanel from './components/CoveragePanel'
import DataQualityBanner from './components/DataQualityBanner'
import EvidenceDrawer from './components/EvidenceDrawer'
import Layout from './components/Layout'
import ProfileSummary from './components/ProfileSummary'
import TierDetailModal from './components/TierDetailModal'
import TierColumn from './components/TierColumn'
import { getHealth, getRecommendation } from './lib/api'
import { downloadCandidatesCsv, flattenCandidates } from './lib/exportRecommendations'
import type { Candidate, RecommendationResponse } from './lib/types'

type TabKey = 'recommend' | 'admissions' | 'coverage' | 'evidence'

export default function App() {
  const [activeTab, setActiveTab] = useState<TabKey>('recommend')
  const [health, setHealth] = useState('checking')
  const [form, setForm] = useState<FormState>(defaultFormState)
  const [result, setResult] = useState<RecommendationResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedCandidate, setSelectedCandidate] = useState<Candidate | null>(null)
  const [selectedTier, setSelectedTier] = useState<'chong' | 'wen' | 'bao' | null>(null)

  useEffect(() => {
    getHealth()
      .then((payload) => setHealth(payload.status))
      .catch(() => setHealth('error'))
  }, [])

  const requestPreview = useMemo(() => buildRecommendationRequest(form), [form])

  const submit = () => {
    setLoading(true)
    setError(null)
    getRecommendation(requestPreview)
      .then((payload) => {
        setResult(payload)
        setActiveTab('recommend')
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
  }

  return (
    <Layout activeTab={activeTab} onTabChange={setActiveTab} health={health}>
      {activeTab === 'recommend' && (
        <div className="grid grid-cols-[360px_1fr_340px] gap-5">
          <CandidateForm form={form} setForm={setForm} loading={loading} onSubmit={submit} />
          <div className="space-y-5">
            <ProfileSummary result={result} />
            <StrategySummaryPanel result={result} />
            <DataQualityBanner result={result} />
            {error && <div className="rounded-3xl bg-rose-50 p-5 text-sm leading-6 text-rose-700">{error}</div>}
            <ResultToolbar result={result} onOpenTier={setSelectedTier} />
            <div className="grid grid-cols-3 gap-4">
              <TierColumn
                tier="chong"
                title="冲刺"
                subtitle="接近或略弱于历史中位线"
                candidates={result?.tiers.chong ?? []}
                onOpenEvidence={setSelectedCandidate}
                onOpenTierDetail={setSelectedTier}
              />
              <TierColumn
                tier="wen"
                title="稳妥"
                subtitle="优于历史中位线但仍需核验"
                candidates={result?.tiers.wen ?? []}
                onOpenEvidence={setSelectedCandidate}
                onOpenTierDetail={setSelectedTier}
              />
              <TierColumn
                tier="bao"
                title="保底"
                subtitle="有安全边际且需官方核验"
                candidates={result?.tiers.bao ?? []}
                onOpenEvidence={setSelectedCandidate}
                onOpenTierDetail={setSelectedTier}
              />
            </div>
            <Checklist result={result} />
          </div>
          <InsightPanel result={result} requestPreview={requestPreview} />
        </div>
      )}
      {activeTab === 'admissions' && <AdmissionsSearch />}
      {activeTab === 'coverage' && <CoveragePanel />}
      {activeTab === 'evidence' && (
        <section className="rounded-3xl bg-white p-6 shadow-soft ring-1 ring-slate-200/70">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Evidence</p>
          <h2 className="mt-1 text-xl font-black text-ink">证据库</h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-500">
            当前首版证据库通过推荐结果中的候选项进入。请先在“志愿推荐”生成结果，然后点击候选卡片里的
            “查看近五年证据与计算依据”。后续可以扩展为 candidate_id 直接搜索。
          </p>
        </section>
      )}
      <EvidenceDrawer candidate={selectedCandidate} onClose={() => setSelectedCandidate(null)} />
      <TierDetailModal
        tier={selectedTier}
        candidates={selectedTier && result ? result.tiers[selectedTier] : []}
        onClose={() => setSelectedTier(null)}
        onOpenEvidence={(candidate) => {
          setSelectedCandidate(candidate)
        }}
      />
    </Layout>
  )
}

function StrategySummaryPanel({ result }: { result: RecommendationResponse | null }) {
  const summary = result ? (result.strategy_summary ?? buildFallbackStrategySummary(result)) : null
  return (
    <section className="rounded-3xl bg-white p-5 shadow-soft ring-1 ring-slate-200/70">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Decision</p>
      <h2 className="mt-1 text-xl font-black text-ink">就业倒推总评</h2>
      {summary ? (
        <div className="mt-4 space-y-4">
          <div className="rounded-2xl bg-slate-950 p-4 text-sm font-semibold leading-6 text-white">
            {summary.headline}
          </div>
          <div className="grid grid-cols-3 gap-3">
            <SummaryList title="定位判断" items={summary.positioning} />
            <SummaryList title="优先顺序" items={summary.priority_order} ordered />
            <SummaryList title="排雷提醒" items={summary.avoidance_advice} tone="rose" />
          </div>
          <SummaryList title="下一步核验" items={summary.next_checks} tone="emerald" ordered />
        </div>
      ) : (
        <p className="mt-4 rounded-2xl bg-slate-50 p-4 text-sm leading-6 text-slate-500">
          生成推荐后，这里会基于家庭画像、目标路径、风险偏好和候选数据给出就业倒推建议。
        </p>
      )}
    </section>
  )
}

function buildFallbackStrategySummary(result: RecommendationResponse): NonNullable<RecommendationResponse['strategy_summary']> {
  const preferences = result.profile.preferences ?? {}
  const familySupport = String(preferences.family_support ?? 'standard')
  const decisionMode = String(preferences.decision_mode ?? 'balanced')
  const educationGoal = String(preferences.education_goal ?? 'flexible')
  const coopProgram = String(preferences.coop_program ?? 'acceptable')
  const riskPreference = String(preferences.risk_preference ?? 'balanced')
  const rankValue = typeof result.profile.rank === 'number'
    ? result.profile.rank
    : typeof result.rank_result.rank === 'number'
      ? result.rank_result.rank
      : null
  const rankText = rankValue ? `${rankValue.toLocaleString('zh-CN')} 位` : '当前位次'
  const tierCounts = result.data_quality.tier_counts ?? {}
  const totalCandidates = (tierCounts.chong ?? 0) + (tierCounts.wen ?? 0) + (tierCounts.bao ?? 0)

  const headline = familySupport === 'high_support'
    ? `按${rankText}定位，家庭托举能力允许把专业平台、城市和读研/出国通道放到更前面，但保底仍要看当年计划和历史位次。`
    : familySupport === 'budget_sensitive'
      ? `按${rankText}定位，优先守住就业确定性、学费可承受和保底完整性，中外合作与高学费项目需要单独复核。`
      : `按${rankText}定位，建议在专业质量、学校平台、城市机会和录取安全之间做平衡取舍。`

  const priorityOrder = decisionMode === 'employment_first'
    ? ['专业可迁移性和就业面', '同档录取安全边际', '学校平台与城市资源', '学费和培养限制']
    : decisionMode === 'school_brand_first'
      ? ['学校层次和平台', '弱就业专业排雷', '同档录取安全边际', '城市与培养路径']
      : decisionMode === 'city_first'
        ? ['城市实习与产业机会', '专业方向匹配', '学校平台', '录取安全边际']
        : decisionMode === 'overseas_path'
          ? ['中外合作和英文培养通道', '英语成绩与自驱力', '专业底盘', '家庭预算和后续升学费用']
          : ['专业方向匹配', '同档录取安全边际', '学校平台', '城市与学费']

  const avoidanceAdvice = [
    riskPreference === 'safe' ? '小计划、计划缩减和高波动候选要提高警惕。' : '冲刺项可以保留，但不要挤占稳妥和保底位置。',
    coopProgram === 'avoid' ? '已选择回避中外合作，遇到高学费或英文授课项目要人工剔除。' : '中外合作项目要核验学费、语种、转专业和升学出口。',
    educationGoal === 'bachelor_job' ? '本科就业导向下，弱专业名校壳子不要排在硬工科和电子信息前面。' : '升学导向下，要核验保研、课程体系、科研平台和海外认可度。'
  ]

  return {
    headline,
    positioning: [
      `当前共生成 ${totalCandidates} 个候选，排序仍保留冲稳保安全边界。`,
      result.data_quality.verified_candidates
        ? `已核验候选 ${result.data_quality.verified_candidates} 个，未核验数据不能当保底。`
        : '建议优先查看已核验当年计划和近五年记录完整的候选。',
      '就业判断暂不接入薪资趋势库，主要依据专业族、城市、学费、计划波动和历史位次。'
    ],
    priority_order: priorityOrder,
    avoidance_advice: avoidanceAdvice,
    next_checks: [
      '到省考试院核对 2026 招生计划、专业代码、选科要求和填报时间。',
      '逐项阅读招生章程，核对语种、单科成绩、校区、体检和转专业限制。',
      '把候选按冲稳保分别复核，不要把历史匹配理解为录取承诺。'
    ]
  }
}

function SummaryList({
  title,
  items,
  tone = 'slate',
  ordered = false
}: {
  title: string
  items: string[]
  tone?: 'slate' | 'rose' | 'emerald'
  ordered?: boolean
}) {
  const toneClass = tone === 'rose'
    ? 'bg-rose-50 text-rose-700'
    : tone === 'emerald'
      ? 'bg-emerald-50 text-emerald-700'
      : 'bg-slate-50 text-slate-600'
  const ListTag = ordered ? 'ol' : 'ul'
  return (
    <div className={`rounded-2xl p-4 text-sm leading-6 ${toneClass}`}>
      <h3 className="mb-2 font-bold text-ink">{title}</h3>
      {items.length > 0 ? (
        <ListTag className={`${ordered ? 'list-decimal' : 'list-disc'} space-y-1 pl-5`}>
          {items.map((item) => <li key={item}>{item}</li>)}
        </ListTag>
      ) : (
        <p>暂无明显提醒</p>
      )}
    </div>
  )
}

function ResultToolbar({
  result,
  onOpenTier
}: {
  result: RecommendationResponse | null
  onOpenTier: (tier: 'chong' | 'wen' | 'bao') => void
}) {
  const allCandidates = flattenCandidates(result)
  const disabled = allCandidates.length === 0
  return (
    <section className="flex flex-wrap items-center justify-between gap-3 rounded-3xl bg-white p-4 shadow-soft ring-1 ring-slate-200/70">
      <div>
        <h3 className="font-bold text-ink">推荐结果操作</h3>
        <p className="mt-1 text-xs text-slate-500">可按档位查看完整详情，也可下载当前推荐结果 CSV 表格。</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <button className="rounded-xl bg-rose-50 px-3 py-2 text-xs font-bold text-rose-700 disabled:opacity-50" disabled={!result} onClick={() => onOpenTier('chong')}>冲刺详情</button>
        <button className="rounded-xl bg-blue-50 px-3 py-2 text-xs font-bold text-brand-700 disabled:opacity-50" disabled={!result} onClick={() => onOpenTier('wen')}>稳妥详情</button>
        <button className="rounded-xl bg-emerald-50 px-3 py-2 text-xs font-bold text-emerald-700 disabled:opacity-50" disabled={!result} onClick={() => onOpenTier('bao')}>保底详情</button>
        <button
          className="rounded-xl bg-slate-900 px-3 py-2 text-xs font-bold text-white disabled:cursor-not-allowed disabled:bg-slate-300"
          disabled={disabled}
          onClick={() => downloadCandidatesCsv(allCandidates, `浙江高考志愿推荐结果-${new Date().toISOString().slice(0, 10)}.csv`)}
        >
          下载全部 CSV
        </button>
      </div>
    </section>
  )
}

function InsightPanel({
  result,
  requestPreview
}: {
  result: RecommendationResponse | null
  requestPreview: ReturnType<typeof buildRecommendationRequest>
}) {
  const risks = [
    ...(result?.tiers.chong ?? []),
    ...(result?.tiers.wen ?? []),
    ...(result?.tiers.bao ?? [])
  ].flatMap((candidate) => candidate.risks)

  return (
    <aside className="space-y-5">
      <section className="rounded-3xl bg-white p-5 shadow-soft ring-1 ring-slate-200/70">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Directions</p>
        <h2 className="mt-1 text-lg font-bold text-ink">专业方向与就业证据</h2>
        {result ? (
          <div className="mt-4 space-y-3">
            {result.major_directions.map((item) => (
              <div key={item.tag ?? item.interest} className="rounded-2xl bg-slate-50 p-4">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-bold text-ink">{item.tag ?? item.interest}</h3>
                  <span className="badge badge-amber">证据待补充</span>
                </div>
                <p className="mt-2 text-sm leading-6 text-slate-600">{item.direction}</p>
                <p className="mt-2 text-xs text-slate-400">关键词：{item.keywords.join('、')}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-4 rounded-2xl bg-slate-50 p-4 text-sm leading-6 text-slate-500">
            生成推荐后，这里会展示已选择兴趣方向映射到的专业族和关键词。
          </p>
        )}
      </section>

      <section className="rounded-3xl bg-white p-5 shadow-soft ring-1 ring-slate-200/70">
        <h2 className="text-lg font-bold text-ink">请求预览</h2>
        {result ? (
          <pre className="mt-3 max-h-72 overflow-auto rounded-2xl bg-slate-950 p-4 text-xs leading-5 text-slate-100 scrollbar-thin">
            {JSON.stringify(requestPreview, null, 2)}
          </pre>
        ) : (
          <p className="mt-3 rounded-2xl bg-slate-50 p-4 text-sm leading-6 text-slate-500">
            填写并生成推荐后，这里会显示本次提交给推荐接口的完整请求。
          </p>
        )}
      </section>

      <section className="rounded-3xl bg-white p-5 shadow-soft ring-1 ring-slate-200/70">
        <h2 className="text-lg font-bold text-ink">风险摘要</h2>
        {risks.length > 0 ? (
          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-6 text-slate-600">
            {Array.from(new Set(risks)).slice(0, 8).map((risk) => (
              <li key={risk}>{risk}</li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 text-sm leading-6 text-slate-500">
            生成推荐后，这里会汇总高波动、计划缩减、就业证据不足、未核验数据等风险。
          </p>
        )}
      </section>
    </aside>
  )
}
