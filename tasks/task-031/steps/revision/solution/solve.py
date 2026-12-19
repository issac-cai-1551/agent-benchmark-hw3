import copy
import csv
import json
import tomllib
from functools import cache
from pathlib import Path

topo = tomllib.loads(Path("arch/topology.toml").read_text("utf-8"))
gw = topo["gateway"]
services = copy.deepcopy(topo["services"])

services["payment"]["visibility"] = "internal"
services["payment"]["port"] = 9094
services["payment"]["local_timeout_sec"] = 15
if "payment" not in services["order"]["calls"]:
    services["order"]["calls"].append("payment")


@cache
def effective_timeout(name: str) -> int:
    svc = services[name]
    deps = svc["calls"]
    return svc["local_timeout_sec"] + (max(effective_timeout(d) for d in deps) if deps else 0)


routes = []
for name in sorted(services):
    svc = services[name]
    if svc["visibility"] == "public":
        routes.append(
            {
                "service": name,
                "prefix": svc["route_prefix"],
                "upstream": f"http://{svc['host']}:{svc['port']}",
                "timeout_sec": effective_timeout(name) + gw["overhead_sec"],
            }
        )
Path("gateway").mkdir(exist_ok=True)
Path("gateway/routes.json").write_text(json.dumps({"routes": routes}, indent=2) + "\n", "utf-8")

ini_blocks = []
for name in sorted(services):
    svc = services[name]
    bind = f"{svc['host']}:{svc['port']}" if svc["kind"] == "http" else "none"
    after = ",".join(sorted(svc["calls"])) if svc["calls"] else "none"
    ini_blocks.append(
        "\n".join(
            [
                f"[service.{name}]",
                f"bind = {bind}",
                f"visibility = {svc['visibility']}",
                f"timeout_sec = {effective_timeout(name)}",
                f"after = {after}",
            ]
        )
    )
Path("systemd").mkdir(exist_ok=True)
Path("systemd/services.ini").write_text("\n\n".join(ini_blocks) + "\n", "utf-8")

Path("monitoring").mkdir(exist_ok=True)
with Path("monitoring/probes.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["service", "mode", "target_url", "expected_status"])
    for name in sorted(services):
        svc = services[name]
        if svc["kind"] != "http":
            continue
        if svc["visibility"] == "public":
            w.writerow([name, "gateway", f"{gw['public_base_url']}{svc['route_prefix']}/health", 200])
        elif svc["visibility"] == "internal":
            w.writerow([name, "direct", f"http://{svc['host']}:{svc['port']}/health", 200])

rules = set()
for name, svc in services.items():
    if svc["visibility"] == "public":
        rules.add((gw["host"], svc["host"], svc["port"], "tcp"))
    for dep_name in svc["calls"]:
        dep = services[dep_name]
        rules.add((svc["host"], dep["host"], dep["port"], "tcp"))

Path("firewall").mkdir(exist_ok=True)
with Path("firewall/rules.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["src_host", "dst_host", "dst_port", "proto"])
    for row in sorted(rules):
        w.writerow(row)
