"""Optional headless viewer checks. Run with python -m tools.browser."""

import argparse
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from riftmap.engine import html, scan, serialize


def smoke(screen: Path | None = None) -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width": 1440, "height": 884})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: errors.append(r.url) if r.url.startswith("http") else None)
        page.set_default_timeout(4000)
        page.set_content(html(Path("riftmap/demo.json").read_text()))
        page.locator("#details .title").wait_for()
        assert "ledger.py" in page.locator("#details").inner_text()
        if screen:
            screen.parent.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=str(screen))
        page.locator("#isolate").click()
        assert "dependents" in page.locator("#scope").inner_text()
        page.locator("#in").click()
        assert "125%" in page.locator("#scale").inner_text()
        page.locator("#fit").click()
        page.locator("#typing").check()
        page.locator(".tabs button").last.click()
        assert page.locator(".links .row").count() > 0
        with page.expect_download() as download:
            page.locator(".export-tests").click()
        tests = download.value.path().read_text().splitlines()
        assert len(tests) == len(set(tests)) == 5
        assert all(path.endswith(".py") for path in tests)
        page.locator("[data-filter=changed]").click()
        assert page.locator("#tree .row").count() == 3
        page.keyboard.press("Escape")
        page.keyboard.press("/")
        page.locator("#query").fill("refunds.py")
        page.keyboard.press("ArrowDown")
        assert page.locator("#tree [data-path]:focus").count() == 1
        page.locator("#query").focus()
        page.keyboard.press("Enter")
        assert page.locator("#details .title").inner_text().strip() == "refunds.py"
        page.locator("[data-view=history]").click()
        page.locator(".range").press("Home")
        assert "1 of 96" in page.locator("#history").inner_text()
        page.locator("[data-view=rules]").click()
        assert "Workers must not" in page.locator("#rules").inner_text()
        page.locator("#rules button").first.click()
        assert page.locator("#canvas").is_visible()
        for selector in ("#export", "#snapshot"):
            with page.expect_download() as save:
                page.locator(selector).click()
            assert save.value.path().stat().st_size > 100
        for width in [1024, 820, 390, 320]:
            page.set_viewport_size({"width": width, "height": 800})
            for target in ["map", "rules", "history"]:
                page.locator(f"[data-view={target}]").click()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
                    width,
                    target,
                )
        report = scan(Path("."), 0)
        report.project = "</script><script>window.injected=true</script>"
        page.goto("about:blank")
        page.set_content(html(serialize(report)))
        assert not page.evaluate("window.injected")
        assert page.locator("#project").text_content() == report.project
        assert not errors, errors
        browser.close()
        print("Browser interactions and offline checks passed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--screen", type=Path)
    smoke(p.parse_args().screen)
