# TradeMind · AI Trading Journal Coach

[![CI](https://github.com/codewithmmui/TradeMind/actions/workflows/ci.yml/badge.svg)](https://github.com/codewithmmui/TradeMind/actions/workflows/ci.yml)

TradeMind is an open-source journal for retail swing traders in NSE equities. Import a CSV or enter closed trades by hand to see realized performance, spot recurring behavior with six transparent detectors, and turn a weekly review into one concrete journaling rule. The app works without an API key and comes with 300 synthetic trades to explore.

## Problem and solution

A trade history records what happened, but it can be hard to see when you repeatedly reopen positions after losses, exit winners early, or change position size during a losing streak. TradeMind connects the patterns to individual trades and shows the reason behind every flag. The weekly coach summarizes what the journal supports and proposes one step you can follow in your next review.

## Features

- Upload a CSV, record a closed trade in the browser, or load the 300-trade synthetic demo.
- Track win rate, average win and loss, expectancy, profit factor, maximum drawdown, holding time, and a realized equity curve.
- Compare P&L by closing weekday or hour, symbol, and setup. Review the flagged-trades list by detector.
- Generate a weekly summary, up to three habits supported by the data, and one rule for next week. Use the deterministic coach or the optional OpenAI integration.
- Review on desktop or mobile. Chart labels, text summaries, and expandable totals accompany the visuals.

## Screenshots

All views below use the synthetic demo. The coach report uses template mode.

![TradeMind dashboard showing realized metrics, the equity curve, and the pattern count and P&L charts](docs/screenshots/dashboard.png)

| Flagged trades | Weekly coach |
| --- | --- |
| ![Flagged-trades table showing the trade, detector, and reason](docs/screenshots/flagged-trades.png) | ![Weekly coach showing a summary, evidence-backed habits, and one rule](docs/screenshots/coach-report.png) |

<img src="docs/screenshots/mobile.png" alt="Mobile dashboard with a stacked layout for trade actions, metric cards, and charts" width="330">

## Quickstart

Requires Git and Python 3.12. Run these commands from a terminal on macOS or Linux.

```sh
git clone https://github.com/codewithmmui/TradeMind.git
cd TradeMind
python3.12 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/python -m uvicorn app.main:app
```

Open [the local dashboard](http://127.0.0.1:8000/) and explore the shared synthetic preview. **Load demo data** adds a copy to your browser's journal. On Windows, use the Python 3.12 interpreter to create the environment and substitute the environment's `Scripts/python.exe` for `.venv/bin/python`.

## Docker

Run from the repository root with Docker running. The named volume keeps SQLite data when the container is replaced. The example binds the web port to the local machine.

```sh
docker build -t trademind .
docker run --rm -p 127.0.0.1:8000:8000 --mount type=volume,source=trademind-data,target=/data trademind
```

Open [the local dashboard](http://127.0.0.1:8000/). The container runs as a non-root user and writes to `/data/trademind.db`.

To run the published image without building from source, use the [one-command GHCR fallback](docs/deploy.md#run-the-release-image-locally).

## Architecture

```mermaid
flowchart LR
    Browser["Jinja2 pages and Chart.js"] --> App["FastAPI"]
    CSV["CSV, manual entry, or demo"] --> Validation["Shared trade validation"]
    App --> Validation
    Validation --> DB[("SQLite via SQLModel")]
    DB --> Metrics["pandas metrics and detector rules"]
    Metrics --> App
    Metrics --> Weekly["Weekly evidence"]
    Weekly --> Template["Deterministic coach"]
    Weekly --> Optional["OpenAI Responses API when configured"]
    Template --> App
    Optional --> App
```

## Environment variables

[.env.example](.env.example) lists example settings. Set variables in your shell, container, or hosting dashboard before starting the app. The application reads the environment directly.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_PATH` | `trademind.db` locally, `/data/trademind.db` in Docker | SQLite database location. Its parent directory must be writable. |
| `OPENAI_API_KEY` | Unset | Enables OpenAI-assisted weekly reports. The template handles unconfigured, timed-out, and failed requests. |
| `OPENAI_MODEL` | `gpt-6-luna` | Overrides the model used for structured weekly reports. |
| `LIVE_DEMO` | `false` locally, falls back to `RENDER` when unset | Shows the temporary-storage notice, sets secure journal cookies, and hides the interactive API docs. Use HTTPS in this mode. |
| `APP_ENV` | Unset locally, `production` in the Render Blueprint | Labels the hosted environment. `LIVE_DEMO` controls the hosted demo behavior. |
| `PORT` | `8000` in Docker | Container listen port. Render supplies the service port. For local Uvicorn, use its command-line port option. |
| `RENDER_EXTERNAL_URL` | Unset locally | Render supplies the canonical origin for checking journal form submissions. |

## CSV format

Use a UTF-8 CSV containing finalized trades. Uploads can be up to 5 MiB and 10,000 rows. Use ISO 8601 timestamps such as `2026-10-12T10:05` or `2026-10-12T10:05:00+05:30`. Times without an offset are read as India Standard Time (IST). A close must be after its open.

| Columns | Format |
| --- | --- |
| `symbol`, `quantity` | ASCII NSE-style ticker and a positive whole quantity. |
| `opened_at`, `closed_at` | Entry and exit timestamps. |
| `entry_price`, `exit_price` | Positive INR amounts with up to two decimal places. |
| `side` | Optional `long` or `short`. Defaults to `long`. |
| `fees` | Optional nonnegative round-trip fee in INR. Defaults to zero. |
| `setup` | Optional plain-text label. Spreadsheet formula prefixes and control characters are rejected. |
| `target_price` | Optional positive price in INR. Above entry for a long trade and below entry for a short trade. |

```csv
symbol,side,quantity,opened_at,closed_at,entry_price,exit_price,fees,setup,target_price
SYNTHBANK,long,25,2026-10-12T10:05:00+05:30,2026-10-13T11:40:00+05:30,120.50,129.75,12.00,Pullback,134.00
SYNTHIT,short,10,2026-10-13T10:10,2026-10-14T11:15,310.00,304.00,9.50,Range reversal,300.00
```

The full [synthetic sample](sample_data/trades.csv) includes examples of every detector. If any row fails validation, the upload is rejected as a batch with row numbers. Retrying the same normalized batch is safe. Two identical rows within that batch represent two separate fills.

## How the detectors work

Position size is the value at entry, calculated as entry price times quantity. Each flag records the trade, the measured evidence, and the reason. [Exact rules and date conventions](docs/plan.md#pattern-rules)

| Detector | What triggers a flag |
| --- | --- |
| Revenge trading | A new trade opens within 30 minutes of a realized loss, including the 30-minute mark, with equal or greater position size. |
| Overtrading | More trades open that day than 1.5 times your median active-day count, rounded up. The baseline uses the prior 60 IST calendar days and needs five active days. |
| Early exit | A net winner with a planned target exits before reaching 70% of the move from entry to target. |
| Loss holding | A loser stays open more than twice as long as the median of recent winners. The baseline uses winners that closed in the prior 60 days and needs at least three. |
| Position-size creep | After at least two consecutive realized losses, a new position is at least 125% of the median size of those losing trades. |
| Tilt streak | The first new trade opens after three or more consecutive realized losses. A profit or break-even close resets the streak. |

## Testing and CI

Run from the root of the quickstart checkout. The Stage 5 review measured **99.10% overall application line coverage**. GitHub Actions enforces an 85% overall minimum and runs the browser journey on every push and pull request. [CI workflow](.github/workflows/ci.yml) · [Review evidence](docs/review.md#verification)

```sh
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev,e2e,review]'
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m pytest -W error --cov=app --cov-report=term-missing --cov-precision=2 --cov-fail-under=85
.venv/bin/python -m mypy --disallow-untyped-defs app sample_data
.venv/bin/python -m bandit -r app sample_data
.venv/bin/python -m pip_audit --local
.venv/bin/python -m playwright install chromium
.venv/bin/python -m pytest -W error e2e
```

The browser smoke test starts its own local server and isolated database. To refresh the docs screenshots, start the quickstart server with the template coach and run the capture in a separate terminal. It waits for the real Chart.js canvases and saves PNGs under `docs/screenshots/`.

```sh
.venv/bin/python -m e2e.capture_screenshots
```

## Security and limitations

- The repository contains synthetic data only. Keep real trade logs, database files, and credentials outside Git. Store optional provider credentials in environment variables.
- Each browser journal has its own cookie. Uploads are checked before insertion, and the coach sends only weekly totals and detector counts to OpenAI when configured. [Security review](docs/review.md)
- The public demo is intended for synthetic trades. Render Free uses temporary local storage, so uploaded trades can disappear on spin-down, restart, or redeploy. The app reseeds the synthetic preview on an empty database. Keep your own backups and use local storage or a Docker volume for a lasting journal. [Render free service limitations](https://render.com/docs/free)
- Journals are tied to the current browser cookie. Clearing it or changing browser profiles loses access to that journal. Flags are rule-based observations whose usefulness depends on accurate trade inputs.
- **Educational tool, not financial advice.** TradeMind reviews historical trades and has no broker integration or order placement.

### Render demo setup

The live URL is **PENDING – owner deploys on Render**. The repository includes a Blueprint for a free Docker web service. Follow the [deployment guide](docs/deploy.md#deploy-on-render) to connect it and optionally enable OpenAI coaching.

## Automation

**Weekly synthetic report** runs on Mondays at 09:00 IST (03:30 UTC). In GitHub Actions, choose **Weekly synthetic report → Run workflow** to run it on demand. The report covers the latest week in the sample CSV, appears in the job summary, and can be downloaded as a Markdown artifact. To generate the same report from the quickstart checkout, run `.venv/bin/python -m sample_data.weekly_report`.

The daily health check skips until the owner sets the `LIVE_URL` Actions repository variable to the deployed service's base URL. A failed `/healthz` probe opens an issue unless an outage issue is already open. Dependabot checks pip, GitHub Actions, and Docker weekly.

## Roadmap

- Deploy the public Render demo and add its URL.

[User guide](docs/user-guide.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Codex evidence](docs/evidence-pack.md)

## Licence

TradeMind is released under the [MIT License](LICENSE). The vendored Chart.js distribution retains its [own licence notice](app/static/vendor/chart-4.6.3.LICENSE.md).
