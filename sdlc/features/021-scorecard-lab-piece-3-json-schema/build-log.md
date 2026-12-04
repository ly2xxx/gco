# Build log: 021-scorecard-lab-piece-3-json-schema

## Phase 1: Schema and request format switch

Status: done. Files: `league_scorecard.py`, `tests/test_scorecard_schema_format.py`.

Added `_hole_schema()` and `scorecard_players_schema()`, and a `response_format` argument
(default `"json"`) to `build_scorecard_players_payload`, which sends the schema for `"schema"`.

Commands:
- `sdlc_stage.py verify --test-command "python -m pytest -q && behave --format progress" --feature 021-scorecard-lab-piece-3-json-schema --phase 1`: exit 0, 4 passed.

Deviations: none.
