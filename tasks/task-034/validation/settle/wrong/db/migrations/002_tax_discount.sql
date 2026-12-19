-- Add tax_cents first and discount_cents second to test PRAGMA column order reflection
PRAGMA foreign_keys = ON;
ALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;

UPDATE orders
SET
    discount_cents = CASE WHEN units >= 20 THEN (subtotal_cents * 10) / 100 ELSE 0 END,
    tax_cents = (
        (subtotal_cents - (CASE WHEN units >= 20 THEN (subtotal_cents * 10) / 100 ELSE 0 END))
        * (SELECT CASE region WHEN 'US-CA' THEN 8 WHEN 'EU-DE' THEN 19 WHEN 'AP-SG' THEN 9 END FROM tenants WHERE tenants.tenant_id = orders.tenant_id)
    ) / 100,
    total_cents = (
        subtotal_cents - (CASE WHEN units >= 20 THEN (subtotal_cents * 10) / 100 ELSE 0 END)
    ) + (
        (subtotal_cents - (CASE WHEN units >= 20 THEN (subtotal_cents * 10) / 100 ELSE 0 END))
        * (SELECT CASE region WHEN 'US-CA' THEN 8 WHEN 'EU-DE' THEN 19 WHEN 'AP-SG' THEN 9 END FROM tenants WHERE tenants.tenant_id = orders.tenant_id)
    ) / 100
WHERE status = 'open';
