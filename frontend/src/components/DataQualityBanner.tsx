import type { RecommendationResponse } from '../lib/types'

export default function DataQualityBanner({ result }: { result: RecommendationResponse | null }) {
  if (!result) {
    return (
      <section className="rounded-3xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-500">…</div>
          <div>
            <div className="font-bold text-ink">等待生成推荐结果</div>
            <div className="mt-1 text-xs leading-5 text-slate-500">
              提交后会显示历史录取数据、2026 招生计划硬过滤、选科排除和候选核验情况。
            </div>
          </div>
        </div>
      </section>
    )
  }

  const warnings = result?.data_quality?.warnings ?? []
  const gate = result?.data_quality?.current_year_plan_gate
  const planGateEnabled = Boolean(gate?.enabled)
  const planRecords = typeof gate?.plan_records === 'number' ? gate.plan_records : null
  return (
    <section className={`rounded-3xl border p-4 text-sm ${
      planGateEnabled ? 'border-emerald-200 bg-emerald-50/90 text-emerald-950' : 'border-amber-200 bg-amber-50/90 text-amber-900'
    }`}>
      <div className="flex items-start gap-3">
        <div className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${
          planGateEnabled ? 'bg-emerald-200 text-emerald-800' : 'bg-amber-200 text-amber-800'
        }`}>
          {planGateEnabled ? '✓' : '!'}
        </div>
        <div>
          <div className="font-bold">
            {planGateEnabled
              ? `当前基于 2021–2025 历史录取数据生成，并已接入 2026 浙江招生计划硬过滤${planRecords ? `（${planRecords.toLocaleString()} 条）` : ''}。`
              : '当前基于历史录取数据生成；当年招生计划未启用时需重新核验。'}
          </div>
          <div className={`mt-1 text-xs leading-5 ${planGateEnabled ? 'text-emerald-800' : 'text-amber-800'}`}>
            数据质量：{result?.data_quality?.status ?? '待生成'}；官方候选数：
            {result?.data_quality?.official_seed_count ?? '-'}；已核验候选：
            {result?.data_quality?.verified_candidates ?? '-'}。
          </div>
          {warnings.length > 0 && (
            <ul className="mt-2 grid max-h-20 list-disc gap-1 overflow-auto pl-5 text-xs scrollbar-thin">
              {warnings.slice(0, 4).map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  )
}
