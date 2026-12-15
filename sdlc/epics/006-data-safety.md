# Data safety: status

Design: [`docs/data-safety.md`](../../docs/data-safety.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Safe GitHub saves | | | | planned |
| 2: Startup restore never overwrites | | | | planned |
| 3: Review counts that add up | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Decisions

- The user chose: a push with missing sections first refills them from GitHub, then is blocked if any are
  still missing; startup restores only missing data/ files and previewed uploads are kept apart as
  `gco_upload_*.json`; the five review counts are one group, counted from 18 read holes when possible, and
  the hole-total warning only compares complete cards; Claude merges each piece's pull request when green
  (the design pull request is the user's).
- Made here: one push worker with a lock instead of a thread per save; one retry on a 409; `save_*` get a
  keyword-only `push=True` so a restore pushes once.
- Found while verifying (2026-12-15): the reported "submitting Game 1 twice gives 36 holes" is the review
  form, not the scores table: two approvals of the same round still leave one row.

## Next

The user reviews and merges the design pull request; then start piece 1.

## Deviations and follow-ups

None yet.
