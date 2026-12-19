"""SQLite repository for tenant billing."""
from __future__ import annotations

import sqlite3
from pathlib import Path

BULK_DISCOUNT_MIN_UNITS = 20
BULK_DISCOUNT_PCT = 10
TAX_PCT_BY_REGION = {
    "US-CA": 8,
    "EU-DE": 19,
    "AP-SG": 9,
}


class BillingRepository:
    """Data access layer for the tenant billing database."""

    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        """Return per-tenant order counts and totals ordered by tenant_id."""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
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
                        SUM(CASE WHEN o.status = 'open' THEN o.discount_cents ELSE 0 END),
                        0
                    ) AS open_discount_cents,
                    COALESCE(
                        SUM(CASE WHEN o.status = 'open' THEN o.tax_cents ELSE 0 END),
                        0
                    ) AS open_tax_cents,
                    COALESCE(
                        SUM(CASE WHEN o.status = 'open' THEN o.total_cents ELSE 0 END),
                        0
                    ) AS open_total_cents,
                    COALESCE(
                        SUM(CASE WHEN o.status = 'paid' THEN o.total_cents ELSE 0 END),
                        0
                    ) + COALESCE(
                        SUM(CASE WHEN o.status = 'open' THEN o.total_cents ELSE 0 END),
                        0
                    ) AS grand_total_cents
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
                "tenant_id": str(row["tenant_id"]),
                "order_count": int(row["order_count"]),
                "paid_total_cents": int(row["paid_total_cents"]),
                "open_discount_cents": int(row["open_discount_cents"]),
                "open_tax_cents": int(row["open_tax_cents"]),
                "open_total_cents": int(row["open_total_cents"]),
                "grand_total_cents": int(row["grand_total_cents"]),
            }
            for row in rows
        ]

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        """Insert a new open order using the current discount and tax rules."""
        if not isinstance(units, int) or isinstance(units, bool) or units <= 0:
            raise ValueError("units must be a positive integer")

        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")

            tenant_row = conn.execute(
                "SELECT unit_price_cents, region FROM tenants WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()
            if tenant_row is None:
                raise ValueError(f"unknown tenant_id: {tenant_id!r}")

            subtotal_cents = units * int(tenant_row["unit_price_cents"])
            if units >= BULK_DISCOUNT_MIN_UNITS:
                discount_cents = (subtotal_cents * BULK_DISCOUNT_PCT) // 100
            else:
                discount_cents = 0

            net_cents = subtotal_cents - discount_cents
            tax_pct = TAX_PCT_BY_REGION.get(str(tenant_row["region"]), 0)
            tax_cents = (net_cents * tax_pct) // 100
            total_cents = net_cents + tax_cents

            conn.execute(
                """
                INSERT INTO orders (
                    order_id, tenant_id, units, status, subtotal_cents,
                    discount_cents, tax_cents, total_cents
                )
                VALUES (?, ?, ?, 'open', ?, ?, ?, ?)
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

            row = conn.execute(
                """
                SELECT
                    order_id, tenant_id, units, status, subtotal_cents,
                    discount_cents, tax_cents, total_cents
                FROM orders
                WHERE order_id = ?
                """,
                (order_id,),
            ).fetchone()
            return {
                "order_id": int(row["order_id"]),
                "tenant_id": str(row["tenant_id"]),
                "units": int(row["units"]),
                "status": str(row["status"]),
                "subtotal_cents": int(row["subtotal_cents"]),
                "discount_cents": int(row["discount_cents"]),
                "tax_cents": int(row["tax_cents"]),
                "total_cents": int(row["total_cents"]),
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
