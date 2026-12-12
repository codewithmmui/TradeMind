from datetime import date, timedelta

import pytest

from app.models import Side
from app.patterns import Pattern, detect_patterns

from .trade_fixtures import moment, trade

MONDAY = "2026-08-31"
MORNING = f"{MONDAY}T09:00"
CLOSE = f"{MONDAY}T12:00"


def is_flagged(pattern, trades, target_id):
    return any(
        flag.pattern == pattern and flag.trade_id == target_id for flag in detect_patterns(trades)
    )


@pytest.mark.parametrize(("minutes", "expected"), [(29, True), (30, True), (31, False)])
def test_revenge_window(minutes, expected):
    loss = trade(1, MORNING, CLOSE, exit=9_900)
    opened_at = moment(CLOSE) + timedelta(minutes=minutes)
    candidate = trade(2, opened_at.isoformat(), "2026-08-31T14:00")
    assert is_flagged(Pattern.REVENGE, [loss, candidate], 2) is expected


@pytest.mark.parametrize(("notional", "expected"), [(9_999, False), (10_000, True), (10_001, True)])
def test_revenge_size_must_match_or_exceed_the_loss(notional, expected):
    loss = trade(1, MORNING, CLOSE, exit=9_900)
    candidate = trade(2, f"{MONDAY}T12:01", f"{MONDAY}T14:00", entry=notional)
    assert is_flagged(Pattern.REVENGE, [loss, candidate], 2) is expected


def openings(day, count, first_id):
    return [trade(first_id + slot, f"{day}T09:{slot:02}", f"{day}T14:00") for slot in range(count)]


@pytest.mark.parametrize(("opening_count", "expected"), [(4, False), (5, False), (6, True)])
def test_overtrading_exceeds_the_rounded_median_threshold(opening_count, expected):
    today = date.fromisoformat(MONDAY)
    history = []
    for days_ago in range(1, 6):
        history.extend(openings(today - timedelta(days=days_ago), 3, days_ago * 10))
    candidates = openings(today, opening_count, 100)
    assert is_flagged(Pattern.OVERTRADING, history + candidates, 99 + opening_count) is expected


@pytest.mark.parametrize(("active_days", "expected"), [(4, False), (5, True), (6, True)])
def test_overtrading_requires_five_active_days(active_days, expected):
    today = date.fromisoformat(MONDAY)
    history = [
        openings(today - timedelta(days=day), 1, day)[0] for day in range(1, active_days + 1)
    ]
    assert is_flagged(Pattern.OVERTRADING, history + openings(today, 3, 100), 102) is expected


@pytest.mark.parametrize(("oldest_days", "expected"), [(59, True), (60, True), (61, False)])
def test_overtrading_includes_the_sixtieth_previous_ist_day(oldest_days, expected):
    today = date.fromisoformat(MONDAY)
    history = [
        openings(today - timedelta(days=day), 1, day)[0] for day in [1, 2, 3, 4, oldest_days]
    ]
    assert is_flagged(Pattern.OVERTRADING, history + openings(today, 3, 100), 102) is expected


@pytest.mark.parametrize("side", [Side.LONG, Side.SHORT])
@pytest.mark.parametrize(("move", "expected"), [(699, True), (700, False), (701, False)])
def test_early_exit_at_exactly_seventy_percent_is_allowed(side, move, expected):
    direction = 1 if side == Side.LONG else -1
    candidate = trade(
        1,
        MORNING,
        CLOSE,
        exit=10_000 + direction * move,
        target=10_000 + direction * 1_000,
        side=side,
    )
    assert is_flagged(Pattern.EARLY_EXIT, [candidate], 1) is expected


def prior_winners(days):
    return [
        trade(
            index,
            (moment(CLOSE) - timedelta(days=day, hours=1)).isoformat(),
            (moment(CLOSE) - timedelta(days=day)).isoformat(),
        )
        for index, day in enumerate(days, 1)
    ]


@pytest.mark.parametrize(("seconds", "expected"), [(7199, False), (7200, False), (7201, True)])
def test_loss_holding_must_exceed_twice_the_median(seconds, expected):
    opened = moment(CLOSE) - timedelta(seconds=seconds)
    candidate = trade(100, opened.isoformat(), CLOSE, exit=9_900)
    assert is_flagged(Pattern.LOSS_HOLD, prior_winners([1, 2, 3]) + [candidate], 100) is expected


@pytest.mark.parametrize(("winners", "expected"), [(2, False), (3, True), (4, True)])
def test_loss_holding_requires_three_prior_winners(winners, expected):
    candidate = trade(100, MORNING, CLOSE, exit=9_900)
    trades = prior_winners(range(1, winners + 1)) + [candidate]
    assert is_flagged(Pattern.LOSS_HOLD, trades, 100) is expected


@pytest.mark.parametrize(("oldest_days", "expected"), [(59, True), (60, True), (61, False)])
def test_loss_holding_includes_a_win_exactly_sixty_days_old(oldest_days, expected):
    candidate = trade(100, MORNING, CLOSE, exit=9_900)
    assert (
        is_flagged(Pattern.LOSS_HOLD, prior_winners([1, 2, oldest_days]) + [candidate], 100)
        is expected
    )


def prior_losses(count):
    return [
        trade(index, MORNING, f"{MONDAY}T10:{index:02}", exit=9_900)
        for index in range(1, count + 1)
    ]


@pytest.mark.parametrize(
    ("notional", "expected"), [(12_499, False), (12_500, True), (12_501, True)]
)
def test_size_creep_at_one_hundred_twenty_five_percent(notional, expected):
    candidate = trade(100, f"{MONDAY}T11:00", CLOSE, entry=notional, exit=13_000)
    assert is_flagged(Pattern.SIZE_CREEP, prior_losses(2) + [candidate], 100) is expected


@pytest.mark.parametrize(
    ("losses", "creep", "tilt"),
    [(1, False, False), (2, True, False), (3, True, True), (4, True, True)],
)
def test_minimum_realized_loss_counts_for_each_streak_detector(losses, creep, tilt):
    candidate = trade(100, f"{MONDAY}T11:00", CLOSE, entry=12_500, exit=13_000)
    history = prior_losses(losses) + [candidate]
    assert is_flagged(Pattern.SIZE_CREEP, history, 100) is creep
    assert is_flagged(Pattern.TILT, history, 100) is tilt


def test_break_even_close_resets_both_streak_detectors():
    flat = trade(10, MORNING, f"{MONDAY}T10:59", exit=10_010, fees=10)
    candidate = trade(100, f"{MONDAY}T11:00", CLOSE, entry=12_500, exit=13_000)
    history = prior_losses(3) + [flat, candidate]
    assert not is_flagged(Pattern.SIZE_CREEP, history, 100)
    assert not is_flagged(Pattern.TILT, history, 100)


def test_creep_keeps_the_median_of_an_unordered_odd_loss_streak():
    losses = [
        trade(1, MORNING, f"{MONDAY}T10:01", entry=20_000, exit=19_900),
        trade(2, MORNING, f"{MONDAY}T10:02", entry=10_000, exit=9_900),
        trade(3, MORNING, f"{MONDAY}T10:03", entry=40_000, exit=39_900),
    ]
    candidate = trade(100, f"{MONDAY}T11:00", CLOSE, entry=25_000, exit=26_000)
    flag = next(
        flag for flag in detect_patterns([candidate, *losses]) if flag.pattern == Pattern.SIZE_CREEP
    )
    assert flag.values["median_loss_notional_paise"] == 20_000
    assert flag.related_trade_ids == (1, 2, 3)
