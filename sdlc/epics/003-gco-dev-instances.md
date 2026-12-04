# gco dev instances on EKS: status

Design: [`docs/gco-dev-instances.md`](../../docs/gco-dev-instances.md) · Base branch: `epic/gco-dev-instances` (one pull request into `main` per repository at the end) · State: complete

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco container image | gco | 024-gco-dev-instances-piece-1-container | #120 | #125 | merged |
| 2: Platform for dev instances | microservices-lab | 008-gco-dev-instances-piece-2-platform | #47, #52 | #53 | merged |
| 3: Start and stop workflow | microservices-lab | 009-gco-dev-instances-piece-3-start | #55 | #60 | merged |
| 4: Expiry sweeper and clean destroy | microservices-lab | 010-gco-dev-instances-piece-4-sweeper | #62 | #66 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

The same status file is kept in both repositories.

## Next

Epic complete. Every piece is merged into `epic/gco-dev-instances`; one pull request per repository
into `main` is left for review (it also removes the pipeline's `base:` line again).

## Closing checklist (what the pipeline's checks couldn't do)

1. Settings in microservices-lab before the first run: secret `GCO_DEV_ADMIN_TOKEN` (required; use a
   value different from the production `ADMIN_TOKEN`), optional secret `GCO_OLLAMA_API_KEY` and
   variable `GCO_OLLAMA_MODEL`.
2. Merge gco's epic pull request first: `gco_ref` defaults to `main`, which needs the Dockerfile.
3. Merging microservices-lab's epic pull request pushes to `main`, so the Deploy workflow's setup job
   waits for your approval; `terraform apply` then creates ECR `gco` and moves the node group from
   `t3.small` to `t3.medium` (the node group is replaced; flixtube restarts briefly).
4. An earlier Deploy run (from the pipeline-base change, #44) is still waiting for `aws-setup`
   approval: reject or cancel it unless you want the cluster up.
5. First real run of **gco dev** (`action: up`, then `down`): it is the first proof of the AWS
   credentials through `env.`, the ECR push, the read-only pod with its `seed-backup` init container
   on EKS, the load balancer, and the smoke test.
6. The hourly **gco dev sweep** only runs from `main`; its first run with no cluster should end
   with a notice and success.
7. Advisory follow-ups from the reviews: `verify-cluster.sh` relies on word splitting of
   `ECR_REPOSITORIES`; the platform tests need `envsubst` (gettext-base); the smoke test can run
   about 20 s past its 120 s budget; the gco CI smoke test proves the server starts, not that the
   mounted secret is read.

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
- Piece 4: built as planned; the README names the workflow **gco dev** (its real `name:`), not
  "gco dev instance". After the review: tests pin the sweep's `-l app.kubernetes.io/part-of=gco-dev`
  selector (safety), cover an empty expiry label, and check exit codes. Not testable here: the
  hourly schedule and a real destroy run.
