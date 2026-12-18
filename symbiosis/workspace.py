"""Local workspace for reusable mappings, job claims and published files."""

from contextlib import closing, contextmanager
import csv
from datetime import datetime
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import tempfile
import threading
import uuid

from . import bundles, conversion, cron, database, erp

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FORMATS = {".csv", ".tsv", ".txt", ".json", ".jsonl", ".ndjson"}
PRESETS = {
    "SAP ECC → Infor · Item": dict(
        MATNR="item",
        MAKTX="description",
        MEINS="uom",
        MATKL="item_group",
        NTGEW="weight",
        MTART="item_type",
        ERSDA="created",
    ),
    "SAP ECC → Oracle · Item": dict(
        MATNR="ITEM_NUMBER",
        MAKTX="DESCRIPTION",
        MEINS="PRIMARY_UOM_CODE",
        NTGEW="UNIT_WEIGHT",
        MATKL="ITEM_CLASS",
    ),
    "SAP ECC → ARAS · Part": dict(
        MATNR="item_number", MAKTX="name", MEINS="unit_of_measure", MTART="sap_material_type"
    ),
    "SAP ECC · Supplier": dict(
        LIFNR="supplier_id",
        NAME1="name",
        LAND1="country",
        ORT01="city",
        PSTLZ="postal_code",
        STCEG="tax_id",
    ),
}


def reserved_filename(name):
    # Keep files portable even when a workspace starts on Linux.
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()


def safe_name(name):
    if (
        not isinstance(name, str)
        or not 1 <= len(name) <= 170
        or not re.fullmatch(r"[\w ()+.,-]+", name)
        or name.startswith(".")
        or Path(name).suffix.lower() not in FORMATS
        or reserved_filename(name)
    ):
        raise ValueError("Choose a CSV, TSV, JSON or JSONL file with a simple filename")
    return name


def records(path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, strict=True))


def public_error(exc):
    if isinstance(exc, UnicodeError):
        return "Check the file encoding"
    if isinstance(exc, (ValueError, csv.Error)):
        return str(exc)[:250]
    if isinstance(exc, (KeyError, TypeError, AttributeError, IndexError)):
        return "Invalid request or mapping"
    if isinstance(exc, OSError):
        return "File unavailable. Check permissions and free disk space."
    return "Operation failed. Check input and workspace."


class Workspace:
    def __init__(self, data, legacy=None):
        self.data = Path(data).resolve()
        self.legacy = legacy
        self.home = self.data / "studio"
        self.inbox = self.home / "inbox"
        self.outputs = self.home / "exports"
        for folder in (self.inbox, self.outputs):
            folder.mkdir(exist_ok=True, parents=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                  id TEXT PRIMARY KEY, name TEXT NOT NULL, plan TEXT NOT NULL,
                  cron TEXT NOT NULL, enabled INTEGER NOT NULL, last_slot TEXT
                );
                CREATE TABLE IF NOT EXISTS runs (
                  id TEXT PRIMARY KEY, stamp TEXT NOT NULL, name TEXT NOT NULL,
                  status TEXT NOT NULL, total INTEGER, note TEXT, filename TEXT,
                  job TEXT, digest TEXT
                );
                CREATE INDEX IF NOT EXISTS by_job ON runs(job, status);
                CREATE TABLE IF NOT EXISTS profiles (
                  id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                  config TEXT NOT NULL
                );
            """)
        self.dispatch = cron.Dispatch()
        self.publication = threading.Lock()

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.home / "state.sqlite", timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def profiles(self):
        with self.db() as db:
            local = [json.loads(row["config"]) for row in db.execute("SELECT config FROM profiles")]
        return local + records(self.data / "connections.csv")

    def add_profile(self, fields):
        """Persist only a verified endpoint. Never store the login secret in Studio."""
        keys = ("name", "conn_type", "host", "port", "database", "username", "password_env")
        cfg = {key: fields.get(key, "").strip() for key in keys}
        if not cfg["name"] or len(cfg["name"]) > 80 or cfg["conn_type"] not in database.DRIVERS:
            raise ValueError("Invalid connection name or type")
        if cfg["conn_type"] == "sqlite":
            if not Path(cfg["database"]).is_absolute():
                raise ValueError("Enter the absolute path to a SQLite database")
            cfg = {k: cfg[k] for k in ("name", "conn_type", "database")}
        elif not re.fullmatch("SYMBIOSIS_DB_[A-Z0-9_]+", cfg["password_env"]):
            raise ValueError("Use an environment variable beginning with SYMBIOSIS_DB_")
        cfg["id"] = "studio-" + uuid.uuid4().hex
        check = database.probe(self._resolved(cfg))
        if not check["ok"]:
            return check
        with self.db() as db:
            try:
                db.execute(
                    "INSERT INTO profiles VALUES (?,?,?)",
                    (cfg["id"], cfg["name"], conversion.encoded(cfg)),
                )
            except sqlite3.IntegrityError:
                raise ValueError("A connection with this name already exists") from None
        return check

    @staticmethod
    def _resolved(cfg):
        name = cfg.get("password_env") or ""
        if name:
            if not re.fullmatch("SYMBIOSIS_DB_[A-Z0-9_]+", name):
                raise ValueError("Invalid database environment variable")
            return {**cfg, "password": os.environ.get(name, "")}
        return cfg

    def profile(self, key):
        with self.db() as db:
            saved = db.execute("SELECT config FROM profiles WHERE id=?", (key,)).fetchone()
            if saved:
                return self._resolved(json.loads(saved["config"]))
        profiles = self.legacy.read_all("connections") if self.legacy else self.profiles()
        cfg = next((row for row in profiles if row["id"] == key), None)
        if not cfg:
            raise ValueError("Connection profile missing")
        if not self.legacy and cfg.get("password"):
            raise ValueError("Use portable mode for stored credentials")
        if (
            cfg["conn_type"] == "sqlite"
            and cfg.get("database")
            and not Path(cfg["database"]).is_absolute()
        ):
            cfg["database"] = str(self.data.parent / cfg["database"])
        return cfg if self.legacy else self._resolved(cfg)

    def catalog(self):
        files = []
        for path in self.inbox.iterdir():
            try:
                if path.is_file() and not path.is_symlink():
                    files.append(safe_name(path.name))
            except ValueError:
                continue
        profiles = [
            {key: row.get(key, "") for key in ("id", "name", "conn_type")}
            for row in self.profiles()
            if row.get("conn_type") in database.DRIVERS
        ]
        presets = PRESETS.copy()
        for entity, maps in erp.CATALOG["maps"].items():
            for system, fields in maps.items():
                presets[f"{system.upper()} → Infor · {entity}"] = fields
        try:
            sources = {k: v["kind"] for k, v in erp.profiles(self.home).items()}
            config_error = False
        except (ValueError, OSError):
            sources, config_error = {}, True
        for row in records(self.data / "mappings.csv"):
            try:
                fields = json.loads(row["field_map"])
                if isinstance(fields, dict) and all(isinstance(v, str) for v in fields.values()):
                    presets["6.0 · " + row["name"]] = fields
            except (KeyError, ValueError, TypeError):
                continue
        return dict(
            files=sorted(files),
            profiles=profiles,
            erp_profiles=sources,
            erp_config_error=config_error,
            erp=erp.CATALOG,
            presets=presets,
            classic=bool(self.legacy),
            transforms=conversion.TRANSFORMS,
            clock=datetime.now().astimezone().tzname(),
        )

    def upload(self, name, body):
        if not body:
            raise ValueError("Empty file")
        name = safe_name(name)
        dest = self.inbox / name
        if dest.exists():
            dest = self.inbox / safe_name(f"{uuid.uuid4().hex[:8]}-{name}")
        with dest.open("xb") as stream:
            stream.write(body)
        return dest.name

    def rows(self, source):
        kind = source["kind"]
        if kind == "erp":
            return erp.rows(self.home, source["id"])
        if kind == "database":
            return database.table_rows(self.profile(source["id"]), source["table"])
        if kind == "example" and source["name"] in ("materials.csv", "checks.csv"):
            path = EXAMPLES / source["name"]
        elif kind == "file":
            path = self.inbox / safe_name(source["name"])
            if (
                path.is_symlink()
                or path.resolve().parent != self.inbox.resolve()
                or not path.is_file()
            ):
                raise ValueError("File missing in data/studio/inbox")
        else:
            raise ValueError("Unknown data source")
        return conversion.file_rows(path, source)

    def inspect(self, source):
        with closing(self.rows(source)) as rows:
            return conversion.inspect(rows)

    def preview(self, plan):
        if plan.get("format") == "zip":
            return bundles.process(self, plan)
        with closing(self.rows(plan["source"])) as rows:
            return conversion.process(rows, plan)

    def _record(self, rid, name, status, total=0, note="", filename="", job="", digest=""):
        with self.db() as db:
            db.execute(
                "INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    rid,
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                    name,
                    status,
                    total,
                    note,
                    filename,
                    job,
                    digest,
                ),
            )
        return dict(id=rid, name=name, status=status, total=total, note=note, filename=filename)

    @contextmanager
    def _destination(self, path, fmt):
        if fmt == "sqlite":
            with closing(sqlite3.connect(path)) as db, db:
                yield db
        else:
            with path.open(mode="w", encoding="utf-8", newline="") as stream:
                yield stream
                stream.flush()
                os.fsync(stream.fileno())

    def run(self, name, plan, expected=None, job=""):
        rid = uuid.uuid4().hex
        temp = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self.outputs, suffix=".part", delete=False
            ) as file:
                temp = Path(file.name)
            if plan.get("format") == "zip":
                result = bundles.process(self, plan, temp)
            else:
                with (
                    closing(self.rows(plan["source"])) as rows,
                    self._destination(temp, plan["format"]) as stream,
                ):
                    result = conversion.process(rows, plan, stream)
            count, digest = result["total"], result["digest"]
            if result["rejected"]:
                problem = result["errors"][0]
                return self._record(
                    rid,
                    name,
                    "blocked",
                    count,
                    f"{result['rejected']} rejected. #{problem['record']} {problem['field']} · {problem['message']}",
                    job=job,
                )
            if expected is not None and expected != digest:
                return self._record(
                    rid, name, "blocked", count, "Data changed. Preview again.", job=job
                )
            with self.publication:
                return self._publish(temp, rid, name, plan["format"], count, digest, job)
        except Exception as exc:
            return self._record(rid, name, "failed", note=public_error(exc), job=job)
        finally:
            if temp:
                temp.unlink(missing_ok=True)

    def _publish(self, temp, rid, name, fmt, count, digest, job):
        if job:
            with self.db() as db:
                last = db.execute(
                    "SELECT digest,filename FROM runs WHERE job=? AND status='ready' "
                    "ORDER BY rowid DESC LIMIT 1",
                    (job,),
                ).fetchone()
            if last and last["digest"] == digest and (self.outputs / last["filename"]).is_file():
                return self._record(
                    rid, name, "skipped", count, "Unchanged since last export", job=job
                )
        filename = rid + "." + bundles.extension(fmt)
        final = self.outputs / filename
        temp.replace(final)
        try:
            return self._record(
                rid, name, "ready", count, filename=filename, job=job, digest=digest
            )
        except Exception:
            final.unlink(missing_ok=True)
            raise

    def save(self, name, plan, expr, digest):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError("Enter a name of 1–80 characters")
        if expr:
            cron.next_time(expr, datetime.now())
        result = self.preview(plan)
        if result["rejected"] or result["digest"] != digest:
            raise ValueError("Check the current data before saving")
        job = uuid.uuid4().hex
        with self.db() as db:
            db.execute(
                "INSERT INTO jobs VALUES (?,?,?,?,?,?)",
                (job, name.strip(), conversion.encoded(plan), expr, int(bool(expr)), None),
            )
        return {"id": job}

    def activity(self):
        with self.db() as db:
            jobs = [dict(row) for row in db.execute("SELECT * FROM jobs ORDER BY rowid DESC")]
            runs = [
                dict(row)
                for row in db.execute(
                    "SELECT id,stamp,name,status,total,note,filename FROM runs ORDER BY rowid DESC LIMIT 100"
                )
            ]
        for job in jobs:
            job["plan"] = json.loads(job["plan"])
            if job["enabled"]:
                job["next"] = cron.next_time(job["cron"], datetime.now()).isoformat(
                    timespec="minutes"
                )
        return dict(jobs=jobs, runs=runs)

    def toggle(self, key, enabled):
        with self.db() as db:
            result = db.execute(
                "UPDATE jobs SET enabled=? WHERE id=? AND cron<>''", (int(enabled), key)
            )
            if not result.rowcount:
                raise ValueError("Scheduled job missing")
        return {"enabled": enabled}

    def _scheduled(self, key, slot):
        with self.db() as db:
            changed = db.execute(
                "UPDATE jobs SET last_slot=? WHERE id=? AND enabled=1 "
                "AND (last_slot IS NULL OR last_slot<?)",
                (slot, key, slot),
            )
            if not changed.rowcount:
                return
            job = db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
        self.run(job["name"], json.loads(job["plan"]), job=key)

    def tick(self, now):
        with self.db() as db:
            jobs = db.execute("SELECT id,cron,last_slot FROM jobs WHERE enabled=1").fetchall()
        for job in jobs:
            if cron.due(job["cron"], job["last_slot"], now):
                self.dispatch.start(
                    job["id"], now, self._scheduled, job["id"], now.isoformat(timespec="minutes")
                )
