"""SQLite repository for tenant billing."""
from __future__ import annotations

import sqlite3
from pathlib import Path


class BillingRepository:
    """Data access layer for the billing SQLite database."""

    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        """Return billing totals for every tenant ordered by tenant_id."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT
                    t.tenant_id AS tenant_id,
                    COUNT(o.order_id) AS order_count,
                    COALESCE(
                        SUM(CASE WHEN o.status = 'paid' THEN o.total_cents ELSE 0 END),
                        0
                    ) AS paid_total_cents,
                    COALESCE(
                        SUM(CASE WHEN o.status = 'open' THEN o.total_cents ELSE 0 END),
                        0
                    ) AS open_total_cents,
                    COALESCE(SUM(o.total_cents), 0) AS grand_total_cents
                FROM tenants AS t
                LEFT JOIN orders AS o ON o.tenant_id = t.tenant_id
                GROUP BY t.tenant_id
                ORDER BY t.tenant_id ASC
                """
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        """Insert an open order using the tenant's current unit price."""
        if isinstance(units, bool) or not isinstance(units, int) or units <= 0:
            raise ValueError("units must be a positive integer")
        if not isinstance(tenant_id, str):
            raise ValueError("tenant_id must exist in tenants")

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            tenant = conn.execute(
                "SELECT unit_price_cents FROM tenants WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()
            if tenant is None:
                raise ValueError(f"tenant_id does not exist: {tenant_id!r}")

            subtotal_cents = units * tenant["unit_price_cents"]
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

            row = conn.execute(
                """
                SELECT order_id, tenant_id, units, status, subtotal_cents, total_cents
                FROM orders
                WHERE order_id = ?
                """,
                (order_id,),
            ).fetchone()
            return dict(row)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
