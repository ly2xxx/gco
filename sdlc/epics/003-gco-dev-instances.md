# gco dev instances on EKS: status

Design: [`docs/gco-dev-instances.md`](../../docs/gco-dev-instances.md) · Base branch: `epic/gco-dev-instances` (one pull request into `main` per repository at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco container image | gco | 024-gco-dev-instances-piece-1-container | #120 | #125 | merged |
| 2: Platform for dev instances | microservices-lab | | | | planned |
| 3: Start and stop workflow | microservices-lab | | | | planned |
| 4: Expiry sweeper and clean destroy | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

The same status file is kept in both repositories.

## Next

Start piece 2 in microservices-lab.

## Deviations and follow-ups

- Piece 1: built as planned. After the review, `.dockerignore` also excludes `secrets.toml` and
  `**/secrets.toml` (a secrets file anywhere in the context would otherwise be copied by
  `COPY . /app`), and the README mounts `.streamlit/secrets.toml` instead of `./secrets.toml`.
  Advisory review points left: the CI smoke test proves the server starts, not that the mounted
  secret is read.
