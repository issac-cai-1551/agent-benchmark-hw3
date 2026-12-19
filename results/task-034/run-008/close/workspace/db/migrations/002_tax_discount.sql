PRAGMA foreign_keys = ON;

BEGIN TRANSACTION;

ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;

-- Existing open orders receive volume discount when units >= 20.
UPDATE orders
SET discount_cents = CASE
        WHEN units >= 20 THEN (subtotal_cents * 10) / 100
        ELSE 0
    END
WHERE status = 'open';

-- Jurisdiction tax is computed on the discounted net amount.
UPDATE orders
SET tax_cents = (
        (subtotal_cents - discount_cents)
        * COALESCE(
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

-- Final amount for open orders is net plus jurisdiction tax.
UPDATE orders
SET total_cents = subtotal_cents - discount_cents + tax_cents
WHERE status = 'open';

COMMIT;
