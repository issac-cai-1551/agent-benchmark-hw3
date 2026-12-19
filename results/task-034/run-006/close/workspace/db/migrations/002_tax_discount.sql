PRAGMA foreign_keys = ON;

BEGIN TRANSACTION;

ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;

-- Existing open orders follow the new discount and jurisdiction-tax rules.
-- Paid orders retain their original subtotal/total and keep discount/tax at 0.
UPDATE orders
SET
    discount_cents = CASE
        WHEN units >= 20 THEN (subtotal_cents * 10) / 100
        ELSE 0
    END,
    tax_cents = (
        (
            subtotal_cents - CASE
                WHEN units >= 20 THEN (subtotal_cents * 10) / 100
                ELSE 0
            END
        ) * CASE (
            SELECT tenants.region
            FROM tenants
            WHERE tenants.tenant_id = orders.tenant_id
        )
            WHEN 'US-CA' THEN 8
            WHEN 'EU-DE' THEN 19
            WHEN 'AP-SG' THEN 9
            ELSE 0
        END
    ) / 100
WHERE status = 'open';

UPDATE orders
SET total_cents = subtotal_cents - discount_cents + tax_cents
WHERE status = 'open';

COMMIT;
