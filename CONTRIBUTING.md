# Contributing to TradeMind

TradeMind is an educational review tool for NSE swing trades. Contributions should preserve the ability to run the journal and coach fully with synthetic data and no API key.

1. Start from the [README quickstart](README.md#quickstart) and open a feature branch from `main`.
2. Keep changes focused. Add hand-built cases with explicit expected results when changing a metric, detector, or validation rule. Add a TestClient or Playwright check when changing a normal user flow.
3. Run the [test and review checks](README.md#testing-and-ci). Use a temporary SQLite database and mock the OpenAI provider in automated tests.
4. Use a conventional commit such as `fix: preserve the IST close bucket`. In the pull request, describe the user-visible change and verification. Request `@codex review` for major changes and record the outcome in the [evidence pack](docs/evidence-pack.md).
5. Update the [plan](docs/plan.md#pattern-rules) and [agent guide](AGENTS.md) when changing detector boundaries, and update the [user guide](docs/user-guide.md) when the journal workflow changes.

Use small, fictional examples in issues, pull requests, tests, and screenshots. Keep brokerage data, customer data, employer code, uploaded CSVs, database files, and secrets outside the repository and CI artifacts. Discuss security problems without publishing credentials or private records. [Review findings](docs/review.md)
