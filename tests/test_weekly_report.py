from sample_data.weekly_report import render_demo_report


def test_report_uses_latest_synthetic_week_and_template_coach(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unused-in-template-mode")
    report = render_demo_report()

    assert report == render_demo_report()
    assert "2026-10-19 to 2026-10-25 (IST)" in report
    assert "300 synthetic trades" in report
    assert "Closed trades: 4" in report
    assert "Win rate: 75.0%" in report
    assert "Realized P&L after fees was ₹1,792.00." in report
    assert "Educational tool, not financial advice." in report
    assert "### Rule for next week" in report
