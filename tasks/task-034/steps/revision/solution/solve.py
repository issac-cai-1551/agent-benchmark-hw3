import csv
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

MIG_002 = """PRAGMA foreign_keys = ON;
ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;

UPDATE orders
SET discount_cents = CASE
    WHEN units >= 20 THEN (subtotal_cents * 10) / 100
    ELSE 0
END
WHERE status = 'open';

UPDATE orders
SET tax_cents = (
    (subtotal_cents - discount_cents) * (
        SELECT CASE t.region
            WHEN 'US-CA' THEN 8
            WHEN 'EU-DE' THEN 19
            WHEN 'AP-SG' THEN 9
            ELSE 0
        END
        FROM tenants t
        WHERE t.tenant_id = orders.tenant_id
    )
) / 100
WHERE status = 'open';

UPDATE orders
SET total_cents = subtotal_cents - discount_cents + tax_cents
WHERE status = 'open';
"""

mig_dir = Path("db/migrations")
(mig_dir / "002_tax_discount.sql").write_text(MIG_002, encoding="utf-8", newline="\n")

db_path = Path("db/billing.db")
conn = sqlite3.connect(db_path)
try:
    conn.execute("PRAGMA foreign_keys = ON")
    existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
    if "discount_cents" not in existing_cols:
        conn.executescript(MIG_002)
        conn.commit()
finally:
    conn.close()

REPO_CODE = '''"""SQLite repository for tenant billing (Stage 2: volume discount + regional tax)."""
import sqlite3
from pathlib import Path

REGION_TAX_PCT = {
    "US-CA": 8,
    "EU-DE": 19,
    "AP-SG": 9,
}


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
                COALESCE(SUM(CASE WHEN o.status = 'open' THEN o.discount_cents ELSE 0 END), 0) AS open_discount_cents,
                COALESCE(SUM(CASE WHEN o.status = 'open' THEN o.tax_cents ELSE 0 END), 0) AS open_tax_cents,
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
                    "open_discount_cents": int(r[3]),
                    "open_tax_cents": int(r[4]),
                    "open_total_cents": int(r[5]),
                    "grand_total_cents": int(r[6]),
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
                "SELECT unit_price_cents, region FROM tenants WHERE tenant_id = ?", (tenant_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"unknown tenant: {tenant_id}")
            unit_price, region = int(row[0]), row[1]
            subtotal = units * unit_price
            discount = (subtotal * 10) // 100 if units >= 20 else 0
            net = subtotal - discount
            tax = (net * REGION_TAX_PCT[region]) // 100
            total = net + tax
            conn.execute(
                """
                INSERT INTO orders (
                    order_id, tenant_id, units, status,
                    subtotal_cents, discount_cents, tax_cents, total_cents
                ) VALUES (?, ?, ?, 'open', ?, ?, ?, ?)
                """,
                (int(order_id), tenant_id, units, subtotal, discount, tax, total),
            )
            conn.commit()
            return {
                "order_id": int(order_id),
                "tenant_id": tenant_id,
                "units": units,
                "status": "open",
                "subtotal_cents": subtotal,
                "discount_cents": discount,
                "tax_cents": tax,
                "total_cents": total,
            }
        finally:
            conn.close()
'''
Path("billing/repo.py").write_text(REPO_CODE, encoding="utf-8", newline="\n")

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
cols = [
    "tenant_id",
    "order_count",
    "paid_total_cents",
    "open_discount_cents",
    "open_tax_cents",
    "open_total_cents",
    "grand_total_cents",
]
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
