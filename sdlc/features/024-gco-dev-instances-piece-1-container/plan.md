<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#piece-1@f9ebe0b -->
## Approach
Add only the container assets and text-based guards: `.dockerignore`, a root `Dockerfile`, an independent CI `container` job, a short README section, and incremental `tests/test_container_image.py` checks. No application code, dependencies, existing tests, or workflows beyond `ci.yml` change.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A `Dockerfile` at the repo root builds from `python:3.11-slim`, installs `requirements.txt` before copying the rest, creates and runs as user `gco` with uid/gid 1000, exposes 8501, has a `HEALTHCHECK` that fetches `http://localhost:8501/_stcore/health` with Python’s `urllib` and succeeds only when the body is `ok`, and starts Streamlit with `--server.address=0.0.0.0 --server.port=8501`; it contains no secrets and no token `ENV`. | 1–7 | 2 |
| A `.dockerignore` excludes the approved paths, and does not exclude `backup`, `scorecard_images`, `pages`, `.streamlit/config.toml` or any root `*.py` file. | 8–9 | 1 |
| CI has an independent `container` job that builds `gco:ci`, mounts only a read-only `secrets.toml` containing `ADMIN_TOKEN = "ci"` at `/app/.streamlit/secrets.toml`, publishes port 8501, polls health for up to 90 seconds until `ok`, asserts `/` returns HTTP 200, prints `docker logs` on failure, and always removes the container. | 10–17 | 3 |
| The README has a short “Run in a container” section covering build, run with the secrets mount, opening `http://localhost:8501`, and the note that without `GITHUB_TOKEN` nothing is saved to GitHub. | 18–21 | 4 |
| `tests/test_container_image.py` checks the Dockerfile’s base image, non-root user, port, health path, `CMD` address and dependency-layer order; no `COPY` of `secrets.toml`; the `.dockerignore` inclusions and required non-exclusions; the `container` job’s steps and mount of only an `ADMIN_TOKEN` `secrets.toml`; and the README section. | 22 | 1–4 |
| The existing tests still pass. | 23 | 4 |

## Phase 1: Docker ignore list

<!-- phase: 1 -->
<!-- targets: .dockerignore, tests/test_container_image.py -->
<!-- frozen: test_streamlit_app.py, features/**, tests/test_ai_*.py, tests/test_announcement_page_wiring.py, tests/test_dependency_floors.py, tests/test_league_*.py, tests/test_pinned_*.py, tests/test_pydantic_dependency.py, tests/test_scorecard_*.py, tests/test_state_backup_on_save.py, tests/test_theme_button_styles.py, tests/test_upcoming_section_visibility.py -->

**Goal:** The repository root has a `.dockerignore` with exactly the approved exclusions and none of the required runtime paths.

**Changes:**
- `.dockerignore`: create at repository root with exactly these non-comment lines:
```text
.git
.venv
__pycache__
*.pyc
.pytest_cache
.coverage
coverage.xml
tests
features
sdlc
docs
.github
.claude
.devcontainer
.streamlit/secrets.toml
```
- `tests/test_container_image.py`: create with `from pathlib import Path`; define `REPO_ROOT = Path(__file__).resolve().parents[1]`, `DOCKERIGNORE = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")`, and `REQUIRED_IGNORES = {".git", ".venv", "__pycache__", "*.pyc", ".pytest_cache", ".coverage", "coverage.xml", "tests", "features", "sdlc", "docs", ".github", ".claude", ".devcontainer", ".streamlit/secrets.toml"}`. Add a helper `def _dockerignore_entries() -> set[str]:` that returns non-empty, non-comment stripped lines.
- Add `def test_dockerignore_excludes_approved_paths():` asserting `REQUIRED_IGNORES <= _dockerignore_entries()`.
- Add `def test_dockerignore_keeps_runtime_files():` asserting `_dockerignore_entries()` contains none of `backup`, `scorecard_images`, `pages`, `.streamlit`, `.streamlit/config.toml`, `*.py`, `**/*.py`, or `/*.py`.

**Definition of done:**
- [ ] `tests/test_container_image.py`, test `test_dockerignore_excludes_approved_paths`: proves spec 8; reads `.dockerignore` as text and asserts every required ignore entry is present. No fixtures or teardown.
- [ ] `tests/test_container_image.py`, test `test_dockerignore_keeps_runtime_files`: proves spec 9; asserts the runtime paths and broad root-Python ignore patterns are absent. No fixtures or teardown.
- [ ] `python -m pytest tests/test_container_image.py -v` passes.

**Verify:**
```bash
python -m pytest tests/test_container_image.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Container image

<!-- phase: 2 -->
<!-- targets: Dockerfile, tests/test_container_image.py -->
<!-- frozen: .dockerignore, test_streamlit_app.py, features/**, tests/test_ai_*.py, tests/test_announcement_page_wiring.py, tests/test_dependency_floors.py, tests/test_league_*.py, tests/test_pinned_*.py, tests/test_pydantic_dependency.py, tests/test_scorecard_*.py, tests/test_state_backup_on_save.py, tests/test_theme_button_styles.py, tests/test_upcoming_section_visibility.py -->

**Goal:** A root `Dockerfile` defines the approved non-root Streamlit image and its invariants are checked by text tests.

**Changes:**
- `Dockerfile`: create at repository root with exactly this content:
```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app

RUN groupadd --gid 1000 gco \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin gco \
    && chown -R gco:gco /app

USER gco

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; assert urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=3).read() == b'ok'"

CMD ["streamlit", "run", "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```
- `tests/test_container_image.py`: add `import json`, `import re`, and `DOCKERFILE = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")`.
- Add `def test_dockerfile_base_image_is_python_311_slim():` asserting the first `FROM` line is exactly `FROM python:3.11-slim`.
- Add `def test_dockerfile_installs_requirements_before_copying_app():` asserting the index of `COPY requirements.txt /app/requirements.txt` is less than `RUN pip install --no-cache-dir -r requirements.txt`, which is less than `COPY . /app`.
- Add `def test_dockerfile_uses_workdir_and_non_root_gco_user():` asserting `re.search(r"^WORKDIR /app$", DOCKERFILE, re.M)`, `groupadd --gid 1000 gco`, `useradd --uid 1000 --gid 1000`, `chown -R gco:gco /app`, and `re.search(r"^USER gco$", DOCKERFILE, re.M)`.
- Add `def test_dockerfile_exposes_port_8501():` asserting `re.search(r"^EXPOSE 8501$", DOCKERFILE, re.M)`.
- Add `def test_dockerfile_healthcheck_uses_urllib_and_exact_ok_body():` asserting `re.search(r"^HEALTHCHECK", DOCKERFILE, re.M)`, `urllib.request.urlopen`, `http://localhost:8501/_stcore/health`, and `== b'ok'`.
- Add `def test_dockerfile_command_starts_streamlit_on_0000_8501():` parsing the `CMD` JSON array and asserting it equals `["streamlit", "run", "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]`.
- Add `def test_dockerfile_has_no_secret_copy_and_no_token_env():` asserting no `COPY` line contains `secrets.toml` and no stripped line starts with `ENV `.

**Definition of done:**
- [ ] `tests/test_container_image.py`, `test_dockerfile_base_image_is_python_311_slim`: proves spec 1.
- [ ] `tests/test_container_image.py`, `test_dockerfile_installs_requirements_before_copying_app`: proves spec 2.
- [ ] `tests/test_container_image.py`, `test_dockerfile_uses_workdir_and_non_root_gco_user`: proves spec 3 and the `WORKDIR` part of spec 4.
- [ ] `tests/test_container_image.py`, `test_dockerfile_exposes_port_8501`: proves the `EXPOSE` part of spec 4.
- [ ] `tests/test_container_image.py`, `test_dockerfile_healthcheck_uses_urllib_and_exact_ok_body`: proves spec 5.
- [ ] `tests/test_container_image.py`, `test_dockerfile_command_starts_streamlit_on_0000_8501`: proves spec 6.
- [ ] `tests/test_container_image.py`, `test_dockerfile_has_no_secret_copy_and_no_token_env`: proves spec 7.
- [ ] `python -m pytest tests/test_container_image.py -v` passes.

**Verify:**
```bash
python -m pytest tests/test_container_image.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: CI container smoke test

<!-- phase: 3 -->
<!-- targets: .github/workflows/ci.yml, tests/test_container_image.py -->
<!-- frozen: .dockerignore, Dockerfile, test_streamlit_app.py, features/**, tests/test_ai_*.py, tests/test_announcement_page_wiring.py, tests/test_dependency_floors.py, tests/test_league_*.py, tests/test_pinned_*.py, tests/test_pydantic_dependency.py, tests/test_scorecard_*.py, tests/test_state_backup_on_save.py, tests/test_theme_button_styles.py, tests/test_upcoming_section_visibility.py -->

**Goal:** `.github/workflows/ci.yml` has an independent `container` job with build, mounted `ADMIN_TOKEN` secret, health/root checks, failure logs, and always cleanup.

**Changes:**
- `.github/workflows/ci.yml`: append this job under `jobs:` after the existing `test` job, with no `needs:`:
```yaml
  container:
    name: Container smoke test
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Build container image
        run: docker build -t gco:ci .

      - name: Prepare secrets file
        run: |
          mkdir -p "$RUNNER_TEMP/gco-secrets"
          printf 'ADMIN_TOKEN = "ci"\n' > "$RUNNER_TEMP/gco-secrets/secrets.toml"

      - name: Run container
        run: |
          docker run -d --name gco-ci \
            -p 8501:8501 \
            -v "$RUNNER_TEMP/gco-secrets/secrets.toml:/app/.streamlit/secrets.toml:ro" \
            gco:ci

      - name: Wait for health endpoint
        run: |
          deadline=$((SECONDS + 90))
          while [ "$SECONDS" -lt "$deadline" ]; do
            if [ "$(curl --max-time 2 -fsS http://localhost:8501/_stcore/health 2>/dev/null || true)" = "ok" ]; then
              exit 0
            fi
            sleep 1
          done
          echo "Container did not become healthy within 90 seconds"
          exit 1

      - name: Assert root page
        run: |
          status="$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8501/)"
          echo "GET / returned HTTP $status"
          test "$status" = "200"

      - name: Print container logs on failure
        if: failure()
        run: docker logs gco-ci || true

      - name: Remove container
        if: always()
        run: docker rm -f gco-ci || true
```
- `tests/test_container_image.py`: add `CI = (REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")`.
- Add helper `def job_block(text: str, job_id: str) -> str:` returning the lines from `  <job_id>:` until the next line matching `^  [A-Za-z0-9_-]+:$`.
- Add helper `def steps(text: str) -> dict[str, str]:` mapping each line matching `^      - name:\s*(.+?)\s*$` to its step text until the next such line.
- Add `def test_container_job_is_independent_ubuntu_job():` asserting `job_block(CI, "container")` contains `runs-on: ubuntu-latest` and does not contain `needs:`.
- Add `def test_container_job_builds_gco_ci():` asserting the `Build container image` step contains `docker build -t gco:ci .`.
- Add `def test_container_job_mounts_only_admin_token_secrets():` asserting the `Prepare secrets file` step contains `ADMIN_TOKEN = "ci"` and none of `OLLAMA`, `GITHUB_TOKEN`, `GITHUB_REPO`, `GITHUB_DATA_PATH`; asserting the `Run container` step has exactly one `-v `, contains `"$RUNNER_TEMP/gco-secrets/secrets.toml:/app/.streamlit/secrets.toml:ro"`, contains `docker run -d --name gco-ci`, `-p 8501:8501`, and `gco:ci`.
- Add `def test_container_job_polls_health_and_asserts_root_200():` asserting the `Wait for health endpoint` step contains `SECONDS + 90`, `http://localhost:8501/_stcore/health`, `= "ok"`, and `sleep 1`; asserting the `Assert root page` step contains `http://localhost:8501/`, `"200"`, and `test "$status" = "200"`.
- Add `def test_container_job_prints_logs_and_always_cleans_up():` asserting `Print container logs on failure` contains `if: failure()` and `docker logs gco-ci`; asserting `Remove container` contains `if: always()` and `docker rm -f gco-ci`.

**Definition of done:**
- [ ] `tests/test_container_image.py`, `test_container_job_is_independent_ubuntu_job`: proves spec 10.
- [ ] `tests/test_container_image.py`, `test_container_job_builds_gco_ci`: proves spec 11.
- [ ] `tests/test_container_image.py`, `test_container_job_mounts_only_admin_token_secrets`: proves specs 12 and 13.
- [ ] `tests/test_container_image.py`, `test_container_job_polls_health_and_asserts_root_200`: proves specs 14 and 15.
- [ ] `tests/test_container_image.py`, `test_container_job_prints_logs_and_always_cleans_up`: proves specs 16 and 17.
- [ ] `python -m pytest tests/test_container_image.py -v` passes.

**Verify:**
```bash
python -m pytest tests/test_container_image.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: README and full regression pass

<!-- phase: 4 -->
<!-- targets: README.md, tests/test_container_image.py -->
<!-- frozen: .dockerignore, Dockerfile, .github/workflows/ci.yml, test_streamlit_app.py, features/**, tests/test_ai_*.py, tests/test_announcement_page_wiring.py, tests/test_dependency_floors.py, tests/test_league_*.py, tests/test_pinned_*.py, tests/test_pydantic_dependency.py, tests/test_scorecard_*.py, tests/test_state_backup_on_save.py, tests/test_theme_button_styles.py, tests/test_upcoming_section_visibility.py -->

**Goal:** The README documents local container use and the full existing pytest/behave suite still passes.

**Changes:**
- `README.md`: insert this section after the `## 🚀 Quick Start` section and before `## 📱 Dashboard Features`:
```markdown
## Run in a container

Build the image from the repository root:

```bash
docker build -t gco:latest .
```

Run it with a local `secrets.toml` mounted read-only at `/app/.streamlit/secrets.toml`. The file must contain `ADMIN_TOKEN`; optional AI settings are `OLLAMA_API_KEY` and `OLLAMA_MODEL`:

```bash
docker run --rm -p 8501:8501 \
  -v "$PWD/secrets.toml:/app/.streamlit/secrets.toml:ro" \
  gco:latest
```

Open <http://localhost:8501>. Without `GITHUB_TOKEN` (and `GITHUB_REPO`), nothing is saved to GitHub; the container's data stays local to the container.
```
- `tests/test_container_image.py`: add `README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")`.
- Add helper `def _section(text: str, title: str) -> str:` returning the text after `## <title>` until the next line starting `## `.
- Add `def test_readme_has_run_in_container_section():` asserting `"## Run in a container" in README` and `_section(README, "Run in a container").strip()` is non-empty.
- Add `def test_readme_documents_build_run_health_and_github_note():` asserting the section contains `docker build`, `docker run`, `secrets.toml`, `/app/.streamlit/secrets.toml`, `http://localhost:8501`, `GITHUB_TOKEN`, and `nothing is saved to GitHub`.

**Definition of done:**
- [ ] `tests/test_container_image.py`, `test_readme_has_run_in_container_section`: proves spec 18.
- [ ] `tests/test_container_image.py`, `test_readme_documents_build_run_health_and_github_note`: proves specs 19–21.
- [ ] `tests/test_container_image.py` contains all earlier Dockerfile, `.dockerignore`, CI, and README checks from phases 1–3, proving spec 22.
- [ ] `python -m pytest tests/test_container_image.py -v`: the new container test module passes.
- [ ] `python -m pytest -q`: all existing pytest tests plus the new container test module pass, proving spec 23.
- [ ] `behave --format progress`: all existing BDD tests pass, proving spec 23.

**Verify:**
```bash
python -m pytest tests/test_container_image.py -v && python -m pytest -q && behave --format progress
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The health check is strict about the exact body `ok`; if Streamlit changes or adds whitespace, the `container` job’s health step fails and its `docker logs` step prints diagnostics.
- Changing `USER`, `chown`, or copy order can make `/app` unwritable for `data.py`; phase 2’s Dockerfile tests catch structural regressions.
- `.dockerignore` can silently exclude `pages`, `backup`, `scorecard_images`, `.streamlit/config.toml`, or root Python files; phase 1 tests catch those changes.
- CI YAML indentation or step renames can break the text parser; phase 3 tests catch missing job steps or mounts.
- The README note can drift from the required `GITHUB_TOKEN` wording; phase 4 tests catch it.
- Existing tests or BDD features can regress; phase 4 runs the full pytest and behave commands.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/024-gco-dev-instances-piece-1-container/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/024-gco-dev-instances-piece-1-container`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

