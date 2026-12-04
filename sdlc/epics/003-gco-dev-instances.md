# gco dev instances on EKS: status

Design: [`docs/gco-dev-instances.md`](../../docs/gco-dev-instances.md) · Base branch: `epic/gco-dev-instances` (one pull request into `main` per repository at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco container image | gco | 024-gco-dev-instances-piece-1-container | #120 | #125 | merged |
| 2: Platform for dev instances | microservices-lab | 008-gco-dev-instances-piece-2-platform | #47, #52 | #53 | merged |
| 3: Start and stop workflow | microservices-lab | 009-gco-dev-instances-piece-3-start | #55 | #60 | merged |
| 4: Expiry sweeper and clean destroy | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

The same status file is kept in both repositories.

## Next

Start piece 4 in microservices-lab.

## Deviations and follow-ups

- Piece 1: built as planned. After the review, `.dockerignore` also excludes `secrets.toml` and
  `**/secrets.toml` (a secrets file anywhere in the context would otherwise be copied by
  `COPY . /app`), and the README mounts `.streamlit/secrets.toml` instead of `./secrets.toml`.
  Advisory review points left: the CI smoke test proves the server starts, not that the mounted
  secret is read.
- Piece 2: the pipeline's security scan (Trivy KSV-0014) required a read-only root filesystem: the
  pod gained an init container that copies the seed backup into an emptyDir, and emptyDirs for
  `/app/backup` and `/tmp`; checked by running gco as `nobody` with only those paths writable (all
  pages load, data seeded). Re-run from build with issue #52. A pre-existing failure in
  `tests/test_deploy_workflow.py` (since bc2eb8d on main) was fixed on the epic branch (#50).
  After the review: `gco-dev-up.sh` also rejects line breaks, and a test pins the Secret's
  `--namespace`. Not testable here: the pod actually starting on EKS (first real `up`).
- Piece 3: the plan's one-line `destroy` summary was invalid YAML (GitHub would have rejected the
  workflow); it is a `run: |` block and a test parses the file. After the review: `ttl_hours` with a
  leading zero is read as decimal (`10#`), so `08` no longer fails and `010` is 10 hours. Not
  testable here: a real dispatch (AWS credentials through `env.`, ECR push, the LoadBalancer).
