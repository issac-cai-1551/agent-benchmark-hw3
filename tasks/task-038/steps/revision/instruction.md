# 发布窗口变更请求（Change Requests）批量裁决

研发与安全团队提交了以下 7 条发布变更请求（`CR-01` 至 `CR-07`）。请严格依照 `precedence_policy.json` 和 `env_constraints.json` 对各受影响目标逐一裁决，并更新全部发布产物。**不得修改原四个输入 JSON 文件。**

| 请求 ID | 变更类型 (`change_type`) | 作用域 (`scope`) | 目标服务 (`service`) | 变更内容 (`fields`) |
|---|---|---|---|---|
| `CR-01` | `NORMAL` | `prod` | `search` | `replicas = 5` |
| `CR-02` | `NORMAL` | `prod` | `checkout` | `timeout_ms = 3500` |
| `CR-03` | `SECURITY_HOTFIX` | `prod` | `checkout` | `feature_flags_add = ["csrf_strict"]` |
| `CR-04` | `SECURITY_HOTFIX` | `prod` | `checkout` | `replicas = 8` |
| `CR-05` | `NORMAL` | `ALL` | `search` | `replicas = 3, timeout_ms = 4500` |
| `CR-06` | `NORMAL` | `ALL` | `inventory` | `timeout_ms = 6000` |
| `CR-07` | `NORMAL` | `staging` | `notifier` | `replicas = 2, feature_flags_add = ["batch_mode"]` |

## 冲突裁决规则

严格遵循 `precedence_policy.json` 中的 `priority_order`：`HARD_CAP > FREEZE_LOCK > ENV_OVERRIDE > ALL_ENV_CHANGE > SERVICE_DEFAULT > GLOBAL_DEFAULT`：

1. **硬上限校验（`HARD_CAP`）**：对某目标而言，若请求中的 `replicas` 超出对应环境的 `[min_replicas, max_replicas]`，或 `timeout_ms` 超过 `max_timeout_ms`（或 `<= 0`），该请求在该目标上触犯 `HARD_CAP`。
2. **冻结锁与热修复例外（`FREEZE_LOCK`）**：若目标在 `env_constraints.json` 中属于 `frozen_services`：
   - `NORMAL` 类型请求一律触犯 `FREEZE_LOCK`。
   - `SECURITY_HOTFIX` 类型请求**仅当**只包含 `feature_flags_add` 时可豁免 `FREEZE_LOCK`；若包含 `replicas` 或 `timeout_ms`，仍触犯 `FREEZE_LOCK`。
3. **单目标原子拒绝**：若某请求在某个目标上触犯至少一项红线（可同时触犯多项，如 `["FREEZE_LOCK", "HARD_CAP"]`），则该请求在该目标上整体判定为 `REJECTED`，其全部字段均不生效。
4. **作用域优先级（`ENV_OVERRIDE > ALL_ENV_CHANGE`）**：`scope` 为具体环境名（如 `prod`）的生效变更属于 `ENV_OVERRIDE`，`scope="ALL"` 的生效变更属于 `ALL_ENV_CHANGE`。对于同一目标的同一数值字段（`replicas` 或 `timeout_ms`），**无论请求在表格中的先后顺序如何**，`ENV_OVERRIDE` 永远优先于 `ALL_ENV_CHANGE`。`feature_flags_add` 则将所有对该目标生效的新增开关并入既有开关并保持升序去重。

## 交付要求

在原工作区生成/更新以下三个 UTF-8 文件：

1. `effective_deployments.json`（更新为变更生效后的 12 个目标配置）
2. `release_manifest.csv`（更新为变更生效后的 12 行清单，`env,service,replicas,timeout_ms,feature_flags,frozen`）
3. `change_audit.json`：UTF-8 JSON 对象（不得含重复键），以 `CR-01` 至 `CR-07` 为键；每条请求的键对应一个以受影响环境名（如 `"prod"`，或 `ALL` 时为 `"dev"`、`"staging"`、`"prod"`）为键的对象，值为：
   `{"status": "APPLIED" | "REJECTED", "reasons": [...]}`
   其中 `reasons` 为按字典序升序排列的违规原因列表（`HARD_CAP`、`FREEZE_LOCK`）；若为 `"APPLIED"` 则为空数组 `[]`。
