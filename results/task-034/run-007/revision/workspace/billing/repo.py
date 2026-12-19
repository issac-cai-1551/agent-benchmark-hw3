"""SQLite repository for tenant billing."""

import sqlite3
from pathlib import Path

TAX_RATES = {
    "US-CA": 8,
    "EU-DE": 19,
    "AP-SG": 9,
}


class BillingRepository:
    """Data access layer for the billing SQLite database."""

    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        """Return per-tenant order counts and totals, ordered by tenant_id."""
        query = """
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
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query).fetchall()
        finally:
            conn.close()

        summary = []
        for row in rows:
            paid_total_cents = int(row["paid_total_cents"])
            open_total_cents = int(row["open_total_cents"])
            summary.append(
                {
                    "tenant_id": str(row["tenant_id"]),
                    "order_count": int(row["order_count"]),
                    "paid_total_cents": paid_total_cents,
                    "open_discount_cents": int(row["open_discount_cents"]),
                    "open_tax_cents": int(row["open_tax_cents"]),
                    "open_total_cents": open_total_cents,
                    "grand_total_cents": paid_total_cents + open_total_cents,
                }
            )
        return summary

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        """Insert a new open order using the tenant's price, discount and region tax rules."""
        if isinstance(units, bool) or not isinstance(units, int) or units <= 0:
            raise ValueError("units must be a positive integer")

        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            tenant_row = conn.execute(
                "SELECT unit_price_cents, region FROM tenants WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()
            if tenant_row is None:
                raise ValueError(f"tenant_id does not exist: {tenant_id!r}")

            unit_price_cents = int(tenant_row[0])
            region = str(tenant_row[1])

            subtotal_cents = units * unit_price_cents
            discount_cents = (subtotal_cents * 10) // 100 if units >= 20 else 0
            net_cents = subtotal_cents - discount_cents
            tax_pct = TAX_RATES.get(region, 0)
            tax_cents = (net_cents * tax_pct) // 100
            total_cents = net_cents + tax_cents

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
            conn.commit()
        except Exception:
            conn.rollback()
            raise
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
