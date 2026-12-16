<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#done,docs/data-safety.md#piece-3@f8dfdc9 -->
## Approach
Make the smallest two-file production change: in `scorecard_workflow.validate`, derive all five counts from a complete card and replace the reader’s count fields only when `scorecard_score_type_counts` succeeds, and gate `hole_total_mismatch` on all 18 holes plus a non-missing `gross`; then in `pages/3_🏆_League.py::_review_form_values`, keep the existing field-by-field prefill for non-count fields but overwrite the five `league_scorecard.COUNT_FIELD_KEYS` as one group. No new dependencies, no persistence changes, and no reader/model changes.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| For a re-submitted League round, when `scorecard_score_type_counts` can derive all five counts from the card’s pars and hole scores, those five counts replace the reader’s counts. | 1, 3 | Phase 1 |
| When fewer than 18 holes are read, the review keeps the reader’s five counts. | 2, 6 | Phase 1 |
| The “hole total mismatch” warning is added only when all 18 holes were read and `fields` contains a gross score; no warning is added for 17 holes or when gross is missing. | 4, 5, 6, 7 | Phase 1 |
| The review form’s five score-type counts are filled as one group: if the picked card has any count, all five come from it with missing values as 0; otherwise all five come from the saved round, else 0. Date, venue, net, gross and stableford keep the existing field-by-field behavior. | 8, 9, 10, 11, 12, 13 | Phase 2 |
| The tests cover full-card count replacement, fewer-hole count retention, the 17-hole and missing-gross no-warning cases, the saved-round-versus-card prefill cases (`0, 0, 10, 0, 8` for a saved 18-bogey round and a card with pars 10 and double bogeys 8), and a card with no counts prefilling the saved round’s five. | 1–12 | Phase 1, Phase 2 |
| The existing tests still pass. | All behaviours, regression | Phase 1, Phase 2 |

## Phase 1: Validate derived counts and gate hole mismatch
<!-- phase: 1 -->
<!-- targets: scorecard_workflow.py, tests/test_scorecard_workflow.py -->
<!-- frozen: league_scorecard.py, pages/3_🏆_League.py, tests/test_scorecard_review_ui.py -->

**Goal:** `validate` replaces all five reader counts only with a complete 18-hole/18-par derivation, and adds `hole_total_mismatch` only when all 18 holes were read and a non-missing gross is present.

**Changes:**
- `scorecard_workflow.py`: Keep the existing `validate` signature and return shape unchanged. Use the existing `league_scorecard` module import; if it is not already imported at module top, add exactly `import league_scorecard`.
- In the existing `validate` loop, keep the current `fields = league_scorecard.scorecard_field_updates(...)` call and the existing assignment of `player["fields"] = fields`, but before assigning, insert this logic using the existing per-player `hole_scores` local:
  - `scores = league_scorecard.coerce_hole_scores(hole_scores)`
  - `derived = league_scorecard.scorecard_score_type_counts(league_scorecard.coerce_par_values(read.get("pars")), scores)`
  - `if derived is not None:` then `for key in league_scorecard.COUNT_FIELD_KEYS: fields[key] = derived[key]`
- In the same loop, replace the old unconditional mismatch check with this exact gate:
  - `gross = fields.get("gross")`
  - `all_holes = set(league_scorecard.HOLE_NUMBERS).issubset(scores)`
  - `hole_sum = sum(scores[hole] for hole in league_scorecard.HOLE_NUMBERS)`
  - Append the existing mismatch entry only when `all_holes and gross is not None and gross != "" and hole_sum != gross`.
  - Keep the existing entry shape and values: `{"type": "hole_total_mismatch", "player": <same player value the current code uses>, "holes": <same holes value the current code uses>, "gross": gross}`. Do not add new keys.
- Do not change `scorecard_field_updates`, `scorecard_score_type_counts`, `coerce_par_values`, `coerce_hole_scores`, `COUNT_FIELD_KEYS`, or `HOLE_NUMBERS`.

**Definition of done:**
- [ ] `tests/test_scorecard_workflow.py`, update existing `test_checks_include_hole_mismatch_and_existing_score`: use 18 hole scores whose sum differs from a present `gross`; keep the existing “existing score” assertion and assert exactly one `hole_total_mismatch` entry with `type == "hole_total_mismatch"`, the same `player`, the same `holes` mapping, and the same `gross`. No threads, servers, network, or cleanup fixtures; pure in-process call.
- [ ] `tests/test_scorecard_workflow.py`, test `test_full_card_counts_replace_reader_counts`: set reader counts to five sentinel values, set `read["pars"] = {h: 4 for h in range(1, 19)}`, set `hole_scores = {h: 4 for h in range(1, 19)}`, call `validate` using the same state builder as the updated test above, then assert `[player["fields"][key] for key in league_scorecard.COUNT_FIELD_KEYS] == [0, 0, 18, 0, 0]`. Proves spec 1.
- [ ] `tests/test_scorecard_workflow.py`, test `test_incomplete_pars_keep_reader_counts`: use 18 hole scores but `read["pars"]` with only holes 1–17; reader counts remain exactly the five sentinels. Proves spec 3.
- [ ] `tests/test_scorecard_workflow.py`, test `test_fewer_than_18_holes_keep_reader_counts`: use all 18 pars but only 17 hole scores; reader counts remain exactly the five sentinels. Proves spec 2.
- [ ] `tests/test_scorecard_workflow.py`, test `test_17_holes_with_gross_have_no_hole_total_mismatch`: 17 hole scores, `fields` contains `gross`, partial sum differs from `gross`; assert no entry with `type == "hole_total_mismatch"` for that player. Proves spec 6.
- [ ] `tests/test_scorecard_workflow.py`, test `test_18_holes_without_gross_have_no_hole_total_mismatch`: 18 hole scores, remove `gross` from the player’s fields, sum differs from any sentinel; assert no `hole_total_mismatch` entry. Proves spec 7.
- [ ] `tests/test_scorecard_workflow.py`, test `test_18_holes_with_matching_gross_have_no_hole_total_mismatch`: 18 hole scores and `gross` equal to their sum; assert no `hole_total_mismatch` entry. Proves spec 5.
- [ ] No process/thread/server fixture is needed in any of these tests; `monkeypatch` is not required because the tests call `validate` in process with fixture dictionaries.

**Verify:**
```bash
python -m pytest tests/test_scorecard_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Prefill review counts as one group
<!-- phase: 2 -->
<!-- targets: pages/3_🏆_League.py, tests/test_scorecard_review_ui.py -->
<!-- frozen: scorecard_workflow.py, tests/test_scorecard_workflow.py, league_scorecard.py -->

**Goal:** `_review_form_values` returns all five score-type counts from the picked card when any count key is present, otherwise all five from the saved round/defaults normalized to zero, while date, venue, net, gross and stableford keep the existing field-by-field order.

**Changes:**
- `pages/3_🏆_League.py`: Keep `_review_form_values(submission, picked)` signature and return type unchanged. Ensure the page module has `import league_scorecard` at top; do not import individual count names.
- Keep the existing field-by-field computation of `values` for every field exactly as today. Immediately before the existing return of `values`, add:
  - `picked_fields = picked.get("fields") or {}`
  - `if any(key in picked_fields for key in league_scorecard.COUNT_FIELD_KEYS):`
    - `for key in league_scorecard.COUNT_FIELD_KEYS: values[key] = picked_fields.get(key) or 0`
  - `else:`
    - `for key in league_scorecard.COUNT_FIELD_KEYS: values[key] = values.get(key) or 0`
  - `return values`
- Do not change the existing field-by-field handling for `date`, `venue`, `net`, `gross`, or `stableford`.

**Definition of done:**
- [ ] `tests/test_scorecard_review_ui.py`, test `test_review_form_prefills_picked_counts_as_a_group`: load the page module with the existing helper in that test file; monkeypatch `league_page._review_existing_row` to return a saved row with counts `[0, 0, 0, 18, 0]` mapped through `league_page.REVIEW_SCORE_COLUMNS`; build `picked = {"fields": {league_scorecard.COUNT_FIELD_KEYS[1]: None, league_scorecard.COUNT_FIELD_KEYS[2]: 10, league_scorecard.COUNT_FIELD_KEYS[4]: 8}}`; call `league_page._review_form_values(object(), picked)`; assert `[values[key] for key in league_scorecard.COUNT_FIELD_KEYS] == [0, 0, 10, 0, 8]`. Proves spec 8 and 11 and the None-as-zero rule.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_review_form_prefills_saved_counts_when_card_has_no_counts`: saved row counts `[1, None, 3, 4, 5]`; `picked = {"fields": {}}`; assert `[values[key] for key in league_scorecard.COUNT_FIELD_KEYS] == [1, 0, 3, 4, 5]`. Proves spec 9, 12 and saved-None-as-zero.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_review_form_defaults_counts_to_zero_when_neither_has_them`: saved row contains no count keys, `picked = {"fields": {}}`; assert all five count values are `0`. Proves spec 10.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_review_form_picked_zero_count_still_uses_picked_group`: saved row counts `[1, 2, 3, 4, 5]`; `picked = {"fields": {league_scorecard.COUNT_FIELD_KEYS[2]: 0}}`; assert all five count values are `0`, proving presence of a zero-valued count key still selects the picked group. Proves spec 8.
- [ ] `tests/test_scorecard_review_ui.py`, test `test_review_form_non_count_fields_keep_field_by_field_order`: saved row supplies `venue` and `net`; `picked["fields"]` supplies `date`; do not supply `gross` or `stableford`; assert `values["date"] == picked date`, `values["venue"] == saved venue`, `values["net"] == saved net`, `values["gross"] == league_page.REVIEW_DEFAULTS["gross"]`, and `values["stableford"] == league_page.REVIEW_DEFAULTS["stableford"]`. Proves spec 13.
- [ ] Build saved rows in tests with a local helper that sets both the form key and `league_page.REVIEW_SCORE_COLUMNS.get(key, key)` for each supplied field, so the test works against the page’s existing mapping without changing it. `monkeypatch` auto-undoes `_review_existing_row`; no AppTest, data files, processes, or teardown needed.

**Verify:**
```bash
python -m pytest tests/test_scorecard_review_ui.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Count replacement placed after `player["fields"]` assignment would leave mixed reader counts; Phase 1 `test_full_card_counts_replace_reader_counts` catches it.
- Mismatch check still using “any hole_scores read” or using raw hole keys instead of all `HOLE_NUMBERS` would raise false warnings; Phase 1 `test_17_holes_with_gross_have_no_hole_total_mismatch`, `test_18_holes_without_gross_have_no_hole_total_mismatch`, and the updated 18-hole mismatch test catch it.
- Treating “picked has any count” as truthiness rather than key presence would mix a picked `0` count with saved counts; Phase 2 `test_review_form_picked_zero_count_still_uses_picked_group` catches it.
- Group count override accidentally resetting date/venue/net/gross/stableford; Phase 2 `test_review_form_non_count_fields_keep_field_by_field_order` catches it.
- A saved count of `None` becoming `None` instead of `0`; Phase 2 saved-None assertion in `test_review_form_prefills_saved_counts_when_card_has_no_counts` catches it.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/031-data-safety-piece-3-review-counts/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/031-data-safety-piece-3-review-counts`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

