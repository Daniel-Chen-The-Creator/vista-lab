"""Exercise installed package resources, loopback UI, studies and optional camera release."""

import argparse
import csv
import json
import platform
import sys
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, build_opener

import cv2
from pypdf import PdfReader

from vista_lab import __version__
from vista_lab.cli import parser
from vista_lab.db import Store
from vista_lab.research.commands import compute
from vista_lab.research.core import manifest
from vista_lab.server import Workbench
from vista_lab.sources import capture


def check_camera(index):
    """Never open a device by default. No image data are saved."""
    if index is None:
        return {"status": "not requested"}
    with capture(index) as stream:
        image, _ = next(stream.frames(limit=1))
        h, w = image.shape[:2]
        backend = stream.device.getBackendName()
    if stream.device.isOpened():
        raise RuntimeError("Camera is still open after release")
    return {"status": "read and released", "width": w, "height": h, "backend": backend}


def check(home, index=None):
    info = dict(
        system=platform.system(),
        release=platform.release(),
        macos=platform.mac_ver()[0] or None,
        architecture=platform.machine(),
        python=platform.python_version(),
        opencv=cv2.__version__,
        vista=__version__,
    )
    results = []
    db = home / "check.sqlite"
    with Store(db) as store:
        for name in ("review", "multi", "sync", "tune", "depth"):
            study = compute(parser().parse_args([name, "--example"]), store)
            out = study.save(home)
            report = PdfReader(out / "report.pdf")
            if (
                manifest(out)["mode"] != name
                or not report.pages
                or not report.pages[0].extract_text()
            ):
                raise RuntimeError(f"{name} export failed")
            for key, rows in study.tables.items():
                with (out / f"{key}.csv").open(encoding="utf-8", newline="") as f:
                    if len(list(csv.DictReader(f))) != len(rows):
                        raise RuntimeError(f"Incorrect row count for {name}/{key}")
            results.append(dict(mode=name, pages=len(report.pages), tables=len(study.tables)))
    http = build_opener(ProxyHandler({}))
    with Workbench(db, port=0) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            for path, marker in [("/", b"VISTA Lab"), ("/research", b"dpMeasureGo")]:
                with http.open(server.url + path, timeout=10) as response:
                    if marker not in response.read():
                        raise RuntimeError("Workbench assets are missing")
        finally:
            server.shutdown()
            worker.join(timeout=5)
    return dict(environment=info, studies=results, loopback=True, camera=check_camera(index))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--camera-index", type=int, help="Explicitly opt in to one in-memory camera frame"
    )
    cli.add_argument("--output", type=Path, help="New file for the numerical verification record")
    args = cli.parse_args()
    if args.output and args.output.exists():
        cli.error("Choose a new output file to preserve the earlier check.")
    with TemporaryDirectory() as temp:
        result = check(Path(temp), args.camera_index)
    value = json.dumps(result, indent=2, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(value + "\n")
    print(value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
