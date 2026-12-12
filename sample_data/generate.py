"""Rebuild the synthetic dataset with python -m sample_data.generate."""

import csv
from datetime import date, datetime, time, timedelta
from pathlib import Path
from random import Random

SYMBOLS = ("SYNTHAUTO", "SYNTHBANK", "SYNTHENERGY", "SYNTHIT", "SYNTHRETAIL")
SETUPS = ("Breakout", "Pullback", "Trend continuation", "Range reversal")


def generate() -> list[dict[str, str | int | datetime]]:
    # Seed only synthetic fixtures so regeneration preserves expected flag counts.
    rng = Random(402)  # nosec B311
    dates = [date(2026, 7, 6) + timedelta(days=day) for day in range(112) if day % 7 < 5]
    rows: list[dict[str, str | int | datetime]] = []
    for day in range(75):
        for slot in range(4):
            entry = rng.choice((200, 250, 300, 400))
            won = (day + slot) % 5 < 3
            exit_price = entry + (rng.choice((16, 18, 22)) if won else -rng.choice((5, 8, 10)))
            rows.append(
                {
                    "symbol": rng.choice(SYMBOLS),
                    "side": "long",
                    "quantity": rng.choice((10, 20, 40, 60)),
                    "opened_at": datetime.combine(dates[day], time(10, slot * 10)),
                    "closed_at": datetime.combine(dates[day + 1], time(14, slot * 10)),
                    "entry_price": entry,
                    "exit_price": exit_price,
                    "fees": 12,
                    "setup": SETUPS[slot],
                    "target_price": entry + 20,
                }
            )

    def plant(
        day: int,
        slot: int,
        label: str,
        *,
        opened: datetime,
        closed: datetime,
        quantity: int,
        exit_price: int,
    ) -> None:
        rows[4 * day + slot].update(
            setup=label,
            opened_at=opened,
            closed_at=closed,
            quantity=quantity,
            entry_price=300,
            exit_price=exit_price,
            target_price=320,
        )

    for slot in range(4):
        rows[4 * 41 + slot]["opened_at"] = datetime.combine(dates[40], time(12, slot * 10))

    plant(
        50,
        0,
        "Demo: early exit",
        opened=datetime.combine(dates[50], time(10)),
        closed=datetime.combine(dates[51], time(11)),
        quantity=20,
        exit_price=306,
    )
    plant(
        54,
        0,
        "Demo: loss holding",
        opened=datetime.combine(dates[54], time(10)),
        closed=datetime.combine(dates[64], time(13)),
        quantity=20,
        exit_price=288,
    )
    for slot in range(3):
        plant(
            70,
            slot,
            "Demo: losing streak",
            opened=datetime.combine(dates[70], time(10, 10 * slot)),
            closed=datetime.combine(dates[71], time(9, 20 + 5 * slot)),
            quantity=20,
            exit_price=290,
        )
    plant(
        71,
        0,
        "Demo: post-loss reopening",
        opened=datetime.combine(dates[71], time(9, 35)),
        closed=datetime.combine(dates[72], time(11)),
        quantity=40,
        exit_price=317,
    )
    return rows


if __name__ == "__main__":
    trades = generate()
    with Path(__file__).with_name("trades.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(trades[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(trades)
