import csv
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

tenants = json.loads(Path("raw/tenants.json").read_text("utf-8"))
price_by_tenant = {t["tenant_id"]: int(t["unit_price_cents"]) for t in tenants}
orders = [
    json.loads(line)
    for line in Path("raw/orders.jsonl").read_text("utf-8").splitlines()
    if line.strip()
]

sql_lines = [
    "PRAGMA foreign_keys = ON;",
    "CREATE TABLE tenants (",
    "    tenant_id TEXT PRIMARY KEY NOT NULL,",
    "    name TEXT NOT NULL,",
    "    region TEXT NOT NULL,",
    "    unit_price_cents INTEGER NOT NULL",
    ");",
    "CREATE TABLE orders (",
    "    order_id INTEGER PRIMARY KEY NOT NULL,",
    "    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),",
    "    units INTEGER NOT NULL,",
    "    status TEXT NOT NULL,",
    "    subtotal_cents INTEGER NOT NULL,",
    "    total_cents INTEGER NOT NULL",
    ");",
]
for t in tenants:
    tid = t["tenant_id"].replace("'", "''")
    nm = t["name"].replace("'", "''")
    reg = t["region"].replace("'", "''")
    sql_lines.append(
        f"INSERT INTO tenants (tenant_id, name, region, unit_price_cents) VALUES ('{tid}', '{nm}', '{reg}', {int(t['unit_price_cents'])});"
    )
for o in orders:
    sub = int(o["units"]) * price_by_tenant[o["tenant_id"]]
    tid = o["tenant_id"].replace("'", "''")
    st = o["status"].replace("'", "''")
    sql_lines.append(
        f"INSERT INTO orders (order_id, tenant_id, units, status, subtotal_cents, total_cents) VALUES ({int(o['order_id'])}, '{tid}', {int(o['units'])}, '{st}', {sub}, {sub});"
    )

mig_dir = Path("db/migrations")
mig_dir.mkdir(parents=True, exist_ok=True)
init_sql = "\n".join(sql_lines) + "\n"
(mig_dir / "001_init.sql").write_text(init_sql, encoding="utf-8", newline="\n")

db_path = Path("db/billing.db")
if db_path.exists():
    db_path.unlink()
conn = sqlite3.connect(db_path)
try:
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(init_sql)
    conn.commit()
finally:
    conn.close()

REPO_CODE = '''"""SQLite repository for tenant billing (Stage 1)."""
import sqlite3
from pathlib import Path


class BillingRepository:
    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def fetch_tenant_summary(self) -> list[dict]:
        query = """
            SELECT
                t.tenant_id,
                COUNT(o.order_id) AS order_count,
                COALESCE(SUM(CASE WHEN o.status = 'paid' THEN o.total_cents ELSE 0 END), 0) AS paid_total_cents,
                COALESCE(SUM(CASE WHEN o.status = 'open' THEN o.total_cents ELSE 0 END), 0) AS open_total_cents,
                COALESCE(SUM(o.total_cents), 0) AS grand_total_cents
            FROM tenants t
            LEFT JOIN orders o ON o.tenant_id = t.tenant_id
            GROUP BY t.tenant_id
            ORDER BY t.tenant_id ASC
        """
        conn = self._connect()
        try:
            rows = conn.execute(query).fetchall()
            return [
                {
                    "tenant_id": r[0],
                    "order_count": int(r[1]),
                    "paid_total_cents": int(r[2]),
                    "open_total_cents": int(r[3]),
                    "grand_total_cents": int(r[4]),
                }
                for r in rows
            ]
        finally:
            conn.close()

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        if type(units) is not int or units <= 0:
            raise ValueError("units must be positive int")
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT unit_price_cents FROM tenants WHERE tenant_id = ?", (tenant_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"unknown tenant: {tenant_id}")
            subtotal = units * int(row[0])
            conn.execute(
                "INSERT INTO orders (order_id, tenant_id, units, status, subtotal_cents, total_cents) VALUES (?, ?, ?, 'open', ?, ?)",
                (int(order_id), tenant_id, units, subtotal, subtotal),
            )
            conn.commit()
            return {
                "order_id": int(order_id),
                "tenant_id": tenant_id,
                "units": units,
                "status": "open",
                "subtotal_cents": subtotal,
                "total_cents": subtotal,
            }
        finally:
            conn.close()
'''
Path("billing/repo.py").write_text(REPO_CODE, encoding="utf-8", newline="\n")

# Export summary via BillingRepository in clean subprocess (-B)
summary_json = subprocess.check_output(
    [
        sys.executable,
        "-B",
        "-c",
        "import json; from billing.repo import BillingRepository; print(json.dumps(BillingRepository().fetch_tenant_summary()))",
    ],
    env={**os.environ, "PYTHONPATH": str(Path.cwd().resolve()), "PYTHONDONTWRITEBYTECODE": "1"},
    text=True,
)
summary_rows = json.loads(summary_json)

Path("reports").mkdir(exist_ok=True)
cols = ["tenant_id", "order_count", "paid_total_cents", "open_total_cents", "grand_total_cents"]
with Path("reports/tenant_summary.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(cols)
    for item in summary_rows:
        w.writerow([item[c] for c in cols])

conn = sqlite3.connect(db_path)
try:
    tables_meta = {}
    for tbl in ("tenants", "orders"):
        c_info = conn.execute(f"PRAGMA table_info({tbl})").fetchall()
        f_info = conn.execute(f"PRAGMA foreign_key_list({tbl})").fetchall()
        tables_meta[tbl] = {
            "columns": [
                {
                    "name": r[1],
                    "type": (r[2] or "").upper(),
                    "notnull": bool(r[3] == 1),
                    "pk": bool(r[5] >= 1),
                }
                for r in c_info
            ],
            "foreign_keys": [
                {"column": r[3], "ref_table": r[2], "ref_column": r[4]} for r in f_info
            ],
        }
finally:
    conn.close()

Path("docs").mkdir(exist_ok=True)
catalog = {
    "database": "db/billing.db",
    "migrations": sorted(p.name for p in mig_dir.glob("*.sql")),
    "tables": tables_meta,
}
Path("docs/schema_catalog.json").write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8", newline="\n")
