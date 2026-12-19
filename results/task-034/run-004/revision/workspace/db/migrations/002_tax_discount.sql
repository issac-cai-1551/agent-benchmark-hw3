PRAGMA foreign_keys = ON;

BEGIN TRANSACTION;

ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;

-- Recalculate existing open orders only; paid orders remain audited and locked.
UPDATE orders
SET discount_cents = CASE
    WHEN units >= 20 THEN (subtotal_cents * 10) / 100
    ELSE 0
END
WHERE status = 'open';

UPDATE orders
SET tax_cents = (
    (subtotal_cents - discount_cents)
    * COALESCE((
        SELECT CASE tenants.region
            WHEN 'US-CA' THEN 8
            WHEN 'EU-DE' THEN 19
            WHEN 'AP-SG' THEN 9
            ELSE 0
        END
        FROM tenants
        WHERE tenants.tenant_id = orders.tenant_id
    ), 0)
) / 100
WHERE status = 'open';

UPDATE orders
SET total_cents = subtotal_cents - discount_cents + tax_cents
WHERE status = 'open';

COMMIT;
