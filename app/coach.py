from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from .models import IST, Trade
from .patterns import Pattern, detect_patterns


@dataclass(frozen=True)
class Habit:
    """A behavior pattern supported by the number of flags in the review week."""

    pattern: Pattern
    count: int
    description: str


@dataclass(frozen=True)
class WeeklyActivity:
    """The local weekly aggregates used by both coach modes."""

    week_start: date
    week_end: date
    opened_trades: int
    closed_trades: int
    wins: int
    losses: int
    net_pnl_paise: int
    habits: tuple[Habit, ...]


@dataclass(frozen=True)
class WeeklyReport:
    """The shared report contract for template and OpenAI-assisted coaching."""

    week_start: date
    week_end: date
    summary: str
    habits: tuple[Habit, ...]
    next_week_rule: str
    mode: Literal["template", "openai"]


HABIT_DESCRIPTIONS = {
    Pattern.REVENGE: "Review entries made soon after a loss at equal or larger size.",
    Pattern.OVERTRADING: "Review entries beyond your recent active-day trade threshold.",
    Pattern.EARLY_EXIT: "Compare winning exits with the targets you wrote down.",
    Pattern.LOSS_HOLD: "Review why losing trades stayed open much longer than prior winners.",
    Pattern.SIZE_CREEP: "Compare entry size during loss streaks with the size of the losing trades.",
    Pattern.TILT: "Review the first new entry you recorded after a string of losses.",
}

NEXT_WEEK_RULES = {
    Pattern.REVENGE: (
        "For each entry within 30 minutes of a realized loss, record the setup and compare its "
        "entry size with the losing trade in your journal."
    ),
    Pattern.OVERTRADING: (
        "At the end of each trading day, compare your opening count with the dashboard threshold "
        "and write one reason for every entry above it."
    ),
    Pattern.EARLY_EXIT: (
        "For every winning exit before the planned target, log the target, the exit price, "
        "and one sentence explaining the exit."
    ),
    Pattern.LOSS_HOLD: (
        "For any loser held over twice your median winning hold, log the original exit plan "
        "and the reason you stayed in the trade."
    ),
    Pattern.SIZE_CREEP: (
        "After two consecutive losses, record the median losing size beside the size of "
        "each new entry through the end of the streak."
    ),
    Pattern.TILT: (
        "After three consecutive losses, write one sentence explaining the setup and one "
        "sentence describing your state of mind for the first new entry."
    ),
}
BASELINE_RULE = (
    "For each trade you close next week, log the planned target and one sentence "
    "about why you exited."
)


def week_start_for(trades: list[Trade], selected: date | None = None) -> date:
    """Return the IST Monday for the selected date or latest activity.

    In an empty journal with no selection, use the current IST week.
    """
    if selected is None:
        selected = (
            max(trade.closed_at for trade in trades).astimezone(IST).date()
            if trades
            else datetime.now(IST).date()
        )
    return selected - timedelta(days=selected.weekday())


def weekly_activity(trades: list[Trade], selected: date | None = None) -> WeeklyActivity:
    """Summarize an IST week and rank up to three habits backed by flags.

    Evaluate detectors on the full journal before filtering flag dates. Attribute
    realized results by close date and break habit-count ties by detector order.
    """
    start = week_start_for(trades, selected)
    end = start + timedelta(days=min(6, (date.max - start).days))

    def in_week(timestamp: datetime) -> bool:
        return start <= timestamp.astimezone(IST).date() <= end

    counts = Counter(flag.pattern for flag in detect_patterns(trades) if in_week(flag.occurred_at))
    ranked = sorted(
        (pattern for pattern in Pattern if counts[pattern]),
        key=lambda pattern: counts[pattern],
        reverse=True,
    )
    realized = [trade.pnl_paise for trade in trades if in_week(trade.closed_at)]
    return WeeklyActivity(
        week_start=start,
        week_end=end,
        opened_trades=sum(in_week(trade.opened_at) for trade in trades),
        closed_trades=len(realized),
        wins=sum(pnl > 0 for pnl in realized),
        losses=sum(pnl < 0 for pnl in realized),
        net_pnl_paise=sum(realized),
        habits=tuple(
            Habit(pattern, counts[pattern], HABIT_DESCRIPTIONS[pattern]) for pattern in ranked[:3]
        ),
    )


def template_report(activity: WeeklyActivity) -> WeeklyReport:
    """Build a repeatable weekly summary and one concrete journaling rule."""
    if activity.closed_trades or activity.opened_trades:
        pnl = activity.net_pnl_paise
        amount = f"{'−' if pnl < 0 else ''}₹{abs(pnl) / 100:,.2f}"
        summary = (
            f"You opened {activity.opened_trades} and closed {activity.closed_trades} trades. "
            f"{activity.wins} closed at a profit and {activity.losses} closed at a loss. "
            f"Realized P&L after fees was {amount}."
        )
    else:
        summary = "Your journal has no recorded trade activity in this week."

    if activity.habits:
        top = activity.habits[0]
        summary += f" The most common pattern was {top.pattern.label.lower()} ({top.count} flags)."
        rule = NEXT_WEEK_RULES[top.pattern]
    else:
        summary += " No trades triggered the six pattern rules."
        rule = BASELINE_RULE

    return WeeklyReport(
        activity.week_start, activity.week_end, summary, activity.habits, rule, "template"
    )
