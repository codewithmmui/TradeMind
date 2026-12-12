import html
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app

from .test_api import ORIGIN


def test_dashboard_renders_scoped_chart_data_and_loads_local_assets(tmp_path: Path):
    with TestClient(create_app(tmp_path / "pages.db")) as client:
        dashboard = client.get("/")
        assert dashboard.status_code == 200
        for chart in ("equity", "weekday", "symbol", "pattern"):
            assert f'id="{chart}-chart"' in dashboard.text
        chart_data = re.search(
            r'<script type="application/json" id="dashboard-data">(.*?)</script>', dashboard.text
        )
        assert chart_data
        data = json.loads(chart_data.group(1))
        assert len(data["equity"]) == 301
        assert data["close_dates"][0] is None
        assert len(data["patterns"]) == 6
        assert sum(data["symbol"].values()) == data["equity"][-1]
        for asset in ("theme.css", "dashboard.js", "vendor/chart-4.6.3.umd.min.js"):
            assert client.get(f"/static/{asset}").status_code == 200


def test_flagged_page_filters_and_displays_reasons(tmp_path: Path):
    with TestClient(create_app(tmp_path / "pages.db")) as client:
        assert client.get("/flags", params={"pattern": ""}).status_code == 200
        flagged = client.get("/flags", params={"pattern": "tilt_streak", "page": 999})
        assert flagged.status_code == 200
        assert "First new trade after" in flagged.text
        assert "consecutive realized losses" in flagged.text
        assert "SYNTH" in flagged.text
        assert "Held this loser" not in flagged.text
        assert client.get("/flags", params={"pattern": "unknown"}).status_code == 422


def test_upload_page_and_manual_form(tmp_path: Path):
    with TestClient(create_app(tmp_path / "pages.db")) as client:
        upload = client.get("/trades/import")
        assert upload.status_code == 200
        assert "CSV columns" in upload.text
        assert 'enctype="multipart/form-data"' in upload.text

        form = client.get("/trades/new")
        assert form.status_code == 200
        assert "Opened at (IST)" in form.text
        assert "Educational tool, not financial advice." in form.text
        trade = {
            "symbol": "SYNTHABC",
            "side": "long",
            "quantity": "2",
            "opened_at": "2026-08-03T10:00",
            "closed_at": "2026-08-04T11:00",
            "entry_price": "100",
            "exit_price": "110",
            "setup": "<script>private</script>",
            "target_price": "95",
        }
        rejected = client.post("/trades/new", data=trade, headers=ORIGIN)
        assert rejected.status_code == 422
        assert "A long target must be above the entry price" in rejected.text
        assert html.escape(trade["setup"]) in rejected.text
        assert trade["setup"] not in rejected.text

        accepted = client.post("/trades/new", data={**trade, "target_price": "120"}, headers=ORIGIN)
        assert accepted.status_code == 200
        assert "1 closed trade" in accepted.text
        assert "1 trade added." in accepted.text
        assert client.get("/api/analytics").json()["metrics"]["net_pnl_paise"] == 2000


def test_coach_page_and_api_have_the_same_template_report(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(create_app(tmp_path / "pages.db")) as client:
        page = client.get("/coach")
        assert page.status_code == 200
        assert "Generate report" in page.text
        assert "Weekly summary" not in page.text

        week = "2026-10-14"
        page = client.post("/coach", data={"week": week}, headers=ORIGIN)
        result = client.post("/api/coach", json={"week": week}, headers=ORIGIN)
        assert page.status_code == result.status_code == 200
        assert result.headers["cache-control"] == "private, no-store"
        report = result.json()
        assert report["mode"] == "template"
        assert report["week_start"] == "2026-10-12"
        assert len(report["habits"]) == 3
        assert html.escape(report["summary"], quote=False) in page.text
        assert report["next_week_rule"] in page.text
        assert "Educational tool, not financial advice." in page.text
        assert client.post("/api/coach", json={"week": week}).status_code == 403


def test_coach_uses_configured_provider_only_when_report_requested(tmp_path: Path, monkeypatch):
    from dataclasses import replace

    from app import main
    from app.coach import template_report

    seen_config = []

    async def mocked_coach(activity, *, api_key, model):
        seen_config.append((api_key, model))
        fallback = template_report(activity)
        return replace(fallback, mode="openai", summary="Mocked provider summary.")

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setattr(main, "generate_report", mocked_coach)
    with TestClient(create_app(tmp_path / "pages.db")) as client:
        assert "weekly totals and pattern counts" in client.get("/coach").text
        assert seen_config == []
        page = client.post("/coach", data={"week": "2026-10-14"}, headers=ORIGIN)
        assert page.status_code == 200
        assert "Mocked provider summary." in page.text
        assert "OpenAI-assisted" in page.text
        assert seen_config == [("test-key", "test-model")]
