from app.analytics import calculate_metrics
from app.coach import template_report, weekly_activity
from app.db import demo_trades
from app.models import IST, Source, Trade


def render_demo_report() -> str:
    """Render the latest synthetic trading week as a deterministic Markdown report."""
    trades = [
        Trade(id=index, journal_id=1, source=Source.DEMO, **record.storage_values())
        for index, record in enumerate(demo_trades(), start=1)
    ]
    if not trades:
        raise ValueError("The synthetic dataset must contain closed trades.")

    report = template_report(weekly_activity(trades))
    metrics = calculate_metrics(
        [
            trade
            for trade in trades
            if report.week_start <= trade.closed_at.astimezone(IST).date() <= report.week_end
        ]
    )
    win_rate = f"{metrics.win_rate:.1%}" if metrics.win_rate is not None else "—"
    habits = [
        f"- **{habit.pattern.label}** ({habit.count}) · {habit.description}"
        for habit in report.habits
    ]

    return "\n".join(
        [
            "# TradeMind synthetic weekly review",
            "",
            f"**{report.week_start} to {report.week_end} (IST)**",
            "",
            f"Latest week with a close in the checked-in sample ({len(trades)} synthetic trades).",
            "Educational tool, not financial advice.",
            "",
            "## Weekly performance",
            "",
            f"- Closed trades: {metrics.trade_count}",
            f"- Win rate: {win_rate}",
            f"- Maximum realized drawdown: ₹{metrics.max_drawdown_paise / 100:,.2f}",
            "",
            "## Template coach",
            "",
            report.summary,
            "",
            "### Flagged habits",
            "",
            *(habits or ["No patterns were flagged in this sample week."]),
            "",
            "### Rule for next week",
            "",
            report.next_week_rule,
            "",
        ]
    )


if __name__ == "__main__":
    print(render_demo_report(), end="")
