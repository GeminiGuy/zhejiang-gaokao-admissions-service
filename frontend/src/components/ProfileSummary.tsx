import type { RecommendationResponse } from '../lib/types'

export default function ProfileSummary({ result }: { result: RecommendationResponse | null }) {
  if (!result) {
    return (
      <section className="rounded-3xl bg-white p-5 shadow-soft ring-1 ring-slate-200/70">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Profile</p>
        <h2 className="mt-1 text-lg font-bold text-ink">考生画像与位次定位</h2>
        <div className="mt-4 grid grid-cols-4 gap-3">
          <Metric label="省份" value="浙江" />
          <Metric label="总分" value="待填写" />
          <Metric label="位次" value="待填写" />
          <Metric label="选科" value="待选择" />
        </div>
        <p className="mt-3 text-xs leading-5 text-slate-500">
          填写分数、位次和三门选科后生成推荐，这里会展示分段线定位和考生画像。
        </p>
      </section>
    )
  }

  const profile = result.profile
  const rank = result.rank_result?.rank ?? profile.rank ?? '待换算'
  const scoreLines = profile.score_lines
  return (
    <section className="rounded-3xl bg-white p-5 shadow-soft ring-1 ring-slate-200/70">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Profile</p>
          <h2 className="mt-1 text-lg font-bold text-ink">考生画像与位次定位</h2>
        </div>
        <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-brand-700 ring-1 ring-blue-100">
          {String(profile.exam_scheme ?? '3+3')}
        </span>
      </div>
      <div className="mt-4 grid grid-cols-4 gap-3">
        <Metric label="省份" value={String(profile.province ?? '-')} />
        <Metric label="总分" value={`${String(profile.score ?? '-')} 分`} />
        <Metric label="位次" value={String(rank)} />
        <Metric label="选科" value={Array.isArray(profile.subjects) ? profile.subjects.join(' / ') : '-'} />
      </div>
      {scoreLines && (
        <div className="mt-4 rounded-3xl border border-blue-100 bg-blue-50/80 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-bold text-ink">2026 浙江普通类分段线定位</h3>
              <p className="mt-1 text-xs leading-5 text-slate-600">
                {scoreLines.position_label ?? '分段线定位待计算'}；来源：{scoreLines.source_title ?? '用户补充分数线截图'}
              </p>
            </div>
            <span className="rounded-full bg-white px-3 py-1 text-xs font-bold text-brand-700 shadow-sm">
              发布 {scoreLines.published_at ?? '时间待核验'}
            </span>
          </div>
          <div className="mt-3 grid grid-cols-3 gap-3">
            <LineMetric label="特殊类型控制线" value={scoreLines.special_type_control} distance={scoreLines.distance?.special_type_control} />
            <LineMetric label="普通类一段线" value={scoreLines.first_stage} distance={scoreLines.distance?.first_stage} />
            <LineMetric label="普通类二段线" value={scoreLines.second_stage} distance={scoreLines.distance?.second_stage} />
          </div>
        </div>
      )}
    </section>
  )
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-slate-50 p-4">
      <div className="truncate text-xl font-bold text-ink">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{label}</div>
    </div>
  )
}

function LineMetric({
  label,
  value,
  distance
}: {
  label: string
  value: number
  distance?: number
}) {
  return (
    <div className="rounded-2xl bg-white p-4">
      <div className="text-xl font-black text-ink">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{label}</div>
      {typeof distance === 'number' && (
        <div className={`mt-2 text-xs font-bold ${distance >= 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
          {distance >= 0 ? `高出 ${distance} 分` : `低于 ${Math.abs(distance)} 分`}
        </div>
      )}
    </div>
  )
}
