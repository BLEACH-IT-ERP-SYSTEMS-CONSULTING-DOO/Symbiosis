"""ERP sources selected by named, server-owned profiles. Only reads are exposed to plans."""

import base64
from contextlib import closing
from decimal import Decimal
import http.client
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode, urlsplit, urljoin, parse_qsl

CATALOG = json.loads(Path(__file__).with_name("erp_catalog.json").read_text("utf-8"))
KINDS = {"sap_rfc", "sap_odata", "oracle_fusion", "infor_ion", "aras_odata", "rest"}
MAX_PAGE = 16 * 1024 * 1024


def profiles(home):
    path = home / "connectors.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text("utf-8"))
    if not isinstance(data, dict) or any(
        not isinstance(v, dict) or v.get("kind") not in KINDS for v in data.values()
    ):
        raise ValueError("Neispravan connectors.json.")
    return data


def secret(name):
    if not re.fullmatch(r"SYMBIOSIS_ERP_[A-Z0-9_]+", name or "") or not os.getenv(name):
        raise ValueError("Nedostaje promenljiva SYMBIOSIS_ERP_* na serveru.")
    return os.environ[name]


def endpoint(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.fragment
    ):
        raise ValueError("ERP izvor zahteva HTTPS adresu bez lozinke.")
    return parts


def fetch(url, headers, body=None):
    parts = endpoint(url)
    target = parts.path or "/"
    if parts.query:
        target += "?" + parts.query
    with closing(
        http.client.HTTPSConnection(parts.hostname, parts.port or 443, timeout=45)
    ) as conn:
        conn.request(
            "GET" if body is None else "POST",
            target,
            body,
            {"Accept": "application/json", **headers},
        )
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"ERP HTTP {response.status}. Proveri adresu i ovlašćenja.")
            raw = response.read(MAX_PAGE + 1)
            if len(raw) > MAX_PAGE:
                raise ValueError("Stranica prelazi 16 MiB. Smanji broj redova po zahtevu.")
            return json.loads(raw, parse_float=Decimal)


def headers(profile):
    if profile.get("ionapi_env"):
        cfg = json.loads(secret(profile["ionapi_env"]))
        gateway = endpoint(cfg["iu"])
        if gateway.netloc != endpoint(profile["url"]).netloc:
            raise ValueError("ION servis i kredencijali moraju koristiti isti gateway.")
        body = urlencode(
            dict(
                grant_type="password",
                username=cfg["saak"],
                password=cfg["sask"],
                client_id=cfg["ci"],
                client_secret=cfg["cs"],
            )
        ).encode()
        token = fetch(
            cfg["pu"].rstrip("/") + "/" + cfg["ot"].lstrip("/"),
            {"Content-Type": "application/x-www-form-urlencoded"},
            body,
        )["access_token"]
        return {"Authorization": "Bearer " + token}
    if profile.get("token_env"):
        return {"Authorization": "Bearer " + secret(profile["token_env"])}
    user = secret(profile.get("user_env"))
    password = secret(profile.get("password_env"))
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


def pages(profile):
    base = profile["url"]
    host = endpoint(base).netloc
    auth = headers(profile)
    oracle = profile["kind"] == "oracle_fusion"
    params = dict(parse_qsl(urlsplit(base).query))
    limit = int(profile.get("page_size", 250))
    if not 1 <= limit <= 2000:
        raise ValueError("page_size mora biti između 1 i 2000.")
    seen = set()
    url = base
    offset = 0
    while True:
        if oracle:
            url = (
                base.split("?")[0]
                + "?"
                + urlencode({**params, "limit": limit, "offset": offset, "onlyData": "true"})
            )
        if endpoint(url).netloc != host or url in seen or len(seen) >= 10000:
            raise ValueError("Neispravan nastavak ERP odgovora. Proveri paginaciju.")
        seen.add(url)
        obj = fetch(url, auth)
        if isinstance(obj, list):
            yield from obj
            break
        data = obj.get("d", obj)
        batch = data.get(profile.get("rows_key", "items" if oracle else "value"))
        if batch is None:
            batch = data.get("results")
        if not isinstance(batch, list):
            raise ValueError("Odgovor nema očekivani niz redova. Proveri rows_key.")
        yield from batch
        if oracle and data.get("hasMore"):
            if not batch:
                raise ValueError("Prazna stranica sa aktivnim nastavkom.")
            offset += len(batch)
            continue
        more = data.get("@odata.nextLink") or data.get("__next") or data.get("nextLink")
        if not more:
            if data.get("hasMore"):
                raise ValueError("Izvor ima dodatne redove bez putanje za nastavak.")
            break
        url = urljoin(url, more)


def sap(profile):
    try:
        from pyrfc import Connection
    except (ImportError, OSError):
        raise ValueError("Potrebni su PyRFC i SAP NetWeaver RFC SDK.") from None
    params = profile["connection"]
    if params.get("snc_mode") != "1":
        raise ValueError("Podesi SNC za SAP RFC vezu.")
    with closing(
        Connection(
            **params, user=secret(profile["user_env"]), passwd=secret(profile["password_env"])
        )
    ) as conn:
        conn.ping()
        if "bapi" in profile:
            name = profile["bapi"]
            if CATALOG["bapi"].get(name, {}).get("mode") != "read" or name == "RFC_READ_TABLE":
                raise ValueError("Za izvlačenje je potreban BAPI za čitanje iz kataloga.")
            result = conn.call(name, **profile.get("params", {}))
            messages = result.get("RETURN", [])
            if isinstance(messages, dict):
                messages = [messages]
            if any(m.get("TYPE") in ("A", "E", "X") for m in messages):
                raise ValueError("SAP je prijavio BAPI grešku.")
            block = result[profile["result_key"]]
            yield from ([block] if isinstance(block, dict) else block)
            return
        table = profile["table"]
        fields = profile.get("fields") or CATALOG["sap"][table]["fields"]
        offset = 0
        while True:
            result = conn.call(
                "RFC_READ_TABLE",
                QUERY_TABLE=table,
                DELIMITER="|",
                ROWSKIPS=offset,
                ROWCOUNT=500,
                OPTIONS=[{"TEXT": s} for s in profile.get("options", [])],
                FIELDS=[{"FIELDNAME": name} for name in fields],
            )
            if [v["FIELDNAME"] for v in result["FIELDS"]] != fields:
                raise ValueError("SAP je vratio drugačiji redosled polja.")
            for row in result["DATA"]:
                parts = row["WA"].split("|")
                if len(parts) != len(fields):
                    raise ValueError("Neusaglašen SAP slog. Proveri dužinu i separator polja.")
                yield dict(zip(fields, (v.strip() for v in parts)))
            if len(result["DATA"]) < 500:
                break
            offset += 500


def rows(home, key):
    profile = profiles(home).get(key)
    if not profile:
        raise ValueError("ERP profil nije pronađen.")
    source = sap(profile) if profile["kind"] == "sap_rfc" else pages(profile)
    fields = profile.get("fields")
    try:
        with closing(source):
            for index, row in enumerate(source):
                if not isinstance(row, dict):
                    raise ValueError("ERP odgovor mora sadržati objekte.")
                if not fields:
                    fields = [k for k in row if not k.startswith(("@", "__"))]
                if index == 0:
                    yield fields
                if not profile.get("fields") and set(fields) != {
                    k for k in row if not k.startswith(("@", "__"))
                }:
                    raise ValueError("Promena ERP šeme. Navedi stabilna polja u profilu.")
                yield [row[k] for k in fields]
    except ValueError:
        raise
    except Exception:
        raise ValueError("ERP čitanje nije uspelo. Proveri šemu, ovlašćenja i profil.") from None
