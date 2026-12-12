from datetime import UTC, datetime

import pytest

from app.analytics import calculate_metrics
from app.models import Trade, TradeInput

from .trade_fixtures import trade


@pytest.mark.parametrize("size", [1, 3])
@pytest.mark.parametrize("won", [True, False], ids=["all-win", "all-loss"])
def test_one_sided_history(size, won):
    prices = [10_200, 10_300, 10_400] if won else [9_800, 9_700, 9_600]
    trades = [
        trade(index, f"2026-08-0{index}T09:30", f"2026-08-0{index}T12:30", exit=price)
        for index, price in enumerate(prices[:size], 1)
    ]
    amount = 200 if size == 1 else 900
    signed_amount = amount if won else -amount
    metrics = calculate_metrics(trades)
    assert metrics.trade_count == size
    assert metrics.net_pnl_paise == signed_amount
    assert metrics.win_rate == (1 if won else 0)
    assert metrics.average_win_paise == (amount / size if won else None)
    assert metrics.average_loss_paise == (None if won else -amount / size)
    assert metrics.expectancy_paise == signed_amount / size
    assert metrics.profit_factor == (None if won else 0)
    assert metrics.profit_factor_unbounded is won
    assert metrics.max_drawdown_paise == (0 if won else amount)
    assert metrics.average_holding_seconds == 10_800
    assert metrics.equity_curve[-1].equity_paise == signed_amount


def test_close_buckets_use_ist_on_both_sides_of_weekend_midnight():
    initial = {
        "symbol": "SYNTHABC",
        "quantity": 1,
        "opened_at": "2026-08-07T15:00:00+05:30",
        "entry_price": "100",
        "exit_price": "102",
    }
    before = TradeInput.model_validate({**initial, "closed_at": "2026-08-09T18:29:59Z"})
    after = TradeInput.model_validate(
        {**initial, "closed_at": "2026-08-10T00:00:00", "exit_price": "99"}
    )
    assert after.closed_at == datetime(2026, 8, 9, 18, 30, tzinfo=UTC)
    metrics = calculate_metrics(
        [
            Trade(id=1, journal_id=1, **before.storage_values()),
            Trade(id=2, journal_id=1, **after.storage_values()),
        ]
    )
    assert metrics.pnl_by_weekday == {"Monday": -100, "Sunday": 200}
    assert metrics.pnl_by_hour == {0: -100, 23: 200}
    assert metrics.average_holding_seconds == 205_199.5
