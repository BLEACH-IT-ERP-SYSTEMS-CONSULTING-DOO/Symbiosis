"""Launch Studio, or validate and run a saved plan from a script."""

import argparse
import json
from pathlib import Path
import sys
import threading
import webbrowser

from . import httpd, portable
from .workspace import Workspace, public_error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=portable.ROOT / "data")
    parser.add_argument(
        "--portable", action="store_true", help="Connect to the installed 6.0 modules"
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-scheduler", action="store_true")
    parser.add_argument("--plan", type=Path, help="Preview a JSON conversion plan and exit")
    parser.add_argument(
        "--export", metavar="DIGEST", help="Export only if the preview digest matches"
    )
    args = parser.parse_args()
    if args.export and not args.plan:
        parser.error("--export requires --plan")
    legacy = portable.load(args.data.resolve()) if args.portable else None
    ws = Workspace(args.data, legacy)
    if args.plan:
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        result = ws.run(args.plan.stem, plan, args.export) if args.export else ws.preview(plan)
        print(json.dumps(result))
        return 0 if result.get("status", "ready") == "ready" and not result.get("rejected") else 2

    stop = threading.Event()
    with httpd.create_server(ws, args.port) as server:
        url = server.origin + "/#" + server.secret
        print("Symbiosis Studio | Ctrl+C to stop\n" + url, flush=True)
        if not args.no_scheduler:
            threading.Thread(target=httpd.schedule, args=(ws, stop), daemon=True).start()
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"{type(exc).__name__}: {public_error(exc)}", file=sys.stderr)
        sys.exit(1)
