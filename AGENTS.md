# TradeMind agent guide

TradeMind is an educational trading journal for retail swing traders in NSE equities. It imports and validates closed trades, calculates realized metrics, flags six behavioral patterns, and turns a weekly review into one concrete rule. The app displays “Educational tool, not financial advice.” Keep the product focused on analysis and journaling.

## Repository layout

- `app/` contains FastAPI routes, SQLModel tables, SQLite persistence, CSV validation, pandas analytics, detector rules, and coach code.
- `app/templates/` and `app/static/` contain Jinja2 pages, styles, and dashboard charts.
- `tests/` contains unit and TestClient integration tests. `e2e/` contains the Playwright smoke test.
- `sample_data/` contains the synthetic CSV and its generator.
- `docs/` contains the [implementation plan](docs/plan.md) and [stage evidence](docs/evidence-pack.md).
- `.github/workflows/` contains CI and the scheduled synthetic-data report once those workflows land.

## Local checks

Use Python 3.12 from the repository root.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
uvicorn app.main:app --reload
```

```sh
ruff check .
ruff format --check .
pytest
pytest -W error --cov=app --cov-report=term-missing --cov-fail-under=85
```

CI gates overall application line coverage at 85%. Keep analytics and detector modules at or above 80% each. Use a temporary SQLite database for integration tests, and mock the OpenAI API in the automated suite.

Install Chromium and run the browser smoke test separately.

```sh
python -m pip install -e '.[dev,e2e]'
python -m playwright install chromium
pytest -W error e2e
```

Run the review checks with the optional tool dependencies.

```sh
python -m pip install -e '.[dev,review]'
mypy --disallow-untyped-defs app sample_data
bandit -r app sample_data
pip-audit --local
```

## Coding conventions

- Use Ruff formatting, clear names, and type annotations on public functions. Keep route handlers thin and analytics pure. Reuse input validation across import, demo loading, and manual entry.
- Store monetary amounts in integer paise and timestamps in UTC. Interpret naive CSV timestamps as IST, and use IST for reporting dates and opening-day baselines.
- Scope database reads and writes to the current journal. Preserve transaction boundaries and import idempotency. Keep metric results and detector flags deterministic.
- Implement a feature and its tests together. Prefer small hand-built fixtures with explicit expected values. Test boundary equality, missing data, and stable ordering.
- Use small conventional commits. Open pull requests for major features, request `@codex review`, and record findings, fixes, and actual commit or PR links in the evidence pack at each stage. Stop at stage boundaries as directed.

## Detector rules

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
