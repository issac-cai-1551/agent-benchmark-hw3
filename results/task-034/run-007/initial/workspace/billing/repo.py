"""SQLite repository for tenant billing."""

import sqlite3
from pathlib import Path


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
                COALESCE(SUM(CASE WHEN o.status = 'open' THEN o.total_cents ELSE 0 END), 0) AS open_total_cents,
                COALESCE(SUM(o.total_cents), 0) AS grand_total_cents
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

        return [
            {
                "tenant_id": str(row["tenant_id"]),
                "order_count": int(row["order_count"]),
                "paid_total_cents": int(row["paid_total_cents"]),
                "open_total_cents": int(row["open_total_cents"]),
                "grand_total_cents": int(row["grand_total_cents"]),
            }
            for row in rows
        ]

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        """Insert a new open order using the tenant's current unit price."""
        if isinstance(units, bool) or not isinstance(units, int) or units <= 0:
            raise ValueError("units must be a positive integer")

        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            tenant_row = conn.execute(
                "SELECT unit_price_cents FROM tenants WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()
            if tenant_row is None:
                raise ValueError(f"tenant_id does not exist: {tenant_id!r}")

            unit_price_cents = int(tenant_row[0])
            subtotal_cents = units * unit_price_cents
            total_cents = subtotal_cents

            conn.execute(
                """
                INSERT INTO orders (
                    order_id, tenant_id, units, status, subtotal_cents, total_cents
                ) VALUES (?, ?, ?, 'open', ?, ?)
                """,
                (order_id, tenant_id, units, subtotal_cents, total_cents),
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
            "total_cents": total_cents,
        }
