from collections import Counter

from fastapi.testclient import TestClient

from app.main import create_app

from .test_api import CSV_HEADER, ORIGIN, upload


def test_personal_journals_are_isolated_in_metrics_flags_and_coaching(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = create_app(tmp_path / "isolation.db")
    journal_a = (
        CSV_HEADER + "SYNTHA,1,2026-08-03T09:00,2026-08-03T10:00,100,99\n"
        "SYNTHA,1,2026-08-03T10:15,2026-08-04T11:00,100,110\n"
    )
    journal_b = CSV_HEADER + "SYNTHB,2,2026-08-03T09:00,2026-08-04T10:00,100,97\n"
    with TestClient(app) as a, TestClient(app) as b:
        assert upload(a, journal_a).headers["location"] == "/?added=2"
        assert upload(b, journal_b).headers["location"] == "/?added=1"
        assert a.cookies != b.cookies

        metrics_a = a.get("/api/analytics").json()
        metrics_b = b.get("/api/analytics").json()
        assert not metrics_a["preview"] and not metrics_b["preview"]
        assert metrics_a["metrics"]["pnl_by_symbol"] == {"SYNTHA": 900}
        assert metrics_b["metrics"]["pnl_by_symbol"] == {"SYNTHB": -600}
        assert [flag["pattern"] for flag in metrics_a["flags"]] == ["revenge_trading"]
        assert metrics_b["flags"] == []

        flags_a = a.get("/flags").text
        flags_b = b.get("/flags").text
        assert "SYNTHA" in flags_a and "SYNTHB" not in flags_a
        assert "SYNTHA" not in flags_b and "No trades triggered this filter" in flags_b

        request = {"headers": ORIGIN, "json": {"week": "2026-08-03"}}
        report_a = a.post("/api/coach", **request).json()
        report_b = b.post("/api/coach", **request).json()
        assert "opened 2 and closed 2" in report_a["summary"]
        assert "₹9.00" in report_a["summary"]
        assert [habit["pattern"] for habit in report_a["habits"]] == ["revenge_trading"]
        assert "within 30 minutes" in report_a["next_week_rule"]
        assert "opened 1 and closed 1" in report_b["summary"]
        assert "−₹6.00" in report_b["summary"]
        assert report_b["habits"] == []
        assert "within 30 minutes" not in report_b["next_week_rule"]


def test_load_demo_persists_300_trades_and_exact_flag_counts(tmp_path):
    with TestClient(create_app(tmp_path / "demo-integration.db")) as client:
        first_load = client.post("/trades/demo", headers=ORIGIN, follow_redirects=False)
        assert first_load.headers["location"] == "/?added=300"
        report = client.get("/api/analytics").json()
        assert not report["preview"]
        assert report["metrics"]["trade_count"] == 300

        # Counts for sample_data/trades.csv, including baseline flags outside the planted examples.
        expected = {
            "revenge_trading": 1,
            "overtrading": 2,
            "early_exit": 1,
            "loss_holding": 15,
            "position_size_creep": 32,
            "tilt_streak": 1,
        }
        assert Counter(flag["pattern"] for flag in report["flags"]) == expected
        assert all(flag["reason"] for flag in report["flags"])

        retry = client.post("/trades/demo", headers=ORIGIN, follow_redirects=False)
        assert retry.headers["location"] == "/?added=0"
        assert client.get("/api/analytics").json() == report
