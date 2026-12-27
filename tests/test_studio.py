"""End-to-end exercises with real loopback HTTP, JavaScript and download handlers."""

from zipfile import ZipFile

import pytest

from vista_lab.research.review import demo_clip


@pytest.fixture
def studio(app, browser):
    errors = []
    page = browser.new_page(viewport={"width": 1366, "height": 890}, accept_downloads=True)
    page.on("pageerror", lambda e: errors.append(str(e)))
    yield page, app.url + "/research#"
    page.close()
    assert not errors


def ready(page):
    page.locator("#busy").wait_for(state="hidden", timeout=60000)
    assert page.locator("#alert").is_hidden(), page.inner_text("#alert")


def responsive(page):
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")


@pytest.mark.browser
def test_annotation_interface(studio, tmp_path):
    from playwright.sync_api import expect

    page, url = studio
    page.goto(url + "review")
    ready(page)
    page.wait_for_function(
        "document.querySelector('#markCanvas').getContext('2d').getImageData(60,180,1,1).data[0]>170"
    )
    page.click("#markCanvas")
    expect(page.locator("#markStatus")).to_have_text("Visible")
    page.click("#markNext")
    page.click("#markHide")
    expect(page.locator("#reviewCount")).to_have_text("2 / 120")
    page.click("#markUndo")
    page.click("#saveDraft")
    ready(page)
    page.reload()
    ready(page)
    expect(page.locator("#reviewCount")).to_have_text("1 / 120")
    page.click("#useTruth")
    page.click("#reviewScore")
    ready(page)
    expect(page.locator("#reviewSummary")).to_contain_text("111 visible")
    expect(page.locator("#reviewSummary")).to_contain_text("4 raw misses")
    with page.expect_download() as item:
        page.locator('#reviewLinks a[href$="bundle.zip"]').click()
    with ZipFile(item.value.path()) as bundle:
        assert "report.pdf" in bundle.namelist()
        assert not any(n.endswith((".avi", ".jpg")) for n in bundle.namelist())
    page.click("#historyOpen")
    ready(page)
    expect(page.locator(".historyEntry")).to_have_count(1)
    page.click("#historyClose")
    source = tmp_path / "sample.avi"
    demo_clip(source)
    page.set_input_files("#reviewFile", source)
    ready(page)
    expect(page.locator("#clipLabel")).to_contain_text("Local video")
    page.set_input_files(
        "#labelsIn",
        dict(
            name="manual.csv",
            mimeType="text/csv",
            buffer=b"frame_index,x_px,y_px,visible\n0,60,180,1\n",
        ),
    )
    ready(page)
    expect(page.locator("#reviewCount")).to_have_text("1 / 120")
    page.click("#reviewScore")
    ready(page)
    expect(page.locator("#reviewSummary")).to_contain_text("119 unlabelled")
    responsive(page)


@pytest.mark.browser
def test_multi_interface(studio, tmp_path):
    from playwright.sync_api import expect

    page, url = studio
    page.goto(url + "multi")
    ready(page)
    expect(page.locator("#multiScores tbody tr")).to_have_count(3)
    expect(page.locator("#multiScores")).to_contain_text("98.4%")
    page.select_option("#multiFocus", "1")
    page.click("#multiJump")
    assert 59 <= int(page.input_value("#motIndex")) <= 67
    page.uncheck("#multiCoast")
    page.click("#motNext")
    source = tmp_path / "hidden.avi"
    demo_clip(source)
    page.set_input_files("#multiFile", source)
    ready(page)
    expect(page.locator("#multiSummary")).to_contain_text("No independent labels")
    page.locator("#multiReference summary").click()
    page.set_input_files(
        "#multiCSV",
        dict(
            name="targets.csv",
            mimeType="text/csv",
            buffer=b"frame_index,target_id,x_px,y_px,visible\n0,4,60,180,1\n",
        ),
    )
    page.click("#multiRerun")
    ready(page)
    expect(page.locator("#multiScores tbody tr")).to_have_count(2)
    expect(page.locator("#multiScores tbody tr").first).to_contain_text("100.0%")
    responsive(page)
    page.click("#reviewTab")
    ready(page)
    expect(page.locator("#reviewCount")).to_have_text("0 / 120")


@pytest.mark.browser
def test_synchronized_replay(studio, tmp_path):
    from pathlib import Path

    from playwright.sync_api import expect

    page, url = studio
    page.goto(url + "sync")
    ready(page)
    expect(page.locator("#svIndex")).to_have_value("99")
    expect(page.locator("#syncRule")).to_contain_text("90 of 210")
    page.click("#svPrev")
    expect(page.locator("#syncStatus")).to_have_text("0 of 5 fingers matched")
    page.click("#syncFirst")
    expect(page.locator("#svIndex")).to_have_value("99")
    page.locator("#syncTable button").first.click()
    expect(page.locator("#svIndex")).to_have_value("119")
    page.select_option("#syncQuantity", "fsr_adc")
    page.click("#syncEdit")
    page.set_input_files(
        "#syncZip", Path(__file__).parents[1] / "examples/VISTA-Lab-Synthetic-Hand.zip"
    )
    ready(page)
    page.select_option("#syncMode", "M0")
    page.select_option("#syncCycle", "2")
    page.check("#syncPair")
    page.fill("#syncFrame", "0")
    page.fill("#syncEndFrame", "60")
    page.fill("#syncEndTime", "1000")
    page.click("#syncApply")
    ready(page)
    expect(page.locator("#syncModeName")).to_contain_text("M0")
    expect(page.locator("#syncRule")).to_contain_text("0.5000")
    expect(page.locator("#syncSummary")).to_contain_text("3000 ms")
    expect(page.locator("#syncTable button")).to_have_count(0)
    page.click("#syncEdit")
    video = tmp_path / "sample.avi"
    demo_clip(video)
    page.set_input_files("#syncVideo", video)
    ready(page)
    page.fill("#syncOffset", "-10000")
    page.click("#syncApply")
    ready(page)
    expect(page.locator("#syncType")).to_contain_text("Local video")
    expect(page.locator("#syncFirst")).to_be_disabled()
    expect(page.locator("#syncSummary")).to_contain_text("600 outside")
    page.click("#syncEdit")
    responsive(page)


@pytest.mark.browser
def test_tuning_ui(studio, tmp_path):
    from playwright.sync_api import expect
    from test_tune import record

    from vista_lab.research.preset import Preset

    page, url = studio
    page.goto(url + "tune")
    ready(page)
    expect(page.locator("#tuneRank tbody tr")).to_have_count(162)
    expect(page.locator("#tuneReading")).to_contain_text("15 improved")
    page.select_option("#tuneGroup", "Narrow")
    expect(page.locator("#tuneRank tbody tr")).to_have_count(27)
    with page.expect_download() as download:
        page.locator('#tuneLinks a[href$="preset.json"]').click()
    exported = download.value.path()
    preset = Preset.read(exported)
    assert preset.filters.ema_tau_ms == 12
    page.set_input_files("#tuneRestore", exported)
    ready(page)
    expect(page.locator("#tuneChosen")).to_contain_text("Imported")
    page.click("#tuneDemo")
    ready(page)
    expect(page.locator("#tuneRun a")).to_be_visible()
    page.select_option("#tuneInput", "open")
    dev = record(tmp_path, "development", 32)
    test = record(tmp_path, "test", 76)
    for field, path in [
        ("Dev", dev.video),
        ("DevCSV", dev.labels),
        ("Test", test.video),
        ("TestCSV", test.labels),
    ]:
        page.set_input_files("#tune" + field, path)
    page.click("#tuneStart")
    ready(page)
    expect(page.locator("#tuneSource")).to_contain_text("Local video")
    page.set_input_files("#tuneTry", test.video)
    ready(page)
    expect(page.locator("#tuneRun a")).to_be_visible()
    rid = page.locator("#tuneRun a").get_attribute("href").split("=")[1]
    responsive(page)
    page.locator("#tuneRun a").click()
    expect(page.locator("#runs")).to_have_value(rid)


@pytest.mark.browser
def test_depth_interface(studio):
    from playwright.sync_api import expect

    page, url = studio
    page.goto(url + "depth")
    ready(page)
    expect(page.locator("#dpStatus")).to_have_text("valid")
    page.locator("#dpTable button").first.click()
    expect(page.locator("#dpStatus")).to_have_text("missing right")
    page.click("#dpMeasure summary")
    for name, value in zip(
        ("LX", "LY", "RX", "RY", "Known"), ("320", "180", "290", "180", "1500"), strict=True
    ):
        page.fill("#dp" + name, value)
    page.click("#dpMeasureGo")
    ready(page)
    expect(page.locator("#dpManualNote")).to_contain_text("Z error 0.00 mm")
    page.click("#dpPlanes")
    ready(page)
    page.click("#dpTop")
    page.click("#dpMap")
    expect(page.locator("#dpSummary")).to_contain_text("XYZ")
    with page.expect_download() as item:
        page.locator('#dpLinks a[href$="depth.npz"]').click()
    with ZipFile(item.value.path()) as table:
        assert set(table.namelist()) == {"z_mm.npy", "valid.npy", "disparity_px.npy"}
    responsive(page)


@pytest.mark.browser
def test_independent_label_review(studio):
    from playwright.sync_api import expect

    page, url = studio
    page.goto(url + "review")
    ready(page)
    page.click("#useTruth")
    page.set_input_files(
        "#secondLabels",
        dict(
            name="other.csv",
            mimeType="text/csv",
            buffer=b"frame_index,x_px,y_px,visible\n0,60,180,1\n1,,,0\n2,50,95,1\n",
        ),
    )
    ready(page)
    expect(page.locator("#agreementSummary")).to_contain_text("3 shared frames")
    expect(page.locator("#reviewCount")).to_have_text("120 / 120")
    expect(page.locator("#disputedFrames button")).to_have_count(2)
    page.locator("#disputedFrames button").first.click()
    page.click("#markHide")
    expect(page.locator("#agreementResults")).to_be_hidden()
    responsive(page)


@pytest.mark.browser
def test_clock_interaction(studio):
    from pathlib import Path

    from playwright.sync_api import expect

    page, url = studio
    page.goto(url + "sync")
    ready(page)
    page.click("#syncEdit")
    page.check("#syncPair")
    page.fill("#syncFrame", "99")
    page.fill("#syncEndFrame", "186")
    page.fill("#syncEndTime", "2900")
    page.set_input_files(
        "#syncChecks", Path(__file__).parents[1] / "examples/validation/synthetic-events.csv"
    )
    page.click("#syncApply")
    ready(page)
    expect(page.locator("#syncCheckSummary")).to_contain_text("5 of 5 held-out events")
    expect(page.locator("#syncCheckTable tbody tr")).to_have_count(5)
    with page.expect_download() as download:
        page.locator('#syncLinks a[href$="checkpoints.csv"]').click()
    assert "thumb" in download.value.path().read_text()
    page.click("#syncEdit")
    page.select_option("#syncCycle", "2")
    assert page.input_value("#syncChecks") == ""
    responsive(page)


@pytest.mark.browser
def test_raw_pair_import(studio):
    import json

    import cv2
    from playwright.sync_api import expect
    from test_rig import identity_rig

    from vista_lab.research.stereo import example_stream

    page, url = studio
    page.goto(url + "depth")
    ready(page)
    page.click("#dpImport")
    page.select_option("#dpKind", "images")
    page.set_input_files(
        "#dpRig",
        dict(
            name="rectification.json",
            mimeType="application/json",
            buffer=json.dumps(identity_rig()).encode(),
        ),
    )
    ready(page)
    expect(page.locator("#dpGeometryInfo")).to_contain_text("Raw views selected")
    _, a, b, _ = next(example_stream())
    for side, img in (("Left", a), ("Right", b)):
        ok, data = cv2.imencode(".png", img)
        assert ok
        page.set_input_files(
            "#dp" + side, dict(name=side + ".png", mimeType="image/png", buffer=data.tobytes())
        )
    page.set_input_files(
        "#dpReference",
        dict(name="ref.csv", mimeType="text/csv", buffer=b"frame_index,reference_z_mm\n0,940\n"),
    )
    page.check("#dpConfirm")
    page.click("#dpStart")
    ready(page)
    expect(page.locator("#dpSummary")).to_contain_text("Compared 1 of 1")
    with page.expect_download() as item:
        page.locator('#dpLinks a[href$="rectification.json"]').click()
    assert json.loads(item.value.path().read_text()) == identity_rig()
    page.click("#dpImport")
    page.click("#dpClearMaps")
    expect(page.locator("#dpConfirm")).not_to_be_checked()
    page.select_option("#dpKind", "points")
    assert not page.locator("#dpReference").input_value()
    responsive(page)
