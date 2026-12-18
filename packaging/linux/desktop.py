#!/usr/bin/env python3
"""GTK 3 + WebKitGTK desktop host for the Linux build."""

import os
from pathlib import Path
import sys
import threading
from urllib.parse import urlsplit

from symbiosis import httpd
from symbiosis.workspace import Workspace


def main():
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gtk, WebKit2

    folder = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    workspace = Workspace(folder / "symbiosis-migration-studio")
    stop = threading.Event()
    windows = []

    with httpd.create_server(workspace, allow_scripts="--allow-scripts" in sys.argv) as server:

        def policy(view, decision, kind):
            if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
                url = urlsplit(decision.get_navigation_action().get_request().get_uri())
                if url.scheme != "http" or url.netloc != server.origin[7:]:
                    decision.ignore()
                    return True
            return False

        def open_view(parent=None, action=None):
            win = Gtk.Window(title="Symbiosis Migration Studio")
            win.set_default_size(1370, 900)
            win.set_icon_from_file(str(Path(__file__).parent / "symbiosis/ui/app-192.png"))
            browser = WebKit2.WebView.new_with_related_view(parent) if parent else WebKit2.WebView()
            browser.connect("create", open_view)
            browser.connect("decide-policy", policy)
            win.add(browser)
            win.connect("destroy", lambda w: windows.remove(w))
            windows.append(win)
            win.show_all()
            return browser

        def save(download, filename):
            dialog = Gtk.FileChooserDialog(
                title="Save / Sačuvaj", parent=windows[0], action=Gtk.FileChooserAction.SAVE
            )
            dialog.add_buttons(
                Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_SAVE, Gtk.ResponseType.ACCEPT
            )
            dialog.set_do_overwrite_confirmation(True)
            dialog.set_current_name(Path(filename).name)
            if dialog.run() == Gtk.ResponseType.ACCEPT:
                download.set_allow_overwrite(True)
                download.set_destination(Path(dialog.get_filename()).as_uri())
            else:
                download.cancel()
            dialog.destroy()
            return True

        threading.Thread(target=server.serve_forever, daemon=True).start()
        if "--no-scheduler" not in sys.argv:
            threading.Thread(target=httpd.schedule, args=(workspace, stop), daemon=True).start()
        try:
            browser = open_view()
            windows[0].connect("destroy", Gtk.main_quit)
            browser.get_context().connect(
                "download-started", lambda ctx, d: d.connect("decide-destination", save)
            )
            browser.load_uri(server.origin + "/#" + server.secret)
            Gtk.main()
        finally:
            stop.set()
            server.shutdown()
            server.chats.client.close()


if __name__ == "__main__":
    main()
