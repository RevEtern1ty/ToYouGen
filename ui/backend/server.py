from __future__ import annotations

from http.server import ThreadingHTTPServer

from ui.backend.routes import UIHandler

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

def create_server(
    host: str,
    port: int,
    handler_class: type[UIHandler] = UIHandler,
    allow_external: bool = False,
) -> ThreadingHTTPServer:
    validate_bind_host(host, allow_external=allow_external)
    return ThreadingHTTPServer((host, port), handler_class)


def run_server(host: str, port: int, *, allow_external: bool = False) -> None:
    server = create_server(host, port, allow_external=allow_external)
    url = f"http://{host}:{port}"
    print(f"ToYouGen Text Factory running at {url}")
    if allow_external:
        print("WARNING: External binding was explicitly enabled.")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping UI server.")
    finally:
        server.server_close()


def validate_bind_host(host: str, *, allow_external: bool = False) -> str:
    value = str(host or "").strip().lower()
    if value in LOOPBACK_HOSTS:
        return value
    if not allow_external:
        raise ValueError(
            "External UI binding is disabled. Use 127.0.0.1 or pass "
            "--allow-external only on a trusted network."
        )
    return value
