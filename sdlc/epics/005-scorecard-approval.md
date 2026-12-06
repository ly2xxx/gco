# Scorecard approval: status

Design: [`docs/scorecard-approval.md`](../../docs/scorecard-approval.md) · Base branch: `epic/scorecard-approval` (one pull request into `main` per repository at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The approval workflow | gco | 026-scorecard-approval-piece-1-approval-work | #145 | #150 (+ #151) | merged |
| 2: Players submit a scorecard | gco | 027-scorecard-approval-piece-2-player-submit | #153 | #156 (+ #157) | merged |
| 3: Admins review and approve | gco | | | | planned |
| 4: gco dev instances get a checkpoint database | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

The same status file is kept in both repositories.

## Decisions

- The user chose: LangGraph `interrupt()` + Postgres checkpointer; Supabase (free tier, session pooler) on
  Streamlit Community Cloud; on EKS the shared `litellm-db` Postgres (a database per gco dev instance); a
  shared league upload code for players.
- Made here: card images are stored in the submissions table (works on both platforms, including dev
  instances without GitHub settings) and go to GitHub only on approval; the card is read when the player
  submits; both new sections live on the League page and render only when configured; CI gets a real
  Postgres job for the storage code.

## Next

Start piece 3 in gco.

## Deviations and follow-ups
- Piece 1: `_configured_value` takes a sequence (`(name,)`); the CI job runs `uv run python -m pytest`
  (`uv run pytest` lacks the repo root on `sys.path`); `validate` keeps normalised `fields` per player. Review
  follow-up #151: the write-back loads scores without a fallback (a read error would have saved over an empty
  table), a failed write stays pending and can be retried, and an already-decided submission is not written.
  Not testable here: Supabase's session pooler, a paused project.
- Piece 2: `section(st, …)`/`flash(st, …)` signatures; the import of `scorecard_workflow` must come after the
  `league_scorecard` reload (phase 1 broke the redeploy test; phase 2 moved it; #157 also reloads
  `scorecard_workflow` itself). Kept against the review: the bilingual `📤 提交 Submit` label, and empty "Decided
  by / Reason" omitted. #157 adds a test that an unreachable database leaves the admin form in place.
