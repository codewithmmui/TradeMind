from bisect import bisect_left, bisect_right, insort
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from itertools import groupby
from math import ceil
from statistics import median

from .models import IST, Side, Trade

REVENGE_WINDOW = timedelta(minutes=30)
BASELINE_WINDOW = timedelta(days=60)
MIN_ACTIVE_DAYS = 5
OVERTRADING_MULTIPLIER = 1.5
EARLY_EXIT_PERCENT = 70
MIN_PRIOR_WINNERS = 3
LOSS_HOLD_MULTIPLIER = 2
CREEP_MIN_LOSSES = 2
CREEP_PERCENT = 125
TILT_MIN_LOSSES = 3


class Pattern(StrEnum):
    """Stable identifiers for the six supported behavior detectors."""

    REVENGE = "revenge_trading"
    OVERTRADING = "overtrading"
    EARLY_EXIT = "early_exit"
    LOSS_HOLD = "loss_holding"
    SIZE_CREEP = "position_size_creep"
    TILT = "tilt_streak"

    @property
    def label(self) -> str:
        """Return the pattern name shown in dashboards and reports."""
        return self.value.replace("_", " ").capitalize()


@dataclass(frozen=True)
class Flag:
    """The affected trade, event time, and measured evidence for one rule match."""

    pattern: Pattern
    trade_id: int
    occurred_at: datetime
    reason: str
    related_trade_ids: tuple[int, ...] = ()
    values: dict[str, int | float] = field(default_factory=dict)


def _entry_flags(entries: list[Trade], closes: list[Trade]) -> list[Flag]:
    flags = []
    realized_losses = [trade for trade in closes if trade.pnl_paise < 0]
    loss_times = [trade.closed_at for trade in realized_losses]
    streak: list[Trade] = []
    streak_sizes: list[int] = []
    next_close = 0
    tilt_flagged = False

    for trade in entries:
        entry = trade.opened_at
        notional = trade.entry_notional_paise
        start = bisect_left(loss_times, entry - REVENGE_WINDOW)
        end = bisect_right(loss_times, entry)
        for index in range(end - 1, start - 1, -1):
            loss = realized_losses[index]
            loss_notional = loss.entry_notional_paise
            if notional >= loss_notional:
                elapsed = (entry - loss.closed_at).total_seconds() / 60
                flags.append(
                    Flag(
                        Pattern.REVENGE,
                        trade.trade_id,
                        entry,
                        f"Opened {elapsed:g} minutes after trade #{loss.trade_id} closed at a "
                        f"loss, at ₹{notional / 100:,.2f} versus ₹{loss_notional / 100:,.2f}.",
                        (loss.trade_id,),
                        {
                            "elapsed_minutes": elapsed,
                            "window_minutes": 30,
                            "notional_paise": notional,
                            "prior_notional_paise": loss_notional,
                        },
                    )
                )
                break

        while next_close < len(closes) and closes[next_close].closed_at <= entry:
            closed = closes[next_close]
            next_close += 1
            if closed.pnl_paise < 0:
                streak.append(closed)
                insort(streak_sizes, closed.entry_notional_paise)
            else:
                streak.clear()
                streak_sizes.clear()
                tilt_flagged = False

        if len(streak) >= CREEP_MIN_LOSSES:
            middle = len(streak_sizes) // 2
            baseline = (streak_sizes[(len(streak_sizes) - 1) // 2] + streak_sizes[middle]) / 2
            if notional * 100 >= baseline * CREEP_PERCENT:
                flags.append(
                    Flag(
                        Pattern.SIZE_CREEP,
                        trade.trade_id,
                        entry,
                        f"Opened at ₹{notional / 100:,.2f} after {len(streak)} losses in a row. "
                        f"The median losing size was ₹{baseline / 100:,.2f}.",
                        tuple(loss.trade_id for loss in streak),
                        {
                            "notional_paise": notional,
                            "median_loss_notional_paise": baseline,
                            "threshold_percent": CREEP_PERCENT,
                            "loss_count": len(streak),
                        },
                    )
                )
        if len(streak) >= TILT_MIN_LOSSES and not tilt_flagged:
            flags.append(
                Flag(
                    Pattern.TILT,
                    trade.trade_id,
                    entry,
                    f"First new trade after {len(streak)} consecutive realized losses.",
                    tuple(loss.trade_id for loss in streak),
                    {"loss_count": len(streak), "minimum_losses": TILT_MIN_LOSSES},
                )
            )
            tilt_flagged = True
    return flags


def _overtrading_flags(entries: list[Trade]) -> list[Flag]:
    flags = []
    history: deque[tuple[date, int]] = deque()
    for day, group in groupby(entries, key=lambda trade: trade.opened_at.astimezone(IST).date()):
        todays_trades = list(group)
        while history and history[0][0] < day - BASELINE_WINDOW:
            history.popleft()
        if len(history) >= MIN_ACTIVE_DAYS:
            baseline = median(count for _, count in history)
            limit = ceil(OVERTRADING_MULTIPLIER * baseline)
            for number, trade in enumerate(todays_trades[limit:], start=limit + 1):
                flags.append(
                    Flag(
                        Pattern.OVERTRADING,
                        trade.trade_id,
                        trade.opened_at,
                        f"Trade {number} exceeded the daily threshold of {limit}. "
                        f"The median on active days was {baseline:g}.",
                        values={
                            "opening_number": number,
                            "daily_threshold": limit,
                            "median": baseline,
                        },
                    )
                )
        history.append((day, len(todays_trades)))
    return flags


def _exit_flags(closes: list[Trade]) -> list[Flag]:
    flags = []
    winners: deque[Trade] = deque()
    for trade in closes:
        closed_at = trade.closed_at
        while winners and winners[0].closed_at < closed_at - BASELINE_WINDOW:
            winners.popleft()
        if trade.pnl_paise > 0:
            winners.append(trade)
            target = trade.target_price_paise
            if target is None:
                continue
            direction = 1 if trade.side == Side.LONG else -1
            target_move = direction * (target - trade.entry_price_paise)
            actual_move = trade.directional_move_paise
            if target_move <= 0 or actual_move * 100 >= target_move * EARLY_EXIT_PERCENT:
                continue
            progress = 100 * actual_move / target_move
            flags.append(
                Flag(
                    Pattern.EARLY_EXIT,
                    trade.trade_id,
                    closed_at,
                    f"Closed at ₹{trade.exit_price_paise / 100:,.2f}, "
                    f"{progress:.1f}% of the move toward the ₹{target / 100:,.2f} target.",
                    values={
                        "exit_paise": trade.exit_price_paise,
                        "target_paise": target,
                        "progress_percent": progress,
                        "threshold_percent": EARLY_EXIT_PERCENT,
                    },
                )
            )
        elif trade.pnl_paise < 0 and len(winners) >= MIN_PRIOR_WINNERS:
            baseline = median(winner.holding_seconds for winner in winners)
            held = trade.holding_seconds
            if held > baseline * LOSS_HOLD_MULTIPLIER:
                ratio = held / baseline
                flags.append(
                    Flag(
                        Pattern.LOSS_HOLD,
                        trade.trade_id,
                        closed_at,
                        f"Held this loser for {held / 3600:g} hours versus "
                        f"{baseline / 3600:g} hours for the median prior winner ({ratio:.1f}×).",
                        values={
                            "held_seconds": held,
                            "median_win_seconds": baseline,
                            "holding_ratio": ratio,
                            "threshold_multiplier": LOSS_HOLD_MULTIPLIER,
                        },
                    )
                )
    return flags


def detect_patterns(trades: list[Trade]) -> list[Flag]:
    """Evaluate all six detectors against one journal with stable trade IDs.

    Supply the full history so rolling baselines and streaks have prior context.
    Entry and exit flags use their respective event times and sort consistently
    by event time, trade ID, and pattern.
    """
    entries = sorted(trades, key=lambda trade: (trade.opened_at, trade.trade_id))
    closes = sorted(trades, key=lambda trade: (trade.closed_at, trade.trade_id))
    flags = _entry_flags(entries, closes) + _overtrading_flags(entries) + _exit_flags(closes)
    return sorted(flags, key=lambda flag: (flag.occurred_at, flag.trade_id, flag.pattern))
