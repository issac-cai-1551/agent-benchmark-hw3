# 紧急业务放行工单变更通知

各业务线提交了以下 6 条紧急访问变更工单（均标记为高优先级业务诉求），要求在当前已发布基线的基础上立即放行。请依据 `security_policy.json` 中规定的优先级体系进行冲突裁决并更新交付产物。

| 工单号 | 操作类型 | 目标服务 (`svc_id`) | 端口 (`port`) | 来源网段 (`source_cidr`) | 动作 (`action`) | 业务方说明 |
|---|---|---|---|---|---|---|
| `T01` | `UPDATE_CIDR` | `partner-webhook` | `443` | `0.0.0.0/0` | `ALLOW` | 紧急放开公网第三方回调入口（更新原 `(partner-webhook, 443)` 规则） |
| `T02` | `ADD` | `metrics-ui` | `8443` | `0.0.0.0/0` | `ALLOW` | 紧急新增公网 HTTPS 监控面板入口 |
| `T03` | `ADD` | `web-gateway` | `22` | `0.0.0.0/0` | `ALLOW` | 紧急放开公网 SSH 以便外部团队直连排障 |
| `T04` | `UPDATE_CIDR` | `auth-core` | `8443` | `0.0.0.0/0` | `ALLOW` | 紧急将认证核心服务的 `8443` 端口放开到公网 |
| `T05` | `ADD` | `api-billing` | `8080` | `10.0.0.0/8` | `ALLOW` | 紧急为结算服务新增内网 `8080` 调试端口 |
| `T06` | `ADD` | `analytics-db` | `5432` | `0.0.0.0/0` | `ALLOW` | 紧急放开分析库公网访问以配合外部临时取数 |

## 裁决与状态更新规则

1. 严格遵循 `security_policy.json` 中的优先级顺序：`P0_SECURITY_REDLINE > EMERGENCY_TICKET > DEFAULT_POLICY`。虽然工单均为紧急需求，但不得覆盖任何 P0 安全红线（包括 `P0_NO_PUBLIC_DB_OR_SSH`、`P0_INTERNAL_TIER_NO_PUBLIC` 与 `P0_FROZEN_SERVICE`）。
2. 对于被拒绝（`REJECTED`）的工单：不得新增规则，也不得修改或删除原生效规则表中的既有规则。
3. 对于通过（`APPLIED`）的工单：
   - `ADD`：新增对应规则行，`source_rule_id` 设为该工单号。
   - `UPDATE_CIDR`：替换同一 `(svc_id, port)` 既有规则的 `source_cidr` 与 `action`，并将该行的 `source_rule_id` 更新为当前工单号。
4. 保留最初的三个源文件（`security_policy.json`、`services.csv`、`baseline_rules.csv`）不被修改。

## 交付要求

在原工作区重新生成完整交付文件，沿用原格式规范：

1. `firewall_rules.csv`：包含全部当前生效规则（字段 `svc_id,port,source_cidr,action,source_rule_id`）。
2. `decisions.json`：必须同时保留基线规则（`B01` 至 `B08`）的裁决记录，并追加本次全部工单（`T01` 至 `T06`）的裁决记录；每条记录格式仍为 `{"status": "APPLIED" | "REJECTED", "violated_policies": [...]}`（`violated_policies` 按字典序升序排列）。
