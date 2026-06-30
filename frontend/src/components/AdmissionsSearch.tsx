import { useState } from 'react'
import { queryZhejiangAdmissions } from '../lib/api'
import type { ZhejiangAdmissionRecord } from '../lib/types'

const pageSize = 50

export default function AdmissionsSearch() {
  const [yearFrom, setYearFrom] = useState('2021')
  const [yearTo, setYearTo] = useState('2025')
  const [school, setSchool] = useState('')
  const [major, setMajor] = useState('计算机')
  const [records, setRecords] = useState<ZhejiangAdmissionRecord[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const search = (nextPage = 1) => {
    const startYear = clampAdmissionYear(Number(yearFrom) || 2021)
    const endYear = clampAdmissionYear(Number(yearTo) || 2025)
    setLoading(true)
    setError(null)
    const offset = (nextPage - 1) * pageSize
    queryZhejiangAdmissions({
      year_from: Math.min(startYear, endYear),
      year_to: Math.max(startYear, endYear),
      school_name: school || undefined,
      major_name: major || undefined,
      limit: pageSize,
      offset
    })
      .then((result) => {
        setRecords(result.records)
        setTotal(result.total)
        setPage(nextPage)
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const showingFrom = total === 0 ? 0 : (page - 1) * pageSize + 1
  const showingTo = Math.min(total, (page - 1) * pageSize + records.length)

  return (
    <section className="rounded-3xl bg-white p-6 shadow-soft ring-1 ring-slate-200/70">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Admissions</p>
      <h2 className="mt-1 text-xl font-black text-ink">浙江历年专业录取查询</h2>
      <div className="mt-5 grid grid-cols-[120px_120px_1fr_1fr_auto] gap-3">
        <input className="input" value={yearFrom} onChange={(event) => setYearFrom(event.target.value)} placeholder="开始年份" />
        <input className="input" value={yearTo} onChange={(event) => setYearTo(event.target.value)} placeholder="结束年份" />
        <input className="input" value={school} onChange={(event) => setSchool(event.target.value)} placeholder="学校名称，可空" />
        <input className="input" value={major} onChange={(event) => setMajor(event.target.value)} placeholder="专业关键词" />
        <button onClick={() => search(1)} className="rounded-xl bg-brand-600 px-5 py-2 text-sm font-bold text-white hover:bg-brand-700">
          查询
        </button>
      </div>
      {loading && <div className="mt-4 rounded-2xl bg-slate-50 p-4 text-sm text-slate-500">正在查询...</div>}
      {error && <div className="mt-4 rounded-2xl bg-rose-50 p-4 text-sm text-rose-700">{error}</div>}
      <div className="mt-5 overflow-hidden rounded-2xl border border-slate-200">
        <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-50 px-4 py-3 text-sm text-slate-500">
          <span>共 {total} 条，当前展示 {showingFrom}-{showingTo} 条</span>
          <div className="flex items-center gap-2">
            <button
              onClick={() => search(page - 1)}
              disabled={loading || page <= 1}
              className="rounded-lg bg-white px-3 py-1.5 text-xs font-bold text-slate-600 shadow-sm ring-1 ring-slate-200 disabled:cursor-not-allowed disabled:opacity-45"
            >
              上一页
            </button>
            <span className="text-xs font-semibold text-slate-500">
              第 {page} / {totalPages} 页
            </span>
            <button
              onClick={() => search(page + 1)}
              disabled={loading || page >= totalPages}
              className="rounded-lg bg-white px-3 py-1.5 text-xs font-bold text-slate-600 shadow-sm ring-1 ring-slate-200 disabled:cursor-not-allowed disabled:opacity-45"
            >
              下一页
            </button>
          </div>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="bg-white text-xs text-slate-500">
            <tr>
              <th className="px-3 py-2">年份</th>
              <th className="px-3 py-2">院校</th>
              <th className="px-3 py-2">专业</th>
              <th className="px-3 py-2">最低分</th>
              <th className="px-3 py-2">最低位次</th>
              <th className="px-3 py-2">计划</th>
              <th className="px-3 py-2">实录</th>
              <th className="px-3 py-2">选科</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {records.map((record, index) => (
              <tr key={`${record.year}-${record.school_name}-${record.major_name}-${index}`} className="text-slate-700">
                <td className="px-3 py-2 font-semibold">{record.year}</td>
                <td className="px-3 py-2">{record.school_name}</td>
                <td className="px-3 py-2">{record.major_name}</td>
                <td className="px-3 py-2">{record.min_score ?? '-'}</td>
                <td className="px-3 py-2">{record.min_rank?.toLocaleString() ?? '-'}</td>
                <td className="px-3 py-2">{record.plan_count ?? '-'}</td>
                <td className="px-3 py-2">{record.admitted_count ?? '-'}</td>
                <td className="px-3 py-2">{record.selection_requirements ?? '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function clampAdmissionYear(value: number) {
  if (!Number.isFinite(value)) {
    return 2025
  }
  return Math.min(2025, Math.max(2021, Math.trunc(value)))
}
