# TradeMind agent guide

TradeMind is an educational trading journal for retail swing traders in NSE equities. It imports and validates closed trades, calculates realized metrics, flags six behavioral patterns, and turns a weekly review into one concrete rule. The app displays “Educational tool, not financial advice.” Keep the product focused on analysis and journaling.

## Repository layout

- `app/` contains FastAPI routes, shared trade and CSV validation, SQLModel tables, SQLite persistence, analytics, detectors, and the template and OpenAI coaches.
- `app/templates/` and `app/static/` contain Jinja2 pages, CSS, dashboard JavaScript, and the pinned Chart.js bundle with its licence.
- `tests/` contains unit and TestClient integration tests. `e2e/` contains the Playwright smoke test and demo screenshot capture.
- `sample_data/` contains the 300-trade synthetic CSV and its deterministic generator.
- `docs/` contains the [plan](docs/plan.md), [user guide](docs/user-guide.md), [review findings](docs/review.md), [deployment guide](docs/deploy.md), [evidence pack](docs/evidence-pack.md), and screenshots.
- `.github/workflows/ci.yml` runs lint, tests, typing, security checks, and the Chromium smoke journey.
- `.github/workflows/release.yml` publishes the versioned container to GHCR and creates the GitHub Release.
- `.github/workflows/weekly-report.yml` generates the synthetic weekly review. `.github/workflows/health-check.yml` checks the live demo when the `LIVE_URL` repository variable is set.
- `pyproject.toml` declares runtime dependencies and the `dev`, `e2e`, and `review` extras. `Dockerfile` and `.dockerignore` describe the container build.
- `render.yaml` defines the free Docker web service and `/healthz` probe.
- `README.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `LICENSE`, and `.env.example` cover project use, contributing, changes, licensing, and environment settings.

## Local checks

Use Python 3.12 from the repository root. The local server uses SQLite in `trademind.db` by default.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/python -m uvicorn app.main:app
```

Run the same [checks documented in the README](README.md#testing-and-ci) before opening a PR.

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

CI enforces at least 85% overall application line coverage. Keep analytics and detector modules at or above 80% each. Use a temporary SQLite database for tests and mock the OpenAI API. Use `e2e.capture_screenshots` with a local synthetic preview and template mode when refreshing the verified PNGs.

## Coding conventions

- Use Ruff formatting, clear names, and type annotations on public functions. Keep route handlers thin and analytics pure. Reuse input validation across import, demo loading, and manual entry.
- Store monetary amounts in integer paise and timestamps in UTC. Interpret naive CSV timestamps as IST, and use IST for reporting dates and opening-day baselines.
- Scope database reads and writes to the current journal. Preserve transaction boundaries and import idempotency. Keep metric results and detector flags deterministic.
- Implement a feature and its tests together. Prefer small hand-built fixtures with explicit expected values. Test boundary equality, missing data, and stable ordering.
- Use small conventional commits. Open pull requests for major features, request `@codex review`, and record findings, fixes, and actual commit or PR links in the evidence pack at each stage. Stop at stage boundaries as directed.

## Detector rules

Use the [add-detector skill](skills/add-detector/SKILL.md) when adding or changing a pattern rule.

Position size is entry price times quantity, in INR. See [the plan](docs/plan.md#pattern-rules) for date attribution, event ordering, and evidence fields.

| Detector | Rule |
| --- | --- |
| Revenge trading | A trade opens within 30 minutes of a realized loss, inclusive, with at least that loss's entry notional. |
| Overtrading | Flag each opening beyond `ceil(1.5 × median)` using daily counts from active opening days in the prior 60 IST calendar days. Require five active prior days. |
| Early exit | A net winner with a valid target closes below 70% of the directional entry-to-target distance. |
| Loss holding | A loser is held more than twice the median holding time of winners that closed in the prior 60 days. Require three prior winners. |
| Position-size creep | After at least two consecutive realized losses, a new opening has at least 125% of the median entry notional of those losses. |
| Tilt streak | Flag the first subsequent opening after three consecutive realized losses. A win or break-even close resets both streak detectors. |

## Data and safety

- Commit synthetic trades only. Keep real trade and brokerage data, customer data, employer code, uploaded CSVs, local databases, and credentials out of Git and CI artifacts.
- Supply secrets through environment variables. Commit placeholder values in `.env.example`. Keep raw uploads and user identifiers out of logs and coaching API inputs.
- Use a temporary-storage notice on the public Render demo, and make startup demo seeding idempotent. Keep personal journals separate from the shared synthetic preview.
- Keep live order placement and broker integration outside the project. Preserve the educational disclaimer on user-facing pages.
