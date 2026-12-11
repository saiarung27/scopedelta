"""Real Chromium checks for the generated offline report. Development only."""

import json
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from scopedelta.demo import demo_reports
from scopedelta.render import html_report


def verify():
    evidence = Path("build/browser-evidence")
    evidence.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory() as temporary, sync_playwright() as runtime:
        root = Path(temporary)
        report_file = root / "report.html"
        report_file.write_text(html_report(demo_reports()), encoding="utf-8")
        browser = runtime.chromium.launch(headless=True)
        try:
            for label, width, height in (("desktop", 1440, 1000), ("mobile", 390, 844)):
                page = browser.new_page(viewport={"width": width, "height": height})
                errors, requests = [], []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
                page.on("request", lambda request: requests.append(request.url) if request.url.startswith(("http:", "https:")) else None)
                page.goto(report_file.as_uri())
                page.wait_for_function("document.getElementById('added').textContent === '3'")
                assert page.locator(".finding").count() == 3
                assert page.locator("#scenarios button").count() == 5
                page.locator("#search").fill("GITHUB_TOKEN")
                assert page.locator(".finding").count() == 1
                page.locator("#search").fill("")
                page.locator("#category").select_option("network_host")
                assert page.locator(".finding").count() == 1
                page.get_by_role("button", name="Documentation edit", exact=True).click()
                assert page.locator("#added").inner_text() == "0"
                assert page.locator("#verdict").inner_text() == "REVIEW REQUIRED"
                assert page.locator("#empty").is_visible()
                page.get_by_role("button", name="Permission expansion", exact=True).click()
                assert page.locator(".finding").count() == 3
                page.get_by_role("button", name="Opaque addition", exact=True).click()
                assert "opaque artifact" in page.locator("#findings").inner_text().lower()
                page.get_by_role("button", name="Unchanged", exact=True).click()
                assert page.locator("#verdict").inner_text() == "UNCHANGED"
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Horizontal overflow"
                page.get_by_role("button", name="Credential upload", exact=True).click()
                page.screenshot(path=str(evidence / f"{label}.png"), full_page=True)
                assert not errors, errors
                assert not requests, requests
                results.append({"viewport": label, "width": width, "height": height, "console_errors": errors, "outbound_requests": requests, "result": "passed"})
                page.close()
            hostile = demo_reports()
            hostile[0]["title"] = '</script><script>alert("injected")</script>'
            hostile_file = root / "hostile.html"
            hostile_file.write_text(html_report(hostile), encoding="utf-8")
            page = browser.new_page()
            dialogs = []
            page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
            page.goto(hostile_file.as_uri())
            assert page.locator("#title").inner_text() == hostile[0]["title"]
            assert not dialogs
            results.append({"case": "hostile report title", "result": "rendered as literal text"})
            page.close()
        finally:
            browser.close()
    (evidence / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    verify()
