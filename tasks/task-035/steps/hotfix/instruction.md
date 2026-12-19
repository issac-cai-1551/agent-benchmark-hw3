# 生产环境异步队列紧急止血通知（Stage 3: `hotfix`）

线上监控发现 `async_worker` 在生产环境引发任务队列积压，现发布 `hotfix` 紧急变更：

* **仅在 `prod` 环境配置关闭 `async_worker`**（即 `async_worker` 的配置开启环境调整为 `["dev", "staging"]`）；`dev` 与 `staging` 环境继续保持 V2 异步批量导出链路开启以便压测排障。
* `rollout` 阶段新增的 `audit_log_export`（审计日志导出能力）运行正常，在全部三套环境中**继续保留开启**。

注意按照既定特性依赖与替代挂起规则推导 `prod` 环境的级联影响及回退恢复状态。**不要修改 `policy/baseline.toml`**。请在原工作区同步更新受影响的环境配置、`engine/evaluator.py`、`docs/access_matrix.csv`、`ci/smoke_plan.toml`，并在保留前两行审计记录不变的前提下向 `audit/release_log.jsonl` 追加第 3 行 `"stage": "hotfix"` 的精确状态翻转差异记录（未发生任何特性生效状态变化的环境不得列入该行的 `"changed_envs"` 与 `"changes"`）。
