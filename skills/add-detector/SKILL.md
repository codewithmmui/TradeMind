---
name: add-detector
description: Add or revise a TradeMind behavioral pattern detector. Use when changing a flag rule, threshold, evidence, event timing, or detector coverage in the journal and weekly coach.
---

# Add a TradeMind detector

1. Define the rule in [the plan](../../docs/plan.md#pattern-rules). State whether an opening or close is flagged, the threshold and equality behavior, lookback and minimum history, and which prior events qualify. Specify evidence fields and tie ordering. Use IST for reporting dates and paise for money.
2. Implement the rule in [app/patterns.py](../../app/patterns.py). Give new patterns a stable `Pattern` value and return a `Flag` with the affected `trade_id`, event time, readable reason, and measured evidence. Reuse the existing ordered entry and close streams where they fit. Evaluate against the full journal so a flag in one week can use earlier history.
3. Update both coach mappings in [app/coach.py](../../app/coach.py) for a new pattern. Give it a description backed by flag evidence and one checkable journaling rule. Check that the dashboard, flag filter, and weekly report display the pattern.
4. Add hand-built fixtures in [the detector tests](../../tests/test_detector_boundaries.py). Check just below, exactly at, and just above the threshold. Include missing or insufficient baseline data, same-timestamp ordering, and streak resets where they affect the rule. Update the [demo count assertions](../../tests/test_journal_integration.py) only when the rule changes which synthetic trades are flagged.
5. Update the [README detector guide](../../README.md#how-the-detectors-work), [user guide](../../docs/user-guide.md), and [AGENTS.md detector rules](../../AGENTS.md#detector-rules) where the visible behavior changes. Run the relevant checks documented in AGENTS.md, including the detector, coach, and journal integration tests.
