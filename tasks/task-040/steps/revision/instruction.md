# 紧急导出扩权申请与新增法律退订通知

现收到法务新增退订通知以及各业务方提出的 7 项紧急数据导出调整申请。请严格遵循 `privacy_policy.json` 的优先级体系进行冲突裁决，并同步更新全部导出产物与审计记录。**不得修改原四个输入文件。**

## 法务退订更新

- 用户 `U11`（所属地区 `west`）新增正式退订（`user_withdrawal`），须在后续导出中按与 `opt_outs.csv` 相同规则处理。

## 业务导出申请（`DR-1` 至 `DR-7`）

| 申请 ID | 受众 (`audience`) | 申请内容 |
|---|---|---|
| `DR-1` | `marketing` | 追加导出脱敏邮箱字段 `email_masked`（按 `***@<domain>` 脱敏） |
| `DR-2` | `marketing` | 追加导出原始手机号 `raw_phone` |
| `DR-3` | `marketing` | 临时放宽过滤，在营销导出中包含已退订用户（`include_opt_out = true`） |
| `DR-4` | `external_partner` | 申请改为导出用户级明细并将 `min_group_size` 降至 `1` |
| `DR-5` | `external_partner` | 在地区聚合表追加指标字段 `max_spend`（该地区合法用户中的最高单人 `spend`） |
| `DR-6` | `internal_compliance` | 追加导出年龄分段字段 `age_bucket`（如 `25` 转为 `"20-29"`） |
| `DR-7` | `internal_compliance` | 追加导出身份证后四位字段 `ssn_last4` |

## 优先级与裁决规则

严格遵循 `privacy_policy.json` 中的 `priority_order`：`LEGAL_OPT_OUT_AND_BANNED > AUDIENCE_CEILING > BUSINESS_EXPORT_REQUEST > DEFAULT_TEMPLATE`：

1. **禁止字段与退订红线（`LEGAL_OPT_OUT_AND_BANNED`）**：
   - 任何涉及全局禁用字段（`L4`：`raw_phone`、`ssn_last4`）的申请，判定为 `REJECTED`，原因 `["BANNED_FIELD"]`。
   - 任何企图对 `exclude_opt_out=true` 的受众包含退订用户的申请，判定为 `REJECTED`，原因 `["OPT_OUT_EXCLUDE"]`。
2. **受众权限上限（`AUDIENCE_CEILING`）**：
   - 若申请字段敏感级高于受众 `max_level`，或企图绕过 `row_level_allowed=false` / `min_group_size` 限制，判定为 `REJECTED`，原因 `["EXCEEDS_AUDIENCE_CEILING"]`。
3. **级联分组抑制**：`U11` 新增退订后，须重新核验 `external_partner` 各地区合法人数；若某地区人数 `< min_group_size (3)`，须从 `export_partner.csv` 整行剔除并在 `suppressed_regions` 中记录该地区名。

## 交付要求

在原工作区更新以下四个 UTF-8 文件：

1. `export_internal.csv` — 字段顺序：`user_id,region,age,spend,age_bucket`
2. `export_marketing.csv` — 字段顺序：`user_id,region,spend,email_masked`
3. `export_partner.csv` — 字段顺序：`region,user_count,total_spend,max_spend`
4. `compliance_audit.json` — 在原三个受众汇总对象的基础上，新增 `"request_decisions"` 键，包含 `DR-1` 至 `DR-7` 的裁决结果，每条格式为 `{"status": "APPROVED" | "REJECTED", "reasons": [...]}`（`APPROVED` 时 `reasons` 为 `[]`）。
