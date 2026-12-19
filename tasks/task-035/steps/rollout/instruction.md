# V2 异步批量导出上线与审计权限扩充通知（Stage 2: `rollout`）

平台进入 `rollout` 发布阶段，在原有基线策略上新增以下功能与规则：

1. **上线两级 V2 批量导出特性链并挂起旧版同步导出**：
   * 新增底层特性 `async_worker`：`requires = ["core_dashboard"]`，`smoke_suite = "suite_async_worker"`，在 `["dev", "staging", "prod"]` 全部配置开启，不直接绑定用户动作。
   * 新增上层特性 `batch_export_v2`：`requires = ["async_worker"]`，`smoke_suite = "suite_batch_export_v2"`，在 `["dev", "staging", "prod"]` 配置开启，绑定动作 `"batch_export_v2"`；角色授权在 `dev` 与 `staging` 为 `["analyst", "admin"]`，在 `prod` 处于灰度期仅开放给 `["admin"]`。
   * **版本替代挂起规则**：凡 `batch_export_v2` 在某环境**实际生效**时，旧版 `sync_export` 在该环境自动进入挂起未生效状态（`effective = False`，对应的旧动作 `"export_report"` 与冒烟套件 `"suite_sync_export"` 在该环境一并停用；若 `batch_export_v2` 因自身关闭或底层依赖失活而未生效，则 `sync_export` 按其原有规则正常生效，`PolicyEvaluator` 在传入 `force_disable` 时也须动态体现该替代与回退关系）。
2. **新增独立审计日志导出能力**：
   * 新增特性 `audit_log_export`：`requires = ["core_dashboard"]`，`smoke_suite = "suite_audit_export"`，在 `["dev", "staging", "prod"]` 全部配置开启，绑定新动作 `"export_audit_log"`，在三套环境下均授权给 `["auditor", "admin"]`。

其余原有特性的配置保持不变。**不要修改 `policy/baseline.toml`**。请在原工作区同步更新 `build/env/{dev,staging,prod}.json`（含全部 7 个特性与 6 个动作）、`engine/evaluator.py`、`docs/access_matrix.csv`、`ci/smoke_plan.toml`，并在保留第 1 行 `"initial"` 记录不变的前提下向 `audit/release_log.jsonl` 追加第 2 行 `"stage": "rollout"` 的精确状态翻转差异记录。
