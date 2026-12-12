import socket
from threading import Thread
from time import monotonic, sleep

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from app.main import create_app


@pytest.fixture
def live_url(tmp_path, monkeypatch):
    for name in ("OPENAI_API_KEY", "RENDER_EXTERNAL_URL"):
        monkeypatch.delenv(name, raising=False)

    app = create_app(tmp_path / "browser-smoke.db", live_demo=False)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", ws="none"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.02)
            assert server.started, "Uvicorn did not start the Playwright smoke-test server"
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def test_synthetic_demo_journey(live_url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            page.goto(live_url)
            page.keyboard.press("Tab")
            expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page.locator("#content")).to_be_focused()
            page.get_by_role("button", name="Load demo data").click()
            expect(page.get_by_role("status")).to_have_text("300 trades added.")
            chart_ids = ["equity-chart", "weekday-chart", "symbol-chart", "pattern-chart"]
            for chart_id in chart_ids:
                expect(page.locator(f"#{chart_id}")).to_be_visible()
            page.wait_for_function(
                """ids => ids.every(id => {
                    const chart = window.Chart?.getChart(id);
                    return chart && chart.width > 0 && chart.data.datasets[0].data.length > 0;
                })""",
                arg=chart_ids,
            )

            page.get_by_role("link", name="Flagged trades").click()
            page.get_by_label("Pattern", exact=True).select_option("tilt_streak")
            page.get_by_role("button", name="Apply filter").click()
            results = page.get_by_role("region", name="Flagged trade results")
            results.focus()
            expect(results).to_be_focused()
            expect(
                page.get_by_text("First new trade after 3 consecutive realized losses.", exact=True)
            ).to_be_visible()

            page.get_by_role("link", name="AI Coach").click()
            page.get_by_label("Date within the week (IST)").fill("2026-10-14")
            page.get_by_role("button", name="Generate report").click()
            for heading in ("Weekly summary", "Habits to fix", "Rule for next week"):
                expect(page.get_by_role("heading", name=heading)).to_be_visible()
            expect(page.get_by_text("Template report", exact=False)).to_be_visible()
            expect(page.get_by_text("Educational tool, not financial advice.")).to_be_visible()
            assert not errors
        finally:
            browser.close()
