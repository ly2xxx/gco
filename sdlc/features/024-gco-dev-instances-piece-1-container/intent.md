<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#piece-1@1989697 -->
# Intent: gco dev instances piece 1: container image

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
GCO maintainers and anyone who wants an isolated dev instance have no production-like container image to run. That blocks the dev-instance flow before deployment work can be exercised, and it leaves container-specific failures such as startup, non-root execution, the health endpoint and missing app files unverified. A working image is the first piece needed for the dev-instance feature.

## Outcome
GCO can build and smoke-test a production-like container image that runs the existing Streamlit app with only a mounted `/app/.streamlit/secrets.toml`, without GitHub persistence secrets. The image is non-root, includes the files the app needs, serves on port 8501, and reports health via `/_stcore/health`. CI proves the image starts and answers both health and `/`, the README documents local container use, and `tests/test_container_image.py` protects these invariants.

## Done when
- A `Dockerfile` at the repo root builds from `python:3.11-slim`, installs `requirements.txt` before copying the rest, creates and runs as user `gco` with uid/gid 1000, exposes 8501, has a `HEALTHCHECK` that fetches `http://localhost:8501/_stcore/health` with Python’s `urllib` and succeeds only when the body is `ok`, and starts Streamlit with `--server.address=0.0.0.0 --server.port=8501`; it contains no secrets and no token `ENV`.
- A `.dockerignore` excludes the approved paths, and does not exclude `backup`, `scorecard_images`, `pages`, `.streamlit/config.toml` or any root `*.py` file.
- CI has an independent `container` job that builds `gco:ci`, mounts only a read-only `secrets.toml` containing `ADMIN_TOKEN = "ci"` at `/app/.streamlit/secrets.toml`, publishes port 8501, polls health for up to 90 seconds until `ok`, asserts `/` returns HTTP 200, prints `docker logs` on failure, and always removes the container.
- The README has a short “Run in a container” section covering build, run with the secrets mount, opening `http://localhost:8501`, and the note that without `GITHUB_TOKEN` nothing is saved to GitHub.
- `tests/test_container_image.py` checks the Dockerfile’s base image, non-root user, port, health path, `CMD` address and dependency-layer order; no `COPY` of `secrets.toml`; the `.dockerignore` inclusions and required non-exclusions; the `container` job’s steps and mount of only an `ADMIN_TOKEN` `secrets.toml`; and the README section.
- The existing tests still pass.

## Not in scope
Kubernetes manifests, Deployments, Services, Secrets, namespaces, labels, lifetimes, workflow triggers for creating dev instances, ECR publishing, Terraform changes, and dev-instance authentication or approval flows. Also excluded are cluster autoscaler, ALB/ingress controllers, HTTPS or DNS names, preview instances per pull request, persistence beyond the pod, and changes to existing flixtube behaviour or gco application features.

## Open questions
None; the approved designs define the image content, ignore list, CI smoke test, README section and tests.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/gco-dev-instances.md#rules-for-every-piece`
- `docs/gco-dev-instances.md#facts-the-plan-must-not-guess`
- `docs/gco-dev-instances.md#piece-1`

