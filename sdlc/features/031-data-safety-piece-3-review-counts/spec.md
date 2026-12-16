<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#done,docs/data-safety.md#piece-3@e85f4c7 -->
## Summary
Admins reviewing a re-submitted League round now see the five score-type counts as one coherent group: the new card’s derived counts when all 18 holes support them, otherwise the saved round’s counts. The false “holes don’t add up” warning is limited to reviews with all 18 hole scores and a gross score present.

## Behaviour
1. Given a re-submitted League round read result where `scorecard_score_type_counts(coerce_par_values(read["pars"]), coerce_hole_scores(hole_scores))` returns a dict of all five counts, when `scorecard_workflow.validate` processes a player, then every count field in `COUNT_FIELD_KEYS` in that player’s `fields` is replaced by the corresponding value from that dict.
2. Given a re-submitted League round read result with fewer than 18 hole scores, when `scorecard_workflow.validate` processes a player, then the player’s five `COUNT_FIELD_KEYS` values in `fields` remain exactly as set by `scorecard_field_updates`.
3. Given all 18 hole scores are read but `read["pars"]` does not cover every hole in `HOLE_NUMBERS`, when `scorecard_workflow.validate` processes a player, then no count field is replaced and the reader’s values remain.
4. Given every hole in `HOLE_NUMBERS` has a read hole score and `fields` contains a non-missing `gross`, when the sum of those hole scores differs from `gross`, then `validate` includes a `hole_total_mismatch` entry for that player with `type` `"hole_total_mismatch"` and the same `player`, `holes`, and `gross` fields.
5. Given every hole in `HOLE_NUMBERS` has a read hole score and `fields` contains a non-missing `gross`, when the sum of those hole scores equals `gross`, then `validate` includes no `hole_total_mismatch` entry for that player.
6. Given fewer than 18 hole scores are read, when `validate` processes a player, then no `hole_total_mismatch` entry is included for that player even if `fields` contains a `gross` and the partial sum differs.
7. Given every hole in `HOLE_NUMBERS` has a read hole score but `fields` does not contain a non-missing `gross`, when `validate` processes a player, then no `hole_total_mismatch` entry is included for that player.
8. Given `picked["fields"]` contains at least one of the five count fields in `COUNT_FIELD_KEYS`, when `_review_form_values(submission, picked)` fills the review form, then all five count fields come from `picked["fields"]` and any absent or `None` count field is `0`.
9. Given `picked["fields"]` contains none of the five count fields in `COUNT_FIELD_KEYS`, when `_review_form_values(submission, picked)` fills the review form, then all five count fields come from the saved round via `_review_existing_row` and `REVIEW_SCORE_COLUMNS`, and any absent or `None` saved count is `0`.
10. Given neither `picked["fields"]` nor the saved round contains any of the five count fields, when `_review_form_values(submission, picked)` fills the review form, then all five count fields are `0`.
11. Given a saved round of 18 bogeys and a picked card whose `fields` has `pars` = 10 and `double_bogeys` = 8 but no other count fields, when `_review_form_values(submission, picked)` fills the review form, then the five count fields in `COUNT_FIELD_KEYS` are `0, 0, 10, 0, 8` in that order.
12. Given a picked card with no count fields and a saved round with all five counts, when `_review_form_values(submission, picked)` fills the review form, then all five count fields equal the saved round’s five counts.
13. Given a review with picked card fields and a saved round, when `_review_form_values(submission, picked)` fills date, venue, net, gross, and stableford, then each of those non-count fields still follows the existing field-by-field order: picked, then saved round via `_review_existing_row`/`REVIEW_SCORE_COLUMNS`, then `REVIEW_DEFAULTS`.

## Interfaces
No new public names or signature changes.

- `scorecard_workflow.py` — existing `validate`: parameters and return type unchanged. It now, after `scorecard_field_updates`, replaces the five `COUNT_FIELD_KEYS` fields when `scorecard_score_type_counts(coerce_par_values(read["pars"]), coerce_hole_scores(hole_scores))` is not `None`, and gates `hole_total_mismatch` as specified.
- `pages/3_🏆_League.py` — existing `_review_form_values(submission, picked)`: parameters and return type unchanged. It now fills the five count fields as one group, while date, venue, net, gross, and stableford keep the field-by-field rule.
- `league_scorecard.py` — no changes. Existing `scorecard_score_type_counts(pars: Mapping[int, int], hole_scores: Mapping[int, int]) -> dict[str, int] | None`, `coerce_par_values(raw: object) -> dict[int, int]`, `coerce_hole_scores(raw: object) -> dict[int, int]`, and `COUNT_FIELD_KEYS` are used as-is.

## Out of scope
- Changing the scorecard reader or its model prompt.
- The player submit flow.
- A database for app state or any change to the `gco_state.json` format.
- Changes to `data.py`, `backup/`, uploads, or other persistence behaviour.
- Visual restyling.

## Open questions
None.
