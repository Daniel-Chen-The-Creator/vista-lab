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
