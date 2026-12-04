# Build log: 024-gco-dev-instances-piece-1-container

## Phase 1: Docker ignore list

- Files: `.dockerignore`, `tests/test_container_image.py`. PR #121.
- Verify: `python -m pytest tests/test_container_image.py -v` → 2 passed.
- Deviations: none.

## Phase 2: Container image

- Files: `Dockerfile`, `tests/test_container_image.py`. PR #122.
- Verify: `python -m pytest tests/test_container_image.py -v` → 9 passed.
- Deviations: none (the Dockerfile is the plan's text).

## Phase 3: CI container smoke test

- Files: `.github/workflows/ci.yml`, `tests/test_container_image.py`. PR #123.
- Verify: `python -m pytest tests/test_container_image.py -v` → 14 passed.
- The real job ran on the push to `feature/024-gco-dev-instances-piece-1-container`: **Container smoke test** passed (image built, `/_stcore/health` returned `ok`, `/` returned 200). No docker daemon was available locally.
- Deviations: `CONTAINER_STEPS` is computed from the `container` job block only, so step names can't collide with the `test` job's.

## Phase 4: README and full regression pass

- Files: `README.md`, `tests/test_container_image.py`. PR #124.
- Verify: `python -m pytest tests/test_container_image.py -v && python -m pytest -q && behave --format progress` → 16 passed; full suite passed; 17 scenarios passed.
- Deviations: none.

## After the pipeline review (PR #125)

- `.dockerignore` also excludes `secrets.toml` and `**/secrets.toml`, so a secrets file anywhere in the build context never reaches the image (`COPY . /app`).
- README mounts `$PWD/.streamlit/secrets.toml` (Streamlit's own path, already ignored) instead of `$PWD/secrets.toml`.
- Tests updated to match, and the health-poll test now also requires the step's `exit 1` timeout path.
