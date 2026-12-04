# Build log: 019-scorecard-lab-piece-1-lab-page

## Phase 1: Extract the parse helper

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_lab.py`.

The parse half of `_read_league_scorecard_players` moved unchanged into
`_players_result_from_body(body)`, which the read now returns. The new test checks the
helper equals the read for a players body, `"not json"` and an empty players list.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 019-scorecard-lab-piece-1-lab-page --phase 1`: exit 0, 42 passed.

Deviations: none.

## Phase 2: Trace API for reads and pasted replies

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_lab.py`.

Added the frozen `ScorecardReadTrace` and `trace_scorecard_read` / `trace_scorecard_reply`,
which share `_players_result_from_body` with the read. The tests cover the payload, the
model choice, PNG sniffing, every failure reason and both pasted forms, with no network.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 019-scorecard-lab-piece-1-lab-page --phase 2`: exit 0, 50 passed.

Deviations:
- `trace_scorecard_read` builds each trace through one small local `trace(...)` helper instead of
  repeating the six fields per branch; a request error with empty text falls back to
  `"service error"`, as the read does. Same values as the plan's branches.
- `trace_scorecard_reply` wraps the model's own JSON with `json.dumps({"response": text})`,
  which is the same string as the plan's `'{"response": ' + json.dumps(text) + '}'`.
