<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#piece-1@60ddf6b -->
## Summary
GCO gains a production-like container image that runs the existing Streamlit app as non-root on port 8501 with only a mounted `/app/.streamlit/secrets.toml`. CI gains an independent container smoke test, the README documents local container use, and `tests/test_container_image.py` protects the image, ignore-list, workflow, and documentation invariants without Docker, network, or secrets in pytest.

## Behaviour
1. Given the repository root `Dockerfile`, when inspected, then its first base image is `python:3.11-slim`.
2. Given the `Dockerfile`, when its dependency layer is inspected, then `requirements.txt` is copied and `pip install --no-cache-dir -r requirements.txt` runs before the remaining application files are copied.
3. Given the `Dockerfile`, when inspected, then it creates user/group `gco` with uid/gid 1000, changes `/app` ownership to `gco:gco`, and runs the container as `USER gco`.
4. Given the `Dockerfile`, when inspected, then it sets `WORKDIR /app` and exposes port `8501`.
5. Given the `Dockerfile` health check, when inspected, then it uses Python’s `urllib` to request `http://localhost:8501/_stcore/health` and exits non-zero unless the response body is exactly `ok`.
6. Given the `Dockerfile` command, when inspected, then it starts Streamlit with `streamlit_app.py`, `--server.address=0.0.0.0`, and `--server.port=8501`.
7. Given the `Dockerfile`, when inspected for secrets, then no `COPY` instruction brings in `secrets.toml` and no `ENV` declaration provides a token value.
8. Given the repository root `.dockerignore`, when inspected, then it contains `.git`, `.venv`, `__pycache__`, `*.pyc`, `.pytest_cache`, `.coverage`, `coverage.xml`, `tests`, `features`, `sdlc`, `docs`, `.github`, `.claude`, `.devcontainer`, and `.streamlit/secrets.toml`.
9. Given the `.dockerignore`, when inspected, then it does not exclude `backup`, `scorecard_images`, `pages`, `.streamlit/config.toml`, or root-level `*.py` files.
10. Given `.github/workflows/ci.yml`, when inspected, then it contains a job id `container` on `ubuntu-latest` that does not depend on the existing `test` job.
11. Given the `container` job, when its build step is inspected, then it builds the image as `gco:ci`.
12. Given the `container` job, when its secret setup is inspected, then it writes a `secrets.toml` containing only `ADMIN_TOKEN = "ci"` and mounts only that file read-only at `/app/.streamlit/secrets.toml`.
13. Given the `container` job, when its run step is inspected, then it starts the image detached with port `8501` published.
14. Given the running container, when health polling runs, then it requests `/_stcore/health` for up to 90 seconds and succeeds only when the body is `ok`.
15. Given the health endpoint has returned `ok`, when the smoke test requests `/`, then it asserts an HTTP 200 response.
16. Given a failure in the container smoke test, when the failure handling step is inspected, then it prints `docker logs` for the container.
17. Given the `container` job finishes, when cleanup is inspected, then a step configured to always run removes the container.
18. Given `README.md`, when inspected, then it contains a section titled `Run in a container`.
19. Given the `Run in a container` section, when inspected, then it documents building the image and running it with the `secrets.toml` mounted at `/app/.streamlit/secrets.toml`.
20. Given the `Run in a container` section, when inspected, then it documents opening `http://localhost:8501`.
21. Given the `Run in a container` section, when inspected, then it notes that without `GITHUB_TOKEN` nothing is saved to GitHub.
22. Given `tests/test_container_image.py`, when run without Docker, network, secrets, or manual steps, then it reads repository files as text and checks the Dockerfile base image, non-root user, port, health path, `CMD` address, dependency-layer order, absence of `secrets.toml` copies, `.dockerignore` inclusions and required non-exclusions, `container` job steps and only-`ADMIN_TOKEN` mount, and README section.
23. Given the existing test suite, when it is run, then all existing tests still pass.

## Interfaces
No Python application function, method, class, parameter, or return type is added or changed.

New file contracts:
- `Dockerfile` at the repository root:
  - base image: `python:3.11-slim`
  - work directory: `/app`
  - runtime user/group: `gco`, uid/gid `1000`
  - exposed port: `8501`
  - health URL: `http://localhost:8501/_stcore/health`
  - health success body: `ok`
  - start command: `["streamlit", "run", "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]`
  - no `COPY` of `secrets.toml`; no token-bearing `ENV`
- `.dockerignore` at the repository root:
  - include: `.git`, `.venv`, `__pycache__`, `*.pyc`, `.pytest_cache`, `.coverage`, `coverage.xml`, `tests`, `features`, `sdlc`, `docs`, `.github`, `.claude`, `.devcontainer`, `.streamlit/secrets.toml`
  - must not exclude: `backup`, `scorecard_images`, `pages`, `.streamlit/config.toml`, root `*.py`
- `.github/workflows/ci.yml`:
  - add job id `container` with `runs-on: ubuntu-latest`
  - image tag: `gco:ci`
  - secrets file content: `ADMIN_TOKEN = "ci"`
  - secrets mount destination: `/app/.streamlit/secrets.toml`, read-only
  - published port: `8501`
  - health path: `/_stcore/health`
  - health timeout: up to 90 seconds
  - root path assertion: `/` returns HTTP 200
- `README.md`:
  - add section titled `Run in a container`
- `tests/test_container_image.py`:
  - new pytest module at this path
  - reads repository files as text; no Docker, network, or secrets required when pytest runs
  - exact test function names are not prescribed by the approved intent

## Out of scope
Kubernetes manifests, Deployments, Services, Secrets, namespaces, labels, lifetimes, and workflow triggers for creating dev instances. ECR publishing, Terraform changes, cluster autoscaler, ALB/ingress controllers, HTTPS or DNS names, preview instances per pull request, and persistence beyond the pod. Dev-instance authentication or approval flows. Changes to existing flixtube behaviour or GCO application features. Application code, dependency, and existing test behaviour changes beyond adding `tests/test_container_image.py`.

## Open questions
None.
