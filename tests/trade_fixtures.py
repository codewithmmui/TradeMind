from datetime import datetime

from app.models import IST, Side, Trade


def moment(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=IST)


def trade(
    trade_id: int,
    opened: str,
    closed: str,
    *,
    entry: int = 10_000,
    exit: int = 10_100,
    quantity: int = 1,
    fees: int = 0,
    target: int | None = None,
    symbol: str = "SYNTHA",
    setup: str | None = None,
    side: Side = Side.LONG,
) -> Trade:
    return Trade(
        id=trade_id,
        journal_id=1,
        symbol=symbol,
        side=side,
        quantity=quantity,
        opened_at=moment(opened),
        closed_at=moment(closed),
        entry_price_paise=entry,
        exit_price_paise=exit,
        fees_paise=fees,
        target_price_paise=target,
        setup=setup,
    )
