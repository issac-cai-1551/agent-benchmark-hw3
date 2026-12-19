"""SQLite repository for tenant billing."""
from pathlib import Path
import sqlite3


TAX_PCT_BY_REGION = {
    "US-CA": 8,
    "EU-DE": 19,
    "AP-SG": 9,
}


class BillingRepository:
    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute(
                """
                SELECT
                    t.tenant_id AS tenant_id,
                    COUNT(o.order_id) AS order_count,
                    COALESCE(SUM(CASE WHEN o.status = 'paid' THEN o.total_cents ELSE 0 END), 0) AS paid_total_cents,
                    COALESCE(SUM(CASE WHEN o.status = 'open' THEN o.discount_cents ELSE 0 END), 0) AS open_discount_cents,
                    COALESCE(SUM(CASE WHEN o.status = 'open' THEN o.tax_cents ELSE 0 END), 0) AS open_tax_cents,
                    COALESCE(SUM(CASE WHEN o.status = 'open' THEN o.total_cents ELSE 0 END), 0) AS open_total_cents
                FROM tenants AS t
                LEFT JOIN orders AS o ON o.tenant_id = t.tenant_id
                GROUP BY t.tenant_id
                ORDER BY t.tenant_id ASC
                """
            ).fetchall()
        finally:
            conn.close()

        summary = []
        for row in rows:
            paid_total_cents = int(row[2])
            open_total_cents = int(row[5])
            summary.append(
                {
                    "tenant_id": row[0],
                    "order_count": int(row[1]),
                    "paid_total_cents": paid_total_cents,
                    "open_discount_cents": int(row[3]),
                    "open_tax_cents": int(row[4]),
                    "open_total_cents": open_total_cents,
                    "grand_total_cents": paid_total_cents + open_total_cents,
                }
            )
        return summary

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        if not isinstance(units, int) or isinstance(units, bool) or units <= 0:
            raise ValueError("units must be a positive integer")

        conn = sqlite3.connect(self.db_path)
        try:
            tenant_row = conn.execute(
                "SELECT unit_price_cents, region FROM tenants WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()
            if tenant_row is None:
                raise ValueError(f"unknown tenant_id: {tenant_id!r}")

            unit_price_cents = int(tenant_row[0])
            region = tenant_row[1]

            subtotal_cents = units * unit_price_cents
            discount_cents = (subtotal_cents * 10) // 100 if units >= 20 else 0
            net_cents = subtotal_cents - discount_cents
            tax_pct = TAX_PCT_BY_REGION.get(region, 0)
            tax_cents = (net_cents * tax_pct) // 100
            total_cents = net_cents + tax_cents

            with conn:
                conn.execute(
                    """
                    INSERT INTO orders (
                        order_id, tenant_id, units, status, subtotal_cents,
                        discount_cents, tax_cents, total_cents
                    ) VALUES (?, ?, ?, 'open', ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        tenant_id,
                        units,
                        subtotal_cents,
                        discount_cents,
                        tax_cents,
                        total_cents,
                    ),
                )
        finally:
            conn.close()

        return {
            "order_id": order_id,
            "tenant_id": tenant_id,
            "units": units,
            "status": "open",
            "subtotal_cents": subtotal_cents,
            "discount_cents": discount_cents,
            "tax_cents": tax_cents,
            "total_cents": total_cents,
        }
