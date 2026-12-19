"""SQLite repository for tenant billing."""
import sqlite3
from contextlib import closing
from pathlib import Path


class BillingRepository:
    """Data access layer for the billing database."""

    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        """Return per-tenant billing totals ordered by tenant_id ascending."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT
                    t.tenant_id AS tenant_id,
                    COUNT(o.order_id) AS order_count,
                    COALESCE(SUM(
                        CASE WHEN o.status = 'paid' THEN o.total_cents ELSE 0 END
                    ), 0) AS paid_total_cents,
                    COALESCE(SUM(
                        CASE WHEN o.status = 'open' THEN o.total_cents ELSE 0 END
                    ), 0) AS open_total_cents,
                    COALESCE(SUM(o.total_cents), 0) AS grand_total_cents
                FROM tenants AS t
                LEFT JOIN orders AS o ON o.tenant_id = t.tenant_id
                GROUP BY t.tenant_id
                ORDER BY t.tenant_id ASC
                """
            ).fetchall()

        return [
            {
                "tenant_id": row["tenant_id"],
                "order_count": int(row["order_count"]),
                "paid_total_cents": int(row["paid_total_cents"]),
                "open_total_cents": int(row["open_total_cents"]),
                "grand_total_cents": int(row["grand_total_cents"]),
            }
            for row in rows
        ]

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        """Validate and insert a new open order, then return its full row."""
        if not isinstance(units, int) or isinstance(units, bool) or units <= 0:
            raise ValueError("units must be a positive integer")

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")

            tenant = conn.execute(
                "SELECT unit_price_cents FROM tenants WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()
            if tenant is None:
                raise ValueError(f"unknown tenant_id: {tenant_id!r}")

            unit_price_cents = int(tenant["unit_price_cents"])
            subtotal_cents = units * unit_price_cents
            total_cents = subtotal_cents

            with conn:
                conn.execute(
                    """
                    INSERT INTO orders (
                        order_id,
                        tenant_id,
                        units,
                        status,
                        subtotal_cents,
                        total_cents
                    ) VALUES (?, ?, ?, 'open', ?, ?)
                    """,
                    (
                        order_id,
                        tenant_id,
                        units,
                        subtotal_cents,
                        total_cents,
                    ),
                )

            row = conn.execute(
                """
                SELECT
                    order_id,
                    tenant_id,
                    units,
                    status,
                    subtotal_cents,
                    total_cents
                FROM orders
                WHERE order_id = ?
                """,
                (order_id,),
            ).fetchone()

        return dict(row)
