from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app

ORIGIN = {"Origin": "http://testserver"}
CSV_HEADER = "symbol,quantity,opened_at,closed_at,entry_price,exit_price\n"
VALID_ROW = "SYNTHABC,3,2026-08-03T10:00,2026-08-04T11:00,100.05,110\n"


def upload(client: TestClient, content: str):
    return client.post(
        "/trades/import",
        files={"file": ("trades.csv", content, "text/csv")},
        headers=ORIGIN,
        follow_redirects=False,
    )


def test_startup_seed_and_temporary_upload_notice(tmp_path: Path):
    app = create_app(tmp_path / "test.db", live_demo=True)
    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        page = client.get("/").text
        assert "300 closed trades" in page
        assert "Uploads on the live demo are temporary" in page
        assert "Educational tool, not financial advice." in page
    with TestClient(app) as client:
        assert "300 closed trades" in client.get("/").text


def test_csv_import_is_atomic_idempotent_and_isolated(tmp_path: Path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client, TestClient(app) as visitor:
        rejected = upload(client, CSV_HEADER + VALID_ROW + VALID_ROW.replace(",3,", ",0,"))
        assert rejected.status_code == 422
        assert "Row 3" in rejected.text
        assert "300 closed trades" in client.get("/").text

        imported = upload(client, CSV_HEADER + VALID_ROW + VALID_ROW)
        assert imported.status_code == 303
        assert imported.headers["location"] == "/?added=2"
        assert "HttpOnly" in imported.headers["set-cookie"]
        assert "2 closed trades" in client.get("/").text
        assert "300 closed trades" in visitor.get("/").text

        duplicate = upload(client, CSV_HEADER + VALID_ROW + VALID_ROW)
        assert duplicate.headers["location"] == "/?added=0"
        assert "2 closed trades" in client.get("/").text


def test_demo_load_is_idempotent_and_cross_origin_writes_are_rejected(tmp_path: Path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        assert (
            client.post("/trades/demo", headers={"Origin": "https://example.com"}).status_code
            == 403
        )
        for added in (300, 0):
            result = client.post("/trades/demo", headers=ORIGIN, follow_redirects=False)
            assert result.headers["location"] == f"/?added={added}"
        assert "Viewing the shared synthetic demo" not in client.get("/").text


def test_manual_trade_api_uses_shared_validation(tmp_path: Path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        trade = {
            "symbol": "synthabc",
            "quantity": 3,
            "opened_at": "2026-08-03T10:00",
            "closed_at": "2026-08-04T11:00",
            "entry_price": "100.05",
            "exit_price": "110",
        }
        invalid = client.post("/api/trades", headers=ORIGIN, json={**trade, "target_price": "90"})
        assert invalid.status_code == 422
        result = client.post("/api/trades", headers=ORIGIN, json=trade)
        assert result.status_code == 201
        assert result.json()["id"] > 0
        assert "1 closed trade" in client.get("/").text


def test_analytics_reads_only_the_current_journal_and_exposes_flag_reasons(tmp_path: Path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client, TestClient(app) as visitor:
        shared = visitor.get("/api/analytics")
        assert shared.headers["cache-control"] == "private, no-store"
        assert shared.json()["preview"]
        assert shared.json()["metrics"]["trade_count"] == 300
        assert {flag["pattern"] for flag in shared.json()["flags"]} == {
            "revenge_trading",
            "overtrading",
            "early_exit",
            "loss_holding",
            "position_size_creep",
            "tilt_streak",
        }
        assert all(flag["reason"] for flag in shared.json()["flags"])

        assert upload(client, CSV_HEADER + VALID_ROW).status_code == 303
        personal = client.get("/api/analytics").json()
        assert not personal["preview"]
        assert personal["metrics"]["trade_count"] == 1
        assert personal["metrics"]["net_pnl_paise"] == 2985
        assert personal["metrics"]["profit_factor_unbounded"]
        assert personal["flags"] == []
        assert visitor.get("/api/analytics").json()["metrics"]["trade_count"] == 300
