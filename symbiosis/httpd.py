"""Single-user loopback server. A fresh launch secret authorizes the browser session."""

from datetime import datetime
import hmac
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import re
import secrets
import shutil
import threading
from urllib.parse import parse_qs, urlsplit

from . import automation, cron, database, legacy_ui
from .ollama import Ollama
from .scripts import Library
from .pairing import Pairing
from .conversations import Conversations
from .attachments import MAX_FILE
from .workspace import public_error

UI = Path(__file__).with_name("ui")
STATIC = {
    "/legacy.css": ("legacy.css", "text/css"),
    "/legacy.js": ("legacy.js", "text/javascript"),
    "/legacy-strings.js": ("legacy-strings.js", "text/javascript"),
    "/preferences.css": ("preferences.css", "text/css"),
    "/preferences.js": ("preferences.js", "text/javascript"),
    "/translations.js": ("translations.js", "text/javascript"),
    "/": ("index.html", "text/html"),
    "/studio.js": ("studio.js", "text/javascript"),
    "/studio.css": ("studio.css", "text/css"),
    "/assistant.js": ("assistant.js", "text/javascript"),
    "/assistant.css": ("assistant.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
    "/app-192.png": ("app-192.png", "image/png"),
    "/app-512.png": ("app-512.png", "image/png"),
    "/app.webmanifest": ("app.webmanifest", "application/manifest+json"),
    "/tools.js": ("tools.js", "text/javascript"),
    "/editor.js": ("editor.js", "text/javascript"),
}
MAX_UPLOAD = 64 * 1024 * 1024


def action(ws, route, data):
    if route == "inspect":
        return ws.inspect(data["source"])
    if route == "preview":
        return ws.preview(data["plan"])
    if route == "export":
        if not re.fullmatch("[0-9a-f]{64}", str(data.get("digest", ""))):
            raise ValueError("Preview required")
        return ws.run(str(data["name"])[:80], data["plan"], expected=data["digest"])
    if route == "save":
        return ws.save(data["name"], data["plan"], data["cron"].strip(), data["digest"])
    if route == "next":
        return {"next": cron.next_time(data["cron"], datetime.now()).isoformat(timespec="minutes")}
    if route == "toggle" and isinstance(data.get("enabled"), bool):
        return ws.toggle(data["id"], data["enabled"])
    if route == "probe":
        return database.probe(ws.profile(data["id"]))
    if route == "add-profile":
        return ws.add_profile(data)
    raise ValueError("Unknown operation")


def make_handler(ws):
    classic = ws.legacy
    base = classic.H if classic else BaseHTTPRequestHandler

    class Handler(base):
        def log_message(self, *args):
            pass

        def send_data(self, body, content_type, status=200, cookie=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            )
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)

        def reply(self, value, status=200, cookie=None):
            self.send_data(json.dumps(value).encode(), "application/json", status, cookie)

        def read_input(self, limit):
            length = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= length <= limit or self.headers.get("Transfer-Encoding"):
                raise ValueError(f"Expected Content-Length up to {limit // 1024} KiB")
            body = self.rfile.read(length)
            if length != len(body):
                raise ValueError("Incomplete upload")
            return body

        def authorized(self):
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            cookie = cookies.get(self.server.cookie_name)
            token = cookie.value if cookie and cookie.value.isascii() else ""
            self.mobile = self.server.pairing.authorized(token)
            return self.mobile or hmac.compare_digest(token, self.server.session)

        def assistant(self, route, query):
            chats = self.server.chats
            if self.command == "GET":
                if route == "models":
                    return self.reply(chats.client.catalog(query.get("provider", ["local"])[0]))
                if route == "state":
                    return self.reply(chats.state(query.get("id", [None])[0]))
            if self.command == "POST":
                if route == "upload":
                    return self.reply(
                        chats.upload(query["id"][0], query["name"][0], self.read_input(MAX_FILE))
                    )
                data = json.loads(self.read_input(128 * 1024))
                if route == "start":
                    return self.reply(chats.client.start())
                if route == "new":
                    return self.reply(chats.new(data["provider"]))
                if route == "delete":
                    return self.reply(chats.remove(data["id"], data.get("document")))
                if route == "ask":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Accel-Buffering", "no")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.close_connection = True
                    try:
                        for part in chats.ask(data):
                            self.wfile.write((json.dumps(part) + "\n").encode())
                            self.wfile.flush()
                    except (ConnectionError, TimeoutError):
                        return
                    except Exception as exc:
                        self.wfile.write((json.dumps({"error": public_error(exc)}) + "\n").encode())
                    return
            self.reply({"error": "Unknown assistant request"}, 404)

        def download(self, filename):
            if not re.fullmatch(r"[0-9a-f]{32}\.(csv|json|jsonl|sqlite|xml|zip)", filename):
                return self.reply({"error": "Unknown export"}, 404)
            path = ws.outputs / filename
            if not path.is_file() or path.is_symlink():
                return self.reply({"error": "File missing"}, 404)
            with path.open("rb") as file:
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header(
                    "Content-Disposition", f'attachment; filename="symbiosis-{filename}"'
                )
                self.send_header("Content-Length", str(path.stat().st_size))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                shutil.copyfileobj(file, self.wfile)

        def route(self):
            request = urlsplit(self.path)
            path = request.path
            origin = self.server.origin
            if (
                self.headers.get("Host") != origin[7:]
                or self.headers.get("Origin", origin) != origin
                or self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")
            ):
                return self.reply({"error": "Local requests only"}, 403)
            if self.command == "GET" and path in STATIC:
                file, mime = STATIC[path]
                return self.send_data(
                    (UI / file).read_bytes(),
                    mime if mime == "image/png" else mime + "; charset=utf-8",
                )
            if path == "/studio/session" and self.command == "POST":
                provided = self.read_input(256)
                if hmac.compare_digest(provided, self.server.secret.encode()):
                    return self.reply(
                        {"ok": True},
                        cookie=(
                            f"{self.server.cookie_name}={self.server.session}; Path=/; HttpOnly; SameSite=Strict"
                        ),
                    )
            if path.startswith("/automation/") and self.command == "POST":
                return self.reply(*automation.dispatch(ws, self.headers, path, self.read_input))
            if path == "/studio/pair-login" and self.command == "POST":
                mobile = self.server.pairing.accept(self.read_input(8))
                if not mobile:
                    return self.reply({"error": "Invalid or expired pairing code."}, 403)
                return self.reply(
                    {"ok": True},
                    cookie=f"{self.server.cookie_name}={mobile}; Path=/; HttpOnly; SameSite=Strict; Max-Age=3600",
                )
            if not self.authorized():
                return self.reply(
                    {"error": "Open the local link printed by Symbiosis Studio."}, 401
                )
            if self.mobile and (
                not path.startswith("/studio/")
                or path
                in {
                    "/studio/pair",
                    "/studio/scripts/run",
                    "/studio/assistant/start",
                    "/studio/add-profile",
                    "/studio/probe",
                }
            ):
                return self.reply({"error": "Desktop only."}, 403)
            if path == "/studio/pair" and self.command == "POST":
                return self.reply({"code": self.server.pairing.issue()})
            if path == "/studio/unpair" and self.command == "POST":
                self.server.pairing.revoke()
                return self.reply({"ok": True})
            if path.startswith("/studio/assistant/"):
                return self.assistant(
                    path.removeprefix("/studio/assistant/"), parse_qs(request.query)
                )
            if path.startswith("/studio/"):
                route = path[8:]
                if self.command == "GET":
                    if route == "catalog":
                        info = ws.catalog()
                        info.update(mobile=self.mobile, classic=bool(classic) and not self.mobile)
                        return self.reply(info)
                    if route == "activity":
                        return self.reply(ws.activity())
                    if route == "automation":
                        return self.reply(automation.status())
                    if route == "scripts":
                        scripts = self.server.library.list()
                        return self.reply(
                            {**scripts, "enabled": scripts["enabled"] and not self.mobile}
                        )
                    if route == "drivers":
                        return self.reply(database.capabilities())
                    if route.startswith("files/"):
                        return self.download(route[6:])
                if self.command == "POST":
                    if route == "upload":
                        name = parse_qs(request.query)["name"][0]
                        return self.reply({"name": ws.upload(name, self.read_input(MAX_UPLOAD))})
                    data = json.loads(self.read_input(1024 * 1024))
                    if route in {"scripts/save", "scripts/get", "scripts/run"}:
                        library = self.server.library
                        handler = {
                            "scripts/save": library.save,
                            "scripts/get": library.get,
                            "scripts/run": library.run,
                        }[route]
                        return self.reply(handler(**data))
                    return self.reply(action(ws, route, data))
                return self.reply({"error": "Unknown route"}, 404)
            if classic:
                if path == "/classic" and self.command == "GET":
                    return self.tout(legacy_ui.page(classic.PAGE))
                if path == "/erp" and self.command == "GET":
                    from erp_console import PAGE_ERP

                    return self.tout(legacy_ui.page(PAGE_ERP))
                if path == "/api/shutdown" and self.command == "POST":
                    self.reply({"ok": True})
                    return threading.Thread(target=self.server.shutdown, daemon=True).start()
                return getattr(super(), "do_" + self.command)()
            return self.reply({"error": "Portable mode required"}, 404)

        def handle_route(self):
            self.connection.settimeout(60)
            try:
                self.route()
            except (ConnectionError, TimeoutError):
                pass
            except Exception as exc:
                self.reply({"error": public_error(exc)}, 400)

        do_GET = do_POST = do_PUT = do_DELETE = handle_route

        def do_OPTIONS(self):
            self.reply({"error": "Cross-origin access is disabled"}, 403)

    return Handler


def create_server(ws, port=8765, container=False, allow_scripts=False):
    server = ThreadingHTTPServer(("0.0.0.0" if container else "127.0.0.1", port), make_handler(ws))
    server.secret, server.session = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    server.origin = f"http://127.0.0.1:{server.server_port}"
    server.cookie_name = f"symbiosis_{server.server_port}"
    server.pairing = Pairing()
    server.chats = Conversations(ws, Ollama(docker=container))
    server.library = Library(ws, enabled=allow_scripts and not container)
    if ws.legacy:
        ws.legacy.HOST = "127.0.0.1"
        ws.legacy.PORT = server.server_port
        ws.legacy.SYMBIOSIS_URL = server.origin
        ws.legacy.HTTPD = server
    return server


def schedule(ws, stop):
    while not stop.is_set():
        try:
            ws.tick(datetime.now())
            if ws.legacy:
                ws.legacy.scheduler._tick()
        except Exception as exc:
            logging.error("Scheduling failed: %s", type(exc).__name__)
        stop.wait(10)
