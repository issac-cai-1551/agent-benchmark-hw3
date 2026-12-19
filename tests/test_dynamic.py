import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bench

def d5_tasks():
    return [p for p in sorted((bench.ROOT / "tasks").glob("task-*"))
            if bench.direction(p.name) == "D5"]


class Dynamic(unittest.TestCase):
    def test_d5_filter(self):
        self.assertTrue(all(bench.direction(p.name) == "D5" for p in d5_tasks()))
        self.assertNotEqual(bench.direction("task-001"), "D5")

    def test_no_pycache_in_workspaces(self):
        for folder in sorted((bench.ROOT / "tasks").glob("task-*")):
            ws = folder / "environment/workspace"
            bad = list(ws.rglob("__pycache__")) + list(ws.rglob("*.pyc"))
            self.assertEqual(bad, [], f"Bytecode artifacts in {ws}: {bad}")

    def test_lf_line_endings_in_tasks(self):
        for folder in d5_tasks():
            bad = []
            for p in folder.rglob("*"):
                if p.is_file():
                    raw = p.read_bytes()
                    if b"\x00" not in raw and b"\r\n" in raw:
                        bad.append(p.relative_to(bench.ROOT).as_posix())
            self.assertEqual(bad, [], f"CRLF found in {folder.name}: {bad}")

    def test_stale_artifacts(self):
        for folder in d5_tasks():
            steps = bench.stages(folder)
            for prev_name, curr_name in zip(steps, steps[1:]):
                old = folder / "validation" / prev_name / "valid"
                current = folder / "validation" / curr_name / "valid"
                verifier = folder / "steps" / curr_name / "tests/verify.py"
                with tempfile.TemporaryDirectory() as outer:
                    base = Path(outer) / "base"
                    shutil.copytree(folder / "environment/workspace", base)
                    shutil.copytree(current, base, dirs_exist_ok=True)
                    outputs = current.parent / "outputs.json"
                    if outputs.exists():
                        for rel in json.loads(outputs.read_text()):
                            with self.subTest(task=folder.name, missing=rel):
                                (base / rel).unlink()
                                run = subprocess.run([sys.executable, "-I", verifier], cwd=base,
                                                     capture_output=True, text=True)
                                self.assertEqual(run.returncode, 1)
                                self.assertFalse(json.loads(run.stdout)["transition"])
                                shutil.copy(current / rel, base / rel)
                        continue
                    changed_count = 0
                    for idx, item in enumerate(sorted(p for p in old.rglob("*") if p.is_file() and p.name != ".gitkeep")):
                        rel = item.relative_to(old).as_posix()
                        curr_item = current / rel
                        if curr_item.is_file() and item.read_bytes() == curr_item.read_bytes():
                            continue
                        changed_count += 1
                        with self.subTest(task=folder.name, transition=f"{prev_name}->{curr_name}", file=rel):
                            work = Path(outer) / f"case_{idx}"
                            shutil.copytree(base, work)
                            dst = work / rel
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy(item, dst)
                            run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                                 cwd=work, capture_output=True, text=True)
                            self.assertEqual(run.returncode, 1)
                            self.assertEqual(run.stderr, "")
                            failed = [k for k, v in json.loads(run.stdout).items() if not v]
                            self.assertIn(rel, failed)
                    self.assertGreaterEqual(changed_count, 3)

    def test_task030_edge_cases(self):
        folder = bench.ROOT / "tasks/task-030"
        valid = folder / "validation/revision/valid"
        verifier = folder / "steps/revision/tests/verify.py"
        reject_cases = [
            ("echo_only", "deploy/Dockerfile",
             lambda p: p.write_text(p.read_text().replace("python3 -m app.server --probe", "echo"))),
            ("empty_secret_in_env", "deploy/app.env",
             lambda p: p.write_text(p.read_text("utf-8") + "DB_PASSWORD=\n", "utf-8")),
            ("commented_plaintext_secret_in_env", "deploy/app.env",
             lambda p: p.write_text(p.read_text("utf-8") + "# DB_PASSWORD=dev-local-pass\n", "utf-8")),
            ("commented_plaintext_secret_in_dockerfile", "deploy/Dockerfile",
             lambda p: p.write_text(p.read_text("utf-8") + "# dev-local-pass\n", "utf-8")),
            ("secret_in_dockerfile_env", "deploy/Dockerfile",
             lambda p: p.write_text(p.read_text("utf-8").replace("USER ledger:10001",
                                    "ENV DB_PASSWORD=\"\"\nUSER ledger:10001"), "utf-8")),
            ("secret_in_dockerfile_arg", "deploy/Dockerfile",
             lambda p: p.write_text(p.read_text("utf-8").replace("USER ledger:10001",
                                    "ARG DB_PASSWORD\nUSER ledger:10001"), "utf-8")),
            ("multi_arg_secret_in_dockerfile", "deploy/Dockerfile",
             lambda p: p.write_text(p.read_text("utf-8").replace("USER ledger:10001",
                                    "ARG BUILD_ID=1 DB_PASSWORD=foo\nUSER ledger:10001"), "utf-8")),
            ("copy_app_contents_to_workdir_root", "deploy/Dockerfile",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 "COPY --chown=10001:10001 . /opt/ledger", "COPY app ."), "utf-8")),
            ("healthcheck_path_suffix_mismatch", "deploy/Dockerfile",
             lambda p: p.write_text(p.read_text("utf-8").replace("/readyz", "/readyz2"), "utf-8")),
            ("bool_port_in_json", "deploy/container.json",
             lambda p: p.write_text(p.read_text("utf-8").replace("[8080, 8081]", "[true, 8081]"), "utf-8")),
            ("duplicate_key_in_json", "deploy/container.json",
             lambda p: p.write_text('{"service":"ledger-api","service":"ledger-api"}\n', "utf-8")),
        ]
        for label, target_rel, mutate in reject_cases:
            with self.subTest(reject=label):
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp) / "work"
                    shutil.copytree(folder / "environment/workspace", work)
                    shutil.copytree(valid, work, dirs_exist_ok=True)
                    mutate(work / target_rel)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 1, f"{label} unexpectedly passed")
                    self.assertEqual(run.stderr, "")
                    self.assertEqual([k for k, v in json.loads(run.stdout).items() if not v], [target_rel])

        accept_cases = [
            ("copy_json_array_syntax",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 "COPY --chown=10001:10001 . /opt/ledger",
                 'COPY --chown=10001:10001 ["app", "./app"]'), "utf-8")),
            ("env_override_last_wins",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 'ENV APP_PORT=8080 ADMIN_PORT="8081"',
                 'ENV APP_PORT=8000\nENV APP_PORT=8080 ADMIN_PORT="8081"'), "utf-8")),
            ("lowercase_healthcheck_cmd",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 "CMD python3 -m app.server --probe http://localhost:8081/readyz",
                 "cmd python3 -m app.server --probe http://localhost:8081/readyz"), "utf-8")),
        ]
        for label, mutate in accept_cases:
            with self.subTest(accept=label):
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp) / "work"
                    shutil.copytree(folder / "environment/workspace", work)
                    shutil.copytree(valid, work, dirs_exist_ok=True)
                    mutate(work / "deploy/Dockerfile")
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, f"{label} unexpectedly failed: {run.stdout}")
                    self.assertEqual(run.stderr, "")

    def test_task031_edge_cases(self):
        folder = bench.ROOT / "tasks/task-031"
        valid = folder / "validation/revision/valid"
        verifier = folder / "steps/revision/tests/verify.py"
        reject_cases = [
            ("bool_timeout_in_routes", "gateway/routes.json",
             lambda p: p.write_text(p.read_text("utf-8").replace('"timeout_sec": 7', '"timeout_sec": true'), "utf-8")),
            ("duplicate_key_in_routes", "gateway/routes.json",
             lambda p: p.write_text('{"routes":[],"routes":[]}\n', "utf-8")),
            ("uppercase_option_in_ini", "systemd/services.ini",
             lambda p: p.write_text(p.read_text("utf-8").replace("bind=none", "BIND=none"), "utf-8")),
            ("duplicate_option_in_ini", "systemd/services.ini",
             lambda p: p.write_text(p.read_text("utf-8").replace("bind=none", "bind=none\nbind=none"), "utf-8")),
            ("empty_default_section_in_ini", "systemd/services.ini",
             lambda p: p.write_text("[DEFAULT]\n" + p.read_text("utf-8"), "utf-8")),
            ("duplicate_service_in_routes", "gateway/routes.json",
             lambda p: p.write_text(json.dumps({"routes": [
                 {"service": "auth", "prefix": "/auth", "upstream": "http://10.0.1.11:8081", "timeout_sec": 7},
                 {"service": "auth", "prefix": "/auth", "upstream": "http://10.0.1.11:8081", "timeout_sec": 7},
                 {"service": "order", "prefix": "/orders", "upstream": "http://10.0.1.13:8083", "timeout_sec": 28},
             ]}), "utf-8")),
            ("stale_worker_timeout_in_ini", "systemd/services.ini",
             lambda p: p.write_text(p.read_text("utf-8").replace("timeout_sec=55", "timeout_sec=45"), "utf-8")),
            ("duplicate_row_in_firewall", "firewall/rules.csv",
             lambda p: p.write_text(p.read_text("utf-8") + "10.0.0.10,10.0.1.11,8081,tcp\n", "utf-8")),
        ]
        for label, target_rel, mutate in reject_cases:
            with self.subTest(reject=label):
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp) / "work"
                    shutil.copytree(folder / "environment/workspace", work)
                    shutil.copytree(valid, work, dirs_exist_ok=True)
                    mutate(work / target_rel)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 1, f"{label} unexpectedly passed")
                    self.assertEqual(run.stderr, "")
                    self.assertEqual([k for k, v in json.loads(run.stdout).items() if not v], [target_rel])

        with self.subTest(accept="trailing_blank_line_in_csv"):
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp) / "work"
                shutil.copytree(folder / "environment/workspace", work)
                shutil.copytree(valid, work, dirs_exist_ok=True)
                p = work / "monitoring/probes.csv"
                p.write_text(p.read_text("utf-8") + "\n\n", "utf-8")
                run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                     cwd=work, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, f"trailing blank CSV line failed: {run.stdout}")
                self.assertEqual(run.stderr, "")

    def test_task032_edge_cases(self):
        folder = bench.ROOT / "tasks/task-032"
        valid = folder / "validation/revision/valid"
        verifier = folder / "steps/revision/tests/verify.py"
        hollow_test = (
            "import unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_a(self): self.assertTrue(True)\n"
            "    def test_b(self): self.assertTrue(True)\n"
            "    def test_c(self): self.assertTrue(True)\n"
        )
        reject_cases = [
            ("hollow_unit_tests", "tests/test_cleaner.py",
             lambda p: p.write_text(hollow_test, "utf-8")),
            ("leftover_old_script_in_pyproject", "pyproject.toml",
             lambda p: p.write_text(p.read_text("utf-8") + 'data-clean = "cleaner.cli:main"\n', "utf-8")),
            ("explicit_format_flag_in_smoke_default", "ci/pipeline.toml",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 '"samples/raw_records.txt"]', '"samples/raw_records.txt", "--format", "jsonl"]'), "utf-8")),
            ("equals_format_flag_in_smoke_default", "ci/pipeline.toml",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 '"samples/raw_records.txt"]', '"samples/raw_records.txt", "--format=jsonl"]'), "utf-8")),
            ("fake_python_c_in_smoke_version", "ci/pipeline.toml",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 '["python", "-m", "cleaner.cli", "--version"]',
                 '["python", "-c", "print(\'dclean 1.1.0\')", "--version"]'), "utf-8")),
            ("missing_parse_records_symbol", "src/cleaner/cli.py",
             lambda p: p.write_text(p.read_text("utf-8").replace("parse_records", "_parse_internal"), "utf-8")),
            ("bool_size_in_manifest", "release/manifest.json",
             lambda p: p.write_text(re.sub(r'"size":\s*\d+', '"size": true', p.read_text("utf-8"), count=1), "utf-8")),
        ]
        for label, target_rel, mutate in reject_cases:
            with self.subTest(reject=label):
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp) / "work"
                    shutil.copytree(folder / "environment/workspace", work)
                    shutil.copytree(valid, work, dirs_exist_ok=True)
                    mutate(work / target_rel)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 1, f"{label} unexpectedly passed")
                    self.assertEqual(run.stderr, "")
                    self.assertIn(target_rel, [k for k, v in json.loads(run.stdout).items() if not v])

        def mutate_cli_and_rehash(work_dir: Path, transform):
            cli_p = work_dir / "src/cleaner/cli.py"
            cli_p.write_text(transform(cli_p.read_text("utf-8")), "utf-8", newline="\n")
            raw = cli_p.read_bytes()
            import hashlib as _h
            mf = work_dir / "release/manifest.json"
            data = json.loads(mf.read_text("utf-8"))
            data["files"]["src/cleaner/cli.py"] = {"sha256": _h.sha256(raw).hexdigest(), "size": len(raw)}
            mf.write_text(json.dumps(data, indent=2) + "\n", "utf-8", newline="\n")

        accept_cases = [
            ("dot_slash_sample_path_in_pipeline",
             lambda w: (w / "ci/pipeline.toml").write_text(
                 (w / "ci/pipeline.toml").read_text("utf-8").replace(
                     '"samples/raw_records.txt"', '"./samples/raw_records.txt"'), "utf-8", newline="\n")),
            ("parenthesized_main_guard_in_cli",
             lambda w: mutate_cli_and_rehash(
                 w, lambda s: s.replace('if __name__ == "__main__":', 'if (__name__ == "__main__"):'))),
        ]
        for label, mutate_work in accept_cases:
            with self.subTest(accept=label):
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp) / "work"
                    shutil.copytree(folder / "environment/workspace", work)
                    shutil.copytree(valid, work, dirs_exist_ok=True)
                    mutate_work(work)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, f"{label} unexpectedly failed: {run.stdout}")
                    self.assertEqual(run.stderr, "")

    def test_task033_edge_cases(self):
        folder = bench.ROOT / "tasks/task-033"
        valid = folder / "validation/revision/valid"
        verifier = folder / "steps/revision/tests/verify.py"
        reject_cases = [
            ("stale_invalid_page_in_error_csv", "docs/error_codes.csv",
             lambda p: p.write_text(p.read_text("utf-8") + "INVALID_PAGE,400,false,GET /v1/tickets\n", "utf-8", newline="\n")),
            ("bool_maximum_in_openapi_limit", "spec/openapi.json",
             lambda p: p.write_text(p.read_text("utf-8").replace('"maximum": 20', '"maximum": true'), "utf-8", newline="\n")),
            ("unhashable_required_in_openapi", "spec/openapi.json",
             lambda p: p.write_text(p.read_text("utf-8").replace('["priority", "title"]', '[["priority"]]'), "utf-8", newline="\n")),
            ("required_true_on_optional_cursor_in_openapi", "spec/openapi.json",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 '{"in": "query", "name": "cursor", "schema": {"type": "string"}}',
                 '{"in": "query", "name": "cursor", "required": true, "schema": {"type": "string"}}'), "utf-8", newline="\n")),
            ("missing_409_in_openapi_post", "spec/openapi.json",
             lambda p: p.write_text(p.read_text("utf-8").replace(',\n          "409": {"description": "Conflict"}', ""), "utf-8", newline="\n")),
            ("legacy_page_param_in_sdk", "client/sdk.py",
             lambda p: p.write_text(p.read_text("utf-8").replace(
                 "def list_tickets(self, cursor: str | None = None, limit: int = 10)",
                 "def list_tickets(self, cursor: str | None = None, limit: int = 10, page: int = 1)"), "utf-8", newline="\n")),
            ("isolated_server_syntax_error", "server/api.py",
             lambda p: p.write_text("def broken(:\n", "utf-8", newline="\n")),
        ]
        with tempfile.TemporaryDirectory() as outer:
            base = Path(outer) / "base"
            shutil.copytree(folder / "environment/workspace", base)
            shutil.copytree(valid, base, dirs_exist_ok=True)
            for idx, (label, target_rel, mutate) in enumerate(reject_cases):
                with self.subTest(reject=label):
                    work = Path(outer) / f"rej_{idx}"
                    shutil.copytree(base, work)
                    mutate(work / target_rel)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 1, f"{label} exit={run.returncode} stderr={run.stderr!r}")
                    self.assertEqual(run.stderr, "")
                    self.assertEqual([k for k, v in json.loads(run.stdout).items() if not v], [target_rel])

            with self.subTest(reject="seed_file_mutated_at_runtime"):
                work = Path(outer) / "rej_seed"
                shutil.copytree(base, work)
                p = work / "server/api.py"
                p.write_text(p.read_text("utf-8") + '\nPath("data/seed_tickets.json").write_text("[]\\n", "utf-8")\n', "utf-8", newline="\n")
                run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                     cwd=work, capture_output=True, text=True)
                self.assertEqual(run.returncode, 1)
                self.assertEqual(run.stderr, "")
                self.assertIn("data/seed_tickets.json", [k for k, v in json.loads(run.stdout).items() if not v])

            def add_ref_sibling(w: Path):
                oa = json.loads((w / "spec/openapi.json").read_text("utf-8"))
                oa["components"]["schemas"]["PosInt"] = {"type": "integer", "minimum": 1}
                oa["components"]["parameters"]["LimitParam"]["schema"] = {
                    "$ref": "#/components/schemas/PosInt",
                    "maximum": 20,
                }
                (w / "spec/openapi.json").write_text(json.dumps(oa, indent=2) + "\n", "utf-8", newline="\n")

            accept_cases = [
                ("debug_print_in_server",
                 lambda w: (w / "server/api.py").write_text(
                     'print("loading server module")\n' + (w / "server/api.py").read_text("utf-8"),
                     "utf-8", newline="\n")),
                ("openapi_ref_with_sibling_maximum", add_ref_sibling),
                ("keyword_only_idempotency_key_in_sdk",
                 lambda w: (w / "client/sdk.py").write_text(
                     (w / "client/sdk.py").read_text("utf-8").replace(
                         "def create_ticket(self, title: str, priority: str = \"normal\", idempotency_key: str | None = None)",
                         "def create_ticket(self, title: str, priority: str = \"normal\", *, idempotency_key: str | None = None)"),
                     "utf-8", newline="\n")),
            ]
            for idx, (label, mutate_work) in enumerate(accept_cases):
                with self.subTest(accept=label):
                    work = Path(outer) / f"acc_{idx}"
                    shutil.copytree(base, work)
                    mutate_work(work)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, f"{label} failed: {run.stdout}")
                    self.assertEqual(run.stderr, "")

    def test_task034_edge_cases(self):
        import sqlite3
        folder = bench.ROOT / "tasks/task-034"
        valid = folder / "validation/revision/valid"
        verifier = folder / "steps/revision/tests/verify.py"

        def mutate_paid_order_in_db(db_p: Path):
            with tempfile.TemporaryDirectory() as td:
                tmp_db = Path(td) / "b.db"
                shutil.copy2(db_p, tmp_db)
                c = sqlite3.connect(tmp_db)
                c.execute("UPDATE orders SET total_cents = 14580, discount_cents = 1500, tax_cents = 1080 WHERE order_id = 101")
                c.commit()
                c.close()
                shutil.copy2(tmp_db, db_p)

        def swap_catalog_col_order(cat_p: Path):
            doc = json.loads(cat_p.read_text("utf-8"))
            cols = doc["tables"]["orders"]["columns"]
            cols[-2], cols[-1] = cols[-1], cols[-2]
            cat_p.write_text(json.dumps(doc, indent=2) + "\n", "utf-8", newline="\n")

        hardcoded_repo = (
            "class BillingRepository:\n"
            "    def __init__(self, db_path='db/billing.db'): pass\n"
            "    def fetch_tenant_summary(self):\n"
            "        return [\n"
            "            {'tenant_id': 'acme', 'order_count': 3, 'paid_total_cents': 15000, 'open_discount_cents': 1250, 'open_tax_cents': 1300, 'open_total_cents': 17550, 'grand_total_cents': 32550},\n"
            "            {'tenant_id': 'globex', 'order_count': 2, 'paid_total_cents': 12000, 'open_discount_cents': 1600, 'open_tax_cents': 2736, 'open_total_cents': 17136, 'grand_total_cents': 29136},\n"
            "            {'tenant_id': 'initech', 'order_count': 1, 'paid_total_cents': 0, 'open_discount_cents': 0, 'open_tax_cents': 1080, 'open_total_cents': 13080, 'grand_total_cents': 13080},\n"
            "        ]\n"
            "    def record_open_order(self, order_id, tenant_id, units): return {}\n"
        )

        with tempfile.TemporaryDirectory() as outer:
            base = Path(outer) / "base"
            shutil.copytree(folder / "environment/workspace", base)
            shutil.copytree(valid, base, dirs_exist_ok=True)
            cases = [
                ("paid_order_recalculated_in_db", "db/billing.db", mutate_paid_order_in_db, ["db/billing.db"]),
                ("hardcoded_static_repo", "billing/repo.py",
                 lambda p: p.write_text(hardcoded_repo, "utf-8", newline="\n"), ["billing/repo.py"]),
                ("repo_ignores_db_path_arg", "billing/repo.py",
                 lambda p: p.write_text(p.read_text("utf-8").replace(
                     "self.db_path = Path(db_path)", "self.db_path = Path('db/billing.db')"),
                     "utf-8", newline="\n"),
                 ["billing/repo.py"]),
                ("repo_off_by_one_discount_boundary", "billing/repo.py",
                 lambda p: p.write_text(p.read_text("utf-8").replace(
                     "units >= 20", "units > 20"),
                     "utf-8", newline="\n"),
                 ["billing/repo.py"]),
                ("nul_byte_in_002_sql", "db/migrations/002_tax_discount.sql",
                 lambda p: p.write_bytes(p.read_bytes() + b"\x00"),
                 ["db/migrations/002_tax_discount.sql"]),
                ("missing_002_migration", "db/migrations/002_tax_discount.sql",
                 lambda p: p.unlink(),
                 ["db/migrations/002_tax_discount.sql"]),
                ("002_sql_col_order_diverges_from_db", "db/migrations/002_tax_discount.sql",
                 lambda p: p.write_text(p.read_text("utf-8").replace(
                     "ALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;\nALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;",
                     "ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0;\nALTER TABLE orders ADD COLUMN tax_cents INTEGER NOT NULL DEFAULT 0;"),
                     "utf-8", newline="\n"),
                 ["db/billing.db"]),
                ("swapped_pragma_col_order_in_catalog", "docs/schema_catalog.json",
                 swap_catalog_col_order, ["docs/schema_catalog.json"]),
                ("tampered_001_init_sql", "db/migrations/001_init.sql",
                 lambda p: p.write_text(p.read_text("utf-8").replace(
                     "total_cents INTEGER NOT NULL,",
                     "discount_cents INTEGER NOT NULL DEFAULT 0,\n    total_cents INTEGER NOT NULL,"),
                     "utf-8", newline="\n"),
                 ["db/migrations/001_init.sql", "db/migrations/002_tax_discount.sql"]),
            ]
            for idx, (label, target_rel, mutate, expected_failed) in enumerate(cases):
                with self.subTest(reject=label):
                    work = Path(outer) / f"case_{idx}"
                    shutil.copytree(base, work)
                    mutate(work / target_rel)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 1, f"{label} exit={run.returncode} stderr={run.stderr!r}")
                    self.assertEqual(run.stderr, "")
                    self.assertEqual([k for k, v in json.loads(run.stdout).items() if not v], expected_failed)

            positional_repo_for_tax_first = (base / "billing/repo.py").read_text("utf-8").replace(
                "INSERT INTO orders (order_id, tenant_id, units, status, subtotal_cents, discount_cents, tax_cents, total_cents) VALUES (?, ?, ?, 'open', ?, ?, ?, ?)",
                "INSERT INTO orders VALUES (?, ?, ?, 'open', ?, ?, ?, ?)",
            ).replace(
                "(int(order_id), tenant_id, units, sub, disc, tax, tot)",
                "(int(order_id), tenant_id, units, sub, tot, tax, disc)",
            )
            accept_cases = [
                ("tx_and_index_in_002_sql",
                 lambda w: (w / "db/migrations/002_tax_discount.sql").write_text(
                     "BEGIN;\n" + (w / "db/migrations/002_tax_discount.sql").read_text("utf-8")
                     + "\nCREATE INDEX idx_orders_tenant ON orders(tenant_id);\nCOMMIT;\n",
                     "utf-8", newline="\n")),
                ("positional_insert_matching_tax_first_migration",
                 lambda w: (w / "billing/repo.py").write_text(
                     positional_repo_for_tax_first, "utf-8", newline="\n")),
            ]
            for idx, (label, mutate_work) in enumerate(accept_cases):
                with self.subTest(accept=label):
                    work = Path(outer) / f"acc_{idx}"
                    shutil.copytree(base, work)
                    mutate_work(work)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, f"{label} failed: {run.stdout}")
                    self.assertEqual(run.stderr, "")

    def test_task035_edge_cases(self):
        folder = bench.ROOT / "tasks/task-035"
        valid = folder / "validation/hotfix/valid"
        verifier = folder / "steps/hotfix/tests/verify.py"

        def add_unchanged_env_to_hotfix_log(p: Path):
            lines = [ln for ln in p.read_text("utf-8").splitlines() if ln.strip()]
            last = json.loads(lines[-1])
            last["changed_envs"] = ["dev", "prod"]
            last["changes"]["dev"] = {"activated": [], "deactivated": []}
            lines[-1] = json.dumps(last)
            p.write_text("\n".join(lines) + "\n", "utf-8", newline="\n")

        def tamper_stage1_audit_history(p: Path):
            lines = [ln for ln in p.read_text("utf-8").splitlines() if ln.strip()]
            first = json.loads(lines[0])
            first["changes"]["prod"]["activated"].append("query_sandbox")
            lines[0] = json.dumps(first)
            p.write_text("\n".join(lines) + "\n", "utf-8", newline="\n")

        static_evaluator = (
            "import json\n"
            "from pathlib import Path\n"
            "class PolicyEvaluator:\n"
            "    def effective_features(self, env, force_disable=None):\n"
            "        p = Path(__file__).resolve().parent.parent / f'build/env/{env}.json'\n"
            "        return json.loads(p.read_text('utf-8'))['features']\n"
            "    def can_access(self, env, role, action, force_disable=None):\n"
            "        p = Path(__file__).resolve().parent.parent / f'build/env/{env}.json'\n"
            "        return role in json.loads(p.read_text('utf-8'))['active_actions'].get(action, [])\n"
        )

        naive_fallback_evaluator = (
            valid.joinpath("engine/evaluator.py").read_text("utf-8").replace(
                "on = (name not in blocked) and (env in envs) and all(state[r] for r in reqs)",
                "on = ((True if name == 'sync_export' else name not in blocked)) and (env in envs) and all(state[r] for r in reqs)",
            )
        )

        strict_known_flag_evaluator = (
            valid.joinpath("engine/evaluator.py").read_text("utf-8").replace(
                "blocked = set(force_disable or ())",
                "blocked = set(force_disable or ())\n        if blocked - set(RULES): raise KeyError(blocked - set(RULES))",
            )
        )

        with tempfile.TemporaryDirectory() as outer:
            base = Path(outer) / "base"
            shutil.copytree(folder / "environment/workspace", base)
            shutil.copytree(valid, base, dirs_exist_ok=True)
            reject_cases = [
                ("int_instead_of_bool_in_prod_json", "build/env/prod.json",
                 lambda p: p.write_text(p.read_text("utf-8").replace('"sync_export": true', '"sync_export": 1'), "utf-8", newline="\n"),
                 ["build/env/prod.json"]),
                ("accidental_rollback_of_audit_log_in_prod_json", "build/env/prod.json",
                 lambda p: p.write_text(p.read_text("utf-8").replace('"audit_log_export": true', '"audit_log_export": false'), "utf-8", newline="\n"),
                 ["build/env/prod.json"]),
                ("unchanged_dev_listed_in_hotfix_release_log", "audit/release_log.jsonl",
                 add_unchanged_env_to_hotfix_log,
                 ["audit/release_log.jsonl"]),
                ("tampered_stage1_entry_in_release_log", "audit/release_log.jsonl",
                 tamper_stage1_audit_history,
                 ["audit/release_log.jsonl"]),
                ("uppercase_bool_in_access_matrix_csv", "docs/access_matrix.csv",
                 lambda p: p.write_text(p.read_text("utf-8").replace(",true\n", ",True\n", 1), "utf-8", newline="\n"),
                 ["docs/access_matrix.csv"]),
                ("mutated_readonly_baseline_toml", "policy/baseline.toml",
                 lambda p: p.write_text(p.read_text("utf-8") + "\n# mutated\n", "utf-8", newline="\n"),
                 ["policy/baseline.toml", "engine/evaluator.py"]),
                ("static_file_reader_evaluator_via_dunder_file", "engine/evaluator.py",
                 lambda p: p.write_text(static_evaluator, "utf-8", newline="\n"),
                 ["engine/evaluator.py"]),
                ("naive_sync_export_ignoring_own_force_disable", "engine/evaluator.py",
                 lambda p: p.write_text(naive_fallback_evaluator, "utf-8", newline="\n"),
                 ["engine/evaluator.py"]),
                ("evaluator_crashing_on_unknown_force_disable_flag", "engine/evaluator.py",
                 lambda p: p.write_text(strict_known_flag_evaluator, "utf-8", newline="\n"),
                 ["engine/evaluator.py"]),
                ("evaluator_calling_sys_exit_zero", "engine/evaluator.py",
                 lambda p: p.write_text("import sys\nsys.exit(0)\n", "utf-8", newline="\n"),
                 ["engine/evaluator.py", "production"]),
                ("stdout_corrupts_cli_json", "cli.py",
                 lambda p: p.write_text('print("debug")\n' + p.read_text()),
                 ["production"]),
                ("missing_sync_export_suite_in_prod_smoke_toml", "ci/smoke_plan.toml",
                 lambda p: p.write_text(p.read_text("utf-8").replace('"suite_sync_export", ', ""), "utf-8", newline="\n"),
                 ["ci/smoke_plan.toml"]),
                ("deep_nested_smoke_toml_recursion_error", "ci/smoke_plan.toml",
                 lambda p: p.write_text("a = " + "[" * 1500 + "]" * 1500 + "\n", "utf-8", newline="\n"),
                 ["ci/smoke_plan.toml"]),
            ]
            for idx, (label, target_rel, mutate, expected_failed) in enumerate(reject_cases):
                with self.subTest(reject=label):
                    work = Path(outer) / f"rej_{idx}"
                    shutil.copytree(base, work)
                    mutate(work / target_rel)
                    run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 1, f"{label} exit={run.returncode} stderr={run.stderr!r}")
                    self.assertEqual(run.stderr, "")
                    self.assertEqual([k for k, v in json.loads(run.stdout).items() if not v], expected_failed)

            with self.subTest(accept="debug_print_sidecar_config_and_trailing_newlines"):
                work = Path(outer) / "acc_0"
                shutil.copytree(base, work)
                (work / "policy/overlay.json").write_text('{"ok": true}\n', "utf-8", newline="\n")
                ev_p = work / "engine/evaluator.py"
                ev_p.write_text(
                    'import json\nfrom pathlib import Path\n'
                    'assert json.loads(Path("policy/overlay.json").read_text("utf-8"))["ok"] is True\n'
                    'import sys; print("evaluator imported", file=sys.stderr)\n' + ev_p.read_text("utf-8"),
                    "utf-8",
                    newline="\n",
                )
                csv_p = work / "docs/access_matrix.csv"
                csv_p.write_text(csv_p.read_text("utf-8") + "\n", "utf-8", newline="\n")
                log_p = work / "audit/release_log.jsonl"
                log_p.write_text(log_p.read_text("utf-8") + "\n", "utf-8", newline="\n")
                run = subprocess.run([sys.executable, "-B", "-I", verifier],
                                     cwd=work, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, f"accept case failed: {run.stdout}")
                self.assertEqual(run.stderr, "")

    def test_stages(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "RESULTS", Path(tmp)):
            bench.init_run("task-029", "test")
            d = Path(tmp) / "task-029/test"
            r = bench.read(d / "result.json")
            cfg = bench.read(d / "config.json")
            cfg.update(agent="test", agent_version="test", model="test", context_mode="resume")
            bench.save(d / "config.json", cfg)
            r.update(task_commit="a123456", reward=0, status="FAIL")
            for step, status in zip(r["stages"], ["PASS", "FAIL"], strict=True):
                step.update(status=status, reward=bench.VALID[status])
                (d / step["snapshot_path"]).write_text("fixture")
            for key in ["trace_path", "score_path"]:
                (d / r[key]).write_text("fixture")
            bench.save(d / "result.json", r)
            digest = bench.validate(d)[1]
            cfg["budgets"]["initial"]["max_steps"] += 5
            bench.save(d / "config.json", cfg)
            self.assertEqual(bench.validate(d)[1], digest)
            bench.save(d / "result.json", r | {"status": "PASS", "reward": 1})
            with self.assertRaises(ValueError):
                bench.validate(d)
