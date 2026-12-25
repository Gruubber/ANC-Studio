import os
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from main import app

s = uvicorn.Server(uvicorn.Config(app, port=8766, log_level="warning"))
threading.Thread(target=s.run, daemon=True).start()
for _ in range(100):
    if s.started:
        break
    time.sleep(0.05)
assert s.started, "Could not start test server on port 8766"
with sync_playwright() as playwright:
    b = playwright.chromium.launch(
        executable_path=os.getenv("CHROMIUM_PATH"),
        args=[
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            "--use-file-for-fake-audio-capture="
            + str(Path("static/demo.wav").resolve()),
        ],
    )
    page = b.new_page(viewport={"width": 1440, "height": 1000})
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: print(e.type, e.text) if e.type == "error" else None)
    page.goto("http://127.0.0.1:8766/")
    page.wait_for_selector("#metrics tr")

    def shot(name):
        if os.getenv("ANC_SCREENSHOTS"):
            page.screenshot(
                path=str(Path(os.environ["ANC_SCREENSHOTS"]) / (name + ".png")),
                full_page=True,
            )

    def click(sel):
        page.locator(sel).click()

    def run():
        with page.expect_response("**/api/process/compare") as response:
            click("#run")
        assert response.value.ok, response.value.text()[:200]
        page.wait_for_selector("#run:enabled")
        print(page.locator("#metrics").inner_text(), flush=True)

    shot("desk")
    for width in [1180, 1024, 900, 390]:
        page.set_viewport_size({"width": width, "height": 900})
        dimensions = page.evaluate(
            """()=>[document.body.scrollWidth,...[...document.querySelectorAll(".scroll,.tabs")].map(x=>x.scrollWidth-x.clientWidth)]"""
        )
        assert dimensions == [width, 0, 0], dimensions
        if width == 390:
            shot("phone")
    page.set_viewport_size({"width": 1360, "height": 950})
    for name in [
        "convergence",
        "spectrum",
        "spectrogram",
        "coefficients",
        "performance",
    ]:
        click('[data-view="' + name + '"]')
        if name != "performance":
            assert page.locator("#plot").is_visible()
        if name == "spectrogram":
            shot("heat")
    click('[aria-label="Play Clean"]')
    page.wait_for_selector('[aria-label="Pause Clean"]')
    click('[aria-label="Play LMS"]')
    click('[aria-label="Pause LMS"]')
    page.select_option("#noise", "Electrical Hum")
    page.select_option("#hum", "60")
    run()
    click("#resetSettings")
    assert not page.locator("#hum").is_visible()
    click("#history")
    click(".entry button")
    assert (
        page.locator("#hum").input_value() == "60" and page.locator("#hum").is_visible()
    )
    for choice in ["csv", "json"]:
        click("#export")
        with page.expect_download() as dl:
            click("#" + choice)
        print(dl.value.suggested_filename, dl.value.path().stat().st_size)
    click("#resetSettings")
    page.locator("#uploadFile").set_input_files("static/demo.wav")
    page.fill("[name=num_taps]", "4")
    run()
    page.select_option("#mode", "Manual")
    page.fill("#mu", "0.02")
    page.select_option("#noise", "Sinusoidal")
    page.fill("#frequency", "1200")
    click("#advanced summary")
    page.fill("[name=epsilon]", "1e-7")
    run()
    assert "0.020000" in page.locator("#actual").inner_text()
    click("#resetSettings")
    click("#guide")
    click("#help [data-close]")
    click("#record")
    page.get_by_text("Stop recording · 1 s").wait_for()
    click("#record")
    page.wait_for_function(
        "document.querySelector('#source').selectedOptions[0].textContent === 'Recording.wav'"
    )
    run()
    print("mic processed", page.locator("#info").inner_text())
    page.select_option("#noise", "My recording")
    assert not page.locator("#seed").is_visible()
    click("#run")
    assert "separate noise" in page.locator("#message").inner_text()
    page.locator("#noiseFile").set_input_files("static/demo.wav")
    page.wait_for_selector("#noisePreview")
    run()
    assert "Trimmed" in page.locator("#message").inner_text()
    click("#history")
    click(".entry button >> nth=0")
    assert page.locator("#noisePanel").is_visible()
    assert not page.locator("#noisePreview").is_visible()
    click("#recordNoise")
    page.get_by_text("Stop recording · 1 s").wait_for()
    click("#recordNoise")
    page.wait_for_selector("#noisePreview")
    assert page.locator("#source").input_value() == "demo"
    run()
    assert "Repeated" in page.locator("#message").inner_text()
    shot("recorded")
    page.set_viewport_size({"width": 375, "height": 850})
    assert page.evaluate("document.body.scrollWidth") == 375
    shot("recorded-mobile")
    click("#clearNoise")
    assert not page.locator("#noisePreview").is_visible()
    click("#resetSettings")
    assert page.locator("#seed").is_enabled()
    assert not page.locator("#noisePanel").is_visible()
    assert not errors, errors
    print("Browser checks passed")
    b.close()
