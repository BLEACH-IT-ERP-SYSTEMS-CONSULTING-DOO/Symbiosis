"""Optional read-only import bridge to the local Symbiosis 6.0 distribution.

The loose _internal/server.py predates the deployed API. Only use the exact
known PYZ under its matching interpreter. Never accept an archive over HTTP.
"""

import hashlib
import csv
from datetime import datetime
from functools import wraps
import importlib.abc
import importlib.util
import marshal
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import zlib

from . import cron, database

ROOT = Path(__file__).resolve().parent.parent
BUILD_SHA256 = "dff5a475c210d34e96e05b5e2cd28979dcac2e38b9962121615fe957fe265582"


class PortableModules(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, binary):
        if sys.version_info[:2] != (3, 11) or hashlib.sha256(binary).hexdigest() != BUILD_SHA256:
            raise RuntimeError("Expected original Symbiosis 6.0 portable and Python 3.11")
        size, offset, length, version = struct.unpack_from("!IIII", binary, len(binary) - 80)
        start = len(binary) - size
        index = start + offset
        while index < start + offset + length:
            n, pos, size, _, _, kind = struct.unpack_from("!IIIIBc", binary, index)
            if kind == b"z":
                self.archive = binary[start + pos : start + pos + size]
                toc = int.from_bytes(self.archive[8:12], "big")
                self.entries = dict(marshal.loads(self.archive[toc:]))
                return
            index += n
        raise RuntimeError("Missing PYZ")

    def find_spec(self, fullname, path=None, target=None):
        package = fullname.partition(".")[0]
        if (
            package in ("hdbcli", "PIL", "pypdf", "defusedxml")
            and (ROOT / ".drivers" / package).exists()
        ):
            return None
        if fullname.partition(".")[0] in sys.stdlib_module_names:
            return None
        item = self.entries.get(fullname)
        if item and item[0] in (0, 1):
            return importlib.util.spec_from_loader(fullname, self, is_package=bool(item[0]))
        return None

    def exec_module(self, module):
        name = module.__name__
        package, pos, size = self.entries[name]
        location = ROOT / "_internal" / name.replace(".", "/")
        if package:
            module.__path__ = [str(location)]
            location = location / "__init__"
        module.__file__ = str(location.with_suffix(".pyc"))
        exec(marshal.loads(zlib.decompress(self.archive[pos : pos + size])), module.__dict__)


def load(data_dir):
    """Expose the installed console and its drivers, without launching a second scheduler."""
    modules = PortableModules((ROOT / "Symbiosis.exe").read_bytes())
    os.environ["SYMBIOSIS_DATA_DIR"] = str(data_dir)
    sys.path.insert(0, str(ROOT / ".drivers"))
    sys.meta_path.insert(0, modules)
    sys.path.append(str(ROOT / "_internal"))
    import paths

    paths.repo_root = lambda: ROOT
    import server

    server._rt()._connect = database.connect
    server.probe_db = database.probe
    server._should_fire = cron.due
    server.scheduler._tick = legacy_tick(server)
    require_live_adapters()
    install_storage(server)
    return server


def require_live_adapters():
    """Prevent the 6.0 adapters from substituting example records for a failed setup."""
    import infor_ion
    import oracle_erp
    import sap_rfc

    def refuse(adapter):
        return dict(
            ok=False,
            mode="unavailable",
            rows=[],
            row_count=0,
            error=f"{adapter} is not configured for a live connection. Check SDK and credentials.",
        )

    def guard(owner, method, adapter, available):
        original = getattr(owner, method)

        @wraps(original)
        def checked(*args, **kwargs):
            if not available(*args, **kwargs):
                return refuse(adapter)
            response = original(*args, **kwargs)
            if isinstance(response, dict) and response.get("mode") in ("simulator", "simulated"):
                return refuse(adapter)
            return response

        setattr(owner, method, checked)

    def live(client, *args, **kwargs):
        return not client.simulator

    for method in ("ping", "read_table", "call_bapi"):
        guard(sap_rfc.SapGateway, method, "SAP RFC", live)
    for method in ("get_token", "send_bod", "m3_execute", "datalake_query"):
        guard(infor_ion.IonClient, method, "Infor ION", live)

    def sap_available(settings, entity, opts=None, *args, **kwargs):
        return sap_rfc.status(settings)["mode"] == "rfc" and not (opts or {}).get("simulate")

    def oracle_available(settings, *args, **kwargs):
        return oracle_erp.status(settings)["mode"] == "db"

    def extract_available(settings, entity, opts=None, *args, **kwargs):
        return oracle_available(settings) and not (opts or {}).get("simulate")

    def fusion_available(settings, *args, **kwargs):
        return oracle_erp.status(settings)["fusion_configured"] and settings[
            "oracle_fusion_url"
        ].lower().startswith("https://")

    guard(sap_rfc, "extract_entity", "SAP RFC", sap_available)
    guard(oracle_erp, "query", "Oracle", oracle_available)
    guard(oracle_erp, "extract_entity", "Oracle", extract_available)
    guard(oracle_erp, "fusion_get", "Oracle Fusion HTTPS", fusion_available)


def legacy_tick(server):
    dispatch = cron.Dispatch()

    def tick():
        now = datetime.now()
        jobs = [("schedules", "cron_expr", server.scheduler._fire)]
        if server.ERP_MODULES:
            jobs.append(("pipelines", "cron", server.scheduler._fire_pipeline))
        for table, field, fire in jobs:
            for row in server.read_all(table):
                if row.get("enabled") == "1" and cron.due(
                    row.get(field, ""), row.get("last_run"), now
                ):
                    dispatch.start((table, row["id"]), now, fire, row)

    return tick


def install_storage(server):
    """Serialize CSV read-modify-write operations and never persist plaintext on encryption failure."""
    import crypto

    lock = threading.RLock()
    server._lock = lock

    def raw(table):
        path = server.FILES[table]
        if not path.exists():
            return []
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            if reader.fieldnames != server.SCHEMAS[table]:
                raise ValueError("Unexpected columns in " + table)
            rows = list(reader)
            if any(None in row or None in row.values() for row in rows):
                raise ValueError("Damaged record in " + table)
            return rows

    def write(table, rows):
        with lock:
            path = server.FILES[table]
            temp = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", newline="", encoding="utf-8", dir=path.parent, delete=False
                ) as stream:
                    temp = Path(stream.name)
                    writer = csv.DictWriter(
                        stream, fieldnames=server.SCHEMAS[table], extrasaction="ignore"
                    )
                    writer.writeheader()
                    for row in rows:
                        password = row.get("password")
                        if (
                            table == "connections"
                            and password
                            and not password.startswith(crypto.PREFIX)
                        ):
                            if not crypto._HAS_CRYPTO:
                                raise RuntimeError("AES-GCM unavailable. Profile was not saved.")
                            encrypted = crypto.encrypt_field(password, data_dir=server.DATA_DIR)
                            if not encrypted.startswith(crypto.PREFIX):
                                raise RuntimeError("Password encryption failed")
                            row = {**row, "password": encrypted}
                        writer.writerow(row)
                    stream.flush()
                    os.fsync(stream.fileno())
                temp.replace(path)
            finally:
                if temp:
                    temp.unlink(missing_ok=True)

    def insert(table, row):
        with lock:
            write(table, [*raw(table), row])

    def delete(table, key, val):
        with lock:
            write(table, [row for row in raw(table) if row.get(key) != val])

    def upsert(table, row, key="id"):
        with lock:
            rows = [old for old in raw(table) if old.get(key) != row.get(key)]
            rows.append(row)
            write(table, rows)

    server.write_all, server.insert, server.delete, server.upsert = write, insert, delete, upsert
