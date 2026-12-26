"""A loopback-only workbench with no filesystem browsing or external resources."""

from __future__ import annotations

import json
import re
import tempfile
import threading
import webbrowser
from collections import OrderedDict
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from .db import Store, encode
from .exports import export, zip_export
from .hand.files import read_zip
from .hand.fixture import FIXTURE, fixture
from .hand.importer import batches, get_cycle, import_pair
from .hand.protocol import ZoneConfig
from .live import LiveCamera
from .model import DetectionConfig
from .replay import page, picture, view
from .research import web as studio
from .research.media import Memory
from .research.preset import Preset
from .run import synthetic_run, video_run
from .synthetic import Sequence

MAX_VIDEO = 128 * 1024 * 1024
MAX_LABELS = 4 * 1024 * 1024


class Workbench(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, db: Path, port: int = 8765):
        self.database = db
        self.camera = LiveCamera()
        self.memory = Memory()
        self.practice_id = None
        self.cache: OrderedDict[str, list[str]] = OrderedDict()
        self.cache_lock = threading.Lock()
        self.writer = threading.Lock()
        with Store(db) as store:
            if not any(
                r["status"] == "complete"
                and r["scene"] == "demo"
                and store.info(r["run_id"])["config"].get("zone")
                for r in store.runs()
            ):
                synthetic_run(store)
        super().__init__(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server_port}"

    def server_close(self):
        self.camera.close()
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    server: Workbench

    def log_message(self, *args):
        pass

    def respond(
        self, content: bytes, mime: str, status: int = 200, name: str | None = None
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
        self.wfile.write(content)

    def json(self, data, status=200):
        self.respond(encode(data).encode("utf-8"), "application/json; charset=utf-8", status)

    def _allowed(self):
        host = self.headers.get("Host", "")
        if host not in (
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        ):
            return False
        origin = self.headers.get("Origin")
        if origin and origin != "http://" + host:
            return False
        if self.headers.get("Sec-Fetch-Site") == "cross-site" and self.path != "/":
            return False
        return self.command != "POST" or self.headers.get("X-Vista-Lab") == "workbench"

    def _dispatch(self):
        if not self._allowed():
            self.json({"error": "Open the workbench directly on localhost."}, 403)
            return
        path = urlsplit(self.path).path
        if self.command == "GET" and path == "/":
            self.respond(page().encode("utf-8"), "text/html; charset=utf-8")
            return
        if self.command == "GET" and path == "/research":
            return self.respond(studio.studio_page(), "text/html; charset=utf-8")
        if self.command == "GET" and path.startswith("/api/studio/"):
            return studio.get(self, path)
        if self.command == "POST":
            if path.startswith("/api/camera/"):
                return self.camera_route(path, self.read_json())
            if not self.server.writer.acquire(blocking=False):
                self.json({"error": "Another import is in progress. Please retry shortly."}, 409)
                return
            try:
                with Store(self.server.database) as store:
                    payload = self._write(store, path)
            finally:
                self.server.writer.release()
            # A browser can submit its next request immediately after the response.
            # Finish and release the write transaction before publishing its result.
            if payload is not None:
                return self.json(payload)
        else:
            if path == "/api/hand/batch/fixture":
                return self.json(fixture())
            with Store(self.server.database) as store:
                if path == "/api/hand/batches":
                    return self.json([FIXTURE, *batches(store)])
                match = re.fullmatch(r"/api/hand/batch/([a-f0-9]{64})(?:/([0-9]{1,16}))?", path)
                if match:
                    return self.json(
                        get_cycle(store, match[1], int(match[2]) if match[2] else None)
                    )
                if path == "/api/runs":
                    return self.json(store.runs())
                if path == "/api/groups":
                    return self.json(store.group_metrics())
                match = re.fullmatch(r"/api/run/([a-f0-9]{32})", path)
                if match:
                    rid = match[1]
                    exp = store.load(rid)
                    payload = view(exp, images=True)
                    with self.server.cache_lock:
                        previews = self.server.cache.get(rid, [])
                    for image, frame in zip(previews, payload["frames"], strict=False):
                        frame["image"] = image
                    return self.json(payload)
                match = re.fullmatch(r"/api/download/([a-f0-9]{32})\.(zip|pdf)", path)
                if match:
                    return self.download(store, match[1], match[2])
        self.json({"error": "Unknown workbench request."}, 404)

    def _write(self, store, path):
        if path.startswith("/api/studio/"):
            return studio.post(self, store, path)
        if path == "/api/demo":
            obj = self.read_json()
            spec = Sequence(scene=obj["scene"], seed=obj["seed"])
            rid = synthetic_run(
                store,
                spec,
                detector=DetectionConfig(**obj["detector"]),
                zone=ZoneConfig(**obj["zone"]) if obj.get("zone") else None,
            )
            return {"run_id": rid}
        if path == "/api/hand/import":
            pair = read_zip(BytesIO(self.read_body(64 << 20)))
            return import_pair(store, pair)
        if path == "/api/video":
            return self.video_route(store)
        return None

    def read_body(self, limit: int):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= limit:
            raise ValueError("Request is empty or exceeds the size limit.")
        data = self.rfile.read(length)
        if len(data) != length:
            raise ValueError("Incomplete request")
        return data

    def read_json(self, limit=16384):
        data = json.loads(self.read_body(limit))
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data

    def video_route(self, store):
        length = int(self.headers.get("X-Video-Bytes", "0"))
        if self.headers.get("X-Preset"):
            preset = Preset.parse(json.loads(self.headers["X-Preset"]))
        else:
            preset = Preset(DetectionConfig(**json.loads(self.headers.get("X-Detector", "{}"))))
        raw = self.read_body(MAX_VIDEO + MAX_LABELS)
        if not 0 < length <= min(len(raw), MAX_VIDEO) or len(raw) - length > MAX_LABELS:
            raise ValueError("Invalid video size. Use the CLI for large recordings.")
        previews = []

        def preview(im, sample):
            if sample.observation.stamp.index >= 3600:
                raise ValueError(
                    "Browser import is limited to 3,600 frames. Use the CLI for longer files."
                )
            if len(previews) < 600:
                previews.append(picture(im))

        with tempfile.TemporaryDirectory(dir=self.server.database.parent) as temp:
            video = Path(temp) / "input.video"
            video.write_bytes(raw[:length])
            labels = None
            if len(raw) > length:
                labels = Path(temp) / "labels.csv"
                labels.write_bytes(raw[length:])
            rid = video_run(
                store,
                video,
                detector=preset.detector,
                filters=preset.filters,
                labels=labels,
                preview=preview,
            )
        with self.server.cache_lock:
            self.server.cache[rid] = previews
            while len(self.server.cache) > 2:
                self.server.cache.popitem(last=False)
        return {"run_id": rid}

    def camera_route(self, path, body):
        device = self.server.camera
        if path == "/api/camera/start":
            return self.json(device.start(body["index"], DetectionConfig(**body["detector"])))
        if path == "/api/camera/frame":
            return self.json(device.frame(body["token"]))
        if path == "/api/camera/reset":
            return self.json(device.reset(body["token"]))
        if path == "/api/camera/stop":
            device.stop(body["token"])
            return self.json({"status": "stopped"})
        return self.json({"error": "Unknown camera command."}, 404)

    def download(self, store, rid, suffix):
        from .report import run_pdf

        exp = store.load(rid)
        if not exp.samples:
            raise ValueError("No saved frames")
        with tempfile.TemporaryDirectory(dir=self.server.database.parent) as tmp:
            out = Path(tmp)
            file = out / ("vista-" + rid[:8] + "." + suffix)
            if suffix == "pdf":
                run_pdf(exp, file)
            else:
                export(exp, out / "files")
                zip_export(out / "files", file)
            self.respond(file.read_bytes(), "application/" + suffix, name=file.name)

    def do_GET(self):
        try:
            self._dispatch()
        except (ConnectionResetError, BrokenPipeError):
            pass
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            self.json({"error": str(exc)}, 400)
        except Exception:
            import traceback

            traceback.print_exc()
            self.json({"error": "Unable to process the experiment. See the local console."}, 500)

    do_POST = do_GET


def serve(path: Path, port: int, open_browser: bool):
    with Workbench(path, port) as app:
        print(f"VISTA Lab · {app.url}   [Ctrl-C to stop]", flush=True)
        if open_browser:
            webbrowser.open(app.url)
        with suppress(KeyboardInterrupt):
            app.serve_forever()
