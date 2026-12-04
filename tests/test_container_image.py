"""The gco container image: Dockerfile, .dockerignore, the CI smoke job and the README, read as text."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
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
