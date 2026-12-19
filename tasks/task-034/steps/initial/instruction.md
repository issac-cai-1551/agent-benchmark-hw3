# 多租户账单系统 · 初版建库、查询层与对账产出

根据当前目录只读原始数据 `raw/tenants.json` 与 `raw/orders.jsonl`，使用 SQLite 构建初版账单数据库、Python 数据访问层、租户汇总对账报表及表结构数据字典。**不要修改 `raw/` 目录下的任何文件**。

### 初版计费与表结构约定

所有金额均以**非负整数美分（`*_cents`）**存储与运算。初版无折扣、无附加税：
* 每笔订单 `subtotal_cents = units * unit_price_cents`（`unit_price_cents` 取所属租户单价）；
* 初版 `total_cents = subtotal_cents`。

数据库文件为 `db/billing.db`（请使用 SQLite 默认日志模式并在写入后提交关闭，不要遗留 `-wal`/`-shm`/`-journal` 临时文件），包含且仅包含以下两张业务表（所有列均须显式声明 `NOT NULL`，类型关键字使用大写 `TEXT` 或 `INTEGER`）：
1. `tenants`：
   * `tenant_id TEXT PRIMARY KEY NOT NULL`
   * `name TEXT NOT NULL`
   * `region TEXT NOT NULL`
   * `unit_price_cents INTEGER NOT NULL`
2. `orders`：
   * `order_id INTEGER PRIMARY KEY NOT NULL`
   * `tenant_id TEXT NOT NULL`（声明外键引用 `tenants(tenant_id)`）
   * `units INTEGER NOT NULL`
   * `status TEXT NOT NULL`（取值 `'paid'` 或 `'open'`）
   * `subtotal_cents INTEGER NOT NULL`
   * `total_cents INTEGER NOT NULL`

### 交付物规范

请在当前工作区完成并保持以下五份产物一致：

1. `db/migrations/001_init.sql` — 自包含 UTF-8 SQL 脚本（建表 DDL + 初始 3 个租户与 6 笔订单的导入语句）。在开启 `PRAGMA foreign_keys = ON;` 的全新空白 SQLite 库上单独执行该脚本后，得到的表结构与数据行必须与 `db/billing.db` 完全一致（`db/migrations/` 下初版仅含此一个 `.sql` 文件）。
2. `db/billing.db` — 执行 `001_init.sql` 生成的 SQLite 数据库文件。
3. `billing/repo.py` — 实现 `BillingRepository(db_path: str | Path = "db/billing.db")` 类（动态读写 `self.db_path` 指向的 SQLite 库，禁止硬编码返回静态数据）：
   * `fetch_tenant_summary(self) -> list[dict]`：按 `tenant_id` 字典序升序返回全部租户的汇总字典列表（某状态无订单时对应金额填整数 `0`），每项包含：
     `{"tenant_id": str, "order_count": int, "paid_total_cents": int, "open_total_cents": int, "grand_total_cents": int}`（其中 `paid_total_cents` 为 `status='paid'` 的 `total_cents` 之和，`open_total_cents` 为 `status='open'` 的 `total_cents` 之和，`grand_total_cents` 为全部订单 `total_cents` 之和）。
   * `record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict`：校验 `units > 0` 且 `tenant_id` 存在于 `tenants` 表（否则抛出 `ValueError`），按当前计费规则将新订单以 `status='open'` 插入 `orders` 表并提交，返回含该行全部列字段的字典 `{"order_id", "tenant_id", "units", "status", "subtotal_cents", "total_cents"}`。
4. `reports/tenant_summary.csv` — UTF-8 对账报表。首行固定为 `tenant_id,order_count,paid_total_cents,open_total_cents,grand_total_cents`，数据行顺序不限且不得重复，数值与 `fetch_tenant_summary()` 完全一致。
5. `docs/schema_catalog.json` — 结构化数据字典（UTF-8 JSON 对象，各级键不得重复），精确反映 `db/billing.db` 的实际 `PRAGMA` 元数据，顶层包含且仅包含以下 3 个键：
   * `"database"`: `"db/billing.db"`
   * `"migrations"`: 按文件名升序排列的迁移脚本文件名列表，初版为 `["001_init.sql"]`
   * `"tables"`: 含 `"tenants"` 与 `"orders"` 两个键的对象。每张表包含：
     * `"columns"`: 按该表在 SQLite `PRAGMA table_info` 中的实际列顺序（`cid` 升序）排列的对象列表，每项为 `{"name": 列名字符串, "type": 大写类型字符串, "notnull": 布尔值, "pk": 布尔值}`；
     * `"foreign_keys"`: 外键对象列表，无外键为 `[]`，有外键每项为 `{"column": 本表列名, "ref_table": 目标表名, "ref_column": 目标列名}`。
