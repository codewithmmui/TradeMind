# Weekly guide to TradeMind

## Start with a journal

Open the [local app](http://127.0.0.1:8000/) after following the [quickstart](../README.md#quickstart). The dashboard starts with a shared synthetic preview. Choose **Load demo data** to copy those 300 trades into your journal. Use a fresh browser profile if you want to explore the sample separately from your own journal, since loading the demo adds trades to the journal in that profile.

Use a local installation or a Docker volume for a journal you want to keep. The hosted free demo can clear uploads when the service restarts. Journal access is tied to the browser cookie, so keep your original CSV files. [Storage limitations](../README.md#security-and-limitations)

## Keep the journal current

- **Upload CSV** lets you import closed trades together. Follow the [column specification and example](../README.md#csv-format). If there are errors, correct the reported rows and retry the batch. Retrying the same normalized CSV leaves the original fills in place.
- **Add trade** records one closed trade. Enter symbol, side, quantity, opening and closing timestamps, and both prices. If you have them, include the round-trip fees, setup, and target you originally recorded.
- Use IST on the manual form. The P&L chart buckets use the date and time each trade closed. Entry-based flags use the time you opened the trade.

## Review the week

1. On **Dashboard**, start with the equity curve and realized net P&L after fees. Check how many trades support the win rate and expectancy. Use the weekday, symbol, hour, and setup views to find useful places to review.
2. Open **Flagged trades** and choose a detector. Read the reason next to each trade and use your journal to check whether it fits the context. For example, a revenge flag means the entry followed a loss within 30 minutes at equal or larger size. The app cannot infer how you felt or why you entered. [Detector definitions](../README.md#how-the-detectors-work)
3. Open **AI Coach**, choose any date within the week in IST, and select **Generate report**. The week runs Monday to Sunday. The report includes a summary, up to three supported habits, and one journaling rule. A week with no pattern evidence has no habits listed. The report can still suggest a review habit.
4. Save that one rule in your notes and revisit it at the end of the next week. For example, for each winning exit before the target, record the target, exit price, and one sentence about why you exited. Compare those notes with any early-exit flags next week.

The app uses template coaching by default. When an OpenAI key is configured, the provider receives only weekly totals and detector counts. Provider errors or timeouts fall back to the template report. [Coaching settings](../README.md#environment-variables)

**Educational tool, not financial advice.**
