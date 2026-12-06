<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-3@8fb2c75 -->
# Intent: Scorecard Approval Piece 3: Admin Review

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
League admins can receive player-submitted scorecards but have no in-app way to inspect them against the automatic read, correct fields, and approve or reject them. Without a review path, submitted cards cannot become official league scores, so admins would re-enter them by hand and players would get no decision.

## Outcome
League admins can work the pending queue from the League page’s admin block: inspect the stored card, compare it with the read and warnings, adjust the fields, and approve or reject. Approved cards produce the same official score Save produces, rejected cards carry a reason, and the queue reflects each decision on rerun. The behavior belongs in the League page admin block with `scorecard_workflow.py`, and the setup and operating flow are documented for admins and players.

## Done when
- With both settings configured, the League page admin block shows `🗂️ 待审核计分卡 Pending scorecards (N)` before `Record / Edit Scores`; selecting a pending submission shows its stored card image beside the scorecard check for the player picked on the card and lists the checks as warnings.
- The review form is prefilled from that player’s normalised fields over the round’s existing score or the defaults; Approve records approval using the admin’s name and Reject requires a reason.
- An approval writes the same row Save writes for the same Player, Tournament and Game, uploads the card under a name built from the submission’s `created_at`, and is idempotent on retry; a failed write stays pending and approving again retries it.
- After a decision the outcome is flashed and the page reruns; a submission already decided by another admin shows that decision rather than an error.
- The feature stays off unless both settings are configured; when the database is unreachable, one info line gives the reason and the existing admin score form still works. The README `## Scorecard submissions` section documents the two settings, Supabase’s session-pooler URL, what players and admins do, and that a paused Supabase project only disables this feature; the review UI is covered by `tests/test_scorecard_review_ui.py`.
- The existing tests still pass.

## Not in scope
- Player accounts or per-player PINs.
- Editing a decided submission.
- E-mail or chat notifications.
- Changes to the existing admin Save form or the Scorecard Lab.
- New submission statuses or reopening/re-deciding approved or rejected cards.

## Open questions
- The form falls back to “the round’s existing score or the defaults”, but placeholder rows may exist; assume a placeholder row is not an existing score and the defaults are used (Net 0, Gross 72, Stableford 36, counts 0).
- The expander is specified whenever the workflow is enabled, not only when submissions exist; assume it appears with `(0)` and an empty state.
- “Reject needs a reason” does not define blank input; assume a reason that is empty after trimming is refused.
- “Shows that, not an error” for an already-decided submission does not define the display; assume the current status, decider and reason are shown and decision controls are not offered.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-approval.md#rules-for-every-piece`
- `docs/scorecard-approval.md#facts-the-plan-must-not-guess`
- `docs/scorecard-approval.md#done`
- `docs/scorecard-approval.md#piece-3`

