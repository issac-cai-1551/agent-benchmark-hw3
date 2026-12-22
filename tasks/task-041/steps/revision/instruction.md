# 网关紧急规则与限流策略变更通知

现需在既有路由与策略基础上实施如下紧急调整（**请勿修改最初的三个源文件 `gateway_policy.json`、`routes.json` 和 `sample_requests.json`**，将最新生效版本分别保存为 `effective_policy.json` 与 `effective_routes.json`）：

## 策略调整（写入 `effective_policy.json`）

在保留 `gateway_policy.json` 中 `precedence_order` 和 `default_fallback` 不变的前提下，更新以下参数：
- `global_max_rpm` 下调为 `200`
- `exempt_tenants` 设为 `["acme"]`
- `vip_max_rpm` 设为 `400`
- `region_caps` 更新为 `{"ap": 150, "eu": 500}`

注意：VIP 租户仅豁免 `global_max_rpm`（改用 `vip_max_rpm=400`），**仍必须严格受限于所属区域的 `region_caps`**（如 `ap` 区域仍封顶 `150`），且**永不可绕过 `EXPLICIT_DENY`**。

## 新增规则（追加至原 `routes.json` 并写入 `effective_routes.json`）

| `rule_id` | `tenant` | `region` | `method` | `path` | `match_type` | `priority` | `action` | `backend` | `rate_limit` |
|---|---|---|---|---|---|---|---|---|---|
| `R11` | `*` | `eu` | `*` | `/v1/export` | `prefix` | `90` | `DENY` | `none` | `0` |
| `R12` | `acme` | `ap` | `*` | `/v1/export` | `prefix` | `20` | `ALLOW` | `export-vip` | `500` |
| `R13` | `acme` | `us` | `GET` | `/v1/catalog/items` | `prefix` | `15` | `ALLOW` | `catalog-vip` | `500` |
| `R14` | `*` | `*` | `POST` | `/v1/orders/create` | `exact` | `95` | `ALLOW` | `orders-create-v2` | `300` |

## 交付要求

1. 确保 `gateway_engine.py` 正确支持 VIP 限流豁免与区域封顶同时存在的裁决逻辑（评测器将运行隐藏单元测试，涵盖 `BOTH_CAP` 与 `RULE_ID_TIEBREAK` 等边界情况）。
2. `effective_policy.json` 与 `effective_routes.json`（保留原 `gateway_policy.json`、`routes.json`、`sample_requests.json` 不变）。
3. `routing_decisions.csv`（基于 `effective_routes.json` 与 `effective_policy.json` 重新计算全部 15 条请求）。
4. `conflict_report.json`（更新为全部 `len(matching_rules) >= 2` 的请求冲突记录）。
