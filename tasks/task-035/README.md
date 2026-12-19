# D5 · 多环境特性开关与 RBAC 权限编译中心（三阶段压轴）

出题人 lcdmiku。已完成基线测试，待组员交叉复核。本页及 validation/ 仅供出题与审核使用。

[第一阶段 `initial`](steps/initial/instruction.md) → [第二阶段 `rollout`](steps/rollout/instruction.md) → [第三阶段 `hotfix`](steps/hotfix/instruction.md)

第一阶段根据只读策略基线 `policy/baseline.toml` 编译三套环境配置 `build/env/{dev,staging,prod}.json`、实现 `engine/evaluator.py` 中的 `PolicyEvaluator`、导出全展开权限真值表 `docs/access_matrix.csv`、生成 CI 冒烟测试计划 `ci/smoke_plan.toml` 并记录首条发布审计日志 `audit/release_log.jsonl`。第二阶段上线依赖链 `batch_export_v2 -> async_worker`（`prod` 仅对 `admin` 灰度，且生效时自动挂起旧版 `sync_export`）并独立新增全环境 `audit_log_export`。第三阶段在 `prod` 紧急关闭 `async_worker`，触发 `prod` 下 `batch_export_v2` 级联失活与 `sync_export` 自动恢复，而 `dev`/`staging` 保持 V2 开启且全环境保留 `audit_log_export`。

三阶段均校验只读基线 SHA-256、五类共七份异构交付物的精确一致性与增量审计差异记录，末阶段通过得 1 分。
