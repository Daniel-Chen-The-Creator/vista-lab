"""Loopback integration, explicit camera consent and optional Chromium checks."""

import json
import os
import shutil
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

import cv2
import numpy as np
import pytest
from pypdf import PdfReader

from vista_lab.db import Store
from vista_lab.live import LiveCamera
from vista_lab.model import DetectionConfig
from vista_lab.server import Workbench
from vista_lab.sources import SourceError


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


def fetch(app, endpoint, *, data=None, headers=None):
    req = Request(app.url + "/api/" + endpoint, data=data, headers=headers or {})
    with urlopen(req, timeout=10) as reply:
        return json.load(reply)


def test_private_loopback(app, monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_: pytest.fail("Unexpected camera access"))
    assert app.server_address[0] == "127.0.0.1"
    assert len(fetch(app, "runs")) == 1
    for headers in [
        {},
        {"X-Vista-Lab": "workbench", "Origin": "https://example.org"},
        {"Host": "example.org", "X-Vista-Lab": "workbench"},
    ]:
        with pytest.raises(HTTPError) as info:
            fetch(app, "camera/start", data=b'{"index":0,"detector":{}}', headers=headers)
        assert info.value.code == 403
    with pytest.raises(HTTPError) as info:
        fetch(app, "run/../../other-file")
    assert info.value.code == 404


class FakeCamera:
    released = False

    def isOpened(self):
        return True

    def get(self, _):
        return 30.0

    def read(self):
        return True, np.zeros((120, 160, 3), np.uint8)

    def release(self):
        self.released = True


def test_idle_release(monkeypatch):
    mock = FakeCamera()
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: mock)
    device = LiveCamera(0.08)
    live = device.start(0, DetectionConfig())
    assert "token" in live and live["frames"][0]["idx"] == 0
    with pytest.raises(SourceError, match="Another"):
        device.start(0, DetectionConfig())
    assert device.frame(live["token"])["frame"]["idx"] == 1
    assert device.reset(live["token"])["generation"] == 1
    fresh = device.frame(live["token"])["frame"]
    assert fresh["idx"] == 2 and fresh["generation"] == 1
    with pytest.raises(SourceError):
        device.reset("unrelated-device")

    until = time.monotonic() + 2
    while not mock.released and time.monotonic() < until:
        time.sleep(0.01)
    assert mock.released
    with pytest.raises(SourceError, match="expired"):
        device.frame(live["token"])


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


@pytest.mark.browser
def test_browser_controls_download_and_offline_replay(app, browser, tmp_path):
    from playwright.sync_api import expect

    page = browser.new_page(viewport={"width": 1366, "height": 768}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(15000)
    page.goto(app.url)
    page.locator('#play[aria-label="Pause"]').click()
    first = page.locator("#runs").input_value()
    timeline = page.locator("#seek")
    box = timeline.bounding_box()
    page.mouse.move(box["x"] + 9, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + 0.55 * box["width"], box["y"] + box["height"] / 2, steps=9)
    page.mouse.up()
    assert 95 < int(timeline.input_value()) < 135
    timeline.fill("74")
    assert page.inner_text("#status") == "Predicted"
    assert page.inner_text("#quality") == "N/A"
    page.click("#next")
    assert timeline.input_value() == "75"
    page.click("#prev")
    assert timeline.input_value() == "74"
    page.locator("#pathLayer").uncheck()
    page.locator("#pathLayer").check()
    page.select_option("#rate", "2")
    page.click("#restart")
    expect(timeline).not_to_have_value("0")
    page.locator('#play[aria-label="Pause"]').click()
    page.click("#compareTab")
    assert page.locator("#scores tbody tr").count() >= 2
    page.locator("#failures button").first.click()
    assert page.locator("#track").is_visible()
    page.click("#new")
    page.select_option("#scene", "stationary")
    page.fill("#seed", "63")
    page.click("#start")
    page.locator('#play[aria-label="Pause"]').click()
    second = page.input_value("#runs")
    assert second != first
    page.select_option("#runs", first)
    expect(page.locator("#metadata")).to_contain_text(first[:12])
    assert timeline.input_value() == "0"
    page.click("#handTab")
    page.wait_for_selector("#digits tbody tr")
    assert page.locator("#digits tbody tr").count() == 5
    page.select_option("#finger", "thumb")
    page.select_option("#cycle", "2")
    page.click("#handPlay")
    expect(page.locator("#handSeek")).not_to_have_value("0")
    page.click("#handPlay")
    page.locator("#handSeek").fill("50")
    assert "1000" in page.inner_text("#handTime")
    page.click("#trackingTab")
    with page.expect_download() as download:
        page.click("#pdf")
    assert len(PdfReader(download.value.path()).pages) >= 3
    with page.expect_download() as download:
        page.click("#export")
    with ZipFile(download.value.path()) as archive:
        assert archive.testzip() is None
        assert {"report.pdf", "config.json", "replay.html", "tracks.csv"} <= set(archive.namelist())
        assert json.loads(archive.read("config.json"))["run_id"] == first
        html = archive.read("replay.html").decode()
    for width, height in [(1280, 720), (1440, 900), (390, 844)]:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        if width > 800:
            assert (
                page.locator("#curve").bounding_box()["y"]
                + page.locator("#curve").bounding_box()["height"]
                <= height
            )
    page.close()
    offline = browser.new_page(offline=True)
    offline.on("pageerror", lambda e: errors.append(str(e)))
    offline.on(
        "request", lambda r: errors.append(r.url[:100]) if r.url.startswith("http") else None
    )
    offline.set_content(html)
    offline.locator('#play[aria-label="Pause"]').click()
    offline.locator("#seek").fill("78")
    assert "Reacquired" in offline.inner_text("#status")
    offline.click("#handTab")
    offline.wait_for_selector("#digits tbody tr")
    offline.close()
    assert not errors


@pytest.mark.browser
def test_camera_consent_and_stop(app, browser, monkeypatch):
    devices = []

    def create(index):
        devices.append(FakeCamera())
        return devices[-1]

    monkeypatch.setattr(cv2, "VideoCapture", create)
    from playwright.sync_api import expect

    p = browser.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(app.url)
    p.click("#new")
    p.select_option("#kind", "camera")
    assert devices == []
    p.click("#start")
    expect(p.locator("#frameIndex")).to_contain_text("LIVE")
    assert p.inner_text("#err") == "N/A"
    assert p.locator("#export").is_disabled()
    p.click("#resetTrack")
    expect(p.locator("#notice")).to_contain_text("Tracking history reset")
    assert len(devices) == 1 and not devices[0].released
    p.click("#new")
    expect(p.locator("#frameIndex")).to_contain_text("/")
    assert len(devices) == 1 and devices[0].released
    with Store(app.database) as store:
        assert len(store.runs()) == 1
    p.close()
    assert not errors


@pytest.mark.browser
def test_hand_zip_gate_and_separate_clocks(app, browser, tmp_path):
    from playwright.sync_api import expect

    from vista_lab.hand.files import read_pair

    pair = read_pair()
    archive = tmp_path / "hand-fixture.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("fixture/results/simulation/summary.csv", pair.summary)
        z.writestr("fixture/results/simulation/traces.csv", pair.traces)
        z.writestr("fixture/unused.txt", "Ignored archive entry")
    errors = []
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(15000)
    page.goto(app.url)
    page.locator('#play[aria-label="Pause"]').click()
    page.locator("#seek").fill("74")
    expect(page.locator("#zoneState")).to_have_text("Zone · Blocked")
    page.click("#zoneState")
    expect(page.locator("#seek")).to_have_value("99")
    expect(page.locator("#zoneState")).to_have_text("Zone · Mock intent")
    page.locator("#zoneLayer").uncheck()
    assert page.locator("#zoneState").is_hidden()
    page.locator("#zoneLayer").check()
    page.click("#handTab")
    expect(page.locator("#cueList button")).to_have_count(3)
    page.set_input_files("#handFile", str(archive))
    expect(page.locator("#notice")).to_contain_text("Imported 20 summaries")
    expect(page.locator("#batch")).to_have_value(pair.identity)
    page.select_option("#cycle", "2")
    expect(page.locator("#handOrigins")).to_contain_text("M1 start 3000 ms")
    page.locator("#digits button").nth(1).click()
    expect(page.locator("#handTime")).to_have_text("800 ms")
    assert page.input_value("#seek") == "99"
    page.set_input_files("#handFile", str(archive))
    expect(page.locator("#notice")).to_contain_text("Already present")
    expect(page.locator("#batch option")).to_have_count(2)
    page.locator("#cueList button").last.click()
    expect(page.locator("#seek")).to_have_value("136")
    page.click("#new")
    page.click("#zoneOptions summary")
    page.fill("#zone_x", "620")
    page.click("#start")
    expect(page.locator("#formError")).to_contain_text("inside the image")
    page.fill("#zone_x", "380")
    page.fill("#zone_stable_frames", "3")
    page.click("#start")
    page.locator('#play[aria-label="Pause"]').click()
    page.click("#zoneState")
    expect(page.locator("#seek")).to_have_value("97")
    page.close()
    assert not errors


def test_annotated_file_preview_and_private_download(app, tmp_path):
    import io

    file = tmp_path / "ephemeral-user-video.avi"
    writer = cv2.VideoWriter(str(file), cv2.VideoWriter_fourcc(*"MJPG"), 25, (160, 120))
    for i in range(10):
        im = np.zeros((120, 160, 3), np.uint8)
        cv2.circle(im, (30 + i, 55), 13, (0, 128, 255), -1)
        writer.write(im)
    writer.release()
    clip = file.read_bytes()
    labels = b"frame_index,x_px,y_px,visible\n0,30,55,1\n1,31,55,1\n"
    headers = {"X-Video-Bytes": str(len(clip)), "X-Vista-Lab": "workbench"}
    run_id = fetch(app, "video", data=clip + labels, headers=headers)["run_id"]
    assert not list(tmp_path.rglob("input.video"))
    result = fetch(app, "run/" + run_id)
    assert result["meta"]["source"] == "video" and len(result["frames"]) == 10
    assert "image" in result["frames"][0]
    assert result["metrics"]["raw"]["rmse_px"]["n"] == 2
    with (
        urlopen(app.url + "/api/download/" + run_id + ".zip", timeout=15) as reply,
        ZipFile(io.BytesIO(reply.read())) as archive,
    ):
        assert b"data:image/jpeg" not in archive.read("replay.html")
        assert all(file.name.encode() not in archive.read(name) for name in archive.namelist())
        assert "input.video" not in archive.namelist()
    with app.cache_lock:
        app.cache.clear()
    assert "image" not in fetch(app, "run/" + run_id)["frames"][0]
    with pytest.raises(HTTPError) as error:
        fetch(app, "video", data=b"broken", headers=headers)
    assert error.value.code == 400
