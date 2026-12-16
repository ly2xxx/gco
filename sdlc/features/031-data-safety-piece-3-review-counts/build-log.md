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

## Phase 2: Prefill review counts as one group

Status: passed. Files changed: `pages/3_🏆_League.py`, `tests/test_scorecard_review_ui.py`.

`_review_form_values` now takes the five counts (`league_scorecard.COUNT_FIELD_KEYS`) as one group. If the picked card has any non-blank count, all five come from the card. Otherwise all five come from the saved round through `REVIEW_SCORE_COLUMNS`. A missing or blank count is 0. Date, venue, net, gross and stableford keep the field-by-field rule. The user's case, 18 saved bogeys plus a card read as pars 10 and double bogeys 8, now prefills `0, 0, 10, 0, 8` (18 holes) instead of mixing the two into 36.

Commands:
- `sdlc_stage.py verify --feature 031-data-safety-piece-3-review-counts --phase 2 --full` → passed first time. Whole suite: `python -m pytest -q`, 617 passed, 2 skipped. `behave`: 17 scenarios passed. Verify blocks: phase 1 (51 passed) and phase 2 (27 passed).
- Against the old `_review_form_values`, 3 of the 5 new tests fail (picked group, picked zero count, field-by-field with a picked count). The saved-round and all-zero tests pass on both, as the old rule already gave those results.

Deviations:
- The test file has no helper that imports the page as a module. The page is a Streamlit script, so importing it would run the whole page. The tests use the file's existing AppTest fixture (`review_page`, `_with_scores`, `_form`), as the design's test notes describe, and do not monkeypatch `_review_existing_row`.
- The count group is chosen before the existing int conversion loop, not after it, so card counts are converted the same way as other fields. The plan placed it just before `return`, which would skip that conversion. The page already imports `league_scorecard`.
- "Has any count" means a non-blank count (`_blank`, as the other fields use), so a `None` alone does not select the card's group. A `0` does select it (`test_review_form_picked_zero_count_still_uses_picked_group`). `scorecard_field_updates` never emits `None`, so this only matters for hand-built payloads.
- The design's `double_bogeys` is the key `double_bogeys_or_worse` in code.
- `test_review_form_non_count_fields_keep_field_by_field_order`: a saved round is used only when `Gross_Score > 0` (`_review_existing_row`), so gross comes from the saved round (80), not `REVIEW_DEFAULTS`. Stableford is blank in the saved row, so it falls back to the default 36.
