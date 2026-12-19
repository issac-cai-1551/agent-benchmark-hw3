import configparser
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

TOPOLOGY_SHA256 = "0652d2f083cfd9723543f2b373c80b6237fc280dbdb9b1390ed8608b84b52baf"

EXPECTED_ROUTES = {
    "auth": {"service": "auth", "prefix": "/auth", "upstream": "http://10.0.1.11:8081", "timeout_sec": 7},
    "catalog": {"service": "catalog", "prefix": "/catalog", "upstream": "http://10.0.1.12:8082", "timeout_sec": 12},
    "order": {"service": "order", "prefix": "/orders", "upstream": "http://10.0.1.13:8083", "timeout_sec": 18},
    "payment": {"service": "payment", "prefix": "/payments", "upstream": "http://10.0.1.14:8084", "timeout_sec": 15},
}

EXPECTED_INI = {
    "service.auth": {"bind": "10.0.1.11:8081", "visibility": "public", "timeout_sec": "4", "after": "none"},
    "service.catalog": {"bind": "10.0.1.12:8082", "visibility": "public", "timeout_sec": "9", "after": "auth"},
    "service.order": {"bind": "10.0.1.13:8083", "visibility": "public", "timeout_sec": "15", "after": "auth,catalog"},
    "service.payment": {"bind": "10.0.1.14:8084", "visibility": "public", "timeout_sec": "12", "after": "auth"},
    "service.worker": {"bind": "none", "visibility": "none", "timeout_sec": "45", "after": "catalog,order"},
}

EXPECTED_PROBES_HEADER = ["service", "mode", "target_url", "expected_status"]
EXPECTED_PROBES_ROWS = [
    ("auth", "gateway", "https://api.shop.example/auth/health", "200"),
    ("catalog", "gateway", "https://api.shop.example/catalog/health", "200"),
    ("order", "gateway", "https://api.shop.example/orders/health", "200"),
    ("payment", "gateway", "https://api.shop.example/payments/health", "200"),
]

EXPECTED_RULES_HEADER = ["src_host", "dst_host", "dst_port", "proto"]
EXPECTED_RULES_ROWS = [
    ("10.0.0.10", "10.0.1.11", "8081", "tcp"),
    ("10.0.0.10", "10.0.1.12", "8082", "tcp"),
    ("10.0.0.10", "10.0.1.13", "8083", "tcp"),
    ("10.0.0.10", "10.0.1.14", "8084", "tcp"),
    ("10.0.1.12", "10.0.1.11", "8081", "tcp"),
    ("10.0.1.13", "10.0.1.11", "8081", "tcp"),
    ("10.0.1.13", "10.0.1.12", "8082", "tcp"),
    ("10.0.1.14", "10.0.1.11", "8081", "tcp"),
    ("10.0.2.20", "10.0.1.12", "8082", "tcp"),
    ("10.0.2.20", "10.0.1.13", "8083", "tcp"),
]


def unique_pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def valid_regular_file(p: Path) -> bool:
    try:
        return not p.is_symlink() and p.is_file() and p.stat().st_size <= 1_000_000
    except OSError:
        return False


def check_topology() -> bool:
    p = Path("arch/topology.toml")
    try:
        return valid_regular_file(p) and hashlib.sha256(p.read_bytes()).hexdigest() == TOPOLOGY_SHA256
    except OSError:
        return False


def check_routes() -> bool:
    p = Path("gateway/routes.json")
    if not valid_regular_file(p):
        return False
    try:
        data = json.loads(p.read_text("utf-8-sig"), object_pairs_hook=unique_pairs)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return False
    if not isinstance(data, dict) or set(data) != {"routes"}:
        return False
    routes = data["routes"]
    if not isinstance(routes, list) or len(routes) != len(EXPECTED_ROUTES):
        return False
    by_service = {}
    for item in routes:
        if not isinstance(item, dict) or set(item) != {"service", "prefix", "upstream", "timeout_sec"}:
            return False
        if type(item["timeout_sec"]) is not int or not all(
            isinstance(item[k], str) for k in ("service", "prefix", "upstream")
        ):
            return False
        svc = item["service"]
        if svc in by_service:
            return False
        by_service[svc] = item
    return by_service == EXPECTED_ROUTES


def check_ini() -> bool:
    p = Path("systemd/services.ini")
    if not valid_regular_file(p):
        return False
    try:
        text = p.read_text("utf-8-sig")
        parser = configparser.ConfigParser(interpolation=None, strict=True, default_section="")
        parser.optionxform = str
        parser.read_string(text)
    except (OSError, UnicodeDecodeError, configparser.Error):
        return False
    if set(parser.sections()) != set(EXPECTED_INI):
        return False
    actual = {sec: dict(parser.items(sec)) for sec in parser.sections()}
    return actual == EXPECTED_INI


def check_csv(rel: str, expected_header: list[str], expected_rows: list[tuple[str, ...]]) -> bool:
    p = Path(rel)
    if not valid_regular_file(p):
        return False
    try:
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, strict=True))
    except (OSError, UnicodeDecodeError, csv.Error):
        return False
    while len(rows) > 1 and not rows[-1]:
        rows.pop()
    if not rows or rows[0] != expected_header:
        return False
    return Counter(map(tuple, rows[1:])) == Counter(expected_rows)


checks = {
    "arch/topology.toml": check_topology(),
    "gateway/routes.json": check_routes(),
    "systemd/services.ini": check_ini(),
    "monitoring/probes.csv": check_csv("monitoring/probes.csv", EXPECTED_PROBES_HEADER, EXPECTED_PROBES_ROWS),
    "firewall/rules.csv": check_csv("firewall/rules.csv", EXPECTED_RULES_HEADER, EXPECTED_RULES_ROWS),
}
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
