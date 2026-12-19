"""D5 v2 regression probes. Run inside the offline test container."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class HardTransitions(unittest.TestCase):
    def probe(self, number, stage, previous, rel, before, after, key):
        task = ROOT / "tasks" / f"task-0{number}"
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "current"
            shutil.copytree(task / "environment/workspace", work)
            shutil.copytree(task / "validation" / stage / "valid", work, dirs_exist_ok=True)
            env = os.environ.copy()
            if previous:
                env["D5_PREVIOUS"] = str(task / "validation" / previous / "valid")
            target = work / rel
            for changed in (False, True):
                if changed:
                    data = target.read_text()
                    self.assertIn(before, data)
                    target.write_text(data.replace(before, after, 1))
                run = subprocess.run(
                    [sys.executable, "-I", task / "steps" / stage / "tests/verify.py"],
                    env=env, cwd=work, capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(run.stderr, "")
                self.assertEqual(run.returncode, int(changed), run.stdout)
                self.assertIs(json.loads(run.stdout)[key], not changed)

    def test_schema_type(self):
        self.probe(33, "revision", None, "spec/openapi.json",
                   '"type": "integer", "minimum": 1, "maximum": 20',
                   '"type": "boolean", "minimum": 1, "maximum": 20', "spec/openapi.json")

    def test_published_migration_comment(self):
        rel = "db/migrations/001_init.sql"
        self.probe(34, "revision", "initial", rel, "CREATE TABLE",
                   "-- republished\nCREATE TABLE", "history/" + rel)

    def test_joint_disable(self):
        self.probe(35, "hotfix", "rollout", "engine/evaluator.py",
                   "blocked = set(force_disable or ())",
                   "blocked = set(force_disable or ())\n        if len(blocked) > 1: blocked.clear()",
                   "engine/evaluator.py")

    def test_lost_receipt(self):
        self.probe(33, "compat", None, "client/partner.py",
                   "except TimeoutError:", "except ValueError:", "transition")

    def test_rounding_drift(self):
        self.probe(34, "close", "revision", "billing/close.py",
                   "total*(n+qty)//units-total*n//units", "total*qty//units", "transition")

    def test_premature_fallback(self):
        self.probe(35, "reconcile", "hotfix", "engine/fleet.py",
                   'if plan=="none"', 'if plan in ("none","apply_hotfix")', "transition")

    def test_legacy_records_retain_fields(self):
        self.probe(33, "compat", "revision", "client/partner.py",
                   "rows.extend(part['items'])",
                   "rows.extend(dict(id=x['id']) for x in part['items'])", "transition")

    def test_refund_isolation_by_order(self):
        self.probe(34, "close", "revision", "billing/close.py",
                   "n = used.get(oid,0)", "n = sum(used.values())", "transition")

    def test_receipt_order(self):
        self.probe(35, "reconcile", "hotfix", "engine/fleet.py",
                   "sorted(receipts,key=lambda r:r[1])", "reversed(receipts)", "transition")

    def test_runtime_ignoring_incident(self):
        self.probe(35, "reconcile", "hotfix", "engine/runtime.py",
                   "return role in actions[action]",
                   'return PolicyEvaluator().can_access("prod", role, action)', "transition")

    def test_late_receipt_after_noop(self):
        self.probe(35, "recover", "reconcile", "ops/latest.json",
                   '"edge": [4,', '"edge": [2,', "transition")

    def test_replayed_batch_appends_log(self):
        self.probe(35, "recover", "reconcile", "engine/restore.py",
                   "if any(", "if False and any(", "transition")

    def test_historical_log_reformatted(self):
        self.probe(35, "recover", "reconcile", "audit/incident.jsonl",
                   '"batch":', '"batch" :', "history/audit/incident.jsonl")

    def test_replayed_notification(self):
        self.probe(33, "resume", "compat", "sync.py",
                   "if seq>pos:", "if seq<=pos: db.execute('insert or replace into notifications values(?,?)',(seq,row[\"id\"]))\n            if seq>pos:",
                   "transition")

    def test_lost_pending_events(self):
        self.probe(33, "resume", "compat", "sync.py",
                   "while True:", "db.execute('delete from pending where seq > ?', (pos+1,))\n        while True:",
                   "transition")

    def test_repeated_reversal(self):
        self.probe(34, "settle", "close", "settlement.py",
                   "and e not in void", "and True", "transition")

    def test_refund_delta_rounding(self):
        self.probe(34, "settle", "close", "settlement.py",
                   "(n+delta)*total//units-n*total//units", "delta*total//units", "transition")

    def test_channel_rewrites_archive(self):
        self.probe(34, "settle", "close", "settlement.py",
                   "if sys.argv[1]=='apply':",
                   "if sys.argv[1]=='apply':\n        with open('close/ledger.csv','a') as f: f.write(chr(10))",
                   "transition")
