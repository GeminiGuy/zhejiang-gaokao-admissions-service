import { useEffect, useState } from 'react'
import { getCoverage } from '../lib/api'
import type { CoverageResponse } from '../lib/types'

export default function CoveragePanel() {
  const [coverage, setCoverage] = useState<CoverageResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getCoverage().then(setCoverage).catch((err: Error) => setError(err.message))
  }, [])

  return (
    <section className="rounded-3xl bg-white p-6 shadow-soft ring-1 ring-slate-200/70">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Coverage</p>
      <h2 className="mt-1 text-xl font-black text-ink">数据覆盖</h2>
      <p className="mt-2 text-sm leading-6 text-slate-500">
        用于核对当前数据库覆盖范围。2026 招生计划导入后，也应在这里能看到新增计划数据入口。
      </p>
      {error && <div className="mt-4 rounded-2xl bg-rose-50 p-4 text-sm text-rose-700">{error}</div>}
      {!coverage && !error && <div className="mt-4 rounded-2xl bg-slate-50 p-4 text-sm text-slate-500">正在读取覆盖率...</div>}
      {coverage && (
        <div className="mt-5 grid grid-cols-2 gap-4">
          <JsonCard title="官方录取记录" value={coverage.official_records} />
          <JsonCard title="浙江详细录取记录" value={coverage.zhejiang_detailed_records} />
        </div>
      )}
    </section>
  )
}

function JsonCard({ title, value }: { title: string; value: unknown }) {
  return (
    <div className="rounded-3xl border border-slate-200 bg-slate-50 p-4">
      <h3 className="font-bold text-ink">{title}</h3>
      <pre className="mt-3 max-h-[520px] overflow-auto rounded-2xl bg-slate-950 p-4 text-xs leading-5 text-slate-100 scrollbar-thin">
        {JSON.stringify(value, null, 2)}
      </pre>
    </div>
  )
}
