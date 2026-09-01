from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from reel_studio.engines.registry import EngineRegistry
from reel_studio.moods import describe_moods
from reel_studio.pipeline import GenerationRequest, OUTPUT_DIR, generate_audio


ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
HOST = "127.0.0.1"
PORT = 8787


class ReelStudioHandler(BaseHTTPRequestHandler):
    server_version = "ReelStudio/0.1"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/engines":
            self._json(EngineRegistry().describe())
            return
        if path == "/api/moods":
            self._json(describe_moods())
            return
        if path == "/":
            self._file(STATIC / "index.html", "text/html; charset=utf-8")
            return
        if path.startswith("/outputs/"):
            output_file = (OUTPUT_DIR / Path(path).name).resolve()
            output_root = OUTPUT_DIR.resolve()
            if output_root == output_file.parent and output_file.is_file():
                self._file(output_file, "audio/wav")
                return
            self._json({"error": "not_found"}, status=404)
            return
        safe_name = path.lstrip("/")
        static_file = (STATIC / safe_name).resolve()
        if STATIC.resolve() in static_file.parents and static_file.is_file():
            self._file(static_file, self._content_type(static_file))
            return
        self._json({"error": "not_found"}, status=404)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/generate":
            self._json({"error": "not_found"}, status=404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
            request = GenerationRequest.from_payload(payload)
            result = generate_audio(request, EngineRegistry())
            self._json(result)
        except Exception as exc:
            self._json({"ok": False, "error": str(exc)}, status=400)

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def _json(self, payload: object, status: int = 200) -> None:
        data = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path: Path, content_type: str) -> None:
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    @staticmethod
    def _content_type(path: Path) -> str:
        return {
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".html": "text/html; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(path.suffix.lower(), "application/octet-stream")


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), ReelStudioHandler)
    print(f"Reel Studio running at http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
