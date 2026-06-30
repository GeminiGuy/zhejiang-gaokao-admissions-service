import { useEffect, useState } from 'react'
import { getEvidence } from '../lib/api'
import type { Candidate, EvidencePayload } from '../lib/types'

export default function EvidenceDrawer({
  candidate,
  onClose
}: {
  candidate: Candidate | null
  onClose: () => void
}) {
  const [evidence, setEvidence] = useState<EvidencePayload | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!candidate) return
    setLoading(true)
    setError(null)
    setEvidence(null)
    getEvidence(candidate.candidate_id)
      .then(setEvidence)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
  }, [candidate])

  if (!candidate) return null

  return (
    <div className="fixed inset-0 z-[90] flex justify-end bg-slate-950/25 backdrop-blur-[2px]">
      <div className="h-full w-[760px] overflow-auto bg-white shadow-[0_24px_80px_rgba(15,23,42,0.35)] ring-1 ring-slate-900/10 scrollbar-thin">
        <div className="sticky top-0 z-10 border-b border-slate-200 bg-white/95 px-6 py-5 backdrop-blur">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Evidence</p>
              <h2 className="mt-1 text-xl font-black text-ink">{candidate.school_name}</h2>
              <p className="mt-1 text-sm text-slate-600">{candidate.major_name}</p>
              <p className="mt-2 text-xs text-slate-400">candidate_id：{candidate.candidate_id}</p>
            </div>
            <button onClick={onClose} className="rounded-full bg-slate-100 px-3 py-1.5 text-sm font-bold text-slate-600">
              关闭
            </button>
          </div>
        </div>

        <div className="space-y-5 p-6">
          {loading && <div className="rounded-2xl bg-slate-50 p-5 text-sm text-slate-500">正在读取证据快照...</div>}
          {error && <div className="rounded-2xl bg-rose-50 p-5 text-sm text-rose-700">{error}</div>}
          {evidence && (
            <>
              <section className="grid grid-cols-3 gap-3">
                <Metric label="最严位次" value={evidence.calculation.strictest_rank.toLocaleString()} />
                <Metric label="中位位次" value={Math.round(evidence.calculation.median_rank).toLocaleString()} />
                <Metric label="最易位次" value={evidence.calculation.easiest_rank.toLocaleString()} />
              </section>

              <section className="rounded-3xl border border-slate-200 p-5">
                <h3 className="font-bold text-ink">计算权重</h3>
                <div className="mt-3 grid grid-cols-3 gap-3">
                  {Object.entries(evidence.calculation.weights).map(([key, value]) => (
                    <Metric key={key} label={weightLabel(key)} value={`${Math.round(Number(value) * 100)}%`} />
                  ))}
                </div>
                <p className="mt-3 text-xs leading-5 text-slate-500">
                  录取匹配分：{evidence.calculation.admission_score}；兴趣分：
                  {evidence.calculation.interest_score ?? '未参与'}；就业分：
                  {evidence.calculation.employment_score ?? '证据不足未参与'}。
                </p>
              </section>

              {evidence.current_year_plan && (
                <section className="rounded-3xl border border-emerald-200 bg-emerald-50/70 p-5">
                  <h3 className="font-bold text-emerald-950">当年招生计划硬核验</h3>
                  <div className="mt-3 grid grid-cols-4 gap-3">
                    <Metric label="年份" value={String(evidence.current_year_plan.year ?? '-')} />
                    <Metric label="计划人数" value={String(evidence.current_year_plan.plan_count ?? '-')} />
                    <Metric label="选科要求" value={evidence.current_year_plan.selection_requirements ?? '-'} />
                    <Metric label="学费" value={evidence.current_year_plan.tuition ? `${evidence.current_year_plan.tuition}` : '-'} />
                  </div>
                  <p className="mt-3 text-xs leading-5 text-emerald-800">
                    {evidence.current_year_plan.school_name} / {evidence.current_year_plan.major_name}。
                    计划人数只表示招生计划，不等同于实际录取人数。
                  </p>
                </section>
              )}

              <section className="rounded-3xl border border-slate-200 p-5">
                <h3 className="font-bold text-ink">近五年录取记录</h3>
                <div className="mt-3 overflow-hidden rounded-2xl border border-slate-200">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-50 text-xs text-slate-500">
                      <tr>
                        <th className="px-3 py-2">年份</th>
                        <th className="px-3 py-2">最低分</th>
                        <th className="px-3 py-2">最低位次</th>
                        <th className="px-3 py-2">计划数</th>
                        <th className="px-3 py-2">实录人数</th>
                        <th className="px-3 py-2">核验</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {evidence.history.map((item) => (
                        <tr key={`${item.year}-${item.min_rank}`} className="text-slate-700">
                          <td className="px-3 py-2 font-semibold">{item.year}</td>
                          <td className="px-3 py-2">{item.min_score ?? '-'}</td>
                          <td className="px-3 py-2">{item.min_rank?.toLocaleString() ?? '-'}</td>
                          <td className="px-3 py-2">{item.plan_count ?? '-'}</td>
                          <td className="px-3 py-2">{item.admitted_count ?? '-'}</td>
                          <td className="px-3 py-2">{item.verification_status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="rounded-3xl border border-slate-200 p-5">
                <h3 className="font-bold text-ink">来源与风险</h3>
                <ul className="mt-3 space-y-2 text-sm">
                  {candidate.sources.map((source) => (
                    <li key={source.url} className="rounded-2xl bg-slate-50 px-3 py-3">
                      <a className="font-semibold text-brand-700 hover:underline" href={source.url} target="_blank" rel="noreferrer">
                        {source.title || source.url}
                      </a>
                      <div className="mt-1 text-xs text-slate-500">
                        {source.tier} / {source.verification_status} / {source.updated_at ?? '更新时间未知'}
                      </div>
                    </li>
                  ))}
                </ul>
                {candidate.risks.length > 0 && (
                  <div className="mt-4 rounded-2xl bg-rose-50 p-3 text-sm leading-6 text-rose-700">
                    {candidate.risks.join('；')}
                  </div>
                )}
              </section>

              <section className="rounded-3xl bg-slate-900 p-5 text-sm leading-6 text-white">
                本结果依据公开历史数据生成，仅供志愿决策参考，不构成录取承诺，也不代替省考试院和高校招生章程。
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-slate-50 p-4">
      <div className="text-xl font-black text-ink">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{label}</div>
    </div>
  )
}

function weightLabel(key: string) {
  return {
    admission: '录取匹配',
    interest: '兴趣匹配',
    employment: '就业趋势'
  }[key] ?? key
}
