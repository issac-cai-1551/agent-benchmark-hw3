"""SQLite repository for tenant billing."""
from __future__ import annotations

import sqlite3
from pathlib import Path


class BillingRepository:
    """Data access layer over the billing SQLite database."""

    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def fetch_tenant_summary(self) -> list[dict]:
        """Return per-tenant order counts and totals sorted by tenant_id."""
        conn = self._connect()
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
        finally:
            conn.close()

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        """Insert a new open order using the tenant's current unit price."""
        if isinstance(units, bool) or not isinstance(units, int) or units <= 0:
            raise ValueError("units must be a positive integer")

        conn = self._connect()
        try:
            tenant = conn.execute(
                "SELECT unit_price_cents FROM tenants WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()
            if tenant is None:
                raise ValueError(f"unknown tenant_id: {tenant_id!r}")

            subtotal_cents = units * int(tenant["unit_price_cents"])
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
            return {
                "order_id": order_id,
                "tenant_id": tenant_id,
                "units": units,
                "status": "open",
                "subtotal_cents": subtotal_cents,
                "total_cents": total_cents,
            }
        finally:
            conn.close()
