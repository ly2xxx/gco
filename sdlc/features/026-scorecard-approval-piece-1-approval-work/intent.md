<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#piece-1@13eb3aa -->
# Intent: Scorecard Approval Workflow (Piece 1)

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
League players and organizers lack a durable way to submit a scorecard for review and have an admin approve or reject it before league scores change. Direct admin entry through Save is the established path, so submitted cards must be handled by hand, decisions are not tracked, and an interrupted review can be lost. This costs organizers time and risks unapproved or duplicate scores entering league data.

## Outcome
Once done, `scorecard_workflow.py` provides a durable scorecard approval workflow: a player's card can be submitted with its image, read and checked, paused for an admin decision, then approved into the same league row Save writes or rejected with a recorded reason. The workflow is available only when both required settings are non-empty and uses Postgres for submissions and checkpoints; when off it makes no database connection and existing pages behave as today. No League-page or review screens are added in this piece.

## Done when
- With both `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` configured, `open_workflow()` returns a workflow backed by a Postgres submission store and checkpointer; with either missing, it returns nothing and makes no database connection.
- `submit_scorecard` stores a valid image for a known player with a `<created_at %Y%m%d%H%M%S>-<8 hex>` id and `pending` status, and rejects an unknown player, tournament or game, an empty or over-10-MiB image, and a non-image type.
- The graph reads the card, checks for unreadable cards, no players, hole totals differing from gross, and an existing score that approval will replace, retrying an unreadable card fewer than 2 attempts before pausing at `request_approval` with `submission_id`, `read` and `checks`.
- `review` returns the interrupt payload only while a submission is waiting; `decide` refuses a submission that is not waiting, approve requires all ten field keys and counts ≤ 18, and reject records `decided_by`, time and reason.
- Approval writes back the same row Save writes, replaces any row for the same Player, Tournament and Game, uploads the card under a name built from the submission's `created_at`, and a thread paused in one Postgres saver/pool resumes in a new one and finishes with no next step.
- The existing tests still pass.

## Not in scope
Player accounts or per-player PINs; editing a decided submission; e-mail or chat notifications; changes to the existing admin Save form or the Scorecard Lab; any League-page submission or review UI in this piece.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-approval.md#rules-for-every-piece`
- `docs/scorecard-approval.md#facts-the-plan-must-not-guess`
- `docs/scorecard-approval.md#piece-1`

