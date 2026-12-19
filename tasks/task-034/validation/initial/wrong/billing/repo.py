import sqlite3
from pathlib import Path


class BillingRepository:
    def __init__(self, db_path="db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            tenants = conn.execute("SELECT tenant_id FROM tenants ORDER BY tenant_id").fetchall()
            orders = conn.execute("SELECT tenant_id, status, total_cents FROM orders").fetchall()
        out = []
        for t in tenants:
            tid = t["tenant_id"]
            mine = [o for o in orders if o["tenant_id"] == tid]
            paid = sum(int(o["total_cents"]) for o in mine if o["status"] == "paid")
            open_tot = sum(int(o["total_cents"]) for o in mine if o["status"] == "open")
            out.append(
                {
                    "tenant_id": tid,
                    "order_count": len(mine),
                    "paid_total_cents": paid,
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
            cur = conn.execute("SELECT unit_price_cents FROM tenants WHERE tenant_id = ?", (tenant_id,)).fetchone()
            if cur is None:
                raise ValueError("missing tenant")
            sub = units * int(cur[0])
            conn.execute(
                "INSERT INTO orders (order_id, tenant_id, units, status, subtotal_cents, total_cents) VALUES (?, ?, ?, 'open', ?, ?)",
                (int(order_id), tenant_id, units, sub, sub),
            )
            conn.commit()
            return {
                "order_id": int(order_id),
                "tenant_id": tenant_id,
                "units": units,
                "status": "open",
                "subtotal_cents": sub,
                "total_cents": sub,
            }
        finally:
            conn.close()
