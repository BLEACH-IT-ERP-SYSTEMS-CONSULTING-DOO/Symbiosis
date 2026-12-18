"""Versioned local scripts. Execution is an opt-in desktop capability, not a sandbox."""

from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid

from .workspace import records

ROOT = Path(__file__).resolve().parent.parent
DOTNET = ROOT / "runtime" / "dotnet"
LANGUAGES = {
    "python": ".py",
    "csharp": ".cs",
    "sql": ".sql",
    "powershell": ".ps1",
    "javascript": ".js",
    "bash": ".sh",
}
MAX_OUTPUT = 65536


class Library:
    def __init__(self, ws, enabled=False):
        self.ws = ws
        self.enabled = enabled
        with ws.db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS scripts(
              id TEXT, revision INTEGER, name TEXT, language TEXT, source TEXT, stamp TEXT,
              PRIMARY KEY(id,revision))""")

    def list(self):
        with self.ws.db() as db:
            versions = [
                dict(r)
                for r in db.execute(
                    "SELECT id,revision,name,language,stamp FROM scripts ORDER BY rowid DESC"
                )
            ]
        legacy = records(self.ws.data / "scripts.csv")
        for s in legacy:
            if s.get("language") in LANGUAGES:
                versions.append(
                    dict(
                        id="legacy-" + s["id"],
                        revision=s["current_version"],
                        name="6.0 · " + s["name"],
                        language=s["language"],
                        stamp=s["updated_at"],
                    )
                )
        return dict(enabled=self.enabled, versions=versions)

    def get(self, key, rev):
        if key.startswith("legacy-"):
            for row in records(self.ws.data / "versions.csv"):
                if row["script_id"] == key[7:] and row["version"] == str(rev):
                    return dict(source=row["content"])
        else:
            with self.ws.db() as db:
                row = db.execute(
                    "SELECT * FROM scripts WHERE id=? AND revision=?", (key, rev)
                ).fetchone()
                if row:
                    return dict(row)
        raise ValueError("Verzija nije pronađena.")

    def save(self, name, language, source, key=None, revision=0):
        if (
            not 1 <= len(name.strip()) <= 100
            or language not in LANGUAGES
            or not source.strip()
            or len(source) > 200000
        ):
            raise ValueError("Proveri ime, jezik i kod do 200.000 znakova.")
        if not key or key.startswith("legacy-"):
            key = uuid.uuid4().hex
            revision = 0
        with self.ws.db() as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute(
                "SELECT coalesce(max(revision),0) FROM scripts WHERE id=?", (key,)
            ).fetchone()[0]
            if version != revision:
                raise ValueError("Već postoji novija verzija. Otvori je ili sačuvaj kopiju.")
            db.execute(
                "INSERT INTO scripts VALUES(?,?,?,?,?,?)",
                (
                    key,
                    version + 1,
                    name.strip(),
                    language,
                    source,
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                ),
            )
        return dict(id=key, revision=version + 1)

    def run(self, key, revision, profile=None):
        if not self.enabled or key.startswith("legacy-"):
            raise ValueError("Sačuvaj verziju u Studiju i pokreni desktop sa --allow-scripts.")
        saved = self.get(key, revision)
        lang, code = saved["language"], saved["source"]
        if lang == "sql":
            return self.query(code, profile)
        with tempfile.TemporaryDirectory(prefix="symbiosis-") as folder:
            directory = Path(folder)
            filename = directory / ("main" + LANGUAGES[lang])
            filename.write_text(code, encoding="utf-8-sig" if lang == "powershell" else "utf-8")
            if lang == "csharp":
                return csharp(directory)
            commands = {
                "python": [sys.executable, "-I", "-X", "utf8"],
                "powershell": [
                    shutil.which("pwsh") or shutil.which("powershell"),
                    "-NoProfile",
                    "-NonInteractive",
                    "-File",
                ],
                "javascript": [shutil.which("node")],
                "bash": [shutil.which("bash"), "--noprofile", "--norc"],
            }
            return run_process([*commands[lang], str(filename)], directory)

    def query(self, code, profile):
        uri = ":memory:"
        if profile:
            cfg = self.ws.profile(profile)
            if cfg["conn_type"] != "sqlite":
                raise ValueError("SQL editor podržava SQLite u režimu čitanja.")
            uri = Path(cfg["database"]).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_OUTPUT)
            deadline = time.monotonic() + 10
            db.set_progress_handler(lambda: time.monotonic() > deadline, 5000)
            try:
                if not code.lstrip().upper().startswith(("SELECT", "WITH")):
                    raise ValueError("Počni upit sa SELECT ili WITH.")
                cur = db.execute(code)
                rows = ["\t".join(col[0] for col in cur.description)]
                for i, row in enumerate(cur):
                    if i >= 100 or sum(map(len, rows)) > MAX_OUTPUT:
                        rows.append("…")
                        break
                    rows.append("\t".join(str(v) for v in row))
                return dict(code=0, output="\n".join(rows)[:MAX_OUTPUT])
            except sqlite3.Error as exc:
                return dict(code=1, output=str(exc))


def run_process(args, directory):
    if not args[0]:
        raise ValueError("Izabrano izvršno okruženje nije instalirano.")
    # Do not pass application credentials to a script. User code still has OS account privileges.
    allowed = {
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
        "PATHEXT",
        "LANG",
        "DOTNET_ROOT",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env.update(DOTNET_NOLOGO="1", DOTNET_CLI_TELEMETRY_OPTOUT="1")
    with tempfile.TemporaryFile() as output:
        try:
            p = subprocess.run(
                args,
                cwd=directory,
                timeout=45,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            return dict(code=124, output="Vreme izvršavanja prelazi 45 sekundi.")
        output.seek(0)
        data = output.read(MAX_OUTPUT + 1)
        return dict(
            code=p.returncode,
            output=data[:MAX_OUTPUT].decode("utf8", "replace")
            + ("…" if len(data) > MAX_OUTPUT else ""),
        )


def csharp(directory):
    runtime = DOTNET / "dotnet.exe"
    compiler = DOTNET / "roslyn" / "csc.dll"
    if compiler.is_file() and runtime.is_file():
        framework = next((DOTNET / "shared" / "Microsoft.NETCore.App").glob("10.*"))
        refs = [
            "-r:" + str(f)
            for f in framework.glob("*.dll")
            if f.name.startswith(("System.", "Microsoft.CSharp", "netstandard", "mscorlib"))
            and not f.name.endswith(".Native.dll")
        ]
        built = run_process(
            [runtime, compiler, "-nologo", "-out:main.dll", *refs, "main.cs"], directory
        )
        if built["code"]:
            return built
        (directory / "main.runtimeconfig.json").write_text(
            json.dumps(
                {
                    "runtimeOptions": {
                        "tfm": "net10.0",
                        "framework": {"name": "Microsoft.NETCore.App", "version": framework.name},
                    }
                }
            )
        )
        return run_process([runtime, "main.dll"], directory)
    return run_process([shutil.which("dotnet"), "run", "--file", "main.cs"], directory)
