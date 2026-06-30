# Data Sources

本仓库只开源代码、导入脚本和数据处理逻辑，不分发浙江官方原始文件、结构化数据结果或 SQLite 数据库。

## Zhejiang Official Data

请优先使用浙江省教育考试院及其官方系统发布的数据：

- 浙江省教育考试院官网：`https://www.zjzs.net/`
- 浙江省高校招生考试信息管理系统：`https://pgzy.zjzs.net:4431/`
- 普通类专业平行投档分段表、专业录取情况汇编、一分一段表、当年招生计划等文件。

部分招生计划电子版可能需要考生账号登录官方系统下载。请遵守官方系统使用条款、版权声明和再分发限制。

## Expected Local Layout

将自行下载的文件放到以下目录：

```text
data/
  zhejiang/
    raw/
      zhejiang_first_stage_2021.xls
      zhejiang_second_stage_2021.xls
      zhejiang_admissions_2021.pdf
      ...
      2025一分一段表.pdf
      2026成绩分段表.pdf
      2026浙江招生计划（普通类）.xlsx
```

脚本会按需生成：

```text
data/gaokao.db
data/zhejiang/normalized/
data/zhejiang/manifests/
```

这些生成文件默认不会被 Git 跟踪。

## Import Commands

导入 2021-2025 浙江专业投档与录取汇编：

```bash
python scripts/import_zhejiang_admissions.py
```

导入 2026 浙江普通类招生计划：

```bash
python scripts/import_zhejiang_2026_plans.py
```

导入一分一段表：

```bash
python scripts/import_zhejiang_score_segments.py --year 2025 --source data/zhejiang/raw/2025一分一段表.pdf
python scripts/import_zhejiang_score_segments.py --year 2026 --source data/zhejiang/raw/2026成绩分段表.pdf
```

## Redistribution Policy

不要把以下文件提交到公开仓库：

- 官方 PDF、XLS、XLSX、RAR、ZIP。
- 解析后的 CSV、XLSX、manifest、检查截图。
- 本地 SQLite 数据库。
- 包含个人路径、账号、考生信息或服务日志的文件。

如需发布可复现实验结果，建议只发布脚本版本、来源说明、哈希校验值和小型脱敏样例。
