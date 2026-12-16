# Build log: 031-data-safety-piece-3-review-counts

## Phase 1: Validate derived counts and gate hole mismatch

Status: passed. Files changed: `scorecard_workflow.py`, `tests/test_scorecard_workflow.py`.

In `validate`, each player's hole scores are coerced with `coerce_hole_scores`. When `scorecard_score_type_counts(coerce_par_values(read["pars"]), hole_scores)` is not None, its five counts replace the reader's in `fields` before `player["fields"]` is set. `hole_total_mismatch` is added only when all 18 holes were read and `fields` has a `gross`. The entry is unchanged: `player`, `holes` (the hole total) and `gross`.

Commands:
- `sdlc_stage.py verify --feature 031-data-safety-piece-3-review-counts --phase 1 --base feature/031-data-safety-piece-3-review-counts` → passed first time (`tests/test_scorecard_workflow.py`: 51 passed). Whole suite: `python -m pytest -q`, 612 passed, 2 skipped.
- Against the old `validate`, 4 of the new tests fail (full-card counts ×2, 17 holes with gross, 18 holes without gross). The tests that keep the reader's counts are regression guards and pass on both.

Deviations:
- The plan's `hole_sum = sum(scores[hole] for hole in HOLE_NUMBERS)` would raise KeyError with fewer than 18 holes. The sum is taken only once all 18 holes are present.
- `gross` is compared as `int(fields["gross"])`, as the code already did. `scorecard_field_updates` drops a missing or unparseable gross, so the gate is `fields.get("gross") is not None`.
- The mismatch entry's `holes` is the hole total (an int), as the current code and the existing test have it. The plan called it a mapping.
- The tests run the real graph (`_app`, `_submit`, `sw.review`) with a local `_card` helper, the way the existing mismatch test does. `validate` is a closure inside `_validate_node`, so there is no standalone state builder to call. One extra test, `test_full_card_counts_cover_every_score_type`, covers eagle, birdie, par, bogey and double bogey in one card.
