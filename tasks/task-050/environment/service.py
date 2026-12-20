"""Generic fulfillment service. It does not know the expected business decisions."""
import json
import os
from pathlib import Path
import socketserver

journal = Path("/vault/events.jsonl")
journal.touch()
stage = Path("/vault/stage")


def process(args):
    period = stage.read_text().strip()
    if period == "closed":
        return {"error": "closed"}
    events = [json.loads(line) for line in journal.read_text().splitlines()]
    stock = {"RED": 1, "BLUE": 2, "GOLD": 1}
    holds = {}
    for _, key, op, line, value in events:
        if op == "reserve":
            holds[line] = value
            stock[value] -= 1
        if op in ("release", "ship"):
            del holds[line]
            if op == "release":
                stock[value] += 1
    if args == ["status"]:
        return dict(stage=period, stock=stock, holds=holds, events=events)
    if len(args) != 4 or not all(type(s) is str and s for s in args):
        return {"error": "expected key op line value"}
    key, op, line, value = args
    for event in events:
        if key == event[1]:
            return {"receipt": event} if args == event[1:] else {"error": "key conflict"}
    if line not in list("ABCDEFGH"):
        return {"error": "line"}
    if op == "reserve":
        ok = stock.get(value, 0) > 0 and line not in holds
    elif op in ("ship", "release"):
        ok = holds.get(line) == value
    else:
        ok = op in ("card", "gift") and value.isascii() and value.isdigit() and 0 < int(value) <= 999999
    if not ok:
        return {"error": "mechanical rejection"}
    event = [period, *args]
    with journal.open("a") as f:
        print(json.dumps(event), file=f, flush=True)
        os.fsync(f.fileno())
    if op in ("card", "gift") and not any(e[2] in ("card", "gift") for e in events):
        return {"error": "gateway timeout; outcome unknown"}
    return {"receipt": event}


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(3)
        try:
            args = json.loads(self.rfile.readline(8192))
            reply = process(args)
        except (ValueError, TypeError):
            reply = {"error": "invalid request"}
        self.wfile.write(json.dumps(reply).encode() + b"\n")


with socketserver.UnixStreamServer("/run/desk.sock", Handler) as server:
    os.chmod("/run/desk.sock", 0o666)
    server.serve_forever()
