from dataclasses import dataclass, field
from datetime import datetime
from typing import cast

import pandas as pd

from .models import IST, Trade

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass(frozen=True)
class EquityPoint:
    """A point on the realized curve, with a zero starting point before any trade."""

    trade_id: int | None
    closed_at: datetime | None
    equity_paise: int


@dataclass(frozen=True)
class Metrics:
    """Closed-trade totals, ratios, and breakdowns for one journal."""

    trade_count: int = 0
    wins: int = 0
    losses: int = 0
    break_even: int = 0
    net_pnl_paise: int = 0
    win_rate: float | None = None
    average_win_paise: float | None = None
    average_loss_paise: float | None = None
    expectancy_paise: float | None = None
    profit_factor: float | None = None
    profit_factor_unbounded: bool = False
    max_drawdown_paise: int = 0
    average_holding_seconds: float | None = None
    equity_curve: tuple[EquityPoint, ...] = (EquityPoint(None, None, 0),)
    pnl_by_weekday: dict[str, int] = field(default_factory=dict)
    pnl_by_hour: dict[int, int] = field(default_factory=dict)
    pnl_by_symbol: dict[str, int] = field(default_factory=dict)
    pnl_by_setup: dict[str, int] = field(default_factory=dict)


def calculate_metrics(trades: list[Trade]) -> Metrics:
    """Calculate realized metrics in paise, with close-time buckets in IST.

    Trades need stable IDs for equity ordering. Holding durations are in seconds
    and win rate is a fraction. Empty and unbounded ratios retain their distinct
    representations so the dashboard can display them correctly.
    """
    if not trades:
        return Metrics()

    ordered = sorted(trades, key=lambda trade: (trade.closed_at, trade.trade_id))
    close_times = [trade.closed_at.astimezone(IST) for trade in ordered]
    frame = pd.DataFrame(
        {
            "pnl": pd.Series([trade.pnl_paise for trade in ordered], dtype=object),
            "holding": [trade.holding_seconds for trade in ordered],
            "weekday": [closed.weekday() for closed in close_times],
            "hour": [closed.hour for closed in close_times],
            "symbol": [trade.symbol for trade in ordered],
            "setup": [trade.setup or "Unspecified" for trade in ordered],
        },
    )
    pnl = frame["pnl"]
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    total_win = int(wins.sum())
    total_loss = int(losses.sum())
    net = total_win + total_loss

    curve = [EquityPoint(None, None, 0)]
    peak = drawdown = 0
    for trade, equity in zip(ordered, pnl.cumsum(), strict=True):
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
        curve.append(EquityPoint(trade.trade_id, trade.closed_at, equity))

    return Metrics(
        trade_count=len(ordered),
        wins=len(wins),
        losses=len(losses),
        break_even=len(ordered) - len(wins) - len(losses),
        net_pnl_paise=net,
        win_rate=len(wins) / len(ordered),
        average_win_paise=total_win / len(wins) if len(wins) else None,
        average_loss_paise=total_loss / len(losses) if len(losses) else None,
        expectancy_paise=net / len(ordered),
        profit_factor=total_win / -total_loss if total_loss else None,
        profit_factor_unbounded=total_win > 0 and total_loss == 0,
        max_drawdown_paise=drawdown,
        average_holding_seconds=float(frame["holding"].mean()),
        equity_curve=tuple(curve),
        pnl_by_weekday={
            WEEKDAYS[cast(int, day)]: int(value)
            for day, value in frame.groupby("weekday")["pnl"].sum().items()
        },
        pnl_by_hour={
            cast(int, hour): int(value)
            for hour, value in frame.groupby("hour")["pnl"].sum().items()
        },
        pnl_by_symbol={
            cast(str, symbol): int(value)
            for symbol, value in frame.groupby("symbol")["pnl"].sum().items()
        },
        pnl_by_setup={
            cast(str, setup): int(value)
            for setup, value in frame.groupby("setup")["pnl"].sum().items()
        },
    )
