from __future__ import annotations

from http.server import ThreadingHTTPServer

from ui.backend.routes import UIHandler


def create_server(
    host: str,
    port: int,
    handler_class: type[UIHandler] = UIHandler,
) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), handler_class)


def run_server(host: str, port: int) -> None:
    server = create_server(host, port)
    url = f"http://{host}:{port}"
    print(f"ToYouGen local admin panel running at {url}")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping UI server.")
    finally:
        server.server_close()
