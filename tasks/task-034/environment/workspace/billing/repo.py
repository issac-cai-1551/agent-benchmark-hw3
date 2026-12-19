"""SQLite repository for tenant billing (draft skeleton)."""
from pathlib import Path


class BillingRepository:
    def __init__(self, db_path: str | Path = "db/billing.db"):
        self.db_path = Path(db_path)

    def fetch_tenant_summary(self) -> list[dict]:
        raise NotImplementedError

    def record_open_order(self, order_id: int, tenant_id: str, units: int) -> dict:
        raise NotImplementedError
