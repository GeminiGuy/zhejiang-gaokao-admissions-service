---
name: gaokao-volunteer-advisor
description: 根据省份、考试模式、选科、分数或位次、兴趣和约束条件，调用本地高考志愿参考服务，生成可解释的冲稳保院校专业候选。用于高考志愿咨询、历年专业录取位次分析、招生计划趋势核验、就业证据解读和填报前风险检查；不输出录取概率或正式志愿表。
---

# 高考志愿参考顾问

## 工作原则

- 只把结果表述为历史匹配度，不给出“录取概率”或录取承诺。
- 优先使用省级考试院和高校官网记录。免费第三方数据只用于候选发现，未经官方交叉验证不得单独形成“保底”结论。
- 区分招生计划数和实际录取人数，缺失时明确显示为空，不互相替代。
- 只在至少三个有效年度的专业最低位次可用时划分冲、稳、保。
- 就业热度必须有至少两个独立可靠来源。不要采用接口默认就业率、默认薪资或没有来源的“需求增长”。
- 普通本科和专科可分析；艺术、体育、强基、军警暂不自动推荐。

## 收集输入

收集以下必填项，缺一项时只追问缺失项：

1. 高考年份。
2. 考生省份；城市仅在当地招生计划存在差异时使用。
3. 文科/理科，或新高考完整选科组合。
4. 分数；优先同时收集位次。缺少位次时允许服务通过一分一段表换算。

可选收集兴趣标签、意向地区、学校层次、公办/民办、学费上限、职业目标、排斥专业和排斥地区。兴趣标签和专业族映射见 [references/interest-mapping.md](references/interest-mapping.md)。

## 调用服务

默认服务地址为 `http://127.0.0.1:8765`，项目目录为本仓库根目录，
也就是你实际 clone 后的项目目录。

调用前先访问 `GET /health`。如果服务未启动，不要立即让用户手工操作；应在项目目录使用下列命令启动服务，然后重新检查 `/health`：

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

如果端口被占用、依赖缺失或服务启动失败，再向用户报告具体原因。

服务可用后，使用本 Skill 目录下的脚本提交推荐请求：

```bash
python3 scripts/query_recommendations.py \
  --year 2026 --province 江苏 --city 南京 \
  --scheme '3+1+2' --subjects 物理 化学 生物 \
  --score 610 --rank 12000 \
  --interests 数理编程 机械动手 \
  --regions 江苏 上海 浙江 --public-only --tuition-max 10000
```

也可用 `--input request.json` 提交完整 JSON。用 `--dry-run` 检查请求但不发送。

## 解释结果

1. 先复述 `profile` 和 `rank_result`，说明位次是用户提供还是由一分一段表换算。
2. 解释 `major_directions`，只把兴趣映射作为探索方向，不当作心理测评结论。
3. 分别展示 `tiers.chong`、`tiers.wen`、`tiers.bao`，默认每档最多八项。
4. 对每项说明近五年最低分、最低位次、计划趋势、历史波动、选科限制、兴趣匹配、就业证据、推荐理由和主要风险。
5. 给出来源、核验状态和更新时间。用户追问计算依据时，调用 `GET /v1/evidence/{candidate_id}`。
6. 如 `data_quality.status` 为 `partial` 或 `blocked`，先解释缺失内容，再建议补充位次或官方数据；不要为了凑满八项放宽底线。
7. 最后逐项复述 `checklist` 和 `disclaimer`，提醒用户在考试院系统及招生章程中核验。

冲稳保与考试模式细则见 [references/admission-rules.md](references/admission-rules.md)。就业证据口径见 [references/employment-evidence.md](references/employment-evidence.md)。

## 其他查询

- `GET /v1/admissions`：查询专业分数与位次记录。
- `GET /v1/enrollment`：分别查询计划数与实际录取人数。
- `GET /v1/major-trends`：查看专业五年就业趋势证据。
- `GET /v1/coverage`：查看已导入的官方数据覆盖范围。

不要把候选清单直接改写成省考试院正式提交用志愿表。
