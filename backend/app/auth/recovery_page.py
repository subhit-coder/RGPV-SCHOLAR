"""Short-lived, loopback-only handler for a development Supabase redirect."""

import os
import re
import secrets
import socket
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from time import monotonic

ASSETS = Path(__file__).with_name("recovery")
# Leave enough time to retry after an hourly email limit during local testing.
CALLBACK_LIFETIME_SECONDS = 75 * 60


def page(project: str, key: str) -> tuple[bytes, str]:
    if not re.fullmatch("[a-z0-9]+", project) or not re.fullmatch(
        "sb_publishable_[A-Za-z0-9_-]+", key
    ):
        raise ValueError("Run AuthSetup to configure the public project values")
    origin = f"https://{project}.supabase.co"
    nonce = secrets.token_urlsafe(24)
    body = (ASSETS / "index.html").read_text(encoding="utf-8")
    body = body.replace("__SCRIPT__", (ASSETS / "reset.js").read_text(encoding="utf-8"))
    body = body.replace("__ORIGIN__", origin).replace("__KEY__", key).replace("__NONCE__", nonce)
    policy = (
        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
        f"connect-src {origin}; frame-ancestors 'none'; form-action 'none'; base-uri 'none'"
    )
    return body.encode("utf-8"), policy


class LoopbackServer(HTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        # Never emit HTTP request lines or exception payloads.
        pass


class Callback(BaseHTTPRequestHandler):
    timeout = 4

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != "localhost:3000" or self.path.partition("?")[0] != "/":
            self.send_error(404)
            return
        content, policy = page(
            os.environ["SUPABASE_PROJECT_REF"], os.environ["SUPABASE_PUBLISHABLE_KEY"]
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Content-Security-Policy", policy)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)


def main():
    page(os.environ["SUPABASE_PROJECT_REF"], os.environ["SUPABASE_PUBLISHABLE_KEY"])
    with LoopbackServer(("127.0.0.1", 3000), Callback) as server:
        server.timeout = 1
        deadline = monotonic() + CALLBACK_LIFETIME_SECONDS
        while monotonic() < deadline:
            server.handle_request()


if __name__ == "__main__":
    main()
