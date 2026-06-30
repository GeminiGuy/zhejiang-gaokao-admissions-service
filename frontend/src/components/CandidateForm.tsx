import type { ReactNode } from 'react'
import {
  excludedMajorOptions,
  mapExcludedMajorDirections,
  mapNaturalInterests,
  naturalInterestOptions
} from '../lib/interestMapping'
import type {
  CoopProgramPreference,
  DecisionMode,
  EducationGoal,
  FamilySupport,
  RecommendationRequest,
  RiskPreference
} from '../lib/types'

export type FormState = {
  year: number
  province: string
  score: string
  rank: string
  subjects: string[]
  naturalInterests: string[]
  provinceChoices: string[]
  regionChoices: string[]
  customRegions: string
  excludedMajorDirections: string[]
  publicOnly: boolean
  undergraduateOnly: boolean
  tuitionMax: string
  decisionMode: DecisionMode
  familySupport: FamilySupport
  educationGoal: EducationGoal
  coopProgram: CoopProgramPreference
  riskPreference: RiskPreference
}

const subjectOptions = ['物理', '化学', '生物', '历史', '政治', '地理', '技术']
const provinceCityMap: Record<string, string[]> = {
  浙江: [
    '杭州', '宁波', '温州', '嘉兴', '湖州', '绍兴', '金华', '衢州', '舟山', '台州', '丽水',
    '上虞', '桐庐', '诸暨', '海宁', '义乌', '临海', '安吉', '东阳', '兰溪', '慈溪'
  ],
  上海: ['上海'],
  江苏: [
    '南京', '苏州', '无锡', '常州', '镇江', '扬州', '南通', '泰州', '徐州', '盐城', '淮安', '连云港', '宿迁',
    '昆山', '太仓', '常熟', '张家港', '江阴', '宜兴', '句容'
  ],
  北京: ['北京'],
  天津: ['天津'],
  广东: ['广州', '深圳', '珠海', '佛山', '东莞', '中山', '惠州', '汕头', '湛江', '韶关', '茂名', '肇庆'],
  湖北: [
    '武汉', '宜昌', '襄阳', '荆州', '黄石',
    '十堰', '鄂州', '荆门', '孝感', '黄冈', '咸宁', '随州', '恩施', '仙桃', '潜江', '天门'
  ],
  湖南: ['长沙', '株洲', '湘潭', '衡阳', '岳阳', '邵阳', '常德', '张家界', '益阳', '郴州', '永州', '怀化', '娄底', '吉首'],
  四川: [
    '成都', '绵阳', '德阳', '南充', '泸州',
    '自贡', '攀枝花', '广元', '遂宁', '内江', '乐山', '眉山', '宜宾', '巴中', '资阳', '凉山', '崇州', '广汉'
  ],
  重庆: ['重庆'],
  陕西: ['西安', '咸阳', '宝鸡', '渭南', '延安', '汉中', '榆林', '商洛', '杨凌'],
  福建: ['福州', '厦门', '泉州', '漳州', '莆田', '三明', '南平', '龙岩', '宁德', '武夷山', '晋江', '永安'],
  安徽: [
    '合肥', '芜湖', '蚌埠', '马鞍山', '安庆',
    '淮南', '淮北', '铜陵', '黄山', '滁州', '阜阳', '宿州', '六安', '池州', '宣城', '巢湖', '凤阳'
  ],
  山东: ['济南', '青岛', '烟台', '潍坊', '威海', '淄博', '枣庄', '东营', '济宁', '泰安', '日照', '临沂', '德州', '聊城', '滨州', '曲阜'],
  河南: [
    '郑州', '洛阳', '开封', '新乡',
    '平顶山', '安阳', '鹤壁', '焦作', '许昌', '漯河', '南阳', '商丘', '信阳', '周口', '驻马店', '新郑'
  ],
}
const provinceOptions = Object.keys(provinceCityMap)
const popularRegionOptions = ['杭州', '宁波', '温州', '上海', '南京', '苏州', '无锡', '北京', '天津', '广州', '深圳', '武汉', '长沙', '成都', '重庆', '西安', '厦门']
const familySupportOptions: Array<{ value: FamilySupport; label: string }> = [
  { value: 'budget_sensitive', label: '预算敏感' },
  { value: 'standard', label: '常规支持' },
  { value: 'high_support', label: '高托举' }
]
const educationGoalOptions: Array<{ value: EducationGoal; label: string }> = [
  { value: 'bachelor_job', label: '本科就业' },
  { value: 'domestic_grad', label: '国内读研' },
  { value: 'overseas_grad', label: '出国读研' },
  { value: 'flexible', label: '先保持弹性' }
]
const coopProgramOptions: Array<{ value: CoopProgramPreference; label: string }> = [
  { value: 'avoid', label: '不考虑' },
  { value: 'acceptable', label: '可接受' },
  { value: 'preferred', label: '优先纳入' }
]
const decisionModeOptions: Array<{ value: DecisionMode; label: string }> = [
  { value: 'employment_first', label: '就业优先' },
  { value: 'balanced', label: '均衡取舍' },
  { value: 'school_brand_first', label: '学校层次' },
  { value: 'city_first', label: '城市机会' },
  { value: 'overseas_path', label: '升学出国' }
]
const riskPreferenceOptions: Array<{ value: RiskPreference; label: string }> = [
  { value: 'safe', label: '稳健' },
  { value: 'balanced', label: '均衡' },
  { value: 'aggressive', label: '进取' }
]

export const defaultFormState: FormState = {
  year: 2026,
  province: '浙江',
  score: '',
  rank: '',
  subjects: [],
  naturalInterests: [],
  provinceChoices: [],
  regionChoices: [],
  customRegions: '',
  excludedMajorDirections: [],
  publicOnly: false,
  undergraduateOnly: false,
  tuitionMax: '',
  decisionMode: 'balanced',
  familySupport: 'standard',
  educationGoal: 'flexible',
  coopProgram: 'acceptable',
  riskPreference: 'balanced'
}

export function buildRecommendationRequest(form: FormState): RecommendationRequest {
  const regions = Array.from(
    new Set([
      ...form.regionChoices,
      ...splitWords(form.customRegions)
    ])
  )
  return {
    year: Number(form.year),
    province: form.province,
    exam_scheme: '3+3',
    subjects: form.subjects,
    score: Number(form.score),
    rank: form.rank ? Number(form.rank) : null,
    interests: mapNaturalInterests(form.naturalInterests),
    preferences: {
      regions,
      public_only: form.publicOnly,
      undergraduate_only: form.undergraduateOnly,
      tuition_max: form.tuitionMax ? Number(form.tuitionMax) : null,
      career_goal: null,
      excluded_majors: mapExcludedMajorDirections(form.excludedMajorDirections),
      excluded_regions: [],
      school_level: null,
      decision_mode: form.decisionMode,
      family_support: form.familySupport,
      education_goal: form.educationGoal,
      coop_program: form.coopProgram,
      risk_preference: form.riskPreference
    },
    per_tier: 30,
    tier_limits: {
      chong: 20,
      wen: 30,
      bao: 20
    }
  }
}

export default function CandidateForm({
  form,
  setForm,
  loading,
  onSubmit
}: {
  form: FormState
  setForm: (form: FormState) => void
  loading: boolean
  onSubmit: () => void
}) {
  const visibleRegionOptions = Array.from(
    new Set([
      ...popularRegionOptions,
      ...form.provinceChoices.flatMap((province) => provinceCityMap[province] ?? [])
    ])
  )

  const toggleSubject = (subject: string) => {
    const exists = form.subjects.includes(subject)
    const subjects = exists
      ? form.subjects.filter((item) => item !== subject)
      : [...form.subjects, subject].slice(-3)
    setForm({ ...form, subjects })
  }

  const toggleInterest = (interest: string) => {
    const naturalInterests = form.naturalInterests.includes(interest)
      ? form.naturalInterests.filter((item) => item !== interest)
      : [...form.naturalInterests, interest]
    setForm({ ...form, naturalInterests })
  }

  const toggleRegion = (region: string) => {
    const regionChoices = form.regionChoices.includes(region)
      ? form.regionChoices.filter((item) => item !== region)
      : [...form.regionChoices, region]
    setForm({ ...form, regionChoices })
  }

  const toggleProvince = (province: string) => {
    const provinceCities = provinceCityMap[province] ?? []
    if (form.provinceChoices.includes(province)) {
      setForm({
        ...form,
        provinceChoices: form.provinceChoices.filter((item) => item !== province),
        regionChoices: form.regionChoices.filter((item) => !provinceCities.includes(item))
      })
      return
    }
    setForm({
      ...form,
      provinceChoices: [...form.provinceChoices, province],
      regionChoices: Array.from(new Set([...form.regionChoices, ...provinceCities]))
    })
  }

  const clearRegions = () => {
    setForm({ ...form, provinceChoices: [], regionChoices: [], customRegions: '' })
  }

  const toggleExcludedMajor = (label: string) => {
    const excludedMajorDirections = form.excludedMajorDirections.includes(label)
      ? form.excludedMajorDirections.filter((item) => item !== label)
      : [...form.excludedMajorDirections, label]
    setForm({ ...form, excludedMajorDirections })
  }

  return (
    <aside className="rounded-3xl bg-white p-5 shadow-soft ring-1 ring-slate-200/70">
      <div className="mb-5">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-600">Candidate</p>
        <h2 className="mt-1 text-lg font-bold text-ink">考生信息</h2>
        <p className="mt-1 text-xs leading-5 text-slate-500">
          首版面向浙江 3+3 普通类，位次优先；没有位次时后端会尝试换算。
        </p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <Field label="年份">
          <input
            className="input"
            type="number"
            value={form.year}
            onChange={(event) => setForm({ ...form, year: Number(event.target.value) })}
          />
        </Field>
        <Field label="省份">
          <input
            className="input"
            value={form.province}
            onChange={(event) => setForm({ ...form, province: event.target.value })}
          />
        </Field>
        <Field label="分数">
          <input
            className="input"
            type="number"
            placeholder="例如 665"
            value={form.score}
            onChange={(event) => setForm({ ...form, score: event.target.value })}
          />
        </Field>
        <Field label="位次">
          <input
            className="input"
            type="number"
            placeholder="例如 5200，可空"
            value={form.rank}
            onChange={(event) => setForm({ ...form, rank: event.target.value })}
          />
        </Field>
      </div>

      <ChipGroup title="选科（浙江 3+3 选择三门）" items={subjectOptions} selected={form.subjects} onToggle={toggleSubject} />
      <ChipGroup
        title="兴趣方向（可多选，会映射到专业族）"
        items={naturalInterestOptions}
        selected={form.naturalInterests}
        onToggle={toggleInterest}
      />

      <div className="mt-4 space-y-3 rounded-2xl bg-slate-50 p-3">
        <SegmentedControl
          title="家庭托举能力"
          options={familySupportOptions}
          value={form.familySupport}
          onChange={(familySupport) => setForm({ ...form, familySupport })}
        />
        <SegmentedControl
          title="目标路径"
          options={educationGoalOptions}
          value={form.educationGoal}
          onChange={(educationGoal) => setForm({ ...form, educationGoal })}
        />
        <SegmentedControl
          title="中外合作态度"
          options={coopProgramOptions}
          value={form.coopProgram}
          onChange={(coopProgram) => setForm({ ...form, coopProgram })}
        />
        <SegmentedControl
          title="排序策略"
          options={decisionModeOptions}
          value={form.decisionMode}
          onChange={(decisionMode) => setForm({ ...form, decisionMode })}
        />
        <SegmentedControl
          title="风险偏好"
          options={riskPreferenceOptions}
          value={form.riskPreference}
          onChange={(riskPreference) => setForm({ ...form, riskPreference })}
        />
      </div>

      <div className="mt-4 space-y-3">
        <ChipGroup
          title="意向省份（选择后自动勾选2026计划涉及城市）"
          items={provinceOptions}
          selected={form.provinceChoices}
          onToggle={toggleProvince}
        />
        <ChipGroup
          title="意向城市（可单独增删，按当前勾选城市过滤）"
          items={visibleRegionOptions}
          selected={form.regionChoices}
          onToggle={toggleRegion}
        />
        <div className="rounded-2xl bg-blue-50 px-3 py-2 text-xs leading-5 text-slate-600">
          <div>
            当前地区筛选：
            <span className="font-semibold text-brand-700">
              {previewRegions(form).length ? previewRegions(form).join('、') : '不限地区'}
            </span>
          </div>
          <button
            type="button"
            onClick={clearRegions}
            className="mt-1 font-semibold text-brand-600 hover:text-brand-700"
          >
            清空地区筛选
          </button>
        </div>
        <Field label="其他意向地区">
          <input
            className="input"
            placeholder="例如 合肥,青岛,香港；可空"
            value={form.customRegions}
            onChange={(event) => setForm({ ...form, customRegions: event.target.value })}
          />
        </Field>
        <ChipGroup
          title="不考虑的专业方向（可多选，命中关键词会排除）"
          items={excludedMajorOptions}
          selected={form.excludedMajorDirections}
          onToggle={toggleExcludedMajor}
        />
        <Field label="学费上限（可空）">
          <input
            className="input"
            type="number"
            placeholder="例如 10000"
            value={form.tuitionMax}
            onChange={(event) => setForm({ ...form, tuitionMax: event.target.value })}
          />
        </Field>
        <label className="flex cursor-pointer items-center justify-between rounded-2xl bg-slate-50 px-3 py-3 text-sm">
          <span className="font-medium text-slate-700">只看公办院校</span>
          <input
            type="checkbox"
            checked={form.publicOnly}
            onChange={(event) => setForm({ ...form, publicOnly: event.target.checked })}
            className="h-5 w-5 accent-brand-600"
          />
        </label>
        <label className="flex cursor-pointer items-center justify-between rounded-2xl bg-slate-50 px-3 py-3 text-sm">
          <span>
            <span className="block font-medium text-slate-700">只看本科专业</span>
            <span className="mt-0.5 block text-xs text-slate-400">按 2026 招生计划“本科/专科”字段过滤</span>
          </span>
          <input
            type="checkbox"
            checked={form.undergraduateOnly}
            onChange={(event) => setForm({ ...form, undergraduateOnly: event.target.checked })}
            className="h-5 w-5 accent-brand-600"
          />
        </label>
      </div>

      <button
        onClick={onSubmit}
        disabled={loading || !form.score || form.subjects.length !== 3}
        className="mt-5 w-full rounded-2xl bg-brand-600 px-4 py-3 text-sm font-bold text-white shadow-lg shadow-blue-200 transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:shadow-none"
      >
        {loading ? '正在生成参考建议...' : '生成冲稳保参考'}
      </button>
      <p className="mt-3 text-xs leading-5 text-slate-500">
        提示：地区过滤依赖 2026 招生计划中的院校所在地；“不考虑专业方向”使用关键词排除，正式填报前仍需逐项核对专业名称。
      </p>
    </aside>
  )
}

function SegmentedControl<T extends string>({
  title,
  options,
  value,
  onChange
}: {
  title: string
  options: Array<{ value: T; label: string }>
  value: T
  onChange: (value: T) => void
}) {
  return (
    <div>
      <div className="mb-2 text-xs font-semibold text-slate-500">{title}</div>
      <div className="grid grid-cols-2 gap-1.5">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            onClick={() => onChange(option.value)}
            className={`min-h-[34px] rounded-xl px-2 py-1.5 text-xs font-semibold transition ${
              value === option.value
                ? 'bg-brand-600 text-white shadow-sm'
                : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100'
            }`}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  )
}

function splitWords(value: string): string[] {
  return value
    .split(/[,，、\s]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function previewRegions(form: FormState): string[] {
  return Array.from(
    new Set([
      ...form.regionChoices,
      ...splitWords(form.customRegions)
    ])
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-semibold text-slate-500">{label}</span>
      {children}
    </label>
  )
}

function ChipGroup({
  title,
  items,
  selected,
  onToggle
}: {
  title: string
  items: string[]
  selected: string[]
  onToggle: (item: string) => void
}) {
  return (
    <div className="mt-4">
      <div className="mb-2 text-xs font-semibold text-slate-500">{title}</div>
      <div className="flex flex-wrap gap-2">
        {items.map((item) => (
          <button
            key={item}
            onClick={() => onToggle(item)}
            className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
              selected.includes(item)
                ? 'bg-brand-600 text-white shadow-sm'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            {item}
          </button>
        ))}
      </div>
    </div>
  )
}
