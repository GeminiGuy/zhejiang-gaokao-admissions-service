import CandidateCard from './CandidateCard'
import type { Candidate } from '../lib/types'

const tierTone = {
  chong: 'from-rose-50 to-white border-rose-100 text-rose-700',
  wen: 'from-blue-50 to-white border-blue-100 text-brand-700',
  bao: 'from-emerald-50 to-white border-emerald-100 text-emerald-700'
}

const tierCandidateLimits = {
  chong: 20,
  wen: 30,
  bao: 20
}

export default function TierColumn({
  tier,
  title,
  subtitle,
  candidates,
  onOpenEvidence,
  onOpenTierDetail
}: {
  tier: 'chong' | 'wen' | 'bao'
  title: string
  subtitle: string
  candidates: Candidate[]
  onOpenEvidence: (candidate: Candidate) => void
  onOpenTierDetail: (tier: 'chong' | 'wen' | 'bao') => void
}) {
  const tierCandidateLimit = tierCandidateLimits[tier]
  return (
    <section className={`rounded-3xl border bg-gradient-to-b p-4 shadow-soft ${tierTone[tier]}`}>
      <div className="mb-4 flex items-center justify-between">
        <button className="text-left" onClick={() => onOpenTierDetail(tier)}>
          <h3 className="text-lg font-black underline-offset-4 hover:underline">{title}</h3>
          <p className="text-xs text-slate-500">{subtitle}</p>
        </button>
        <button
          onClick={() => onOpenTierDetail(tier)}
          className="rounded-full bg-white px-3 py-1 text-xs font-bold shadow-sm transition hover:bg-slate-50"
        >
          {candidates.length}/{tierCandidateLimit} 详情
        </button>
      </div>
      <div className="max-h-[760px] space-y-3 overflow-auto pr-1 scrollbar-thin">
        {candidates.length > 0 ? (
          candidates.map((candidate) => (
            <CandidateCard key={candidate.candidate_id} candidate={candidate} onOpenEvidence={onOpenEvidence} />
          ))
        ) : (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white/80 p-5 text-sm leading-6 text-slate-500">
            符合当前规则的候选不足。系统不会为了凑满 {tierCandidateLimit} 个而放宽选科、兴趣、中外合作或官方核验底线。
          </div>
        )}
      </div>
    </section>
  )
}
