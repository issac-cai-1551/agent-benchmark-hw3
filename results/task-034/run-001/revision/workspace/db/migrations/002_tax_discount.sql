PRAGMA foreign_keys = ON;

BEGIN;

ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;

-- Apply discount only to open orders; paid orders remain locked at zero.
UPDATE orders
SET discount_cents = CASE
    WHEN units >= 20 THEN (subtotal_cents * 10) / 100
    ELSE 0
END
WHERE status = 'open';

-- Reduce open-order totals to the discounted net amount before tax.
UPDATE orders
SET total_cents = subtotal_cents - discount_cents
WHERE status = 'open';

-- Calculate jurisdiction tax from the discounted net amount.
UPDATE orders
SET tax_cents = (
    total_cents * (
        SELECT CASE t.region
            WHEN 'US-CA' THEN 8
            WHEN 'EU-DE' THEN 19
            WHEN 'AP-SG' THEN 9
            ELSE 0
        END
        FROM tenants AS t
        WHERE t.tenant_id = orders.tenant_id
    )
) / 100
WHERE status = 'open';

-- Add tax to the discounted net amount to obtain the open-order total.
UPDATE orders
SET total_cents = total_cents + tax_cents
WHERE status = 'open';

COMMIT;
