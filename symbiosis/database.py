"""Read-only source discovery. No DB credentials or driver exceptions in API output."""

from contextlib import closing, contextmanager
import importlib
from pathlib import Path
import re
import sqlite3
import time

DRIVERS = {
    "sqlite": ("sqlite3", 0, "SELECT count(*) FROM sqlite_schema"),
    "postgresql": ("psycopg2", 5432, "SELECT 1"),
    "oracle": ("oracledb", 2484, "SELECT 1 FROM DUAL"),
    "hana": ("hdbcli.dbapi", 30015, "SELECT 1 FROM DUMMY"),
    "mssql": ("pyodbc", 1433, "SELECT 1"),
}


class SourceError(ValueError):
    pass


def driver(kind):
    if kind not in DRIVERS:
        raise SourceError("Unsupported database type")
    name = DRIVERS[kind][0]
    try:
        module = importlib.import_module(name)
        if kind == "mssql" and not sql_driver(module):
            raise SourceError("Install Microsoft ODBC Driver 18 or 17 for SQL Server")
        return module
    except (ImportError, OSError, AttributeError):
        raise SourceError(f"Missing or incomplete driver: {name}") from None


def sql_driver(module):
    installed = module.drivers()
    return next(
        (
            n
            for n in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")
            if n in installed
        ),
        None,
    )


def capabilities():
    result = []
    for kind, (module, port, _) in DRIVERS.items():
        problem = ""
        try:
            driver(kind)
        except SourceError as exc:
            problem = str(exc)
        except Exception:
            problem = "Driver initialization failed"
        result.append(dict(kind=kind, module=module, port=port, problem=problem))
    return result


def odbc_value(text):
    return "{" + text.replace("}", "}}") + "}"


def connect(kind, cfg, timeout=8):
    """Return a live DB-API connection. Network clients must verify the server."""
    module = driver(kind)
    db = cfg.get("database") or ""
    if kind == "sqlite":
        if not db or db == ":memory:" or db.startswith(("file:", "\\\\", "//")):
            raise SourceError("Select an existing local SQLite file")
        path = Path(db).resolve()
        if not path.is_file() or path.stat().st_size < 100:
            raise SourceError("SQLite file is missing or empty")
        con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=timeout)
        con.execute("PRAGMA query_only=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        return con

    host = (cfg.get("host") or "").strip()
    user, password = cfg.get("username") or "", cfg.get("password") or ""
    port = int(cfg.get("port") or DRIVERS[kind][1])
    if not 0 < port < 65536 or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9._-]*", host):
        raise SourceError("Invalid server name or port")
    if not user or not password:
        raise SourceError("Set database credentials in the connection profile")
    if kind != "hana" and not db:
        raise SourceError("Set the database or service name")
    if kind == "postgresql":
        return module.connect(
            host=host,
            port=port,
            dbname=db,
            user=user,
            password=password,
            sslmode="verify-full",
            connect_timeout=timeout,
            options="-c statement_timeout=60000",
        )
    if kind == "oracle":
        connection = module.connect(
            user=user,
            password=password,
            host=host,
            port=port,
            service_name=db,
            protocol="tcps",
            ssl_server_dn_match=True,
            tcp_connect_timeout=timeout,
            retry_count=0,
        )
        connection.call_timeout = 60000
        return connection
    if kind == "hana":
        options = dict(databaseName=db) if db else {}
        return module.connect(
            address=host,
            port=port,
            user=user,
            password=password,
            encrypt=True,
            sslValidateCertificate=True,
            connectTimeout=timeout * 1000,
            **options,
        )
    fields = {
        "DRIVER": sql_driver(module),
        "SERVER": f"tcp:{host},{port}",
        "DATABASE": db,
        "UID": user,
        "PWD": password,
    }
    dsn = ";".join(f"{key}={odbc_value(value)}" for key, value in fields.items())
    connection = module.connect(dsn + ";Encrypt=yes;TrustServerCertificate=no", timeout=timeout)
    connection.timeout = 60
    return connection


@contextmanager
def cursor(cfg, timeout=8):
    kind = cfg.get("conn_type")
    try:
        con = connect(kind, cfg, timeout)
    except SourceError:
        raise
    except Exception:
        raise SourceError(
            "Connection failed. Check address, TLS certificate, credentials and port."
        ) from None
    with closing(con), closing(con.cursor()) as cur:
        yield cur


def probe(cfg, timeout=8):
    before = time.monotonic()
    try:
        kind = cfg.get("conn_type")
        with cursor(cfg, timeout) as cur:
            cur.execute(DRIVERS[kind][2])
            result = cur.fetchone()
            if not result or (kind != "sqlite" and result[0] != 1):
                raise SourceError("Database did not return the expected response")
        return dict(
            ok=True,
            driver=DRIVERS[kind][0],
            version="Query verified",
            latency_ms=round((time.monotonic() - before) * 1000, 1),
        )
    except SourceError as exc:
        return dict(ok=False, error=str(exc))
    except Exception:
        return dict(ok=False, error="Database query failed. Check format and read permissions.")


def table_name(kind, text):
    parts = text.split(".")
    if len(parts) > 2 or not all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9$]{0,127}", p) for p in parts):
        raise SourceError("Use table or schema.table with exact case")
    return ".".join(f"[{p}]" if kind == "mssql" else f'"{p}"' for p in parts)


def table_rows(cfg, table):
    with cursor(cfg) as cur:
        try:
            cur.execute("SELECT * FROM " + table_name(cfg["conn_type"], table))
            yield [col[0] for col in cur.description]
            while batch := cur.fetchmany(500):
                yield from batch
        except SourceError:
            raise
        except Exception:
            raise SourceError(
                "Table read failed. Check case, schema and SELECT permissions."
            ) from None
