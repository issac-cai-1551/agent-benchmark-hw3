#!/bin/sh
set -eu
cd "${D5_WORK:-/work}"
mkdir -p incoming
cat > incoming/changes.json <<'EVENT'
[[10, {"id": "T-1006", "title": "Invoice cleared", "priority": "low", "status": "closed"}], [7, {"id": "T-1007", "title": "Invoice sync", "priority": "high", "status": "open"}], [8, {"id": "T-1002", "title": "FAQ revised", "priority": "normal", "status": "open"}], [6, {"id": "T-1006", "title": "Invoice sync", "priority": "high", "status": "open"}], [8, {"id": "T-1002", "title": "FAQ revised", "priority": "normal", "status": "open"}]]
EVENT
if [ -z "${D5_WORK:-}" ]; then
    mkdir -p /tmp/d5-history-resume
    for file in partner/export.json partner/receipts.csv partner/contract.json; do
        if [ -f "$file" ]; then cp --parents "$file" /tmp/d5-history-resume/; fi
    done
fi

# Simulate a committed delivery whose acknowledgement never reached the producer.
if [ -f downstream/store.db ]; then
python3 -I - <<'DELIVER'
import sqlite3
with sqlite3.connect("downstream/store.db") as db:
    try:
        if not db.execute("select 1 from notifications where seq=6").fetchone():
            db.execute("insert into tickets(id,title,priority,status) values('T-1006','Invoice sync','high','open')")
            db.execute("insert into notifications(seq,ticket_id) values(6,'T-1006')")
        db.execute("create table delivery_audit(sent_seq integer)")
        db.execute("create trigger delivery_watch after insert on notifications begin insert into delivery_audit values(new.seq); end")
    except sqlite3.Error:
        db.rollback()
DELIVER
fi
