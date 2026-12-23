# 科室周排班基线与汇总生成

根据当前目录的 `scheduling_rules.json`、`staff.csv` 和 `initial_schedule.csv`，核验基线排班合规性，并生成排班表、工时汇总及班次交接表。请勿修改这三个源文件。

## 核验与交付要求

当前 `initial_schedule.csv` 已满足全部资质、工时上限与排班约束。请在当前目录写出以下三个 UTF-8 文件（无需提交生成脚本）：

1. `roster.csv`
   - 首行字段固定为：`day,shift_type,unit,staff_id`
   - 包含全部 12 个班次槽位，数据行顺序不限。

2. `hours_summary.json`
   - UTF-8 JSON 对象，不得包含重复键。
   - 以 `staff.csv` 中的全部 `staff_id`（`D01` 至 `D06`）为键，值为：
     `{"total_shifts": <int>, "night_shifts": <int>, "icu_shifts": <int>}`。

3. `handover.csv`
   - 首行字段固定为：`day,unit,day_staff,night_staff`
   - 每个 `(day, unit)` 组合占一行（共 6 行），列出该日该病区的白班（`DAY`）与夜班（`NIGHT`）负责医生 `staff_id`，数据行顺序不限。
