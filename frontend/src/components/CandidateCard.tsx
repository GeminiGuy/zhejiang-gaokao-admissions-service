import { useState } from 'react'
import type { Candidate } from '../lib/types'

export default function CandidateCard({
  candidate,
  onOpenEvidence
}: {
  candidate: Candidate
  onOpenEvidence: (candidate: Candidate) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const primaryRisk = candidate.risks[0]
  const decisionTags = candidate.decision_tags ?? []
  const cautionTags = candidate.caution_tags ?? []

  return (
    <article className={`rounded-2xl border bg-white p-4 shadow-sm transition hover:shadow-md ${
      expanded ? 'border-brand-200 ring-2 ring-brand-100' : 'border-slate-200'
    }`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h4 className="font-bold leading-snug text-ink">{candidate.school_name}</h4>
          <p
            className="mt-1 text-sm font-medium leading-5 text-slate-700"
            style={expanded ? undefined : { display: '-webkit-box', WebkitLineClamp: 3, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}
            title={candidate.major_name}
          >
            {candidate.major_name}
          </p>
        </div>
        <span className={`badge shrink-0 ${candidate.verification_status === 'verified' ? 'badge-green' : 'badge-amber'}`}>
          {candidate.verification_status === 'verified' ? '已核验' : '待核验'}
        </span>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-1.5 text-center">
        <MiniMetric label="最严" value={candidate.history_summary.strictest_min_rank} />
        <MiniMetric label="中位" value={candidate.history_summary.median_min_rank} />
        <MiniMetric label="最易" value={candidate.history_summary.easiest_min_rank} />
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <span className="badge badge-blue">
          {candidate.current_year_plan?.year ?? '最新'}计划 {candidate.latest_plan_count ?? '-'}
        </span>
        <span className="badge badge-slate">{candidate.plan_trend}</span>
        <span className="badge badge-slate">波动 {candidate.history_summary.volatility}</span>
        <span className="badge badge-slate">{candidate.selection_requirements || '选科待核验'}</span>
      </div>

      {candidate.current_year_plan && (
        <p className="mt-2 text-xs leading-5 text-emerald-700">
          已匹配当年浙江招生计划{candidate.school_region ? `（${candidate.school_region}）` : ''}；计划人数不等同于实际录取人数。
        </p>
      )}

      {candidate.interest_match.length > 0 && (
        <p className="mt-3 text-xs text-brand-700">兴趣匹配：{candidate.interest_match.join('、')}</p>
      )}
      {(decisionTags.length > 0 || cautionTags.length > 0) && (
        <TagGroup decisionTags={decisionTags} cautionTags={cautionTags} />
      )}
      <p className="mt-2 text-xs text-slate-500">
        就业热度：{candidate.employment_heat.label}（证据 {candidate.employment_heat.evidence_count}）
      </p>

      {primaryRisk && (
        <div className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-xs leading-5 text-rose-700">
          {primaryRisk}
        </div>
      )}

      {expanded && <ExpandedDetails candidate={candidate} />}

      <div className="mt-3 grid grid-cols-2 gap-2">
        <button
          onClick={() => setExpanded((value) => !value)}
          aria-expanded={expanded}
          className="rounded-xl bg-brand-50 px-3 py-2 text-xs font-bold text-brand-700 transition hover:bg-brand-100"
        >
          {expanded ? '收起详情' : '展开详情'}
        </button>
        <button
          onClick={() => onOpenEvidence(candidate)}
          className="rounded-xl bg-slate-100 px-3 py-2 text-xs font-bold text-slate-700 transition hover:bg-brand-50 hover:text-brand-700"
        >
          五年证据
        </button>
      </div>
    </article>
  )
}

function MiniMetric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl bg-slate-50 px-1.5 py-2">
      <div className="text-sm font-bold tracking-tight text-ink">{value.toLocaleString()}</div>
      <div className="text-[11px] text-slate-500">{label}位次</div>
    </div>
  )
}

function ExpandedDetails({ candidate }: { candidate: Candidate }) {
  const decisionTags = candidate.decision_tags ?? []
  const cautionTags = candidate.caution_tags ?? []

  return (
    <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
      <DetailBlock title="推荐理由">
        <ul className="list-disc space-y-1 pl-4">
          {candidate.reasons.length > 0 ? candidate.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          )) : <li>暂无额外理由</li>}
        </ul>
      </DetailBlock>

      <div className="grid grid-cols-2 gap-2">
        <InfoPill label="综合分" value={candidate.composite_score.toFixed(1)} />
        <InfoPill label="录取匹配" value={candidate.score_breakdown.admission.toFixed(1)} />
        <InfoPill label="兴趣分" value={formatNullableScore(candidate.score_breakdown.interest)} />
        <InfoPill label="就业分" value={formatNullableScore(candidate.score_breakdown.employment)} />
      </div>

      {(decisionTags.length > 0 || cautionTags.length > 0) && (
        <DetailBlock title="决策标签">
          <TagGroup decisionTags={decisionTags} cautionTags={cautionTags} />
        </DetailBlock>
      )}

      {candidate.current_year_plan && (
        <DetailBlock title="2026 招生计划">
          <div className="grid grid-cols-2 gap-2">
            <InfoPill label="计划人数" value={String(candidate.current_year_plan.plan_count ?? '-')} tone="emerald" />
            <InfoPill label="选科要求" value={candidate.current_year_plan.selection_requirements ?? '-'} tone="emerald" />
            <InfoPill label="所在地" value={candidate.current_year_plan.school_region ?? candidate.school_region ?? '-'} tone="emerald" />
            <InfoPill label="学费" value={candidate.current_year_plan.tuition ? `${candidate.current_year_plan.tuition}` : '-'} tone="emerald" />
          </div>
          <p className="mt-2 text-[11px] leading-5 text-emerald-700">
            计划人数来自当年招生计划，不等同于实际录取人数。
          </p>
        </DetailBlock>
      )}

      <DetailBlock title="近五年记录">
        <div className="overflow-hidden rounded-xl border border-slate-100">
          <table className="w-full text-left text-[11px]">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-2 py-1.5">年份</th>
                <th className="px-2 py-1.5">最低分</th>
                <th className="px-2 py-1.5">最低位次</th>
                <th className="px-2 py-1.5">计划</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {candidate.recent_history.slice(0, 5).map((item) => (
                <tr key={`${candidate.candidate_id}-${item.year}-${item.min_rank}`}>
                  <td className="px-2 py-1.5 font-semibold">{item.year}</td>
                  <td className="px-2 py-1.5">{item.min_score ?? '-'}</td>
                  <td className="px-2 py-1.5">{item.min_rank?.toLocaleString() ?? '-'}</td>
                  <td className="px-2 py-1.5">{item.plan_count ?? '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DetailBlock>

      {candidate.risks.length > 0 && (
        <DetailBlock title="主要风险">
          <ul className="list-disc space-y-1 pl-4 text-rose-700">
            {candidate.risks.map((risk) => (
              <li key={risk}>{risk}</li>
            ))}
          </ul>
        </DetailBlock>
      )}

      <DetailBlock title="来源摘要">
        <div className="space-y-1">
          {candidate.sources.slice(0, 3).map((source) => (
            <div key={source.url} className="rounded-lg bg-slate-50 px-2 py-1.5">
              <div className="truncate font-medium text-slate-700" title={source.title || source.url}>
                {source.title || source.url}
              </div>
              <div className="text-[10px] text-slate-400">{source.tier} / {source.verification_status}</div>
            </div>
          ))}
          {candidate.sources.length > 3 && (
            <div className="text-[11px] text-slate-400">另有 {candidate.sources.length - 3} 个来源，点“五年证据”查看。</div>
          )}
        </div>
      </DetailBlock>
    </div>
  )
}

function TagGroup({
  decisionTags,
  cautionTags
}: {
  decisionTags: string[]
  cautionTags: string[]
}) {
  return (
    <div className="mt-3 flex flex-wrap gap-1.5">
      {decisionTags.map((tag) => (
        <span key={`decision-${tag}`} className="rounded-full bg-emerald-50 px-2 py-1 text-[11px] font-bold leading-4 text-emerald-700 ring-1 ring-emerald-100">
          {tag}
        </span>
      ))}
      {cautionTags.map((tag) => (
        <span key={`caution-${tag}`} className="rounded-full bg-amber-50 px-2 py-1 text-[11px] font-bold leading-4 text-amber-700 ring-1 ring-amber-100">
          {tag}
        </span>
      ))}
    </div>
  )
}

function DetailBlock({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl bg-slate-50/80 p-3 text-xs leading-5 text-slate-600">
      <h5 className="mb-2 font-bold text-ink">{title}</h5>
      {children}
    </section>
  )
}

function InfoPill({
  label,
  value,
  tone = 'slate'
}: {
  label: string
  value: string
  tone?: 'slate' | 'emerald'
}) {
  const className = tone === 'emerald'
    ? 'bg-emerald-50 text-emerald-900'
    : 'bg-white text-slate-800'
  return (
    <div className={`rounded-xl px-2.5 py-2 ${className}`}>
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className="mt-0.5 break-words text-xs font-bold">{value}</div>
    </div>
  )
}

function formatNullableScore(value: number | null) {
  return value === null ? '未参与' : value.toFixed(1)
}
