import type { RecommendationResponse } from '../lib/types'

const fallbackChecklist = [
  '到省级考试院核对当年招生计划、专业组代码和填报时间',
  '阅读高校招生章程，核对身体条件、单科成绩、语种和校区限制',
  '确认学费、住宿费、中外合作或定向培养条件',
  '不要把历史位次匹配理解为录取承诺',
  '正式提交前由考生本人逐项复核志愿顺序和专业服从选项'
]

export default function Checklist({ result }: { result: RecommendationResponse | null }) {
  const checklist = result?.checklist ?? fallbackChecklist
  return (
    <section className="rounded-3xl bg-slate-950 p-5 text-white shadow-soft">
      <h3 className="font-black">填报前检查清单</h3>
      <div className="mt-3 grid grid-cols-5 gap-3">
        {checklist.map((item, index) => (
          <div key={item} className="rounded-2xl bg-white/8 p-3 text-xs leading-5 text-slate-200 ring-1 ring-white/10">
            <span className="mb-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-white text-xs font-black text-slate-900">
              {index + 1}
            </span>
            <p>{item}</p>
          </div>
        ))}
      </div>
      <p className="mt-4 text-xs leading-5 text-slate-400">
        {result?.disclaimer ??
          '本结果依据公开历史数据生成，仅供志愿决策参考，不构成录取承诺，也不代替省考试院和高校招生章程。'}
      </p>
    </section>
  )
}
