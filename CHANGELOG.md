# Changelog

## v1.0.0

### Stage 7 · Ship

- Added the Render Blueprint and deployment guide for a free Docker service with a seeded preview and a health endpoint.
- Configured a single Uvicorn worker with request access logging disabled. The container listens on the platform's port.
- Added tag-triggered releases and the runnable GHCR image. [Deployment guide](docs/deploy.md)

### Stage 6 · Document

- Added the project README, Playwright demo screenshots, MIT licence, contributor guide, and weekly-use guide.
- Updated AGENTS.md and documented the public analytics, detector, and coach functions.
- Added a Dockerfile and verified the clean-clone quickstart and container commands.

### Stage 5 · Review

- Hardened CSV handling, error redaction, and security headers. Improved keyboard access, chart summaries, and contrast.
- Optimized the losing-streak median and added mypy, Bandit, and pip-audit to CI. [Review](docs/review.md) · [PR #5](https://github.com/codewithmmui/TradeMind/pull/5)

### Stage 4 · Test

- Covered CSV and metric edge cases, detector boundaries, journal isolation, and the exact demo detector counts.
- Added the 85% overall coverage gate and the Chromium demo journey. [PR #4](https://github.com/codewithmmui/TradeMind/pull/4)

### Stage 3 · Build

- Built the FastAPI and SQLite journal, CSV import, synthetic dataset, metrics, and six detectors. [PR #2](https://github.com/codewithmmui/TradeMind/pull/2)
- Added the responsive dashboard, trade forms, flagged-trade list, and weekly template and OpenAI coaches. [PR #3](https://github.com/codewithmmui/TradeMind/pull/3)

### Stage 2 · Plan

- Defined the architecture, journal data model, detector thresholds, and delivery milestones. [Plan](docs/plan.md) · [PR #1](https://github.com/codewithmmui/TradeMind/pull/1)

### Stage 1 · Understand

- Defined the NSE swing trader audience, the behavior-review problem, and measurable acceptance criteria. [Evidence](docs/evidence-pack.md#1-understand)
