# Build log: 019-scorecard-lab-piece-1-lab-page

## Phase 1: Extract the parse helper

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_lab.py`.

The parse half of `_read_league_scorecard_players` moved unchanged into
`_players_result_from_body(body)`, which the read now returns. The new test checks the
helper equals the read for a players body, `"not json"` and an empty players list.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 019-scorecard-lab-piece-1-lab-page --phase 1`: exit 0, 42 passed.

Deviations: none.
