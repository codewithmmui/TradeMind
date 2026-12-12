from datetime import date

from app.coach import BASELINE_RULE, template_report, weekly_activity
from app.db import demo_trades
from app.models import Trade
from app.patterns import Pattern

from .trade_fixtures import trade


def test_template_is_deterministic_and_uses_only_supported_habits():
    trades = [
        trade(1, "2026-08-03T09:00", "2026-08-03T10:00", exit=9_900),
        trade(2, "2026-08-03T10:15", "2026-08-04T11:00", exit=10_200, target=10_500),
        trade(3, "2026-08-05T10:00", "2026-08-10T11:00"),
    ]
    report = template_report(weekly_activity(trades, date(2026, 8, 5)))
    assert report == template_report(weekly_activity(trades[::-1], date(2026, 8, 9)))
    assert (report.week_start, report.week_end) == (date(2026, 8, 3), date(2026, 8, 9))
    assert report.mode == "template"
    assert "opened 3 and closed 2" in report.summary
    assert "₹1.00" in report.summary
    assert [(habit.pattern, habit.count) for habit in report.habits] == [
        (Pattern.REVENGE, 1),
        (Pattern.EARLY_EXIT, 1),
    ]
    assert "within 30 minutes" in report.next_week_rule
    latest = weekly_activity(trades)
    assert latest.week_start == date(2026, 8, 10)


def test_prior_week_closes_can_produce_a_flag_in_the_selected_week():
    trades = [
        trade(1, "2026-08-09T21:00", "2026-08-09T23:55", exit=9_900),
        trade(2, "2026-08-10T00:10", "2026-08-10T13:00"),
    ]
    activity = weekly_activity(trades, date(2026, 8, 10))
    assert activity.closed_trades == 1
    assert activity.habits[0].pattern == Pattern.REVENGE


def test_empty_or_unflagged_week_has_no_fabricated_habits():
    empty = template_report(weekly_activity([], date(2026, 8, 5)))
    assert empty.habits == ()
    assert empty.next_week_rule == BASELINE_RULE
    assert "no recorded trade activity" in empty.summary
    clean_trade = trade(1, "2026-08-03T09:00", "2026-08-03T10:00")
    unflagged = template_report(weekly_activity([clean_trade]))
    assert unflagged.habits == ()
    assert unflagged.next_week_rule == BASELINE_RULE
    assert "No trades triggered" in unflagged.summary


def test_demo_report_caps_habits_at_three():
    trades = [
        Trade(id=index, journal_id=1, **record.storage_values())
        for index, record in enumerate(demo_trades(), start=1)
    ]
    activity = weekly_activity(trades, date(2026, 10, 14))
    assert len(activity.habits) == 3
    counts = [habit.count for habit in activity.habits]
    assert counts == sorted(counts, reverse=True)
