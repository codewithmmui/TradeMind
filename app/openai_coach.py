import asyncio
import json
from dataclasses import replace
from typing import Annotated, Any

from httpx2 import AsyncClient, HTTPError
from pydantic import BaseModel, ConfigDict, StringConstraints

from .coach import WeeklyActivity, WeeklyReport, template_report

DEFAULT_MODEL = "gpt-6-luna"
TIMEOUT_SECONDS = 8.0
RESPONSES_URL = "https://api.openai.com/v1/responses"

INSTRUCTIONS = (
    "Write a plain-language weekly review for an educational trading journal. "
    "Use only the aggregate statistics provided. Net P&L is in paise, with 100 paise per rupee. "
    "Do not invent trades, habits, ticker symbols, or reasons for trades. "
    "Keep the summary to at most three short sentences. "
    "Write exactly one specific, checkable journaling rule for next week. "
    "Use the first ranked habit for the rule, or focus on recording planned targets and "
    "exit reasons when the habit list is empty. Avoid investment advice and predictions."
)


class ReportText(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=650)]
    next_week_rule: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=320)
    ]


def read_model_text(payload: dict[str, Any]) -> ReportText:
    """Validate structured text from a completed, non-refused Responses API result."""
    if payload["status"] != "completed":
        raise ValueError("The provider did not complete the report.")
    parts = [
        part for item in payload["output"] if item["type"] == "message" for part in item["content"]
    ]
    if any(part["type"] == "refusal" for part in parts):
        raise ValueError("The provider declined the report.")
    text = "".join(part["text"] for part in parts if part["type"] == "output_text")
    return ReportText.model_validate_json(text)


async def generate_report(
    activity: WeeklyActivity, *, api_key: str | None, model: str = DEFAULT_MODEL
) -> WeeklyReport:
    """Use aggregate-only OpenAI coaching when configured, with a template fallback.

    Keep week boundaries and supported habits from local data in either mode.
    Return the deterministic report when the provider is absent, exceeds the
    deadline, or returns an error or invalid output.
    """
    baseline = template_report(activity)
    if not api_key:
        return baseline

    # Explicit allowlist. The provider never receives Trade, Flag, or request objects.
    evidence = {
        "opened_trades": activity.opened_trades,
        "closed_trades": activity.closed_trades,
        "wins": activity.wins,
        "losses": activity.losses,
        "net_pnl_paise": activity.net_pnl_paise,
        "habits": [
            {"pattern": habit.pattern.value, "count": habit.count} for habit in activity.habits
        ],
    }
    body = {
        "model": model,
        "instructions": INSTRUCTIONS,
        "input": json.dumps(evidence),
        "store": False,
        "max_output_tokens": 650,
        "text": {
            "format": {
                "type": "json_schema",
                "name": "weekly_coach_report",
                "strict": True,
                "schema": ReportText.model_json_schema(),
            }
        },
    }

    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            async with AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                response = await client.post(
                    RESPONSES_URL, json=body, headers={"Authorization": f"Bearer {api_key}"}
                )
                response.raise_for_status()
                copy = read_model_text(response.json())
    except (HTTPError, TimeoutError, ValueError, TypeError, KeyError):
        return baseline

    return replace(
        baseline, summary=copy.summary, next_week_rule=copy.next_week_rule, mode="openai"
    )
