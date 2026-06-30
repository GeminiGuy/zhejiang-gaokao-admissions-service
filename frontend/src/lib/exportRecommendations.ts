import type { Candidate, RecommendationResponse } from './types'

const tierLabels: Record<string, string> = {
  chong: '冲刺',
  wen: '稳妥',
  bao: '保底'
}

export function flattenCandidates(result: RecommendationResponse | null): Candidate[] {
  if (!result) return []
  return [
    ...result.tiers.chong,
    ...result.tiers.wen,
    ...result.tiers.bao
  ]
}

export function downloadCandidatesCsv(candidates: Candidate[], filename: string) {
  const rows = candidates.map((candidate, index) => ({
    序号: index + 1,
    档位: tierLabels[candidate.tier] ?? candidate.tier,
    院校: candidate.school_name,
    专业: candidate.major_name,
    所在地: candidate.school_region ?? candidate.current_year_plan?.school_region ?? '',
    选科要求: candidate.selection_requirements ?? '',
    学费: candidate.tuition ?? candidate.current_year_plan?.tuition ?? '',
    '2026计划人数': candidate.current_year_plan?.plan_count ?? candidate.latest_plan_count ?? '',
    计划趋势: candidate.plan_trend,
    最严位次: candidate.history_summary.strictest_min_rank,
    中位位次: candidate.history_summary.median_min_rank,
    最易位次: candidate.history_summary.easiest_min_rank,
    波动程度: candidate.history_summary.volatility,
    兴趣匹配: candidate.interest_match.join('、'),
    决策标签: (candidate.decision_tags ?? []).join('、'),
    排雷标签: (candidate.caution_tags ?? []).join('、'),
    就业热度: candidate.employment_heat.label,
    综合分: candidate.composite_score,
    录取匹配分: candidate.score_breakdown.admission,
    兴趣分: candidate.score_breakdown.interest ?? '',
    就业分: candidate.score_breakdown.employment ?? '',
    推荐理由: candidate.reasons.join('；'),
    主要风险: candidate.risks.join('；'),
    策略模式: candidate.decision_mode ?? '',
    数据核验: candidate.verification_status,
    来源摘要: candidate.sources.map((source) => source.title || source.url).join('；')
  }))
  const csv = toCsv(rows)
  const blob = new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

function toCsv(rows: Array<Record<string, unknown>>) {
  if (rows.length === 0) return ''
  const headers = Object.keys(rows[0])
  return [
    headers.join(','),
    ...rows.map((row) => headers.map((header) => csvCell(row[header])).join(','))
  ].join('\n')
}

function csvCell(value: unknown) {
  const text = value === null || value === undefined ? '' : String(value)
  return `"${text.replace(/"/g, '""')}"`
}
