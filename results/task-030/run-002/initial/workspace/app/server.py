"""Minimal entrypoint for ledger-api."""
import importlib.util
import json
import pathlib
import sys

try:
    from app import settings
except ImportError:
    _spec = importlib.util.spec_from_file_location(
        "settings", pathlib.Path(__file__).with_name("settings.py")
    )
    settings = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(settings)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    cfg = settings.load_config()
    if "--dump-config" in args:
        print(json.dumps(cfg, sort_keys=True))
        return 0
    import urllib.request
    if args[:1] == ["--probe"]:
        with urllib.request.urlopen(args[1], timeout=2) as response:
            return int(response.status != 200)

    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            port = self.server.server_port
            if port == cfg["admin_port"] and self.path == cfg["health_path"]:
                body = b"ready"
            elif port == cfg["app_port"] and self.path == "/":
                body = b"ledger-api"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

    app = ThreadingHTTPServer(("0.0.0.0", cfg["app_port"]), Handler)
    if cfg["admin_port"] != cfg["app_port"]:
        admin = ThreadingHTTPServer(("0.0.0.0", cfg["admin_port"]), Handler)
        Thread(target=admin.serve_forever, daemon=True).start()
    app.serve_forever()


if __name__ == "__main__":
    raise SystemExit(main())
