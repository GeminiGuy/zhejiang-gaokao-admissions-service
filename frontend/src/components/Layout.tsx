import type { ReactNode } from 'react'

type TabKey = 'recommend' | 'admissions' | 'coverage' | 'evidence'

const tabs: Array<{ key: TabKey; label: string }> = [
  { key: 'recommend', label: '志愿推荐' },
  { key: 'admissions', label: '历年录取' },
  { key: 'coverage', label: '数据覆盖' },
  { key: 'evidence', label: '证据库' }
]

export default function Layout({
  activeTab,
  onTabChange,
  health,
  children
}: {
  activeTab: TabKey
  onTabChange: (tab: TabKey) => void
  health: string
  children: ReactNode
}) {
  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_top_left,#dbeafe_0,#eef4fb_32%,#f8fbff_70%)]">
      <header className="sticky top-0 z-30 border-b border-white/70 bg-white/80 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] items-center justify-between px-8 py-4">
          <div>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-brand-600 text-lg font-black text-white shadow-soft">
                浙
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-tight text-ink">浙江高考志愿参考顾问</h1>
                <p className="text-xs text-slate-500">基于公开历史数据的冲稳保分析工作台</p>
              </div>
            </div>
          </div>
          <nav className="flex items-center gap-2 rounded-2xl bg-slate-100 p-1">
            {tabs.map((tab) => (
              <button
                key={tab.key}
                onClick={() => onTabChange(tab.key)}
                className={`rounded-xl px-4 py-2 text-sm font-medium transition ${
                  activeTab === tab.key
                    ? 'bg-white text-brand-700 shadow-sm'
                    : 'text-slate-500 hover:text-slate-900'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </nav>
          <div
            className={`rounded-full px-3 py-1.5 text-xs font-semibold ${
              health === 'ok'
                ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'
                : 'bg-amber-50 text-amber-700 ring-1 ring-amber-200'
            }`}
          >
            {health === 'ok' ? '本地数据服务运行中' : '服务状态待确认'}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1600px] px-8 py-6">{children}</main>
    </div>
  )
}
