"""The gco container image: Dockerfile, .dockerignore, the CI smoke job and the README, read as text."""
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
CI = (REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
DOCKERIGNORE = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")
REQUIRED_IGNORES = {".git", ".venv", "__pycache__", "*.pyc", ".pytest_cache", ".coverage", "coverage.xml", "tests",
                    "features", "sdlc", "docs", ".github", ".claude", ".devcontainer", ".streamlit/secrets.toml", "secrets.toml",
                    "**/secrets.toml"}


def _dockerignore_entries() -> set[str]:
    return {line.strip() for line in DOCKERIGNORE.splitlines() if line.strip() and not line.strip().startswith("#")}


def test_dockerignore_excludes_approved_paths():
    assert REQUIRED_IGNORES <= _dockerignore_entries()


def test_dockerignore_keeps_runtime_files():
    for kept in ("backup", "scorecard_images", "pages", ".streamlit", ".streamlit/config.toml", "*.py", "**/*.py", "/*.py"):
        assert kept not in _dockerignore_entries()


def test_dockerfile_base_image_is_python_311_slim():
    assert next(line for line in DOCKERFILE.splitlines() if line.startswith("FROM ")) == "FROM python:3.11-slim"


def test_dockerfile_installs_requirements_before_copying_app():
    order = ("COPY requirements.txt /app/requirements.txt", "RUN pip install --no-cache-dir -r requirements.txt",
             "COPY . /app")
    assert [DOCKERFILE.index(line) for line in order] == sorted(DOCKERFILE.index(line) for line in order)


def test_dockerfile_uses_workdir_and_non_root_gco_user():
    assert re.search(r"^WORKDIR /app$", DOCKERFILE, re.M) and re.search(r"^USER gco$", DOCKERFILE, re.M)
    for part in ("groupadd --gid 1000 gco", "useradd --uid 1000 --gid 1000", "chown -R gco:gco /app"):
        assert part in DOCKERFILE


def test_dockerfile_exposes_port_8501():
    assert re.search(r"^EXPOSE 8501$", DOCKERFILE, re.M)


def test_dockerfile_healthcheck_uses_urllib_and_exact_ok_body():
    assert re.search(r"^HEALTHCHECK", DOCKERFILE, re.M)
    for part in ("urllib.request.urlopen", "http://localhost:8501/_stcore/health", "== b'ok'"):
        assert part in DOCKERFILE


def test_dockerfile_command_starts_streamlit_on_0000_8501():
    cmd = next(line for line in DOCKERFILE.splitlines() if line.startswith("CMD "))
    assert json.loads(cmd[4:]) == ["streamlit", "run", "streamlit_app.py", "--server.port=8501",
                                   "--server.address=0.0.0.0"]


def test_dockerfile_has_no_secret_copy_and_no_token_env():
    lines = [line.strip() for line in DOCKERFILE.splitlines()]
    assert not any(line.startswith("COPY") and "secrets.toml" in line for line in lines)
    assert not any(line.startswith("ENV ") for line in lines)


def job_block(text: str, job_id: str) -> str:
    lines = text.splitlines()
    start = lines.index(f"  {job_id}:")
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^  [A-Za-z0-9_-]+:$", lines[i])), len(lines))
    return "\n".join(lines[start:end])


def steps(text: str) -> dict[str, str]:
    matches = list(re.finditer(r"^      - name:\s*(.+?)\s*$", text, re.M))
    return {m.group(1): text[m.start():(matches[i + 1].start() if i + 1 < len(matches) else len(text))]
            for i, m in enumerate(matches)}


CONTAINER_STEPS = steps(job_block(CI, "container"))


def test_container_job_is_independent_ubuntu_job():
    block = job_block(CI, "container")
    assert "runs-on: ubuntu-latest" in block and "needs:" not in block


def test_container_job_builds_gco_ci():
    assert "docker build -t gco:ci ." in CONTAINER_STEPS["Build container image"]


def test_container_job_mounts_only_admin_token_secrets():
    prepare, run = CONTAINER_STEPS["Prepare secrets file"], CONTAINER_STEPS["Run container"]
    assert 'ADMIN_TOKEN = "ci"' in prepare
    assert not any(name in prepare for name in ("OLLAMA", "GITHUB_TOKEN", "GITHUB_REPO", "GITHUB_DATA_PATH"))
    assert run.count("-v ") == 1
    for part in ('"$RUNNER_TEMP/gco-secrets/secrets.toml:/app/.streamlit/secrets.toml:ro"',
                 "docker run -d --name gco-ci", "-p 8501:8501", "gco:ci"):
        assert part in run


def test_container_job_polls_health_and_asserts_root_200():
    wait, root = CONTAINER_STEPS["Wait for health endpoint"], CONTAINER_STEPS["Assert root page"]
    for part in ("SECONDS + 90", "http://localhost:8501/_stcore/health", '= "ok"', "sleep 1", "exit 1"):
        assert part in wait
    for part in ("http://localhost:8501/", '"200"', 'test "$status" = "200"'):
        assert part in root


def test_container_job_prints_logs_and_always_cleans_up():
    logs, remove = CONTAINER_STEPS["Print container logs on failure"], CONTAINER_STEPS["Remove container"]
    assert "if: failure()" in logs and "docker logs gco-ci" in logs
    assert "if: always()" in remove and "docker rm -f gco-ci" in remove


def _section(text: str, title: str) -> str:
    start = text.index(f"## {title}") + len(f"## {title}")
    end = text.find("\n## ", start)
    return text[start:end if end != -1 else len(text)]


def test_readme_has_run_in_container_section():
    assert "## Run in a container" in README and _section(README, "Run in a container").strip()


def test_readme_documents_build_run_health_and_github_note():
    section = _section(README, "Run in a container")
    assert '"$PWD/.streamlit/secrets.toml:/app/.streamlit/secrets.toml:ro"' in section  # Streamlit's own path
    for part in ("docker build", "docker run", "secrets.toml", "/app/.streamlit/secrets.toml", "http://localhost:8501",
                 "GITHUB_TOKEN", "nothing is saved to GitHub"):
        assert part in section
