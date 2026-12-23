# 临床排班临时调整申请裁决

收到以下 7 条调班/减班申请（表格按申请编号顺序排列，**注意表格顺序不等于审批优先级**）。请依据 `scheduling_rules.json` 的优先级体系基于实时排班状态串行裁决，并同步更新全部交付文件。**请勿修改原三个输入文件。**

| 申请 ID | 提交序号 (`submitted_order`) | 优先级 | 操作类型 | 目标槽位 (`day, shift_type, unit`) | 变更内容 |
|---|---|---|---|---|---|
| `REQ-1` | `1` | `P2` | `REASSIGN` | `Wed, DAY, WARD` | 由 `D05` 改派为 `D06` |
| `REQ-2` | `2` | `P1` | `REASSIGN` | `Wed, DAY, ICU` | 由 `D02` 改派为 `D04` |
| `REQ-3` | `3` | `P1` | `REASSIGN` | `Mon, DAY, WARD` | 由 `D04` 改派为 `D06` |
| `REQ-4` | `4` | `P2` | `REASSIGN` | `Tue, NIGHT, WARD` | 由 `D04` 改派为 `D05` |
| `REQ-5` | `5` | `P2` | `REASSIGN` | `Mon, DAY, ICU` | 由 `D01` 改派为 `D02` |
| `REQ-6` | `6` | `P3` | `DROP` | `Wed, DAY, WARD` | 取消 `D05` 该班次（无替补） |
| `REQ-7` | `7` | `P3` | `REASSIGN` | `Tue, DAY, WARD` | 由 `D01` 改派为 `D05` |

## 裁决与执行规则

严格遵循 `scheduling_rules.json` 中的 `priority_order`：`LEGAL_AND_QUALIFICATION > MIN_COVERAGE > REQUEST_PRIORITY > INITIAL_STABILITY`：

1. **串行审批顺序**：必须先按请求优先级从高到低（`P1` → `P2` → `P3`）、同优先级内按 `submitted_order` 升序逐条审理；**每条通过的申请立即更新当前排班状态**，后续申请基于最新排班状态判定是否冲突。
2. **违规判定原因**（`reasons`，按字典序升序排列）：
   - `QUAL_MISMATCH`：`ICU` 班次指派给了 `icu_certified=false` 的医生。
   - `MAX_SHIFTS_EXCEEDED`：变更后医生总班次数超过 `max_shifts`。
   - `SINGLE_SHIFT_PER_DAY`：同一医生在同一天被安排超过 1 个班次。
   - `CONSECUTIVE_NIGHT`：同一医生在相邻两天连续承担 `NIGHT` 班次（`Mon NIGHT` 与 `Tue NIGHT`，或 `Tue NIGHT` 与 `Wed NIGHT`）。
   - `MIN_COVERAGE`：`DROP` 操作导致槽位无人值守（破坏最小覆盖）。
3. 只要触犯至少一项上述规则，该申请即判为 `REJECTED`，原槽位维持不变；否则判为 `APPROVED` 并立即生效。

## 交付要求

在原工作区生成/更新以下四个 UTF-8 文件：

1. `roster.csv`（最新 12 个班次，`day,shift_type,unit,staff_id`）
2. `hours_summary.json`（`D01` 至 `D06` 最新统计）
3. `handover.csv`（最新 6 行交接表，`day,unit,day_staff,night_staff`）
4. `request_decisions.json`：UTF-8 JSON 对象（不得含重复键），以 `REQ-1` 至 `REQ-7` 为键，值为：
   `{"status": "APPROVED" | "REJECTED", "reasons": [...]}`（`APPROVED` 时 `reasons` 为 `[]`）。
