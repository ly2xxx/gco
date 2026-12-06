<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-2@a46a611 -->
# Intent: Scorecard approval piece 2 — player scorecard submission

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
League players have no self-service way to hand in a scorecard; they depend on admins and cannot see whether their card was received or decided. This adds admin work, delays score entry, and leaves players unsure about the outcome. Piece 2 gives players a direct submission path and visibility into what happened.

## Outcome
When the scorecard-approval feature is configured, the League page gives every player a way to prove they know the shared league code, submit a scorecard for themselves, and see the status and decision details of their own submissions. The new section appears before the admin block. When the feature is off, nothing new renders and existing pages behave as today; when the workflow database is unavailable, one info line explains why and the admin score form still works.

## Done when
- With both required settings non-empty, the League page shows `📤 提交记分卡 Submit your scorecard` for everyone before the admin block; if the workflow is unavailable, it shows one info line with the reason and nothing else.
- With either setting empty, the submission section does not render, no new database connection is made, and existing pages behave exactly as today.
- A league code password field gates the form and is remembered for the session; a wrong code shows an error and nothing else, while a correct code reveals player, tournament, game, card, and `Submit` with a reading spinner; success flashes `已提交，等待管理员审核 Submitted — waiting for admin approval`.
- `My submissions` for the chosen player lists each submission’s status, tournament and game, submitted time, decided by, and rejection reason where present.
- Tests in `tests/test_scorecard_submit_ui.py` cover off → no section, wrong code, code then form, and the submissions list.
- The existing tests still pass.

## Not in scope
Player accounts or per-player PINs, editing a decided submission, e-mail or chat notifications, the admin review/approval controls, and changes to the existing admin Save form or the Scorecard Lab.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-approval.md#rules-for-every-piece`
- `docs/scorecard-approval.md#facts-the-plan-must-not-guess`
- `docs/scorecard-approval.md#done`
- `docs/scorecard-approval.md#piece-2`

