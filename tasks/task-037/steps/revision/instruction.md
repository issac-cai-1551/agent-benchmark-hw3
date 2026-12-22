# 双旦大促紧急活动叠加通知

运营团队为冲刺大促业绩，紧急要求在现有 `promos.csv` 的基础上追加以下 3 条新促销活动（**注意：不得修改原 `products.csv`、`promos.csv` 和 `pricing_policy.json`**）：

| 促销 ID (`promo_id`) | 适用范围 (`scope_type`) | 匹配值 (`scope_value`) | 折扣百分比 (`discount_pct`) | 是否可叠加 (`stackable`) |
|---|---|---|---|---|
| `P05` | `all` | `*` | `30` | `false` |
| `P06` | `category` | `audio` | `15` | `true` |
| `P07` | `sku` | `SKU-005` | `25` | `false` |

## 裁决要求

1. 运营方要求优先保障大促降价力度，但你必须严格遵循 `pricing_policy.json` 的优先级顺序：`MAP_FLOOR > NON_STACKABLE > BEST_PRICE > BASE_PRICE`。
2. 原有 `P01`–`P04` 与新增 `P05`–`P07` 共同参与候选。对于任意促销组合，只要组合折后价 `< map_price` 或违背 `stackable=false` 互斥限制，该组合即不可用；对于单独使用即 `< map_price` 的适用促销，须记入对应商品的 `blocked_promos`。
3. 严禁修改 `pricing_policy.json`、`products.csv` 和 `promos.csv`。

## 交付要求

在原工作区重新生成完整交付文件，沿用原格式规范：

1. `final_prices.csv`（`sku,final_price,applied_promos`）
2. `promo_audit.json`（包含全部 7 个 SKU 的最新 `final_price`、`applied_promos`、`blocked_promos`）
