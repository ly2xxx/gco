<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/data-safety.md#rules-for-every-piece,docs/data-safety.md#facts-the-plan-must-not-guess,docs/data-safety.md#done,docs/data-safety.md#piece-3@c3d6ca2 -->
# Intent: Data Safety Piece 3: Review Counts That Add Up

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
League admins reviewing a re-submitted round can see score-type counts mixed between the new scorecard and the previously saved round. That makes correct cards look inconsistent, can raise a false “holes don’t add up” warning, and forces admins to second-guess data before approving it.

## Outcome
An admin reviewing a re-submitted League round sees one coherent set of five score-type counts: the new card’s counts when all 18 holes support deriving them, otherwise the saved round’s counts as a complete group. The “holes don’t add up” warning appears only when all 18 holes were read and a gross score is present, so valid reviews can be approved without false warnings. This behavior belongs in the scorecard workflow’s validation and the League review form’s prefill logic (`scorecard_workflow.py` and `pages/3_🏆_League.py`).

## Done when
- For a re-submitted League round, when `scorecard_score_type_counts` can derive all five counts from the card’s pars and hole scores, those five counts replace the reader’s counts.
- When fewer than 18 holes are read, the review keeps the reader’s five counts.
- The “hole total mismatch” warning is added only when all 18 holes were read and `fields` contains a gross score; no warning is added for 17 holes or when gross is missing.
- The review form’s five score-type counts are filled as one group: if the picked card has any count, all five come from it with missing values as 0; otherwise all five come from the saved round, else 0. Date, venue, net, gross and stableford keep the existing field-by-field behavior.
- The tests cover full-card count replacement, fewer-hole count retention, the 17-hole and missing-gross no-warning cases, the saved-round-versus-card prefill cases (`0, 0, 10, 0, 8` for a saved 18-bogey round and a card with pars 10 and double bogeys 8), and a card with no counts prefilling the saved round’s five.
- The existing tests still pass.

## Not in scope
- Changing the scorecard reader or its model prompt.
- The player submit flow.
- A database for app state or any change to the `gco_state.json` format.
- Visual restyling.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/data-safety.md#rules-for-every-piece`
- `docs/data-safety.md#facts-the-plan-must-not-guess`
- `docs/data-safety.md#done`
- `docs/data-safety.md#piece-3`

