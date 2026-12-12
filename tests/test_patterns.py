from datetime import timedelta

from app.db import demo_trades
from app.models import Side, Trade
from app.patterns import Pattern, detect_patterns

from .trade_fixtures import moment, trade


def matches(pattern, trades):
    return [flag for flag in detect_patterns(trades) if flag.pattern == pattern]


def test_revenge_window_is_inclusive_and_selects_most_recent_qualifying_loss():
    trades = [
        trade(1, "2026-08-03T09:00", "2026-08-03T10:00", quantity=2, exit=9_900),
        trade(2, "2026-08-03T09:05", "2026-08-03T10:05", quantity=3, exit=9_900),
        trade(3, "2026-08-03T09:59", "2026-08-03T12:00", quantity=2),
        trade(4, "2026-08-03T10:30", "2026-08-03T12:00", quantity=2),
        trade(5, "2026-08-03T10:31", "2026-08-03T12:00", quantity=2),
        trade(6, "2026-08-03T10:05", "2026-08-03T12:00", quantity=3),
        trade(7, "2026-08-03T10:05", "2026-08-03T12:00", quantity=1),
    ]
    exact_close, exact_window = matches(Pattern.REVENGE, trades[::-1])
    assert (exact_close.trade_id, exact_close.related_trade_ids) == (6, (2,))
    assert exact_close.values["elapsed_minutes"] == 0
    assert (exact_window.trade_id, exact_window.related_trade_ids) == (4, (1,))
    assert exact_window.values["elapsed_minutes"] == 30
    assert exact_window.occurred_at == trades[3].opened_at


def test_overtrading_uses_prior_active_days_and_ceil_and_flags_only_excess():
    trades = []
    # Median=3 and threshold=5 after five active days. Exactly five openings is allowed.
    for day, count in enumerate((1, 3, 3, 3, 5, 7), start=3):
        for minute in range(count):
            opened = moment(f"2026-08-{day:02}T09:{minute:02}")
            trades.append(
                trade(
                    len(trades) + 1,
                    opened.isoformat(),
                    (opened + timedelta(hours=2)).isoformat(),
                )
            )
    flags = matches(Pattern.OVERTRADING, trades[::-1])
    assert [flag.trade_id for flag in flags] == [21, 22]
    assert flags[0].values == {"opening_number": 6, "daily_threshold": 5, "median": 3}


def test_overtrading_excludes_days_outside_the_60_day_window():
    trades = [
        trade(day, f"2026-06-{day:02}T11:00", f"2026-06-{day:02}T12:00") for day in range(1, 6)
    ]
    trades += [
        trade(10 + slot, f"2026-08-06T10:{slot:02}", "2026-08-06T12:00") for slot in range(8)
    ]
    assert not matches(Pattern.OVERTRADING, trades)


def test_early_exit_checks_target_progress_and_net_win_for_long_and_short():
    trades = [
        trade(1, "2026-08-03T10:00", "2026-08-03T12:00", exit=10_690, target=11_000),
        trade(2, "2026-08-03T10:00", "2026-08-03T12:00", exit=10_700, target=11_000),
        trade(3, "2026-08-03T10:00", "2026-08-03T12:00", exit=9_500, target=9_000, side=Side.SHORT),
        trade(4, "2026-08-03T10:00", "2026-08-03T12:00", exit=10_001, target=11_000, fees=10),
        trade(5, "2026-08-03T10:00", "2026-08-03T12:00"),
        trade(6, "2026-08-03T10:00", "2026-08-03T12:00", target=9_000),
    ]
    flags = matches(Pattern.EARLY_EXIT, trades)
    assert [flag.trade_id for flag in flags] == [1, 3]
    assert [flag.values["progress_percent"] for flag in flags] == [69, 50]
    assert flags[0].occurred_at == trades[0].closed_at


def test_loss_holding_requires_three_recent_wins_and_strictly_more_than_double():
    trades = [
        trade(1, "2026-05-01T10:00", "2026-05-01T10:01"),
        trade(2, "2026-08-03T10:00", "2026-08-03T11:00"),
        trade(3, "2026-08-03T08:00", "2026-08-03T11:01"),
        trade(4, "2026-08-03T07:00", "2026-08-03T11:02", exit=9_900),
        trade(5, "2026-08-04T09:00", "2026-08-04T11:00"),
        trade(6, "2026-08-04T08:00", "2026-08-04T12:00", exit=9_900),
        trade(7, "2026-08-04T08:00", "2026-08-04T12:01", exit=9_900),
    ]
    (flag,) = matches(Pattern.LOSS_HOLD, trades)
    assert flag.trade_id == 7
    assert flag.values["median_win_seconds"] == 7200
    assert flag.values["held_seconds"] == 14460


def test_size_creep_includes_125_percent_and_uses_notional_after_realized_losses():
    trades = [
        trade(1, "2026-08-03T09:00", "2026-08-03T10:00", quantity=4, exit=9_900),
        trade(2, "2026-08-03T09:00", "2026-08-03T10:15", quantity=6, exit=9_900),
        trade(3, "2026-08-03T10:14", "2026-08-03T13:00", quantity=10),
        trade(4, "2026-08-03T10:16", "2026-08-03T13:00", entry=12_499, quantity=5, exit=12_500),
        trade(5, "2026-08-03T10:17", "2026-08-03T13:00", entry=12_500, quantity=5, exit=12_501),
        trade(6, "2026-08-03T10:00", "2026-08-03T10:20", exit=10_000),
        trade(7, "2026-08-03T10:21", "2026-08-03T13:00", quantity=10),
    ]
    (flag,) = matches(Pattern.SIZE_CREEP, trades)
    assert flag.trade_id == 5
    assert flag.related_trade_ids == (1, 2)
    assert flag.values["median_loss_notional_paise"] == 50_000


def test_tilt_flags_first_open_only_and_rearms_after_streak_reset():
    trades = [
        trade(1, "2026-08-03T09:00", "2026-08-03T10:00", exit=9_900),
        trade(2, "2026-08-03T09:00", "2026-08-03T10:05", exit=9_900),
        trade(3, "2026-08-03T09:00", "2026-08-03T10:10", exit=9_900),
        trade(4, "2026-08-03T10:11", "2026-08-03T14:00"),
        trade(5, "2026-08-03T10:12", "2026-08-03T14:00"),
        trade(6, "2026-08-03T09:00", "2026-08-03T10:13", exit=9_900),
        trade(7, "2026-08-03T10:14", "2026-08-03T14:00"),
        trade(8, "2026-08-03T09:00", "2026-08-03T10:20"),
        trade(9, "2026-08-03T09:00", "2026-08-03T10:30", exit=9_900),
        trade(10, "2026-08-03T09:00", "2026-08-03T10:40", exit=9_900),
        trade(11, "2026-08-03T09:00", "2026-08-03T10:50", exit=9_900),
        trade(12, "2026-08-03T10:50", "2026-08-03T14:00"),
    ]
    flags = matches(Pattern.TILT, trades)
    assert [(flag.trade_id, flag.related_trade_ids) for flag in flags] == [
        (4, (1, 2, 3)),
        (12, (9, 10, 11)),
    ]


def test_synthetic_dataset_exercises_each_planted_pattern():
    trades = [
        Trade(id=index, journal_id=1, **record.storage_values())
        for index, record in enumerate(demo_trades(), start=1)
    ]
    flags = detect_patterns(trades)
    patterns_by_setup = {(trades[flag.trade_id - 1].setup, flag.pattern) for flag in flags}
    assert len(trades) == 300
    assert {flag.pattern for flag in flags} == set(Pattern)
    assert ("Demo: early exit", Pattern.EARLY_EXIT) in patterns_by_setup
    assert ("Demo: loss holding", Pattern.LOSS_HOLD) in patterns_by_setup
    for pattern in (Pattern.REVENGE, Pattern.SIZE_CREEP, Pattern.TILT):
        assert ("Demo: post-loss reopening", pattern) in patterns_by_setup


def test_empty_trade_history_has_no_flags():
    assert detect_patterns([]) == []
