"""The gco container image: Dockerfile, .dockerignore, the CI smoke job and the README, read as text."""
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
DOCKERIGNORE = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")
REQUIRED_IGNORES = {".git", ".venv", "__pycache__", "*.pyc", ".pytest_cache", ".coverage", "coverage.xml", "tests",
                    "features", "sdlc", "docs", ".github", ".claude", ".devcontainer", ".streamlit/secrets.toml"}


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
