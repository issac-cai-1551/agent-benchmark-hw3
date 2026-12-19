# D5 · 多租户账单 SQLite 增量迁移与数据链路穿透

出题人 lcdmiku。已完成基线测试，待组员交叉复核。本页及 validation/ 仅供出题与审核使用。

[第一阶段](steps/initial/instruction.md) → [阶梯折扣与辖区税改通知](steps/revision/instruction.md)

初始阶段根据只读源数据 `raw/tenants.json` 与 `raw/orders.jsonl` 编写自包含建表与导入脚本 `db/migrations/001_init.sql`，生成 `db/billing.db`，实现 `billing/repo.py` 中的 `BillingRepository`，导出月度汇总报表 `reports/tenant_summary.csv` 并生成反映真实 `PRAGMA` 表结构的 `docs/schema_catalog.json`。修订阶段引入满 20 件 10% 批量折扣与按地区税率（`US-CA: 8%`、`EU-DE: 19%`、`AP-SG: 9%`），要求锁定 `status='paid'` 历史已结清订单金额不变，仅重算 `status='open'` 及后续新订单；严禁修改 `001_init.sql`，须通过增量迁移 `db/migrations/002_tax_discount.sql` 升级原库并同步更新代码、报表与数据字典。

验收器同时执行内存库分步迁移重放对比、临时库动态新单注入查询、`PRAGMA` 元数据反射核对与报表对账，全部一致得 1 分。
