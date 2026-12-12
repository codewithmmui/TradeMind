import pytest
from fastapi.testclient import TestClient

from app import main
from app.csv_import import TradeCSVError, parse_trade_csv
from app.main import create_app

from .test_api import CSV_HEADER, ORIGIN, VALID_ROW


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "  @", "＝", "\t="])
def test_formula_like_setup_labels_are_rejected(prefix):
    content = CSV_HEADER.rstrip() + ",setup\n" + VALID_ROW.rstrip() + f",{prefix}sample\n"
    with pytest.raises(TradeCSVError, match="plain-text setup label"):
        parse_trade_csv(content.encode())


def test_csv_rejects_null_bytes_and_accepts_plain_labels():
    header = CSV_HEADER.rstrip() + ",setup\n"
    with pytest.raises(TradeCSVError, match="null bytes"):
        parse_trade_csv((header + VALID_ROW.rstrip() + ",sample\x00label\n").encode())
    benign = header + VALID_ROW.rstrip() + ",Earnings - review\n"
    assert parse_trade_csv(benign.encode())[0].setup == "Earnings - review"


def test_upload_checks_envelope_file_type_and_file_size(tmp_path, monkeypatch):
    body = CSV_HEADER + VALID_ROW
    with TestClient(create_app(tmp_path / "uploads.db")) as client:
        assert client.post("/trades/import", content=body, headers=ORIGIN).status_code == 415
        wrong_media = client.post(
            "/trades/import", files={"file": ("trades.csv", body, "image/png")}, headers=ORIGIN
        )
        assert wrong_media.status_code == 415
        assert "Choose a CSV file." in wrong_media.text
        assert (
            client.post(
                "/trades/import",
                files={"file": ("trades", body, "application/octet-stream")},
                headers=ORIGIN,
            ).status_code
            == 415
        )
        assert (
            client.post(
                "/trades/import",
                files={"file": ("trades.CSV", body, "application/octet-stream")},
                headers=ORIGIN,
                follow_redirects=False,
            ).headers["location"]
            == "/?added=1"
        )
        monkeypatch.setattr(main, "MAX_CSV_BYTES", 32)
        oversized = client.post(
            "/trades/import", files={"file": ("trades.csv", body, "text/csv")}, headers=ORIGIN
        )
        assert oversized.status_code == 413
        assert client.get("/api/analytics").json()["metrics"]["trade_count"] == 1


def test_headers_and_redacted_error_surfaces(tmp_path, monkeypatch, caplog):
    app = create_app(tmp_path / "headers.db", live_demo=True)
    with TestClient(app, base_url="https://testserver") as client:
        response = client.get("/")
        assert "script-src 'self'" in response.headers["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert response.headers["Referrer-Policy"] == "same-origin"
        assert "camera=()" in response.headers["Permissions-Policy"]
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 200

        sent = "sensitive-argument-for-test"
        rejected = client.post(
            "/api/coach", json={"week": sent}, headers={"Origin": "https://testserver"}
        )
        assert rejected.status_code == 422
        assert sent not in rejected.text
        assert rejected.headers["cache-control"] == "private, no-store"

        def fail(_):
            raise RuntimeError("private failure detail for test")

        monkeypatch.setattr(main, "calculate_metrics", fail)
        failure = client.get("/")
        assert failure.status_code == 500
        assert "Please try again" in failure.text
        assert "private failure detail" not in failure.text
        assert "private failure detail" not in caplog.text
        assert "RuntimeError" in caplog.text
        assert "Content-Security-Policy" in failure.headers


def test_json_and_form_writes_are_bounded_before_validation(tmp_path):
    with TestClient(create_app(tmp_path / "body-limit.db")) as client:
        for route in ("/api/trades", "/api/coach", "/trades/new", "/coach"):
            response = client.post(route, content=b"x" * 8193, headers=ORIGIN)
            assert response.status_code == 413
