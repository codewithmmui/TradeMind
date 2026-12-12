from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app import csv_import
from app.csv_import import TradeCSVError, batch_digest, parse_trade_csv
from app.main import create_app

from .test_api import CSV_HEADER, VALID_ROW, upload


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "Missing columns"),
        (CSV_HEADER.encode(), "CSV contains no trade rows"),
        (b"\xff", "CSV must be UTF-8"),
        ((CSV_HEADER + '"SYNTHABC,1,2026-08-03T10:00\n').encode(), "malformed CSV"),
        ((CSV_HEADER + "SYNTHABC,3,2026-08-03T10:00\n").encode(), "wrong number of columns"),
        ((CSV_HEADER + VALID_ROW.rstrip() + ",extra\n").encode(), "wrong number of columns"),
        (CSV_HEADER.replace("symbol", "ticker").encode(), "Missing columns: symbol"),
        (
            CSV_HEADER.replace("symbol", "ticker").encode(),
            "Unrecognized columns: ticker",
        ),
        (CSV_HEADER.replace("quantity", " symbol").encode(), "duplicate column names"),
    ],
)
def test_csv_rejects_invalid_data(data, message):
    with pytest.raises(TradeCSVError, match=message):
        parse_trade_csv(data)


def test_csv_reports_bounded_errors_and_enforces_import_limits(monkeypatch):
    invalid = VALID_ROW.replace(",3,", ",0,")
    with pytest.raises(TradeCSVError) as error:
        parse_trade_csv((CSV_HEADER + invalid * 23).encode())
    assert len(error.value.errors) == 20
    assert error.value.errors[0].startswith("Row 2, quantity")
    assert error.value.errors[-1].startswith("Row 21, quantity")

    monkeypatch.setattr(csv_import, "MAX_CSV_ROWS", 2)
    with pytest.raises(TradeCSVError, match="2-row limit"):
        parse_trade_csv((CSV_HEADER + VALID_ROW * 3).encode())

    monkeypatch.setattr(csv_import, "MAX_CSV_BYTES", len(CSV_HEADER) - 1)
    with pytest.raises(TradeCSVError, match="5 MiB limit"):
        parse_trade_csv(CSV_HEADER.encode())


@pytest.mark.parametrize(
    ("row", "field"),
    [
        (VALID_ROW.replace(",3,", ",0,"), "quantity"),
        (VALID_ROW.replace(",3,", ",1000001,"), "quantity"),
        (VALID_ROW.replace(",100.05,", ",1000000.01,"), "entry_price"),
        (VALID_ROW.replace(",100.05,", ",100.051,"), "entry_price"),
        (VALID_ROW.replace("T10:00", ""), "opened_at"),
    ],
)
def test_csv_rejects_values_outside_the_model_contract(row, field):
    with pytest.raises(TradeCSVError, match=f"Row 2, {field}"):
        parse_trade_csv((CSV_HEADER + row).encode())


def test_csv_accepts_largest_supported_quantity_and_price(tmp_path):
    data = CSV_HEADER + "SYNTHBIG,1000000,2026-08-03T10:00,2026-08-04T11:00,0.01,1000000.00\n"
    with TestClient(create_app(tmp_path / "large-values.db")) as client:
        assert upload(client, data).headers["location"] == "/?added=1"
        result = client.get("/api/analytics").json()["metrics"]
    assert result["net_pnl_paise"] == 99_999_999_000_000
    assert result["equity_curve"][-1]["equity_paise"] == 99_999_999_000_000
    assert result["pnl_by_symbol"] == {"SYNTHBIG": 99_999_999_000_000}


def test_duplicate_rows_and_normalized_batch_retry_keep_original_fills(tmp_path):
    first = CSV_HEADER + VALID_ROW * 2
    normalized_header = (
        "\ufeffsymbol,quantity,opened_at,closed_at,entry_price,exit_price,fees,side\n"
    )
    normalized_row = (
        " synthabc ,3,2026-08-03T04:30:00Z,2026-08-04T11:00:00+05:30,100.05,110.00,0,LONG\n"
    )
    normalized = normalized_header + normalized_row * 2
    original = parse_trade_csv(first.encode())
    retry = parse_trade_csv(normalized.encode())
    assert original[0].opened_at == datetime(2026, 8, 3, 4, 30, tzinfo=UTC)
    assert original == retry
    assert batch_digest(original) == batch_digest(retry)

    with TestClient(create_app(tmp_path / "duplicates.db")) as client:
        assert upload(client, first).headers["location"] == "/?added=2"
        assert upload(client, normalized).headers["location"] == "/?added=0"
        assert client.get("/api/analytics").json()["metrics"]["trade_count"] == 2


def test_short_target_must_be_below_entry():
    data = CSV_HEADER.rstrip() + ",side,target_price\n" + VALID_ROW.rstrip() + ",short,110\n"
    with pytest.raises(TradeCSVError, match="short target must be below"):
        parse_trade_csv(data.encode())


@pytest.mark.parametrize("symbol", ["ßYNTH", "SYNTHı", "रेल"])
def test_unicode_symbols_do_not_normalize_to_ascii_tickers(symbol):
    row = VALID_ROW.replace("SYNTHABC", symbol)
    with pytest.raises(TradeCSVError, match="Row 2, symbol"):
        parse_trade_csv((CSV_HEADER + row).encode())


def test_unicode_setup_labels_are_preserved():
    data = CSV_HEADER.rstrip() + ",setup\n" + VALID_ROW.rstrip() + ",पुलबैक 📈\n"
    assert parse_trade_csv(data.encode())[0].setup == "पुलबैक 📈"
