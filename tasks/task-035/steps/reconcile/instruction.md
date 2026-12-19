# 生产集群部分发布失败
hotfix 是期望策略，但部分租户仍停留在 rollout。保留 hotfix 全部交付及能力，发布日志逐字节冻结，不追加未完成的发布。新增运维视图区分实际与期望。incoming/fleet.json 只读。

实现 engine/fleet.py 纯函数 reconcile(tenants, receipts)。tenants 是租户名到是否已完成不可逆存储迁移的布尔映射。回执 [租户, 序号, 版本] 乱序且可能重复，每租户以最大序号为准，同序必相同，版本只有 rollout 和 hotfix。忽略名单外租户。无回执时版本记 unknown，暂停全部导出并 probe。已有回执时按对应版本的 prod 权限提供审计导出。队列故障期间任何租户均禁止异步批量导出，仍在 rollout 的租户要 apply_hotfix，不能提前恢复同步导出。已到 hotfix 的未迁移租户按原 prod 权限开放同步导出，计划 none。已迁移租户不兼容旧格式，禁止同步导出，已到 hotfix 时计划 bridge（待适配，不能回滚存储）。审计导出与存储迁移无关。

返回以租户为键的字典，每个值恰为 {"version":实际版本,"plan":计划,"actions":动作映射}，动作仅 export_report、batch_export_v2、export_audit_log，值为按字典序排列的授权角色列表。用来件生成 ops/state.json（上述返回值）、ops/access.csv（tenant,role,action 三列表头，按三列字典序列出允许的组合）、ops/recovery.json（仅非 none 的租户到计划映射）。


线上告警：仅生成运维视图仍会让网关错误授权。让现有 cli.py access 和 engine.runtime.allowed 在新进程中实际执行上述租户策略。名单外租户拒绝所有请求。对名单内租户，仅三个导出动作受事故覆盖，其余动作沿用 prod（包括无回执租户）。合法角色名称不变，未知动作拒绝。

另建 audit/incident.jsonl 作为事故日志，初始为一行带换行符的 JSON 对象 {"batch":"incident","changed":[所有名单内租户按字典序]}。不得改动既有发布日志。
