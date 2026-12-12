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
