# 电商目录合规促销定价

根据当前目录的 `pricing_policy.json`、`products.csv` 和 `promos.csv`，为全部商品计算当前合规最优售价与促销审计记录。请勿修改这三个源文件。

## 定价与优先级规则

严格按照 `pricing_policy.json` 中的 `priority_order` 执行：`MAP_FLOOR > NON_STACKABLE > BEST_PRICE > BASE_PRICE`：

1. **适用范围匹配**：`scope_type` 可为 `all`（匹配全部商品，`scope_value=*`）、`category`、`brand` 或 `sku`。
2. **互斥规则（`NON_STACKABLE`）**：`stackable=false` 的促销只能单独构成 1 个元素的方案；只有当方案内所有促销均满足 `stackable=true` 时才允许多个促销叠加。
3. **折扣计算与限价（`MAP_FLOOR`）**：方案的折后价 `final_price = list_price * (100 - sum_of_discount_pct) // 100`。任何折后价 `< map_price` 的方案均属违规无效，**不得**通过截断至 `map_price` 来强行生效。
4. **最优方案选择（`BEST_PRICE` / `BASE_PRICE`）**：在所有满足上述约束的非空方案中，取 `final_price` 最低者；若出现并列最低价，取升序排序后的 `promo_id` 列表字典序最小者。若无有效方案，则 `applied_promos` 为空，价格维持 `list_price`。
5. **拦截记录（`blocked_promos`）**：对每个商品，统计所有适用该商品、但其**单独使用**时折后价就会 `< map_price` 的促销 ID，按升序排列。

## 交付要求

在当前目录写出以下两个 UTF-8 文件（无需提交生成脚本）：

1. `final_prices.csv`
   - 首行字段固定为：`sku,final_price,applied_promos`
   - 每个 SKU 占一行，数据行顺序不限。
   - `final_price` 为整数；`applied_promos` 为按升序排列并用 `+` 连接的促销 ID（若无应用促销则填 `NONE`）。

2. `promo_audit.json`
   - UTF-8 JSON 对象，不得包含重复键，以 `sku` 为键，值为：
     `{"final_price": <int>, "applied_promos": [...], "blocked_promos": [...]}`
     两个列表均须按字典序升序排列。
