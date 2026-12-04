# gco dev instances on EKS

Every developer can start their own throwaway copy of the gco Streamlit app on the
microservices-lab EKS cluster, built from any gco branch, play with it at its own URL,
and destroy it when done (or let it expire). gco gets a container image; microservices-lab
gets the platform, a workflow to start and stop an instance, and a sweeper. It is built in
4 pieces, one SDLC feature each, in order: piece 1 in `ly2xxx/gco`, pieces 2–4 in
`ly2xxx/microservices-lab`. Each piece builds on the code the earlier ones merged: extend
those files, never redesign them. Every piece merges into `epic/gco-dev-instances`.

## Rules for every piece

- **Dev data never reaches production.** gco saves to its own GitHub repo when
  `GITHUB_TOKEN`/`GITHUB_REPO` are set. A dev instance's `secrets.toml` holds only
  `ADMIN_TOKEN`, `OLLAMA_API_KEY` and `OLLAMA_MODEL`; never `GITHUB_TOKEN`, `GITHUB_REPO`
  or `GITHUB_DATA_PATH`. Its data lives in the pod and is gone when the instance is.
- **Names**: namespace `gco-<github user>` (lowercase, characters outside `a-z0-9-`
  become `-`, at most 63 characters, no trailing `-`); labels
  `app.kubernetes.io/part-of: gco-dev`, `gco-dev/owner: <user part>`,
  `gco-dev/expires-at: "<unix seconds>"`; Deployment and Service `gco`; Secret
  `gco-secrets` with key `secrets.toml`; ECR repository `gco`; image tag
  `<namespace>-<12-char gco commit>`; container port 8501; Service port 80.
- **Who**: anyone who can run a workflow in microservices-lab (write access). No approval
  environment for dev instances. Default lifetime 8 hours, 1–72 allowed.
- **Existing flixtube behaviour is unchanged** (deploy.yaml setup/deploy, `kubernetes/deploy.yaml`,
  existing scripts and tests) unless a piece names the change.
- **Secrets are never printed**: not in logs, not in the job summary.
- **Tests**: pytest under `tests/`, reading files as text like
  `tests/test_deploy_workflow.py` (microservices-lab) or
  `tests/test_scorecard_check_shared_wiring.py` (gco). Bash scripts are run with
  `subprocess` and a fake `kubectl`/`curl` on `PATH` where needed. No AWS, no network, no
  docker in pytest. `bash -n` every new script.
- **Never in scope**: cluster autoscaler, ALB/ingress controllers, HTTPS or DNS names,
  preview instances per pull request, persistence beyond the pod.

## Facts the plan must not guess

Read from the code on 2026-12-04. Use these exactly.

- gco: entry `streamlit_app.py` plus `pages/`; `requires-python = ">=3.11.5"`;
  dependencies in `requirements.txt`; `.streamlit/config.toml` (theme, `headless = true`,
  `enableCORS = false`, `enableXsrfProtection = true`) must stay in the image. Streamlit's
  health endpoint `/_stcore/health` answers `ok`.
- gco `data.py`: at import it creates `ROOT/data` and `ROOT/backup` (`mkdir`), so the app
  folder must be writable. Without GitHub secrets `_gh_headers()` returns None and the sync
  status is `disabled`; state starts from the newest `backup/gco_backup_*.json` (in the
  repo, 328 KB). `scorecard_images/` is 79 MB and the Scorecard Lab lists it.
- gco secrets: `auth.py` reads `ADMIN_TOKEN` / `ADMIN_TOKENS`; `ai_summary.py` reads
  `OLLAMA_API_KEY`, `OLLAMA_MODEL`; `league_scorecard._configured_value` reads environment
  then secrets (`OLLAMA_API_KEY`, `OLLAMA_MODEL`, `OLLAMA_SCORECARD_FORMAT`). Admin pages
  open with `?admin=<token>`.
- gco CI `.github/workflows/ci.yml`: job `test` (matrix 3.11–3.13, `uv sync`, flake8,
  pytest, behave); runs on pull requests into `main` and `epic/**`.
- microservices-lab `.github/workflows/deploy.yaml`: env `AWS_REGION:
  ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}`, `EKS_CLUSTER_NAME:
  ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}`; credentials via
  `aws-actions/configure-aws-credentials@v4` with `secrets.AWS_ACCESS_KEY_ID` /
  `secrets.AWS_SECRET_ACCESS_KEY`; ECR login `aws-actions/amazon-ecr-login@v2` (id
  `login-ecr`, output `registry`); kubeconfig `aws eks update-kubeconfig --region
  "$AWS_REGION" --name "$EKS_CLUSTER_NAME"`. The destroy job's steps include
  `Update kubeconfig for EKS (tolerate a missing cluster)` then
  `Delete application resources (releases the LoadBalancer)`.
- `scripts/verify-cluster.sh` checks the cluster, then loops `for repo in video-streaming
  s3-storage`. `scripts/wait-for-endpoint.sh` takes `SERVICE`, `NAMESPACE` (default
  `default`), `TIMEOUT_SECONDS`, prints `http://<host>`. `scripts/deploy.sh` renders with
  `envsubst '${A} ${B}' < file | kubectl apply -f -`.
- Terraform: `variables.tf` `ecr_repositories` default `["video-streaming",
  "s3-storage"]`; `kubernetes-cluster.tf` node group `instance_types = ["t3.small"]`,
  `scaling_config` desired/min/max 1; `container-registry.tf` `aws_ecr_repository.app`
  (`for_each`, `force_delete = true`).
- `tests/test_deploy_workflow.py` has `steps(text)` mapping `      - name:` lines to step
  text; reuse that approach. The SDLC pipeline's own test command in microservices-lab is
  only the video-streaming npm suite, so each phase's Verify must run its pytest files.

## Done

- Piece 1 (gco #125): `Dockerfile` (python:3.11-slim, user `gco` uid/gid 1000 owns `/app`, port 8501,
  `HEALTHCHECK` on `/_stcore/health`, `CMD streamlit run streamlit_app.py --server.port=8501
  --server.address=0.0.0.0`); `.dockerignore` also drops `secrets.toml` anywhere in the context;
  CI job `container` builds `gco:ci`, mounts only `ADMIN_TOKEN = "ci"` at
  `/app/.streamlit/secrets.toml`, and checks health `ok` and `/` 200 (passed on GitHub Actions).
  A dev instance therefore needs only the image, a `secrets.toml` mount and port 8501; the
  image already contains `backup/` and `scorecard_images/` (about 80 MB).
- Piece 2 (microservices-lab #53): Terraform `ecr_repositories` includes `gco` (lifecycle policy
  keeps 30 images), node group uses `var.node_instance_type` (`t3.medium`) and `var.node_count` (1);
  `scripts/verify-cluster.sh` reads `ECR_REPOSITORIES`; `scripts/gco-dev-namespace.sh <user>`;
  `kubernetes/gco-dev.yaml` (Namespace labels, Deployment `gco` with read-only root filesystem,
  init container `seed-backup` copying `/app/backup` into an emptyDir, emptyDirs at `/app/data`,
  `/app/backup`, `/tmp`, Secret `gco-secrets` mounted with `subPath`, probes on `/_stcore/health`;
  Service `gco` LoadBalancer 80→8501); `scripts/gco-dev-up.sh` (env `NAMESPACE OWNER EXPIRES_AT
  GCO_IMAGE ADMIN_TOKEN`, optional `OLLAMA_API_KEY OLLAMA_MODEL`; rejects `"`, `\` and line breaks;
  exit 2 on bad env; ends with `kubectl rollout status deployment/gco -n "$NAMESPACE" --timeout=300s`)
  and `scripts/gco-dev-down.sh` (`NAMESPACE`). Tests: `tests/test_gco_dev_platform.py` (fake `aws`/`kubectl`
  helpers `_fake`, `run_script_with_fake_kubectl`, `read_kubectl_calls`; needs `envsubst` on PATH).
- Piece 3 (microservices-lab #60): `.github/workflows/gco-dev.yaml` (name `gco dev`; inputs
  `action` up/down, `gco_ref`, `ttl_hours`; job `instance`; step names include `Resolve namespace`,
  `Configure AWS credentials`, `Preflight cluster and gco ECR repository`, `Update kubeconfig`,
  `Destroy instance`, `Summarise destroy`, `Validate up inputs` … `Smoke test instance`,
  `Write job summary`; secrets only in `env:` blocks); `scripts/gco-dev-smoke.sh <base url>`
  (`SMOKE_TIMEOUT_SECONDS` default 120). Tests: `tests/test_gco_dev_workflow.py` (`steps()`,
  `run_text()`, a YAML parse test).
- Piece 4 (microservices-lab #66): `scripts/gco-dev-sweep.sh` (lists `-l app.kubernetes.io/part-of=gco-dev`,
  deletes missing/non-numeric/expired or `ALL=1`, one `deleted`/`kept` line each);
  `.github/workflows/gco-dev-sweep.yaml` (cron `17 * * * *`, no-op notice without a cluster); the
  deploy.yaml destroy job runs `ALL=1 bash ./scripts/gco-dev-sweep.sh` before deleting the app;
  README "Personal gco instances". Tests: `tests/test_gco_dev_sweep.py`.

## Piece 1: gco container image

gco gains a production-like image that runs with only a mounted `secrets.toml`.

- `Dockerfile` at the repo root: `FROM python:3.11-slim`; `WORKDIR /app`; copy
  `requirements.txt` and `pip install --no-cache-dir -r requirements.txt` before copying the
  rest; create user `gco` (uid/gid 1000) and `chown -R gco:gco /app`; `USER gco`;
  `EXPOSE 8501`; a `HEALTHCHECK` that fetches `http://localhost:8501/_stcore/health` with
  Python's `urllib` and exits non-zero unless the body is `ok`; `CMD ["streamlit", "run",
  "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]`. No secrets, no
  `ENV` with tokens.
- `.dockerignore`: `.git`, `.venv`, `__pycache__`, `*.pyc`, `.pytest_cache`, `.coverage`,
  `coverage.xml`, `tests`, `features`, `sdlc`, `docs`, `.github`, `.claude`, `.devcontainer`,
  `.streamlit/secrets.toml`. It must not exclude `backup`, `scorecard_images`, `pages`,
  `.streamlit/config.toml` or any `*.py` at the root.
- `ci.yml`: new job `container` (ubuntu-latest, independent of `test`): build `gco:ci`;
  write a `secrets.toml` with only `ADMIN_TOKEN = "ci"`; run the image detached with it
  mounted read-only at `/app/.streamlit/secrets.toml` and port 8501 published; poll
  `/_stcore/health` for up to 90 s until it returns `ok`; assert `/` returns HTTP 200;
  print `docker logs` on failure; always remove the container.
- README: a short "Run in a container" section (build, run with the secrets mount, open
  `http://localhost:8501`, note that without `GITHUB_TOKEN` nothing is saved to GitHub).
- Tests `tests/test_container_image.py`: the Dockerfile's base image, non-root user, port,
  health path, `CMD` address and dependency-layer order; no `COPY` of `secrets.toml`; the
  `.dockerignore` includes and must-not-excludes above; the `container` job's steps and
  that it mounts only a `secrets.toml` containing `ADMIN_TOKEN`; the README section.

## Piece 2: Platform for dev instances

The cluster can host a dev instance: registry, node size, manifests and up/down scripts.

- Terraform: `ecr_repositories` default gains `"gco"`; new variables `node_instance_type`
  (default `"t3.medium"`) and `node_count` (number, default 1) used by the node group
  (`instance_types = [var.node_instance_type]`, desired/min/max `var.node_count`); an
  `aws_ecr_lifecycle_policy` on `aws_ecr_repository.app["gco"]` that expires images beyond
  the newest 30.
- `scripts/verify-cluster.sh`: repositories come from `ECR_REPOSITORIES` (space-separated,
  default `video-streaming s3-storage`); existing callers unchanged.
- `scripts/gco-dev-namespace.sh <github user>`: prints the namespace per the naming rule;
  exits 2 with a message for an empty argument.
- `kubernetes/gco-dev.yaml`, rendered with `envsubst '${NAMESPACE} ${OWNER} ${EXPIRES_AT}
  ${GCO_IMAGE}'`: the Namespace with the three labels; Deployment `gco` (1 replica,
  `strategy: Recreate`, pod `securityContext` runAsUser/runAsGroup/fsGroup 1000, image
  `${GCO_IMAGE}`, `imagePullPolicy: Always`, port 8501, requests cpu `100m` memory
  `320Mi`, limit memory `768Mi`, readiness and liveness `httpGet /_stcore/health` port
  8501, Secret `gco-secrets` mounted at `/app/.streamlit/secrets.toml` with `subPath:
  secrets.toml` read-only, an `emptyDir` at `/app/data`); Service `gco` type LoadBalancer,
  port 80 → 8501.
- `scripts/gco-dev-up.sh`: requires `NAMESPACE OWNER EXPIRES_AT GCO_IMAGE ADMIN_TOKEN`,
  optional `OLLAMA_API_KEY OLLAMA_MODEL`; refuses values containing `"` or `\`; renders and
  applies the manifest, applies Secret `gco-secrets` (`--dry-run=client -o yaml | kubectl
  apply`) whose `secrets.toml` holds `ADMIN_TOKEN` and only the Ollama keys that are set,
  then `kubectl rollout status deployment/gco -n "$NAMESPACE" --timeout=300s`. Running it
  again updates the image and expiry.
- `scripts/gco-dev-down.sh`: requires `NAMESPACE`; `kubectl delete namespace "$NAMESPACE"
  --ignore-not-found --wait=true --timeout=300s` (this deletes the Service and its ELB).
- Tests `tests/test_gco_dev_platform.py`: Terraform text, the manifest (labels, probes,
  mounts, resources, no `GITHUB_` anywhere), the namespace rule (`Alice_Smith` →
  `gco-alice-smith`, length cap, trailing `-`), and up/down with a fake `kubectl` that
  records its arguments and stdin (secret holds no `GITHUB_`, missing env fails before any
  kubectl call).

## Piece 3: Start and stop workflow

A developer runs one workflow to get a URL for their own gco, or to destroy it.

- `.github/workflows/gco-dev.yaml`, `workflow_dispatch` inputs `action` (choice `up`/`down`,
  default `up`), `gco_ref` (string, default `main`), `ttl_hours` (string, default `8`);
  `concurrency: gco-dev-${{ github.actor }}` without cancelling; `permissions: contents:
  read`; the deploy.yaml `AWS_REGION`/`EKS_CLUSTER_NAME` env; one job `instance`, timeout 30.
- Steps: checkout; resolve `NAMESPACE` with `scripts/gco-dev-namespace.sh "${{ github.actor
  }}"` into `GITHUB_ENV`; AWS credentials; preflight `ECR_REPOSITORIES=gco bash
  scripts/verify-cluster.sh` (its error says to run the Deploy workflow's setup first);
  kubeconfig. For `up` only: fail unless `ttl_hours` is a whole number 1–72 and
  `secrets.GCO_DEV_ADMIN_TOKEN` is set; checkout `ly2xxx/gco` at `gco_ref` into `gco-src`;
  ECR login; build and push `${registry}/gco:${NAMESPACE}-<12-char sha>`; run
  `gco-dev-up.sh` with `EXPIRES_AT` = now + hours, `OWNER` = the namespace without `gco-`,
  `ADMIN_TOKEN` from `secrets.GCO_DEV_ADMIN_TOKEN`, `OLLAMA_API_KEY` from
  `secrets.GCO_OLLAMA_API_KEY`, `OLLAMA_MODEL` from `vars.GCO_OLLAMA_MODEL`; wait with
  `SERVICE=gco NAMESPACE=$NAMESPACE TIMEOUT_SECONDS=600 scripts/wait-for-endpoint.sh`;
  smoke-test; write the job summary: URL, namespace, gco ref and commit, expiry in UTC, "admin
  pages: add `?admin=` and the GCO_DEV_ADMIN_TOKEN secret", how to destroy. For `down`:
  `gco-dev-down.sh` and a one-line summary.
- `scripts/gco-dev-smoke.sh <base url>`: `curl` `/_stcore/health` must be `ok` and `/`
  HTTP 200, retrying for up to 120 s; exits non-zero with the last status otherwise.
- Tests `tests/test_gco_dev_workflow.py`: inputs and defaults, concurrency, step order
  (preflight before build, wait before smoke), `up`-only steps guarded by the action,
  secrets only in `env:` and never in `run:` text or the summary, no `continue-on-error`;
  the smoke script against a fake `curl` on `PATH` (passes on `ok`/200, fails otherwise).

## Piece 4: Expiry sweeper and clean destroy

Forgotten instances disappear on their own, and destroying the cluster removes them first.

- `scripts/gco-dev-sweep.sh`: lists namespaces with `-l app.kubernetes.io/part-of=gco-dev`
  and their `gco-dev/expires-at` label; deletes each whose expiry is missing, not a number,
  or ≤ `NOW` (default `date +%s`), or every one when `ALL=1`; prints one line per namespace
  (`deleted`/`kept` and why); exits 0 when there are none.
- `.github/workflows/gco-dev-sweep.yaml`: `schedule` cron `17 * * * *` and
  `workflow_dispatch`; `concurrency: gco-dev-sweep`; checkout, AWS credentials, and when
  `aws eks describe-cluster` fails, a notice and success; else kubeconfig and the sweep.
- `deploy.yaml` destroy job: a new step `Delete gco dev instances (releases their load
  balancers)` between the two named steps above, running `ALL=1 bash
  ./scripts/gco-dev-sweep.sh || echo "No gco dev instances to delete."`.
- README: a "Personal gco instances" section: run **gco dev instance** (up/down, gco_ref,
  ttl_hours), the secrets `GCO_DEV_ADMIN_TOKEN` (required), `GCO_OLLAMA_API_KEY` and
  variable `GCO_OLLAMA_MODEL` (optional), that the cluster must be up, the hourly sweep,
  and rough costs (each instance has its own load balancer, about $0.03/hour).
- Tests `tests/test_gco_dev_sweep.py`: the sweep with a fake `kubectl` (expired, future,
  missing and non-numeric expiry, `ALL=1`, none), the sweep workflow text, and the destroy
  step's position; `tests/test_deploy_workflow.py` still passes unchanged.
