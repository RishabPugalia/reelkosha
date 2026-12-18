"""Optional local browser smoke test. Needs Playwright and Chromium with H.264."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import socket
import time
import urllib.request

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def test(base):
    errors = []
    with sync_playwright() as pw:
        chrome = os.environ.get("REELKOSHA_TEST_CHROME")
        browser = pw.chromium.launch(
            executable_path=chrome,
            args=[
                "--disable-background-networking",
                "--disable-component-update",
                "--disable-sync",
                "--disable-gpu",
                "--no-zygote",
            ],
        )
        page = browser.new_page(viewport={"width": 1312, "height": 920})
        page.route(
            "**/*",
            lambda route: (
                route.continue_() if route.request.url.startswith(base + "/") else route.abort()
            ),
        )
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.set_default_timeout(12000)

        def button(text):
            return page.get_by_role("button", name=text, exact=True)

        def at(t):
            page.wait_for_function(
                "t=>{const v=document.querySelector('video');return v && v.videoWidth>0 && Math.abs(v.currentTime-t)<0.2}",
                arg=t,
            )

        page.goto(base)
        expect(page.locator(".scene-row")).to_have_count(20, timeout=20000)
        at(0)
        button("Bar chart").click()
        expect(page.locator(".scene-info h2")).to_have_text("Bar chart")
        at(12)
        button("Compare").click()
        page.wait_for_function(
            "()=>[...document.querySelectorAll('figure img')].filter(i=>i.naturalWidth>0).length===2"
        )
        page.keyboard.press("Escape")
        button("Save scene").click()
        button("Saved").click()
        at(12)
        expect(page.locator(".transcript .now time")).to_have_text("00:12")
        button("Ask").click()
        button("Where is the confusion matrix displayed?").click()
        expect(page.locator(".proof-img").first).to_be_visible(timeout=15000)
        at(6)
        page.locator(".upload").click()
        page.locator("input[type=file]").first.set_input_files(str(ROOT / "samples/charts.mp4"))
        page.locator("input[name=title]").fill("My silent upload")
        page.locator("select[name=method]").select_option("visual")
        button("Upload and index").click()
        expect(page.locator(".video-item").first).to_contain_text("5 scenes", timeout=30000)
        page.locator("nav").get_by_role("button", name="Scenes", exact=True).click()
        page.get_by_label("Filter scenes by video").select_option(label="My silent upload")
        expect(page.locator(".scene-row")).to_have_count(5)
        page.locator(".scene-row").nth(3).click()
        at(18)
        button("Inspect frame").click()
        page.wait_for_function("()=>document.querySelector('figure img')?.naturalWidth===1280")
        page.keyboard.press("Escape")
        for width in [1360, 1024, 860, 768, 390, 360]:
            page.set_viewport_size({"width": width, "height": 845})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
        button("Library").click()
        page.locator('[title="Remove upload"]').click()
        button("Remove video").click()
        expect(page.locator(".video-item")).to_have_count(4)
        assert not errors, errors
        print(
            "PASS: playback, comparison, bookmark, visual Ask, upload, five chapters, frame inspection, viewport widths, deletion"
        )
        browser.close()


if __name__ == "__main__":
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as home:
        env = dict(
            os.environ,
            REELKOSHA_PORT=str(port),
            REELKOSHA_NO_BROWSER="1",
            REELKOSHA_DATA=home,
            REELKOSHA_LLM="extractive",
            REELKOSHA_VISION_MODEL="",
        )
        env.pop("REELKOSHA_DATABASE_URL", None)
        proc = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=env)
        try:
            client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(240):
                if proc.poll() is not None:
                    raise RuntimeError("App quit unexpectedly")
                try:
                    with client.open(base + "/api/library", timeout=2):
                        break
                except OSError:
                    time.sleep(0.25)
            test(base)
        finally:
            proc.terminate()
            proc.wait(timeout=10)
