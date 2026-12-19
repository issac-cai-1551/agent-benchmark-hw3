#!/bin/sh
set -eu
cd "${D5_WORK:-/work}"
mkdir -p incoming
cat > incoming/partner.py <<'EVENT'
def export_page(client, number):
    return client.list_tickets(page=number, per_page=2)["items"]

def dispatch(client, event):
    return client.deliver(event["ref"], event["title"], event["priority"])
EVENT
cat > incoming/outbox.json <<'EVENT'
[{"ref":"R7","title":" Invoice sync ","priority":"high","lost":true},
{"ref":"R8","title":"Invoice sync","priority":"high","lost":false},
{"ref":"R7","title":"Invoice sync","priority":"high","lost":false},
{"ref":"R7","title":"Escalate","priority":"low","lost":false}]
EVENT
