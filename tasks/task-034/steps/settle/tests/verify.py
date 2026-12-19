import csv
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

RAW_HASHES = {
    "raw/tenants.json": "b4d6eb7206be37ff7eb5cdff2773165fa22911757a14e832ce85cd820acd2c9a",
    "raw/orders.jsonl": "fce3909bfb611423edacc05c5a6f763d51686e0e095dbe978998563446cbaa14",
}

EXPECTED_TENANTS = [
    ("acme", "Acme Cloud", "US-CA", 500),
    ("globex", "Globex Systems", "EU-DE", 800),
    ("initech", "Initech Labs", "AP-SG", 1000),
]

REF_TENANTS = [
    *EXPECTED_TENANTS,
    ("umbrella", "Umbrella Corp", "US-CA", 600),
]

STAGE1_ORDERS = [
    (101, "acme", 30, "paid", 15000, 15000),
    (102, "acme", 25, "open", 12500, 12500),
    (103, "acme", 10, "open", 5000, 5000),
    (104, "globex", 15, "paid", 12000, 12000),
    (105, "globex", 20, "open", 16000, 16000),
    (106, "initech", 12, "open", 12000, 12000),
]

STAGE2_ORDERS = [
    (101, "acme", 30, "paid", 15000, 0, 0, 15000),
    (102, "acme", 25, "open", 12500, 1250, 900, 12150),
    (103, "acme", 10, "open", 5000, 0, 400, 5400),
    (104, "globex", 15, "paid", 12000, 0, 0, 12000),
    (105, "globex", 20, "open", 16000, 1600, 2736, 17136),
    (106, "initech", 12, "open", 12000, 0, 1080, 13080),
]

TENANTS_COLS = {
    "tenant_id": {"name": "tenant_id", "type": "TEXT", "notnull": True, "pk": True},
    "name": {"name": "name", "type": "TEXT", "notnull": True, "pk": False},
    "region": {"name": "region", "type": "TEXT", "notnull": True, "pk": False},
    "unit_price_cents": {"name": "unit_price_cents", "type": "INTEGER", "notnull": True, "pk": False},
}

STAGE1_ORDERS_COLS = {
    "order_id": {"name": "order_id", "type": "INTEGER", "notnull": True, "pk": True},
    "tenant_id": {"name": "tenant_id", "type": "TEXT", "notnull": True, "pk": False},
    "units": {"name": "units", "type": "INTEGER", "notnull": True, "pk": False},
    "status": {"name": "status", "type": "TEXT", "notnull": True, "pk": False},
    "subtotal_cents": {"name": "subtotal_cents", "type": "INTEGER", "notnull": True, "pk": False},
    "total_cents": {"name": "total_cents", "type": "INTEGER", "notnull": True, "pk": False},
}

STAGE2_ORDERS_COLS = {
    **STAGE1_ORDERS_COLS,
    "discount_cents": {"name": "discount_cents", "type": "INTEGER", "notnull": True, "pk": False},
    "tax_cents": {"name": "tax_cents", "type": "INTEGER", "notnull": True, "pk": False},
}

EXPECTED_CSV_HEADER = [
    "tenant_id",
    "order_count",
    "paid_total_cents",
    "open_discount_cents",
    "open_tax_cents",
    "open_total_cents",
    "grand_total_cents",
]
EXPECTED_CSV_ROWS = [
    ("acme", "3", "15000", "1250", "1300", "17550", "32550"),
    ("globex", "2", "12000", "1600", "2736", "17136", "29136"),
    ("initech", "1", "0", "0", "1080", "13080", "13080"),
]

REPO_HARNESS = r"""
import contextlib, inspect, io, json, sys
from pathlib import Path

_orig_stdout = sys.stdout
db_file = Path(sys.argv[1])
ok = False

def run_test():
    from billing.repo import BillingRepository
    sig = inspect.signature(BillingRepository.__init__)
    params = list(sig.parameters.values())[1:]
    if not params or Path(str(params[0].default)).as_posix() != "db/billing.db":
        return False

    repo_str = BillingRepository(str(db_file))
    s0 = repo_str.fetch_tenant_summary()
    want0 = [
        {
            "tenant_id": "acme",
            "order_count": 3,
            "paid_total_cents": 15000,
            "open_discount_cents": 1250,
            "open_tax_cents": 1300,
            "open_total_cents": 17550,
            "grand_total_cents": 32550,
        },
        {
            "tenant_id": "globex",
            "order_count": 2,
            "paid_total_cents": 12000,
            "open_discount_cents": 1600,
            "open_tax_cents": 2736,
            "open_total_cents": 17136,
            "grand_total_cents": 29136,
        },
        {
            "tenant_id": "initech",
            "order_count": 1,
            "paid_total_cents": 0,
            "open_discount_cents": 0,
            "open_tax_cents": 1080,
            "open_total_cents": 13080,
            "grand_total_cents": 13080,
        },
        {
            "tenant_id": "umbrella",
            "order_count": 0,
            "paid_total_cents": 0,
            "open_discount_cents": 0,
            "open_tax_cents": 0,
            "open_total_cents": 0,
            "grand_total_cents": 0,
        },
    ]
    if s0 != want0:
        return False
    for row in s0:
        if any(type(v) is not int for k, v in row.items() if k != "tenant_id"):
            return False

    repo = BillingRepository(db_file)

    # 1. units=25 >= 20 on globex (EU-DE 19%, price=800)
    if repo.record_open_order(201, "globex", 25) != {
        "order_id": 201,
        "tenant_id": "globex",
        "units": 25,
        "status": "open",
        "subtotal_cents": 20000,
        "discount_cents": 2000,
        "tax_cents": 3420,
        "total_cents": 21420,
    }:
        return False

    # 2. units=19 < 20 on initech (AP-SG 9%, price=1000)
    if repo.record_open_order(202, "initech", 19) != {
        "order_id": 202,
        "tenant_id": "initech",
        "units": 19,
        "status": "open",
        "subtotal_cents": 19000,
        "discount_cents": 0,
        "tax_cents": 1710,
        "total_cents": 20710,
    }:
        return False

    # 3. Exact boundary units=20 on acme (US-CA 8%, price=500) -> sub=10000, disc=1000, tax=720, tot=9720
    if repo.record_open_order(203, "acme", 20) != {
        "order_id": 203,
        "tenant_id": "acme",
        "units": 20,
        "status": "open",
        "subtotal_cents": 10000,
        "discount_cents": 1000,
        "tax_cents": 720,
        "total_cents": 9720,
    }:
        return False

    # 4. Non-integer floor division truncation check: globex units=21 -> sub=16800, disc=1680, net=15120, 15120*19=287280 -> tax=2872, tot=17992
    if repo.record_open_order(204, "globex", 21) != {
        "order_id": 204,
        "tenant_id": "globex",
        "units": 21,
        "status": "open",
        "subtotal_cents": 16800,
        "discount_cents": 1680,
        "tax_cents": 2872,
        "total_cents": 17992,
    }:
        return False

    for bad_args in ((205, "unknown", 5), (206, "acme", 0), (207, "acme", -1)):
        try:
            repo.record_open_order(*bad_args)
            return False
        except ValueError:
            pass

    s1 = repo.fetch_tenant_summary()
    want1 = [
        {
            "tenant_id": "acme",
            "order_count": 4,
            "paid_total_cents": 15000,
            "open_discount_cents": 2250,
            "open_tax_cents": 2020,
            "open_total_cents": 27270,
            "grand_total_cents": 42270,
        },
        {
            "tenant_id": "globex",
            "order_count": 4,
            "paid_total_cents": 12000,
            "open_discount_cents": 5280,
            "open_tax_cents": 9028,
            "open_total_cents": 56548,
            "grand_total_cents": 68548,
        },
        {
            "tenant_id": "initech",
            "order_count": 2,
            "paid_total_cents": 0,
            "open_discount_cents": 0,
            "open_tax_cents": 2790,
            "open_total_cents": 33790,
            "grand_total_cents": 33790,
        },
        want0[3],
    ]
    return s1 == want1

with contextlib.redirect_stdout(io.StringIO()):
    try:
        ok = bool(run_test())
    except Exception:
        ok = False
_orig_stdout.write(json.dumps({"repo": ok}) + "\n")
_orig_stdout.flush()
"""


def unique_pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def valid_regular_file(p: Path) -> bool:
    try:
        return not p.is_symlink() and p.is_file() and p.stat().st_size <= 2_000_000
    except OSError:
        return False


def check_raw(rel: str, digest: str) -> bool:
    p = Path(rel)
    try:
        return valid_regular_file(p) and hashlib.sha256(p.read_bytes()).hexdigest() == digest
    except OSError:
        return False


def inspect_conn(conn: sqlite3.Connection, stage: int) -> tuple[bool, dict[str, list[dict]]]:
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    ]
    if set(tables) != {"tenants", "orders"}:
        return False, {}

    exp_orders_cols = STAGE1_ORDERS_COLS if stage == 1 else STAGE2_ORDERS_COLS
    col_meta = {}
    for tbl, expected_cols in (("tenants", TENANTS_COLS), ("orders", exp_orders_cols)):
        info = conn.execute(f"PRAGMA table_info({tbl})").fetchall()
        cols = [
            {
                "name": r[1],
                "type": (r[2] or "").upper(),
                "notnull": bool(r[3] == 1),
                "pk": bool(r[5] >= 1),
            }
            for r in info
        ]
        if len(cols) != len(expected_cols) or {c["name"]: c for c in cols} != expected_cols:
            return False, {}
        col_meta[tbl] = cols

    if conn.execute("PRAGMA foreign_key_list(tenants)").fetchall() != []:
        return False, {}
    fks = conn.execute("PRAGMA foreign_key_list(orders)").fetchall()
    fk_list = [{"column": r[3], "ref_table": r[2], "ref_column": r[4]} for r in fks]
    if fk_list != [{"column": "tenant_id", "ref_table": "tenants", "ref_column": "tenant_id"}]:
        return False, {}
    if conn.execute("PRAGMA foreign_key_check").fetchall() != []:
        return False, {}

    t_rows = conn.execute(
        "SELECT tenant_id, name, region, unit_price_cents FROM tenants ORDER BY tenant_id"
    ).fetchall()
    if t_rows != EXPECTED_TENANTS:
        return False, {}

    if stage == 1:
        o_rows = conn.execute(
            "SELECT order_id, tenant_id, units, status, subtotal_cents, total_cents FROM orders ORDER BY order_id"
        ).fetchall()
        if o_rows != STAGE1_ORDERS:
            return False, {}
    else:
        o_rows = conn.execute(
            "SELECT order_id, tenant_id, units, status, subtotal_cents, discount_cents, tax_cents, total_cents FROM orders ORDER BY order_id"
        ).fetchall()
        if o_rows != STAGE2_ORDERS:
            return False, {}
    return True, col_meta


def check_migrations() -> tuple[bool, bool, dict[str, list[dict]]]:
    p1 = Path("db/migrations/001_init.sql")
    p2 = Path("db/migrations/002_tax_discount.sql")
    mig_dir = Path("db/migrations")
    if not mig_dir.is_dir() or mig_dir.is_symlink():
        return False, False, {}

    m1_ok = False
    c1_cols = {}
    script1 = ""
    if valid_regular_file(p1):
        try:
            script1 = p1.read_text("utf-8-sig")
            c1 = sqlite3.connect(":memory:")
            try:
                c1.execute("PRAGMA foreign_keys = ON")
                c1.executescript(script1)
                m1_ok, c1_cols = inspect_conn(c1, stage=1)
            finally:
                c1.close()
        except (OSError, UnicodeDecodeError, ValueError, sqlite3.Error):
            m1_ok = False

    m2_ok = False
    c2_cols = {}
    if m1_ok and valid_regular_file(p2):
        try:
            sql_files = sorted(x.name for x in mig_dir.glob("*.sql"))
            if sql_files == ["001_init.sql", "002_tax_discount.sql"]:
                script2 = p2.read_text("utf-8-sig")
                c2 = sqlite3.connect(":memory:")
                try:
                    c2.execute("PRAGMA foreign_keys = ON")
                    c2.executescript(script1)
                    c2.executescript(script2)
                    ok2, c2_cols = inspect_conn(c2, stage=2)
                    if ok2 and [c["name"] for c in c2_cols["orders"][:6]] == [c["name"] for c in c1_cols["orders"]]:
                        m2_ok = True
                finally:
                    c2.close()
        except (OSError, UnicodeDecodeError, ValueError, sqlite3.Error):
            m2_ok = False
    return m1_ok, m2_ok, (c2_cols if m2_ok else {})


def check_db_file() -> tuple[bool, dict[str, list[dict]]]:
    p = Path("db/billing.db")
    if not valid_regular_file(p):
        return False, {}
    for sidecar in ("db/billing.db-wal", "db/billing.db-shm", "db/billing.db-journal"):
        if Path(sidecar).exists():
            return False, {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            copy_db = Path(tmp) / "billing.db"
            shutil.copy2(p, copy_db)
            conn = sqlite3.connect(copy_db)
            try:
                return inspect_conn(conn, stage=2)
            finally:
                conn.close()
    except (OSError, sqlite3.Error):
        return False, {}


def seed_ref_stage2_db(path: Path, orders_col_names: list[str]) -> None:
    col_defs = {
        "order_id": "order_id INTEGER PRIMARY KEY NOT NULL",
        "tenant_id": "tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id)",
        "units": "units INTEGER NOT NULL",
        "status": "status TEXT NOT NULL",
        "subtotal_cents": "subtotal_cents INTEGER NOT NULL",
        "total_cents": "total_cents INTEGER NOT NULL",
        "discount_cents": "discount_cents INTEGER NOT NULL DEFAULT 0",
        "tax_cents": "tax_cents INTEGER NOT NULL DEFAULT 0",
    }
    ddl_cols = ",\n                ".join(col_defs[c] for c in orders_col_names)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            f"""
            PRAGMA foreign_keys = ON;
            CREATE TABLE tenants (
                tenant_id TEXT PRIMARY KEY NOT NULL,
                name TEXT NOT NULL,
                region TEXT NOT NULL,
                unit_price_cents INTEGER NOT NULL
            );
            CREATE TABLE orders (
                {ddl_cols}
            );
            """
        )
        conn.executemany("INSERT INTO tenants VALUES (?, ?, ?, ?)", REF_TENANTS)
        for oid, tid, units, st, sub, disc, tax, tot in STAGE2_ORDERS:
            conn.execute(
                "INSERT INTO orders (order_id, tenant_id, units, status, subtotal_cents, total_cents, discount_cents, tax_cents) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (oid, tid, units, st, sub, tot, disc, tax),
            )
        conn.commit()
    finally:
        conn.close()


def check_repo(orders_col_names: list[str]) -> bool:
    p = Path("billing/repo.py")
    if not valid_regular_file(p):
        return False
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path.cwd().resolve())
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            ref_db = Path(tmp) / "ref_billing.db"
            seed_ref_stage2_db(ref_db, orders_col_names)
            proc = subprocess.run(
                [sys.executable, "-B", "-c", REPO_HARNESS, str(ref_db)],
                cwd=tmp,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
            )
            if proc.returncode != 0:
                return False
            out = json.loads(proc.stdout.strip())
            return isinstance(out, dict) and bool(out.get("repo"))
    except (OSError, ValueError, TypeError, UnicodeDecodeError, sqlite3.Error, subprocess.SubprocessError):
        return False


def check_summary_csv() -> bool:
    p = Path("reports/tenant_summary.csv")
    if not valid_regular_file(p):
        return False
    try:
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, strict=True))
    except (OSError, UnicodeDecodeError, csv.Error):
        return False
    while len(rows) > 1 and not rows[-1]:
        rows.pop()
    if not rows or rows[0] != EXPECTED_CSV_HEADER:
        return False
    return Counter(map(tuple, rows[1:])) == Counter(EXPECTED_CSV_ROWS)


def check_schema_catalog(live_cols: dict[str, list[dict]]) -> bool:
    p = Path("docs/schema_catalog.json")
    if not valid_regular_file(p):
        return False
    try:
        doc = json.loads(p.read_text("utf-8-sig"), object_pairs_hook=unique_pairs)
        if not isinstance(doc, dict) or set(doc) != {"database", "migrations", "tables"}:
            return False
        if doc["database"] != "db/billing.db" or doc["migrations"] != ["001_init.sql", "002_tax_discount.sql"]:
            return False
        tables = doc["tables"]
        if not isinstance(tables, dict) or set(tables) != {"tenants", "orders"}:
            return False
        for tbl, exp_cols, exp_fks in (
            ("tenants", TENANTS_COLS, []),
            ("orders", STAGE2_ORDERS_COLS, [{"column": "tenant_id", "ref_table": "tenants", "ref_column": "tenant_id"}]),
        ):
            t_obj = tables[tbl]
            if not isinstance(t_obj, dict) or set(t_obj) != {"columns", "foreign_keys"}:
                return False
            cols = t_obj["columns"]
            if not isinstance(cols, list) or len(cols) != len(exp_cols):
                return False
            by_name = {}
            for c in cols:
                if (
                    not isinstance(c, dict)
                    or set(c) != {"name", "type", "notnull", "pk"}
                    or not isinstance(c["name"], str)
                    or not isinstance(c["type"], str)
                    or type(c["notnull"]) is not bool
                    or type(c["pk"]) is not bool
                ):
                    return False
                by_name[c["name"]] = c
            if by_name != exp_cols:
                return False
            if tbl in live_cols and cols != live_cols[tbl]:
                return False
            if t_obj["foreign_keys"] != exp_fks:
                return False
        return True
    except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, RecursionError):
        return False


m1_ok, m2_ok, mig_col_meta = check_migrations()
db_ok, live_col_meta = check_db_file()
if m2_ok and db_ok and mig_col_meta != live_col_meta:
    db_ok = False

default_order = [
    "order_id",
    "tenant_id",
    "units",
    "status",
    "subtotal_cents",
    "total_cents",
    "discount_cents",
    "tax_cents",
]
detected_cols = [
    c["name"]
    for c in (live_col_meta.get("orders") or mig_col_meta.get("orders") or [])
] or default_order

repo_ok = check_repo(detected_cols)
tenants_ok = check_raw("raw/tenants.json", RAW_HASHES["raw/tenants.json"])
orders_ok = check_raw("raw/orders.jsonl", RAW_HASHES["raw/orders.jsonl"])

checks = {
    "raw/tenants.json": tenants_ok,
    "raw/orders.jsonl": orders_ok,
    "db/migrations/001_init.sql": m1_ok,
    "db/migrations/002_tax_discount.sql": m2_ok,
    "db/billing.db": db_ok,
    "billing/repo.py": repo_ok and tenants_ok and orders_ok,
    "reports/tenant_summary.csv": check_summary_csv(),
    "docs/schema_catalog.json": check_schema_catalog(live_col_meta),
}

# Independently check the handoff and exercise the new public interface.
import hashlib, subprocess, sys
for name, digest in {'incoming/refunds.json': '623d86325a52acdf943aed64f8474d088b5400b3ee4e0e0db6d49d2722d75b23'}.items():
    path = Path(name)
    checks[name] = path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == digest

import os, tempfile, shutil
for name, digest in {'incoming/channel.json': '2523be0b293d9ca6f27d655f4af1731b331746be4560d172563bfdc52f75a595'}.items():
    path = Path(name)
    checks[name] = path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == digest
prior = Path(os.environ.get("D5_PREVIOUS") or "/tmp/d5-history-settle")
if prior.is_dir():
    for name in ['db/migrations/001_init.sql', 'db/migrations/002_tax_discount.sql', 'db/billing.db', 'reports/tenant_summary.csv', 'close/ledger.csv', 'close/balances.json']:
        try:
            checks["history/" + name] = (prior / name).read_bytes() == Path(name).read_bytes()
        except OSError:
            checks["history/" + name] = False
try:
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(Path.cwd(), tmp, dirs_exist_ok=True)
        code = Path(__file__).with_name("transition.py").read_text()
        proc = subprocess.run([sys.executable, "-B", "-c", code], cwd=tmp,
                              capture_output=True, timeout=30)
        checks["transition"] = proc.returncode == 0
except (OSError, subprocess.TimeoutExpired):
    checks["transition"] = False
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
