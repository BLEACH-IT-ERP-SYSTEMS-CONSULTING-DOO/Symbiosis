import csv
import io
import json
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from symbiosis import cron, database
from symbiosis.workspace import Workspace, safe_name


def example():
    return json.loads((Path(__file__).parents[1] / "examples" / "plan.json").read_text())


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ws = Workspace(self.root)
        self.plan = example()

    def upload(self, name, text):
        self.ws.upload(name, text.encode())
        source = {"kind": "file", "name": name}
        fields = self.ws.inspect(source)["fields"]
        self.plan = dict(
            source=source,
            fields=fields,
            format="csv",
            columns=[dict(source=n, target=n, op="text") for n in fields],
        )

    def test_materials(self):
        preview = self.ws.preview(self.plan)
        self.assertEqual(preview["valid"], 5)
        self.assertEqual(
            preview["sample"][0],
            ["000000000000001204", "Bearing 6204", "PCE", "0.106", "2026-01-31"],
        )
        for fmt in ("csv", "json", "jsonl"):
            self.plan["format"] = fmt
            result = self.ws.run("Test", self.plan, self.ws.preview(self.plan)["digest"])
            self.assertEqual(result["status"], "ready")
            output = (self.ws.outputs / result["filename"]).read_text(encoding="utf8")
            self.assertIn("Čelična", output)
            if fmt == "json":
                self.assertEqual(json.loads(output)[2]["weight"], "14.250")
            if fmt == "jsonl":
                self.assertEqual(len([json.loads(line) for line in output.splitlines()]), 5)

    def test_invalid_rows_block_the_entire_batch(self):
        self.plan["source"]["name"] = "checks.csv"
        result = self.ws.preview(self.plan)
        self.assertEqual(result["rejected"], 3)
        self.assertEqual(result["valid"], 1)
        self.assertEqual(self.ws.run("blocked", self.plan)["status"], "blocked")
        self.assertEqual(list(self.ws.outputs.iterdir()), [])

    def test_sqlite_staging_and_profile_registration(self):
        cfg = dict(conn_type="sqlite", name="staging", database=str(self.root / "missing.db"))
        self.assertFalse(self.ws.add_profile(cfg)["ok"])
        self.assertEqual(self.ws.catalog()["profiles"], [])
        self.plan["format"] = "sqlite"
        self.plan["columns"][0]["target"] = 'item "key"'
        run = self.ws.run("stage", self.plan)
        cfg["database"] = str(self.ws.outputs / run["filename"])
        self.assertTrue(self.ws.add_profile(cfg)["ok"])
        profile = self.ws.catalog()["profiles"][0]
        result = self.ws.inspect(dict(kind="database", id=profile["id"], table="records"))
        self.assertEqual(result["fields"][0], 'item "key"')
        self.assertEqual(result["sample"][0][0], "000000000000001204")

    def test_network_profile_uses_environment_not_stored_password(self):
        cfg = dict(
            conn_type="oracle",
            name="remote",
            password_env="SYMBIOSIS_DB_TEST",
            password="never-save",
        )
        with (
            patch.dict("os.environ", SYMBIOSIS_DB_TEST="runtime-secret"),
            patch.object(database, "probe", return_value={"ok": True}) as probe,
        ):
            self.ws.add_profile(cfg)
            self.assertEqual(probe.call_args.args[0]["password"], "runtime-secret")
        with self.ws.db() as db:
            saved = db.execute("select config from profiles").fetchone()[0]
        self.assertNotIn("runtime-secret", saved)
        self.assertNotIn("never-save", saved)

    def test_schema_drift_and_changed_content(self):
        self.upload("items.csv", "a,b\n1,2\n")
        confirmed = self.ws.preview(self.plan)["digest"]
        path = self.ws.inbox / "items.csv"
        for content, status in [("a,b\n1,3\n", "blocked"), ("b,a\n2,1\n", "failed")]:
            path.write_text(content)
            self.assertEqual(self.ws.run("drift", self.plan, confirmed)["status"], status)
        self.assertFalse(list(self.ws.outputs.iterdir()))

    def test_csv_bom_quoted_and_formula(self):
        self.upload("a.csv", '\ufeffcode;note;number\n001;"a;b\nc";-1.5\n002;=1+1;0\n')
        self.plan["spreadsheet"] = True
        self.assertEqual(self.ws.preview(self.plan)["risky"], 1)
        result = self.ws.run("safe", self.plan)
        rows = list(csv.reader(io.StringIO((self.ws.outputs / result["filename"]).read_text())))
        self.assertEqual(rows[1], ["001", "a;b\nc", "-1.5"])
        self.assertEqual(rows[2][1], "'=1+1")

    def test_composite_keys(self):
        self.upload("codes.tsv", "id\tplant\n01\tA\n01\tB\n01\tA\n\tC\n")
        for col in self.plan["columns"]:
            col["key"] = True
        result = self.ws.preview(self.plan)
        self.assertEqual([e["record"] for e in result["errors"]], [3, 4])

    def test_late_errors_and_bounded_diagnostics(self):
        self.upload("x.csv", "id,name\n" + "123,A\n" * 500 + "000\n" * 130)
        r = self.ws.preview(self.plan)
        self.assertEqual((r["total"], r["valid"], r["rejected"]), (630, 500, 130))
        self.assertEqual((len(r["errors"]), len(r["sample"])), (100, 5))

    def test_files_stay_inside_inbox(self):
        for value in (
            "a/../b.csv",
            "../data.csv",
            r"C:\tmp\a.csv",
            "a:stream.csv",
            "x.exe",
            "CON.csv",
            "lpt1.jsonl",
            ".env",
        ):
            with self.assertRaises(ValueError):
                safe_name(value)
        self.upload("ok.csv", "x\n1")
        self.assertNotEqual(self.ws.upload("ok.csv", b"x\n2"), "ok.csv")
        self.assertEqual((self.ws.inbox / "ok.csv").read_bytes(), b"x\n1")

    def test_json_integrity_and_precision(self):
        self.upload(
            "row.jsonl", '{"id":"001","value":12345678901234567890.30}\n{"value":2,"id":"002"}'
        )
        self.assertEqual(
            self.ws.preview(self.plan)["sample"][0], ["001", "12345678901234567890.30"]
        )
        for name, data in [
            ("bad.json", '[{"a":1,"a":2}]'),
            ("drift.jsonl", '{"a":1}\n{"b":2}'),
            ("nan.json", '[{"a":NaN}]'),
            ("nested.json", '[{"a":[1]}]'),
            ("bad.csv", "a,A\n1,2\n"),
        ]:
            with self.assertRaises(ValueError):
                self.upload(name, data)

    def test_schedule_restart_and_duplicate_content(self):
        key = self.ws.save(
            "Materials", self.plan, "* * * * *", self.ws.preview(self.plan)["digest"]
        )["id"]
        self.ws._scheduled(key, "2026-04-01T08:00")
        reopened = Workspace(self.root)
        reopened._scheduled(key, "2026-04-01T08:00")
        reopened._scheduled(key, "2026-04-01T08:01")
        reopened.toggle(key, False)
        reopened._scheduled(key, "2026-04-01T08:02")
        self.assertEqual([r["status"] for r in reopened.activity()["runs"]], ["skipped", "ready"])
        self.assertEqual(len(list(self.ws.outputs.iterdir())), 1)

    def test_sqlite_live_read_and_failed_probe(self):
        db = self.root / "stage #1.sqlite"
        cfg = dict(conn_type="sqlite", database=str(db))
        self.assertFalse(database.probe(cfg)["ok"])
        self.assertFalse(db.exists())
        db.write_text("bad db" * 100)
        self.assertFalse(database.probe(cfg)["ok"])
        db.unlink()
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE items (code TEXT)")
        con.execute("INSERT INTO items VALUES ('001')")
        con.commit()
        con.close()
        self.assertTrue(database.probe(cfg)["ok"])
        with database.cursor(cfg) as cur, self.assertRaises(sqlite3.OperationalError):
            cur.execute("DELETE FROM items")
        self.assertEqual(list(database.table_rows(cfg, "items")), [["code"], ("001",)])
        with self.assertRaises(database.SourceError):
            list(database.table_rows(cfg, "items; DROP TABLE items"))
        (self.root / "connections.csv").write_text(
            f"id,name,conn_type,database,username,password\n1,Demo,sqlite,{db},private-user,\n",
            encoding="utf-8",
        )
        self.assertNotIn("private-user", json.dumps(self.ws.catalog()))
        self.assertEqual(
            self.ws.inspect(dict(kind="database", id="1", table="items"))["sample"], [["001"]]
        )

    def test_sensitive_errors_are_not_returned(self):
        with patch.object(database, "connect", side_effect=Exception("secret-value")):
            result = database.probe({"conn_type": "postgresql"})
            self.assertFalse(result["ok"])
            self.assertNotIn("secret-value", str(result))

    def test_network_connections_require_certificate_verification(self):
        cfg = dict(username="a", password="p};q", host="db.test", database="erp")
        with patch.object(database, "driver") as get:
            module = get.return_value
            database.connect("postgresql", cfg)
            self.assertEqual(module.connect.call_args.kwargs["sslmode"], "verify-full")
            database.connect("oracle", cfg)
            self.assertEqual(module.connect.call_args.kwargs["protocol"], "tcps")
            self.assertTrue(module.connect.call_args.kwargs["ssl_server_dn_match"])
            database.connect("hana", cfg)
            self.assertTrue(module.connect.call_args.kwargs["sslValidateCertificate"])
            module.drivers.return_value = ["ODBC Driver 18 for SQL Server"]
            database.connect("mssql", cfg)
            dsn = module.connect.call_args.args[0]
            self.assertIn("TrustServerCertificate=no", dsn)
            self.assertIn("PWD={p}};q}", dsn)


class ClockTests(unittest.TestCase):
    def test_cron(self):
        monday = datetime(2026, 12, 14, 8)
        self.assertTrue(cron.matches("0 8 * * 1-5", monday))
        sunday = datetime(2026, 12, 13, 8)
        self.assertTrue(all(cron.matches(f"0 8 * * {n}", sunday) for n in [0, 7]))
        self.assertEqual(cron.next_time("0 8 * * 1-5", sunday), monday)
        self.assertTrue(cron.matches("0 8 15 * 1", monday))
        self.assertFalse(cron.due("* * * * *", monday.astimezone(timezone.utc).isoformat(), monday))
        for expr in ("0 24 * * *", "*/0 * * * *", "60 * * * *", "* * *", "* * * * 8", "0 0 31 2 *"):
            with self.assertRaises(ValueError):
                cron.next_time(expr, monday)
        self.assertEqual(cron.next_time("5-15/5 * * * *", monday), monday.replace(minute=5))

    def test_no_overlap_or_duplicate_in_one_minute(self):
        gate = cron.Dispatch()
        release = threading.Event()
        now = datetime(2026, 12, 14, 8)
        try:
            self.assertTrue(gate.start("job", now, release.wait, 3))
            self.assertFalse(gate.start("job", now, release.wait, 3))
            self.assertFalse(gate.start("job", now.replace(minute=1), release.wait, 3))
        finally:
            release.set()
