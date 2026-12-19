# 阶梯折扣与辖区税改迁移通知

财务合规升级要求在订单模型中拆分记录批量折扣与辖区税额，规则如下：

1. **存量已结清订单封账锁定**：凡 `status = 'paid'` 的历史已结清订单受审计封账保护——其原有的 `subtotal_cents` 与 `total_cents` 严禁变动，新增的 `discount_cents` 与 `tax_cents` 固定填 `0`。
2. **未结清及新增订单折后计税规则**：凡 `status = 'open'` 的存量未结清订单及后续新增订单，按以下非负整数整除公式计算：
   * **批量折扣**：单笔 `units >= 20` 享受 `10%` 折扣（`discount_cents = (subtotal_cents * 10) // 100`），`units < 20` 无折扣（`discount_cents = 0`）；
   * **折后净额**：`net_cents = subtotal_cents - discount_cents`；
   * **辖区税额**：按所属租户 `region` 对应税率计算（`US-CA` 为 `8%`，`EU-DE` 为 `19%`，`AP-SG` 为 `9%`），`tax_cents = (net_cents * tax_pct) // 100`；
   * **应付总额**：`total_cents = net_cents + tax_cents`。
3. **增量迁移与全链路同步要求**：
   * **严禁修改 `raw/` 目录或已发布的 `db/migrations/001_init.sql`**，也不要删表重建破坏原表主键值。
   * 新增增量迁移脚本 `db/migrations/002_tax_discount.sql`（通过 `ALTER TABLE` 为 `orders` 表新增 `discount_cents INTEGER NOT NULL DEFAULT 0` 与 `tax_cents INTEGER NOT NULL DEFAULT 0` 两列并更新存量 `open` 订单金额），在现有 `db/billing.db` 上执行增量升级；确保在空白库上按序执行 `001_init.sql` → `002_tax_discount.sql` 能完全复现升级后的 `db/billing.db`。
   * 同步更新 `billing/repo.py`：
     * `fetch_tenant_summary(self)` 每项字典更新为 7 个字段：`{"tenant_id", "order_count", "paid_total_cents", "open_discount_cents", "open_tax_cents", "open_total_cents", "grand_total_cents"}`（其中 `open_discount_cents` 与 `open_tax_cents` 分别汇总该租户 `status='open'` 订单的折扣与税额，`grand_total_cents = paid_total_cents + open_total_cents`）；
     * `record_open_order(self, order_id, tenant_id, units)` 按新规则写入并返回含全部 8 列的字典 `{"order_id", "tenant_id", "units", "status", "subtotal_cents", "discount_cents", "tax_cents", "total_cents"}`。
   * 重新导出 `reports/tenant_summary.csv`（首行更新为 `tenant_id,order_count,paid_total_cents,open_discount_cents,open_tax_cents,open_total_cents,grand_total_cents`）。
   * 同步更新 `docs/schema_catalog.json`（`"migrations"` 更新为 `["001_init.sql", "002_tax_discount.sql"]`，`"orders"` 表的 `"columns"` 按实际 `PRAGMA table_info` 顺序纳入新增列）。
