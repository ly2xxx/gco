# Scorecard approval: status

Design: [`docs/scorecard-approval.md`](../../docs/scorecard-approval.md) · Base branch: `epic/scorecard-approval` (one pull request into `main` per repository at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The approval workflow | gco | | | | planned |
| 2: Players submit a scorecard | gco | | | | planned |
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

Start piece 1 in gco.

## Deviations and follow-ups
