"""Shared local application and headless browser fixtures."""

import os
import shutil
import threading

import pytest

from vista_lab.server import Workbench


@pytest.fixture
def app(tmp_path):
    with Workbench(tmp_path / "data.sqlite", port=0) as workbench:
        worker = threading.Thread(target=workbench.serve_forever, daemon=True)
        worker.start()
        try:
            yield workbench
        finally:
            workbench.shutdown()
            worker.join(3)


@pytest.fixture
def browser():
    api = pytest.importorskip("playwright.sync_api")
    binary = (
        os.environ.get("VISTA_CHROMIUM")
        or shutil.which("chromium")
        or shutil.which("google-chrome")
    )
    with api.sync_playwright() as engine:
        if not binary and not os.path.isfile(engine.chromium.executable_path):
            pytest.skip("Install Chromium to run the browser suite")
        b = engine.chromium.launch(headless=True, executable_path=binary)
        try:
            yield b
        finally:
            b.close()
