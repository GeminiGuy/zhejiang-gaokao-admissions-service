import type { Candidate } from '../lib/types'
import { downloadCandidatesCsv } from '../lib/exportRecommendations'

const tierMeta = {
  chong: {
    title: '冲刺',
    subtitle: '接近或略弱于历史中位线，适合少量试探。',
    tone: 'text-rose-700 bg-rose-50 border-rose-100'
  },
  wen: {
    title: '稳妥',
    subtitle: '优于历史中位线但仍需结合当年计划复核。',
    tone: 'text-brand-700 bg-blue-50 border-blue-100'
  },
  bao: {
    title: '保底',
    subtitle: '有安全边际且通过官方历史数据核验。',
    tone: 'text-emerald-700 bg-emerald-50 border-emerald-100'
  }
}

export default function TierDetailModal({
  tier,
  candidates,
  onClose,
  onOpenEvidence
}: {
  tier: 'chong' | 'wen' | 'bao' | null
  candidates: Candidate[]
  onClose: () => void
  onOpenEvidence: (candidate: Candidate) => void
}) {
  if (!tier) return null
  const meta = tierMeta[tier]
  const filename = `浙江高考志愿参考-${meta.title}-${new Date().toISOString().slice(0, 10)}.csv`

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 p-6 backdrop-blur-sm">
      <section className="flex max-h-[88vh] w-[min(1280px,96vw)] flex-col overflow-hidden rounded-[2rem] bg-white shadow-2xl">
        <header className={`border-b px-6 py-5 ${meta.tone}`}>
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] opacity-80">Tier Detail</p>
              <h2 className="mt-1 text-2xl font-black">{meta.title}候选详情</h2>
              <p className="mt-1 text-sm opacity-80">{meta.subtitle}</p>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => downloadCandidatesCsv(candidates, filename)}
                disabled={candidates.length === 0}
                className="rounded-full bg-white px-4 py-2 text-xs font-bold text-slate-700 shadow-sm transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                下载本档 CSV
              </button>
              <button onClick={onClose} className="rounded-full bg-white/80 px-4 py-2 text-xs font-bold text-slate-700 shadow-sm">
                关闭
              </button>
            </div>
          </div>
        </header>

        <div className="overflow-auto p-6 scrollbar-thin">
          {candidates.length === 0 ? (
            <div className="rounded-3xl border border-dashed border-slate-300 bg-slate-50 p-8 text-center text-sm leading-6 text-slate-500">
              当前规则下本档候选不足。系统不会为了凑满数量而放宽选科、三年数据或官方核验底线。
            </div>
          ) : (
            <div className="space-y-5">
              <div className="overflow-hidden rounded-3xl border border-slate-200">
                <table className="w-full min-w-[1120px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500">
                    <tr>
                      <th className="px-3 py-3">#</th>
                      <th className="px-3 py-3">院校 / 专业</th>
                      <th className="px-3 py-3">位次区间</th>
                      <th className="px-3 py-3">2026计划</th>
                      <th className="px-3 py-3">匹配</th>
                      <th className="px-3 py-3">风险</th>
                      <th className="px-3 py-3">操作</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {candidates.map((candidate, index) => (
                      <CandidateRow
                        key={candidate.candidate_id}
                        candidate={candidate}
                        index={index}
                        onOpenEvidence={onOpenEvidence}
                      />
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {candidates.map((candidate) => {
                  const decisionTags = candidate.decision_tags ?? []
                  const cautionTags = candidate.caution_tags ?? []
                  return (
                  <article key={`${candidate.candidate_id}-detail`} className="rounded-3xl border border-slate-200 p-5">
                    <h3 className="text-lg font-black text-ink">{candidate.school_name}</h3>
                    <p className="mt-2 text-sm leading-6 text-slate-700">{candidate.major_name}</p>
                    <div className="mt-4 grid grid-cols-4 gap-2">
                      <SmallStat label="最严" value={candidate.history_summary.strictest_min_rank.toLocaleString()} />
                      <SmallStat label="中位" value={candidate.history_summary.median_min_rank.toLocaleString()} />
                      <SmallStat label="最易" value={candidate.history_summary.easiest_min_rank.toLocaleString()} />
                      <SmallStat label="计划" value={String(candidate.current_year_plan?.plan_count ?? candidate.latest_plan_count ?? '-')} />
                    </div>
                    <DetailList title="推荐理由" items={candidate.reasons} />
                    <DetailList title="决策标签" items={[...decisionTags, ...cautionTags]} />
                    <DetailList title="主要风险" items={candidate.risks} tone="rose" />
                  </article>
                  )
                })}
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  )
}

function CandidateRow({
  candidate,
  index,
  onOpenEvidence
}: {
  candidate: Candidate
  index: number
  onOpenEvidence: (candidate: Candidate) => void
}) {
  const decisionTags = candidate.decision_tags ?? []
  const cautionTags = candidate.caution_tags ?? []

  return (
    <tr className="align-top text-slate-700">
                        <td className="px-3 py-4 font-black text-slate-400">{index + 1}</td>
                        <td className="max-w-[360px] px-3 py-4">
                          <div className="font-bold text-ink">{candidate.school_name}</div>
                          <div className="mt-1 leading-6 text-slate-600">{candidate.major_name}</div>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            <Badge>{candidate.verification_status === 'verified' ? '已核验' : '待核验'}</Badge>
                            <Badge>{candidate.school_region ?? candidate.current_year_plan?.school_region ?? '地区待核验'}</Badge>
                            <Badge>{candidate.selection_requirements ?? '选科待核验'}</Badge>
                          </div>
                          <TagBadges decisionTags={decisionTags} cautionTags={cautionTags} />
                        </td>
                        <td className="px-3 py-4">
                          <Metric label="最严" value={candidate.history_summary.strictest_min_rank.toLocaleString()} />
                          <Metric label="中位" value={candidate.history_summary.median_min_rank.toLocaleString()} />
                          <Metric label="最易" value={candidate.history_summary.easiest_min_rank.toLocaleString()} />
                          <div className="mt-1 text-xs text-slate-400">波动：{candidate.history_summary.volatility}</div>
                        </td>
                        <td className="px-3 py-4">
                          <div className="font-bold text-brand-700">{candidate.current_year_plan?.plan_count ?? candidate.latest_plan_count ?? '-'} 人</div>
                          <div className="mt-1 text-xs text-slate-500">{candidate.plan_trend}</div>
                          <div className="mt-1 text-xs text-slate-500">学费：{candidate.tuition ?? candidate.current_year_plan?.tuition ?? '-'}</div>
                        </td>
                        <td className="px-3 py-4">
                          <div className="font-bold text-ink">综合 {candidate.composite_score.toFixed(1)}</div>
                          <div className="mt-1 text-xs leading-5 text-slate-500">
                            录取 {candidate.score_breakdown.admission.toFixed(1)} / 兴趣 {formatScore(candidate.score_breakdown.interest)} / 就业 {formatScore(candidate.score_breakdown.employment)}
                          </div>
                          <div className="mt-2 text-xs text-brand-700">
                            {candidate.interest_match.length > 0 ? candidate.interest_match.join('、') : '兴趣未命中'}
                          </div>
                        </td>
                        <td className="max-w-[260px] px-3 py-4 text-xs leading-5">
                          {cautionTags.length > 0 ? cautionTags.join('；') : candidate.risks.length > 0 ? candidate.risks.join('；') : '暂无明显风险'}
                        </td>
                        <td className="px-3 py-4">
                          <button
                            onClick={() => onOpenEvidence(candidate)}
                            className="rounded-xl bg-slate-100 px-3 py-2 text-xs font-bold text-slate-700 transition hover:bg-brand-50 hover:text-brand-700"
                          >
                            五年证据
                          </button>
                        </td>
    </tr>
  )
}

function Badge({ children }: { children: React.ReactNode }) {
  return <span className="rounded-full bg-slate-100 px-2 py-1 text-[11px] font-semibold text-slate-600">{children}</span>
}

function TagBadges({ decisionTags, cautionTags }: { decisionTags: string[]; cautionTags: string[] }) {
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {decisionTags.map((tag) => (
        <span key={`decision-${tag}`} className="rounded-full bg-emerald-50 px-2 py-1 text-[11px] font-semibold text-emerald-700">{tag}</span>
      ))}
      {cautionTags.map((tag) => (
        <span key={`caution-${tag}`} className="rounded-full bg-amber-50 px-2 py-1 text-[11px] font-semibold text-amber-700">{tag}</span>
      ))}
    </div>
  )
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="text-xs leading-5"><span className="text-slate-400">{label}：</span><span className="font-semibold text-ink">{value}</span></div>
}

function SmallStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-slate-50 p-3 text-center">
      <div className="text-sm font-black text-ink">{value}</div>
      <div className="mt-1 text-[11px] text-slate-500">{label}</div>
    </div>
  )
}

function DetailList({ title, items, tone = 'slate' }: { title: string; items: string[]; tone?: 'slate' | 'rose' }) {
  const color = tone === 'rose' ? 'text-rose-700 bg-rose-50' : 'text-slate-600 bg-slate-50'
  return (
    <section className={`mt-4 rounded-2xl p-4 text-sm leading-6 ${color}`}>
      <h4 className="mb-2 font-bold text-ink">{title}</h4>
      {items.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5">
          {items.map((item) => <li key={item}>{item}</li>)}
        </ul>
      ) : (
        <p>暂无</p>
      )}
    </section>
  )
}

function formatScore(value: number | null) {
  return value === null ? '未参与' : value.toFixed(1)
}
