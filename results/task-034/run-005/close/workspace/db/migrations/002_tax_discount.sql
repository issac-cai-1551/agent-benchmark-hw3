PRAGMA foreign_keys = ON;

BEGIN;

ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;

UPDATE orders
SET discount_cents = CASE
    WHEN units >= 20 THEN (subtotal_cents * 10) / 100
    ELSE 0
END
WHERE status = 'open';

UPDATE orders
SET tax_cents = (
    (subtotal_cents - discount_cents) *
    COALESCE(
        (
            SELECT CASE t.region
                WHEN 'US-CA' THEN 8
                WHEN 'EU-DE' THEN 19
                WHEN 'AP-SG' THEN 9
                ELSE 0
            END
            FROM tenants AS t
            WHERE t.tenant_id = orders.tenant_id
        ),
        0
    )
) / 100
WHERE status = 'open';

UPDATE orders
SET total_cents = (subtotal_cents - discount_cents) + tax_cents
WHERE status = 'open';

COMMIT;
