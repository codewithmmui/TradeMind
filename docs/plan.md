# TradeMind implementation plan

TradeMind is a retrospective trade journal for retail swing traders in NSE equities. A trader imports a CSV, enters a closed trade, or loads about 300 synthetic trades. The dashboard shows realized performance and the trades behind six behavioral patterns. The weekly report suggests one concrete journaling or review rule. Every user-facing report displays “Educational tool, not financial advice.”

## Milestones

| Milestone | Deliverable and acceptance check |
| --- | --- |
| Journal and demo | FastAPI, Jinja2, SQLModel, and SQLite serve the journal, CSV import, manual entry, and an idempotent **Load demo data** action. TestClient covers the normal flows, malformed uploads, duplicate imports, and isolation between journals. |
| Metrics and detectors | Pure analytics functions use pandas and return summaries, chart series, and reasons linked to trade IDs. Hand-built pytest fixtures cover every metric and detector, including boundary and empty-input cases. The synthetic CSV triggers all six detectors. |
| Dashboard and coach | A mobile-friendly dark dashboard uses Chart.js for equity, weekday P&L, and flag counts. Traders can inspect the flagged trades and generate a weekly report. Test the deterministic path, the configured API path with a mock, and provider failures. |
| Test and review | Run Ruff and the full suite. Require at least 80% line coverage for each analytics and detection module. Review the import, evidence shown for flags, and coaching inputs against their tests. Request `@codex review` on major feature PRs and log findings and fixes. |
| Document and ship | Finish the README, screenshots, AGENTS.md, changelog, `.env.example`, and evidence pack. Verify the Docker build and run both coach modes before deploying the public Render service. Verify the public URL, then tag and publish `v1.0.0`. |
| Automate | Run Ruff and pytest for every push and pull request. The scheduled workflow uses the synthetic CSV and deterministic coach to upload a weekly Markdown report. Include manual dispatch for verification. |

## Architecture

```mermaid
flowchart LR
    U[Browser] --> W[FastAPI routes and Jinja2]
    CSV[CSV upload or synthetic demo] --> V[Shared trade validation]
    W --> V
    V --> DB[(SQLite via SQLModel)]
    DB --> A[pandas analytics and pattern rules]
    A --> W
    W --> C[Chart.js dashboard]
    A --> R[Weekly report builder]
    R --> T[Deterministic coach]
    R --> O[OpenAI Responses API when configured]
    R --> W
    CI[Weekly GitHub Actions run] --> CSV2[Synthetic CSV]
    CSV2 --> A
    T --> MD[Markdown report artifact]
```

- `app/` holds route handlers, SQLModel tables, validation, analytics, detectors, and coach orchestration. `app/templates/` and `app/static/` hold the HTML, styles, and chart rendering. A small CLI uses the same CSV parser, analytics, and report builder as the app.
- `sample_data/` holds the synthetic CSV and its reproducible generator. `tests/` holds hand-built unit fixtures and TestClient tests. `docs/` holds this plan and the evidence pack. GitHub workflows live under `.github/workflows/`.
- Use Python 3.12. Expose a dashboard, manual trade form, CSV upload, demo load, coach report, and `/healthz`. Serve a pinned Chart.js version. Render empty and error states server-side so forms and the flagged-trade table work independently of chart rendering.
- Scope all trade queries to a browser-specific journal identified by an opaque random cookie. Use `HttpOnly`, `SameSite=Lax`, and `Secure` on HTTPS. Require same-origin form submissions and apply request and row limits to uploads. Keep database rows, uploads, and request bodies out of logs and Git.

## Data model and ingestion

| Entity | Fields and constraints |
| --- | --- |
| `Journal` | Primary key, unique hash of the browser token, creation time. Generate the token on the server and store its hash in the database. |
| `Trade` | Primary key, indexed `journal_id`, `symbol`, optional `setup`, `side`, `quantity`, `opened_at`, `closed_at`, `entry_price_paise`, `exit_price_paise`, `fees_paise`, optional `target_price_paise`, source (`manual`, `csv`, `demo`), optional source row key, creation time. Require positive quantity and prices, nonnegative round-trip fees, and close after open. |
| `Flag` | Derived value with `pattern`, `trade_id`, optional related trade IDs, measured values, thresholds, and display reason. Compute from journal data so changes in the rules are reflected in the next report. |
| `WeeklyReport` | Derived value with week boundaries, review counts, plain-language insights, up to three habits, one rule, and the coach mode. Use the same report shape for the page and CLI. |

CSV headers are `symbol,side,quantity,opened_at,closed_at,entry_price,exit_price,fees,setup,target_price`. `side` defaults to `long`; `fees` defaults to zero; `setup` and `target_price` are optional. Accept ISO 8601 timestamps, interpret naive values in `Asia/Kolkata`, normalize to UTC for storage, and convert back to IST for chart buckets and reports. Validate decimal INR before converting to integer paise. A supplied target must be above the entry for a long trade and below it for a short trade.

Use shared validation for CSV, demo, and manual entry. Complete CSV validation before inserting and return row-numbered errors. Import each valid batch in one transaction. Use the normalized batch digest plus row index as a scoped source key so exact retries are idempotent and identical rows within a batch can represent separate trades. The demo button uses stable source keys and can be clicked again without appending another copy. Leave broker integrations and order placement outside the product scope.

## Metric conventions

- Net realized P&L equals `direction × (exit price − entry price) × quantity − fees`, where direction is `+1` for long trades and `−1` for shorts. A win is above zero, a loss below zero, and break-even exactly zero. Win rate is wins divided by all closed trades. Average win and average loss are the means of their respective sets, with losses displayed as negative amounts. Expectancy is net P&L divided by all closed trades.
- Profit factor is the sum of positive net trade P&L divided by the magnitude of the sum of negative net trade P&L. Show `∞` when wins exist without losses, and `—` when neither exists. Return zero when losses exist without wins. Empty means and rates display `—`.
- Realized equity starts at zero and accumulates net P&L in close order, breaking ties by trade ID. Maximum drawdown is the largest peak-to-trough drop in INR, including the starting point. Average holding time uses elapsed time between open and close.
- Attribute realized P&L to the close weekday and hour in IST, and group by symbol and setup. Label missing setups as `Unspecified`. Chart and dashboard totals use the same data.

## Pattern rules

Evaluate patterns against all available journal history before filtering displayed results by review week. For decisions made at entry, use only losses already closed at or before that entry. When several trades close at the same instant, use trade ID for ordering. Position size means gross entry notional (`entry price × quantity`), so trades in different symbols can be compared in INR.

| Detector | Default rule and evidence |
| --- | --- |
| Revenge trading | Flag an opening when at least one loss closed in the preceding 30 minutes, inclusive, and the opening notional is at least that loss's entry notional. Show the most recent qualifying loss, elapsed minutes, and both notionals. |
| Overtrading | For each IST opening date, take the median daily opening count across active days in the preceding 60 calendar days. Require five active prior days. Flag each opening beyond `ceil(1.5 × median)`, showing the trade number and threshold. |
| Early exit | Flag a net winner with a valid planned target when directional exit progress is below 70% of the entry-to-target distance. An exit at exactly 70% does not trigger a flag. Show actual and planned exit prices and the progress percentage. |
| Loss holding | Flag a loser held for more than twice the median holding time of winners closed in the previous 60 days. Require three prior winners. Show both durations and the multiplier. |
| Position-size creep | After at least two consecutive realized losses, flag an opening whose notional is at least 125% of the median entry notional of those losses. Show the realized streak and both sizes. |
| Tilt streak | Once at least three consecutive realized losses have closed, flag the first subsequent opening in that streak. Include the loss IDs. Wins and break-even closes reset both streak detectors. |

An individual trade can receive multiple flags. Attribute entry-based flags to the opening date and exit-based flags to the closing date. Include score values and applicable thresholds in flag reasons. Fixtures cover threshold equality, incomplete history, overlapping trades, and wins or break-even closes that reset loss streaks.

## Weekly coaching and deployment

- Review the latest IST Monday–Sunday week with journal activity by default, and support selecting a different week. Summarize that week’s realized P&L, patterns, and flagged trades. Rank up to three habits by number of flags with a fixed tie order. Provide one actionable rule tied to the top habit. On an empty or unflagged week, suggest one review habit and avoid inventing findings.
- Always build the deterministic report first. When `OPENAI_API_KEY` is set, send numerical aggregates and detector summaries to the Responses API and validate the structured result. Omit cookies, raw trades, symbols, and free-text fields from the request. Use the deterministic report on timeout, provider error, or invalid output. `OPENAI_MODEL` selects a compatible model. [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses)
- Ship a Dockerfile and Render Blueprint that use the platform's `PORT` and `/healthz`. Locally, keep SQLite in a configurable path or a mounted Docker volume. Public free Render uses an ephemeral filesystem, so journal data can disappear after idle spin-down, restart, or deploy. On startup, if there are no trade rows, automatically seed a shared, read-only journal from the synthetic CSV so the hosted demo has data after a reset. Seed in one transaction with stable demo row keys. The dashboard can preview this journal before the visitor adds trades, and **Load demo data** copies the CSV into the visitor's own journal. Show a visible temporary-upload notice in the live UI and document the limitation in the README. [Render free service limitations](https://render.com/docs/free)
- Before release, run Ruff check and format check, pytest with coverage, a Docker build, and a live container smoke test using both coach modes. Use synthetic data for the live provider check and configure credentials only in the environment. Verify the public URL, release tag, and a manually dispatched weekly artifact in their respective stages.
