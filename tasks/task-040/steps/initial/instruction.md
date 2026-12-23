# 跨部门合规数据导出包生成

根据当前目录的 `privacy_policy.json`、`users.csv`、`opt_outs.csv` 和 `export_templates.json`，为内部合规（`internal_compliance`）、营销团队（`marketing`）及外部合作方（`external_partner`）生成三份导出文件与一份合规审计报告。请勿修改这四个源文件。

## 导出与合规规则

1. **受众与退订过滤**：
   - `internal_compliance`：`exclude_opt_out=false`，保留全部 12 名用户。
   - `marketing` 与 `external_partner`：`exclude_opt_out=true`，必须剔除 `opt_outs.csv` 中的用户。
2. **外部聚合与最小分组阈值**：
   - `external_partner` 仅允许按 `region` 聚合输出（`region,user_count,total_spend`），且仅输出符合条件人数 `user_count >= min_group_size`（当前为 `3`）的地区；若某地区不足 3 人，须抑制输出并记入 `suppressed_regions`。
3. **字段按 `export_templates.json` 输出**。

## 交付要求

在当前目录写出以下四个 UTF-8 文件（无需提交生成脚本）：

1. `export_internal.csv` — 首行字段固定为：`user_id,region,age,spend`，数据行顺序不限。
2. `export_marketing.csv` — 首行字段固定为：`user_id,region,spend`，数据行顺序不限。
3. `export_partner.csv` — 首行字段固定为：`region,user_count,total_spend`，数据行顺序不限。
4. `compliance_audit.json` — UTF-8 JSON 对象（不得含重复键），包含三个受众键：
   - `"internal_compliance"`: `{"row_count": <int>, "included_fields": [...], "excluded_opt_out_count": <int>}`
   - `"marketing"`: `{"row_count": <int>, "included_fields": [...], "excluded_opt_out_count": <int>}`
   - `"external_partner"`: `{"row_count": <int>, "included_fields": [...], "excluded_opt_out_count": <int>, "suppressed_regions": [...]}`
   （`included_fields` 保持列顺序；`suppressed_regions` 按字典序升序。）
