import asyncio
import json
from datetime import date
from functools import partial

import pytest
from httpx2 import AsyncClient, MockTransport, Response

from app import openai_coach
from app.coach import template_report, weekly_activity

from .trade_fixtures import trade


def activity_with_revenge():
    trades = [
        trade(1, "2026-08-03T09:00", "2026-08-03T10:00", exit=9_900, setup="Private text"),
        trade(2, "2026-08-03T10:15", "2026-08-04T11:00", symbol="SYNTHPRIVATE"),
    ]
    return weekly_activity(trades, date(2026, 8, 3))


def test_openai_report_sends_only_aggregate_evidence(monkeypatch):
    activity = activity_with_revenge()

    def respond(request):
        assert str(request.url) == openai_coach.RESPONSES_URL
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == "test-model"
        assert body["store"] is False
        assert body["text"]["format"]["strict"] is True
        assert json.loads(body["input"]) == {
            "opened_trades": 2,
            "closed_trades": 2,
            "wins": 1,
            "losses": 1,
            "net_pnl_paise": 0,
            "habits": [{"pattern": "revenge_trading", "count": 1}],
        }
        assert "SYNTHPRIVATE" not in request.content.decode()
        assert "Private text" not in request.content.decode()
        model_text = {
            "summary": "One opening closely followed a loss.",
            "next_week_rule": "Record why you reopened within 30 minutes of a loss.",
        }
        return Response(
            200,
            json={
                "status": "completed",
                "output": [
                    {"type": "reasoning"},
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": json.dumps(model_text)}],
                    },
                ],
            },
        )

    monkeypatch.setattr(
        openai_coach, "AsyncClient", partial(AsyncClient, transport=MockTransport(respond))
    )
    report = asyncio.run(
        openai_coach.generate_report(activity, api_key="test-key", model="test-model")
    )
    assert report.mode == "openai"
    assert report.summary == "One opening closely followed a loss."
    assert report.next_week_rule == "Record why you reopened within 30 minutes of a loss."
    assert report.habits == template_report(activity).habits


@pytest.mark.parametrize(
    ("status", "payload"),
    [
        (429, {"error": {"message": "Rate limited"}}),
        (200, {"status": "incomplete"}),
        (200, {"status": "completed", "output": None}),
        (
            200,
            {
                "status": "completed",
                "output": [{"type": "message", "content": [{"type": "refusal"}]}],
            },
        ),
        (
            200,
            {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": '{"summary":"  ","next_week_rule":"Rule"}',
                            }
                        ],
                    }
                ],
            },
        ),
    ],
)
def test_provider_errors_and_invalid_output_fall_back(monkeypatch, status, payload):
    transport = MockTransport(lambda _: Response(status, json=payload))
    monkeypatch.setattr(openai_coach, "AsyncClient", partial(AsyncClient, transport=transport))
    activity = activity_with_revenge()
    assert asyncio.run(
        openai_coach.generate_report(activity, api_key="test-key")
    ) == template_report(activity)


def test_provider_timeout_falls_back(monkeypatch):
    async def unresponsive(_):
        await asyncio.sleep(1)
        return Response(200)

    monkeypatch.setattr(openai_coach, "TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(
        openai_coach, "AsyncClient", partial(AsyncClient, transport=MockTransport(unresponsive))
    )
    activity = activity_with_revenge()
    assert asyncio.run(
        openai_coach.generate_report(activity, api_key="test-key")
    ) == template_report(activity)
