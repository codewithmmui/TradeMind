"""Capture documentation screenshots from a running synthetic demo."""

import argparse
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

CHARTS = ["equity-chart", "weekday-chart", "symbol-chart", "pattern-chart"]
REVIEW_WEEK = "2026-10-14"


def wait_for_demo_dashboard(page: Page, url: str) -> None:
    """Open a fresh demo journal and wait for its rendered Chart.js canvases."""
    page.goto(url)
    expect(page.get_by_role("heading", name="Trading dashboard")).to_be_visible()
    expect(page.get_by_text("Synthetic demo", exact=True)).to_be_visible()
    expect(page.get_by_text("300 closed trades", exact=False)).to_be_visible()
    page.wait_for_function(
        """ids => ids.every(id => {
            const chart = window.Chart?.getChart(id);
            return chart && chart.width > 0 && chart.data.datasets[0].data.length > 0;
        })""",
        arg=CHARTS,
    )


def capture(url: str, output: Path) -> None:
    """Save the demo dashboard, flagged trades, coach report, and mobile dashboard."""
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            desktop = browser.new_page(viewport={"width": 1440, "height": 960})
            wait_for_demo_dashboard(desktop, url)
            desktop.screenshot(path=output / "dashboard.png", full_page=True, animations="disabled")

            desktop.get_by_role("link", name="Flagged trades", exact=True).click()
            expect(desktop.get_by_role("region", name="Flagged trade results")).to_be_visible()
            expect(desktop.get_by_role("columnheader", name="Reason")).to_be_visible()
            desktop.screenshot(path=output / "flagged-trades.png", animations="disabled")

            desktop.get_by_role("link", name="AI Coach", exact=True).click()
            desktop.get_by_label("Date within the week (IST)").fill(REVIEW_WEEK)
            desktop.get_by_role("button", name="Generate report").click()
            expect(desktop.get_by_role("heading", name="Weekly summary")).to_be_visible()
            expect(desktop.get_by_text("Template report", exact=False)).to_be_visible()
            desktop.screenshot(path=output / "coach-report.png", animations="disabled")

            mobile = browser.new_page(
                viewport={"width": 390, "height": 1050}, is_mobile=True, has_touch=True
            )
            wait_for_demo_dashboard(mobile, url)
            mobile.screenshot(path=output / "mobile.png", animations="disabled")
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("docs/screenshots"))
    args = parser.parse_args()
    capture(args.url, args.output)
