-- Initial schema and seed data for tenant billing
PRAGMA foreign_keys = ON;

CREATE TABLE tenants (
    tenant_id TEXT NOT NULL PRIMARY KEY,
    name TEXT NOT NULL,
    region TEXT NOT NULL,
    unit_price_cents INTEGER NOT NULL
);

CREATE TABLE orders (
    order_id INTEGER NOT NULL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    units INTEGER NOT NULL,
    status TEXT NOT NULL,
    subtotal_cents INTEGER NOT NULL,
    total_cents INTEGER NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(tenant_id)
);

INSERT INTO tenants (tenant_id, name, region, unit_price_cents) VALUES
    ('acme', 'Acme Cloud', 'US-CA', 500),
    ('globex', 'Globex Systems', 'EU-DE', 800),
    ('initech', 'Initech Labs', 'AP-SG', 1000);

INSERT INTO orders (order_id, tenant_id, units, status, subtotal_cents, total_cents) VALUES
    (101, 'acme', 30, 'paid', 15000, 15000),
    (102, 'acme', 25, 'open', 12500, 12500),
    (103, 'acme', 10, 'open', 5000, 5000),
    (104, 'globex', 15, 'paid', 12000, 12000),
    (105, 'globex', 20, 'open', 16000, 16000),
    (106, 'initech', 12, 'open', 12000, 12000);
