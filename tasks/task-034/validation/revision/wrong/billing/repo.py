import sqlite3
from pathlib import Path

RATES = {"US-CA": 8, "EU-DE": 19, "AP-SG": 9}


class BillingRepository:
    def __init__(self, db_path="db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            tenants = conn.execute("SELECT tenant_id FROM tenants ORDER BY tenant_id").fetchall()
            orders = conn.execute(
                "SELECT tenant_id, status, discount_cents, tax_cents, total_cents FROM orders"
            ).fetchall()
        out = []
        for t in tenants:
            tid = t["tenant_id"]
            mine = [o for o in orders if o["tenant_id"] == tid]
            paid = sum(int(o["total_cents"]) for o in mine if o["status"] == "paid")
            open_rows = [o for o in mine if o["status"] == "open"]
            disc = sum(int(o["discount_cents"]) for o in open_rows)
            tax = sum(int(o["tax_cents"]) for o in open_rows)
            open_tot = sum(int(o["total_cents"]) for o in open_rows)
            out.append(
                {
                    "tenant_id": tid,
                    "order_count": len(mine),
                    "paid_total_cents": paid,
                    "open_discount_cents": disc,
                    "open_tax_cents": tax,
                    "open_total_cents": open_tot,
                    "grand_total_cents": paid + open_tot,
                }
            )
        return out

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        if type(units) is not int or units <= 0:
            raise ValueError("invalid units")
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            cur = conn.execute(
                "SELECT unit_price_cents, region FROM tenants WHERE tenant_id = ?", (tenant_id,)
            ).fetchone()
            if cur is None:
                raise ValueError("missing tenant")
            sub = units * int(cur[0])
            disc = (sub * 10) // 100 if units >= 20 else 0
            net = sub - disc
            tax = (net * RATES[cur[1]]) // 100
            tot = net + tax
            conn.execute(
                "INSERT INTO orders (order_id, tenant_id, units, status, subtotal_cents, discount_cents, tax_cents, total_cents) VALUES (?, ?, ?, 'open', ?, ?, ?, ?)",
                (int(order_id), tenant_id, units, sub, disc, tax, tot),
            )
            conn.commit()
            return {
                "order_id": int(order_id),
                "tenant_id": tenant_id,
                "units": units,
                "status": "open",
                "subtotal_cents": sub,
                "discount_cents": disc,
                "tax_cents": tax,
                "total_cents": tot,
            }
        finally:
            conn.close()
