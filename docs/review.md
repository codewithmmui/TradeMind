# Stage 5 repository review

The review covered the full checked-in application, templates and JavaScript, test suites, synthetic fixture, dependencies, Git history, and CI workflow. The review used only synthetic trade data.

## Findings and dispositions

| Area | Source | Severity | File or scope | Finding and disposition |
| --- | --- | --- | --- | --- |
| Upload validation | Codex | Medium | `app/main.py`, `app/security.py`, `app/csv_import.py` | The old route checked multipart framing but accepted any file media type, and other writes could reach body parsing without an early limit. Writes now enforce origin and declared body size before parsing. Uploads check file media type and the actual 5 MiB limit. UTF-8, strict headers, and the 10,000-row limit still validate the data. [Fix](https://github.com/codewithmmui/TradeMind/commit/3b078312ef0b2131e745c7006555117783559291) |
| Formula prefixes | Codex | Low | `app/models.py`, `app/csv_import.py` | Free-text setup labels accepted spreadsheet formula prefixes. Both CSV and manual entry now reject `=`, `+`, `-`, and `@` at the start of setup labels, including leading whitespace and full-width equivalents. Labels with control characters and CSV files with null bytes are rejected. Numeric columns are parsed as typed values. TradeMind does not export user-controlled CSV. [Fix](https://github.com/codewithmmui/TradeMind/commit/3b078312ef0b2131e745c7006555117783559291) |
| Security headers | Codex | Medium | `app/security.py`, `app/main.py` | Added a same-origin content policy, frame blocking, MIME-sniff prevention, referrer and permissions policies, and HSTS on HTTPS responses. Interactive API docs are development-only because their generated pages use inline or CDN scripts. The OpenAPI schema remains available. [Fix](https://github.com/codewithmmui/TradeMind/commit/3b078312ef0b2131e745c7006555117783559291) |
| Errors and logging | Codex | Medium | `app/main.py`, `app/templates/error.html` | Default API validation could reflect the submitted value. Validation errors now return safe text, and unexpected failures show a generic page or JSON response. The application logs the exception class and omits the exception message. Tests verify response headers and redaction. [Fix](https://github.com/codewithmmui/TradeMind/commit/3b078312ef0b2131e745c7006555117783559291) |
| HTML and script contexts | Codex | None | `app/templates/`, `app/static/dashboard.js` | Jinja autoescaping protects uploaded labels and provider copy. Dashboard chart data uses `tojson` in a non-executable data element. The app loads pinned Chart.js locally. Existing form tests verify markup characters are rendered as text. |
| SQL | Codex | None | `app/db.py`, `app/main.py` | SQLModel filters and SQLAlchemy insert statements bind trade and journal values. The only direct SQL string is the fixed SQLite foreign-key pragma. Journal isolation is tested across metrics, flags, and coaching. |
| Secrets | Codex | None | `.env.example`, `.gitignore`, `app/openai_coach.py`, Git history | API credentials are read from the environment and sent only as the OpenAI authorization header. Client responses and provider evidence exclude the key. The reachable tracked patches contained zero matches for the credential-prefix patterns checked. |
| Anonymous coaching | Codex | Low, accepted | `app/main.py`, `app/openai_coach.py` | Enabling a key on an anonymous deployment makes report requests billable. The planned public demo works with the key unset. Configured calls require an explicit same-origin POST and have an eight-second deadline and bounded output. Deployment-level quotas and authentication are outside this journal's current account model. |
| Production assertions | Bandit B101 | Low | `app/db.py` | Two production assertions checked IDs assigned during journal creation and demo startup. Explicit runtime checks preserve those invariants under optimized Python. [Fix](https://github.com/codewithmmui/TradeMind/commit/b7d5714e63a6fcac5a7a7f984669d332c37fb27b) |
| Demo sentinel | Bandit B105 | Low, false positive | `app/db.py` | The shared demo key is a database sentinel. Personal journal tokens are randomly generated and hashed, so the sentinel cannot be presented as a browser credential. Renamed the constant to reflect that distinction. [Fix](https://github.com/codewithmmui/TradeMind/commit/b7d5714e63a6fcac5a7a7f984669d332c37fb27b) |
| Seeded random generator | Bandit B311 | Low, accepted | `sample_data/generate.py` | The deterministic PRNG produces fictional trades so the fixture and flag counts are reproducible. It does not generate credentials. Narrow suppression covers that one line. [Justification in code](https://github.com/codewithmmui/TradeMind/commit/b7d5714e63a6fcac5a7a7f984669d332c37fb27b) |
| Dependency audit | pip-audit and advisory lookup | None | Python environment, `app/static/vendor/` | pip-audit found no known vulnerabilities in the resolved Python versions on GitHub Actions. A separate GitHub Advisory Database query returned no advisories affecting the vendored Chart.js 4.6.3. [CI audit](https://github.com/codewithmmui/TradeMind/actions/runs/48965495685) · [Chart.js query](https://api.github.com/advisories?ecosystem=npm&affects=chart.js%404.6.3) |
| Type checking | mypy | Low | `app/`, `sample_data/generate.py` | Four model hooks, one generator helper, and one render context needed annotations. The detector deque, four pandas grouping keys, and three database typing issues needed concrete types or a correctly typed Core execution. All 14 initial errors were resolved without global ignores. [Fix](https://github.com/codewithmmui/TradeMind/commit/b7d5714e63a6fcac5a7a7f984669d332c37fb27b) |
| Duplication and function length | Codex | Low | `app/main.py`, `app/security.py` | Replaced repeated origin and body checks with one HTTP write guard. The application factory retains route registration and per-app database setup so tests can use isolated engines. The route bodies delegate persistence, analytics, and coaching to their modules. The source sweep identified no dead production paths requiring removal. [Fix](https://github.com/codewithmmui/TradeMind/commit/3b078312ef0b2131e745c7006555117783559291) |
| Correctness | Codex and pytest | None | `app/analytics.py`, `app/patterns.py` | The hand calculation and six plan thresholds matched the implementation and regression suite. The performance change preserves medians, reset behavior, and the exact six demo counts. |
| Long losing streak | Codex and benchmark | Medium | `app/patterns.py` | Size-creep detection repeatedly rebuilt the median over the full active loss streak. Retaining sorted sizes allows a direct median lookup. Added a test for an out-of-order odd streak and retained boundary coverage for even streaks and resets. [Fix](https://github.com/codewithmmui/TradeMind/commit/bf476a20b978378f89795b1d555d43d4871c8479) |
| Keyboard and charts | Codex and Playwright | Low | `app/templates/`, `e2e/test_demo_smoke.py` | The skip link needed a focus target, the horizontally scrollable flags table needed a named focusable region, and the equity chart needed an always-visible text summary. Added these and connected the other charts to their text tables. Browser tests assert focus and exercise the chart and report flow. Form controls use explicit or wrapping labels. [Fix](https://github.com/codewithmmui/TradeMind/commit/532d5b3858b44ed271c72ac31c1b5365b0b2acf9) |
| Colour contrast | Codex and sRGB calculation | Low | `app/static/theme.css` | The input border against the field background measured 2.17:1. The replacement measures 4.03:1 there and 3.20:1 on secondary buttons. Normal and muted panel text measure 14.89:1 and 8.18:1. [Fix](https://github.com/codewithmmui/TradeMind/commit/532d5b3858b44ed271c72ac31c1b5365b0b2acf9) · [WCAG non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html) |
| Continuous checks | Codex | Low | `.github/workflows/ci.yml` | Added mypy, Bandit, and pip-audit alongside lint, the coverage gate, and Playwright. The dependency audit checks the exact installed versions and excludes only the local TradeMind project. [CI change](https://github.com/codewithmmui/TradeMind/commit/9388607364d5d40f9afd2a0e0952aa7971a995b1) |

The HTTP review used the OWASP guidance for response headers and spreadsheet formula handling. The contrast check used WCAG 2.2's 4.5:1 target for ordinary text and 3:1 for control boundaries. [OWASP HTTP headers](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html) · [OWASP CSV injection](https://wstg.owasp.org/latest/11-Injection/20-CSV_Injection/) · [WCAG text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum)

## Correctness checks

The five-trade fixture realizes +500, −420, +200, 0, and −300 paise after fees. That gives a 40% win rate, average win of 350 paise, average loss of −360 paise, expectancy of −4 paise, profit factor of 700/720, and net P&L of −20 paise. The curve from 0 to −20 peaks at 500, so the maximum drawdown is 520 paise. Holds of 1, 3, 2, 4, and 1 hours average 2.2 hours. The weekday, hour, symbol, and setup totals reconcile to −20 paise. [Fixture](../tests/test_analytics.py)

| Detector | Checked against the plan |
| --- | --- |
| Revenge | Qualifying close at or before entry, inclusive 30-minute window, equal or larger entry notional, most recent qualifying loss |
| Overtrading | Prior 60 IST calendar days, five active days minimum, strictly beyond the ceiling of 1.5 times the median |
| Early exit | Net winner and valid target, below 70% directional progress for both sides |
| Loss holding | At least three prior winners in the 60-day window, strictly above twice their median hold |
| Size creep | At least two consecutive realized losses, at least 125% of the median losing entry notional |
| Tilt | First opening after at least three realized losses, with wins and break-even closes resetting the streak |

## Performance

Measured through `POST /trades/import` and `GET /api/analytics` using TestClient, a new SQLite database per repetition, and Python 3.12 on macOS ARM64. Each number is the median of three runs. The mixed batch repeats the 300-trade generator with 112-day offsets and truncates to 5,000 rows. The stress batch opens 5,000 equal-size losing trades an hour apart and closes each after 45 minutes.

| 5,000-trade workload | Before import | Before analysis | Before total | After import | After analysis | After total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mixed, 860 flags | 0.145 s | 0.317 s | 0.462 s | 0.163 s | 0.316 s | 0.479 s |
| Losing streak, 5,000 flags | 0.145 s | 4.633 s | 4.805 s | 0.150 s | 0.346 s | 0.509 s |

Each total was measured directly, so it may differ from the sum of the component medians. This measures request handling, persistence, aggregation, detectors, and JSON generation. It excludes public-network latency and browser drawing.

## Verification

112 unit and integration tests passed with warnings treated as errors. Overall application line coverage was 99.10%, with 100% in analytics and detectors. Ruff, mypy, and Bandit passed locally. The local sandbox blocked Python's access to PyPI, so the dependency audit was verified on GitHub Actions. [CI run](https://github.com/codewithmmui/TradeMind/actions/runs/48965495685)
