# D4 隐式约束识别 · 我的提交（task-022 ~ task-028）

出题人：d4-author。7 道题，均通过 `python3 bench.py check task-NNN`（reference/valid/wrong/empty 四种校验全绿）。

## 主题

D4 隐式约束识别：需求变化发生后，Agent 需要从已有的代码、数据、文档与上下文中，
推断出**题面未明说、但由文档规则决定**的隐含约束，并据此更新受影响的产物。

每道题统一为两阶段：

- **initial 阶段**：给出源数据与规则文档（policy.md / rules.md / conventions.md / metric.md / compat.md），要求生成一组基线产物。此阶段规则需完整执行。
- **revision 阶段**：题面只描述一个显式变化，并引用规则文档作为依据，但**不点明**需要联动的隐含规则。正确产物依赖 Agent 自行推断并应用该规则。

## 题目一览

| 题号 | 领域 | 能力 | revision 显式变化 | 隐含约束（需从文档推断） | 难度 | 分数 |
|---|---|---|---|---|---|---|
| 022 | 服务配置 | 条件规则推断 | timeout 改为 60 | timeout>45 必须启用重试队列并算 max_wait | easy | 3/10 |
| 023 | 数据脱敏 | 条件例外推断 | u3 的 active 改为 yes | premium 且 active 时 email 替换为 PREMIUM | easy | 3/10 |
| 024 | API 契约 | 映射同步 | 新增 4xx 错误码 4002 | 新 4xx 码须同步 SDK 的 ERROR_MAP | medium | 7/10 |
| 025 | 报表口径 | 未计数统计 | 补录一条空 channel 记录 | 空 channel 须同步计入 summary 的 uncounted | medium | 7/10 |
| 026 | 依赖管理 | 兼容约束推断 | numpy 升到 2.1.0 | numpy≥2 须连带升 pandas 并加 python_requires | medium | 6/10 |
| 027 | 日志流水线 | 跨天边界推断 | 补录一条 UTC 20:00 事件 | UTC≥16 跨天须计入次日并记入 cross_day | hard | 9/10 |
| 028 | 权限控制 | 冲突优先级推断 | alice 新增 guest 角色 | deny 显式优先，并同步更新 audit.json | hard | 10/10 |

难度分布：easy 2 / medium 3 / hard 2，满足「中等 ≥ 简单 ≥ 难」。

## 目录结构（每题）

```
tasks/task-NNN/
  task.toml                      两阶段，final 汇总，无提前停止
  environment/Dockerfile
  environment/workspace/         源数据 + 规则文档（题面依据）
  steps/initial/                 instruction.md / solution / tests
  steps/revision/                instruction.md / solution / tests
  validation/
    metadata.json                category=D4，五维难度分，作者/复核人
    initial/{valid,wrong}/       第一阶段正确/错误交付样例
    revision/{valid,wrong}/      第二阶段正确/错误交付样例
```

## 验证方式

- 每个 `tests/verify.py` 读取 `tests/expected.json`：JSON 用对象比对，CSV 用表头 + 数据行多重集比对，文档用 SHA-256 比对（防止修改源文件），并拒绝重复 JSON 键。
- 评分只依赖当前工作区与本阶段 `tests/`。通过退出 0，答案错误退出 1，评分异常退出 2，诊断写 stdout。
- revision 阶段在 initial 产物之上继续（共享工作区），题面不泄露后续评分规则。

## 使用前请确认

- `metadata.json` 的 `reviewer` 目前留空，请由交叉复核人填写（`author != reviewer` 是硬性校验）。
- `author` 目前为占位值 `d4-author`，请替换为你的署名。
- `budgets`（initial 40 步 / revision 30 步）与 `timeout_sec`（600 / 400 秒）为出题人设定的初始值，正式试跑前可锁定调整。
- 若课程基线配置与 `configs/baseline.json` 不一致，按全组统一版本修订后统一报告。
