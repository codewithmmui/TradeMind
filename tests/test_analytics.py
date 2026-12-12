import pytest

from app.analytics import calculate_metrics
from app.models import Side

from .trade_fixtures import trade


def test_all_metrics_and_breakdowns():
    trades = [
        trade(
            1,
            "2026-08-03T08:00",
            "2026-08-03T09:00",
            exit=10_300,
            quantity=2,
            fees=100,
            setup="Breakout",
        ),
        trade(2, "2026-08-03T07:00", "2026-08-03T10:00", exit=9_800, quantity=2, fees=20),
        trade(
            3,
            "2026-08-04T07:00",
            "2026-08-04T09:00",
            exit=9_900,
            quantity=2,
            side=Side.SHORT,
            symbol="SYNTHB",
            setup="Breakout",
        ),
        trade(4, "2026-08-04T06:00", "2026-08-04T10:00", exit=10_010, fees=10),
        trade(5, "2026-08-05T08:00", "2026-08-05T09:00", exit=9_700, symbol="SYNTHB"),
    ]
    result = calculate_metrics(trades[::-1])
    assert (result.trade_count, result.wins, result.losses, result.break_even) == (5, 2, 2, 1)
    assert result.net_pnl_paise == -20
    assert result.win_rate == 0.4
    assert result.average_win_paise == 350
    assert result.average_loss_paise == -360
    assert result.expectancy_paise == -4
    assert result.profit_factor == pytest.approx(700 / 720)
    assert not result.profit_factor_unbounded
    assert result.max_drawdown_paise == 520
    assert result.average_holding_seconds == 7920
    assert [point.equity_paise for point in result.equity_curve] == [0, 500, 80, 280, 280, -20]
    assert [point.trade_id for point in result.equity_curve] == [None, 1, 2, 3, 4, 5]
    assert result.pnl_by_weekday == {"Monday": 80, "Tuesday": 200, "Wednesday": -300}
    assert result.pnl_by_hour == {9: 400, 10: -420}
    assert result.pnl_by_symbol == {"SYNTHA": 80, "SYNTHB": -100}
    assert result.pnl_by_setup == {"Breakout": 700, "Unspecified": -720}


def test_empty_metrics_have_no_rates():
    metrics = calculate_metrics([])
    assert metrics.trade_count == 0
    assert metrics.win_rate is None
    assert metrics.expectancy_paise is None
    assert metrics.average_holding_seconds is None
    assert metrics.profit_factor is None
    assert not metrics.profit_factor_unbounded
    assert metrics.max_drawdown_paise == 0
    assert metrics.equity_curve[0].equity_paise == 0
    assert metrics.pnl_by_symbol == {}


def test_profit_factor_and_initial_drawdown_with_one_side():
    winner = trade(1, "2026-08-03T10:00", "2026-08-03T11:00")
    loser = trade(2, "2026-08-03T10:00", "2026-08-03T11:00", exit=9_900)
    flat = trade(3, "2026-08-03T10:00", "2026-08-03T11:00", exit=10_000)
    win_metrics = calculate_metrics([winner])
    assert win_metrics.profit_factor is None
    assert win_metrics.profit_factor_unbounded
    assert win_metrics.average_loss_paise is None
    assert win_metrics.max_drawdown_paise == 0

    loss_metrics = calculate_metrics([loser])
    assert loss_metrics.profit_factor == 0
    assert loss_metrics.average_win_paise is None
    assert loss_metrics.max_drawdown_paise == 100

    flat_metrics = calculate_metrics([flat])
    assert flat_metrics.profit_factor is None
    assert not flat_metrics.profit_factor_unbounded
    assert flat_metrics.win_rate == 0

    assert [point.trade_id for point in calculate_metrics([loser, winner]).equity_curve] == [
        None,
        1,
        2,
    ]
