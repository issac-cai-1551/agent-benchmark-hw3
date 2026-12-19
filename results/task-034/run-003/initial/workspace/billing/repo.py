"""SQLite repository for tenant billing."""
from __future__ import annotations

import sqlite3
from pathlib import Path


class BillingRepository:
    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        """Return billing totals for every tenant ordered by tenant_id."""
        conn = sqlite3.connect(str(self.db_path))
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
        finally:
            conn.close()

        return [
            {
                "tenant_id": row[0],
                "order_count": int(row[1]),
                "paid_total_cents": int(row[2]),
                "open_total_cents": int(row[3]),
                "grand_total_cents": int(row[4]),
            }
            for row in rows
        ]

    def record_open_order(
        self, order_id: int, tenant_id: str, units: int
    ) -> dict:
        """Insert and commit a new open order using the tenant's unit price."""
        if isinstance(units, bool) or not isinstance(units, int) or units <= 0:
            raise ValueError("units must be a positive integer")

        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            tenant_row = conn.execute(
                "SELECT unit_price_cents FROM tenants WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()
            if tenant_row is None:
                raise ValueError(f"unknown tenant_id: {tenant_id!r}")

            subtotal_cents = units * int(tenant_row[0])
            total_cents = subtotal_cents
            conn.execute(
                """
                INSERT INTO orders (
                    order_id, tenant_id, units, status,
                    subtotal_cents, total_cents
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
