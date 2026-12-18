"""Run the browser workflow against an ephemeral HTTP server and synthetic data."""

import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

from symbiosis import httpd, portable
from symbiosis.workspace import Workspace


class TestClient:
    """Deterministic browser fixture. Real local inference has a separate live test."""

    vectors = {}

    def catalog(self, provider):
        return dict(
            ready=True,
            key=True,
            provider=provider,
            running=[],
            models=[dict(name="test-model"), dict(name="test-embed", embedding=True)],
        )

    def capabilities(self, *args):
        return {"completion"}

    def stream(self, provider, model, messages, capabilities):
        assert provider == "local"
        assert "000823" in messages[-1]["content"]
        yield "Merna jedinica je "
        yield "KG."


def portable_checks(legacy):
    import sap_rfc
    import oracle_erp
    import infor_ion

    for result in (
        sap_rfc.SapGateway({}).ping(),
        sap_rfc.extract_entity({}, "materials", {}),
        infor_ion.IonClient({}).get_token(),
        oracle_erp.query({}, "SELECT 1 FROM DUAL"),
        oracle_erp.extract_entity({}, "items", {}),
        oracle_erp.fusion_get({}, "items"),
    ):
        assert result["ok"] is False and result["mode"] == "unavailable", result
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda i: legacy.insert("history", {"id": str(i)}), range(16)))
    assert len(legacy.read_all("history")) == 16
    legacy.insert("connections", dict(id="secret", password="fixture-value"))
    assert "fixture-value" not in legacy.FILES["connections"].read_text()
    assert legacy.read_all("connections")[0]["password"] == "fixture-value"
    for language, code in (
        ("python", "print(40+2)"),
        ("sql", "SELECT 42;"),
        ("csharp", "System.Console.WriteLine(42);"),
    ):
        result = legacy.execute_script({"language": language, "name": "check"}, None, code, "test")
        assert result["status"] == "success" and "42" in str(result), language
    print("Legacy checks passed")


def smoke():
    with tempfile.TemporaryDirectory() as temp:
        data = Path(temp)
        legacy = portable.load(data) if "--portable" in sys.argv else None
        if legacy:
            portable_checks(legacy)
        profile = data / "connections.csv"
        db = data / "stage.db"
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE materials (code TEXT)")
            con.execute("INSERT INTO materials VALUES ('000239')")
        con.close()
        profile.write_text(
            "id,name,conn_type,host,port,database,username,password,options,created_at\n"
            f"fixture,Test SQLite,sqlite,,,{db},,,,\n",
            encoding="utf-8",
        )
        with httpd.create_server(Workspace(data, legacy), 0, allow_scripts=True) as server:
            server.chats.client = TestClient()
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                env = dict(
                    os.environ,
                    STUDIO_TEST_URL=server.origin + "/#" + server.secret,
                    STUDIO_TEST_DB=str(db),
                )
                subprocess.run(
                    ["node", str(Path(__file__).with_name("browser.cjs"))],
                    env=env,
                    check=True,
                    timeout=120,
                )
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    smoke()
