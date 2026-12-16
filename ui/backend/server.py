"""Bind the local HTTP server and serve the workspace and API routes."""

from __future__ import annotations

import os
import socket
import threading
import webbrowser
from http.server import ThreadingHTTPServer

from ui.backend.routes import UIHandler


class IPv6ThreadingHTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def create_server(
    host: str,
    port: int,
    handler_class: type[UIHandler] = UIHandler,
) -> ThreadingHTTPServer:
    server_type = IPv6ThreadingHTTPServer if host == "::1" else ThreadingHTTPServer
    return server_type((host, port), handler_class)


def run_server(host: str, port: int, *, open_browser: bool = False) -> None:
    server = create_server(host, port)
    display_host = f"[{host}]" if host == "::1" else host
    url = f"http://{display_host}:{server.server_port}"
    previous_port = os.environ.get("TOYOUGEN_ACTIVE_PORT")
    os.environ["TOYOUGEN_ACTIVE_PORT"] = str(server.server_port)
    print(f"ToYouGen local admin panel running at {url}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    try:
        if open_browser:
            threading.Thread(target=webbrowser.open, args=(url + "/",), daemon=True).start()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping UI server.")
    finally:
        server.server_close()
        if previous_port is None:
            os.environ.pop("TOYOUGEN_ACTIVE_PORT", None)
        else:
            os.environ["TOYOUGEN_ACTIVE_PORT"] = previous_port
