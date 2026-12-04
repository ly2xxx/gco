"""Scorecard Lab piece 2, phase 1: pydantic 2 is a declared and locked dependency."""
import pathlib
import tomllib

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_pydantic_declared_in_pyproject_and_requirements():
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    assert "pydantic>=2" in data["project"]["dependencies"]
    lines = [line.strip() for line in (REPO_ROOT / "requirements.txt").read_text().splitlines()]
    assert "pydantic>=2" in [line for line in lines if line and not line.startswith("#")]


def test_lockfile_contains_pydantic_v2():
    data = tomllib.loads((REPO_ROOT / "uv.lock").read_text())
    packages = {package["name"]: package for package in data["package"]}
    assert int(packages["pydantic"]["version"].split(".")[0]) >= 2
