"""Shared fixtures for all tests."""

import shutil
import subprocess
import pytest
from pathlib import Path

FIXTURE_PROJECT = Path(__file__).parent / "fixtures" / "sample_project"
LIBRARIAN_ROOT = Path(__file__).parent.parent


@pytest.fixture
def fixture_project_path(tmp_path) -> Path:
    """Copy the fixture project into a temp dir and initialise a git repo.

    The fixture source files live in tests/fixtures/sample_project/ as plain
    files (no nested .git). This fixture creates a fresh git repo per test run
    so git-dependent tests (Phase 2+) get a clean, known history.
    """
    dest = tmp_path / "sample_project"
    shutil.copytree(FIXTURE_PROJECT, dest)
    subprocess.run(["git", "init", "-q"], cwd=dest, check=True)
    subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=dest, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=dest, check=True)
    subprocess.run(["git", "add", "-A"], cwd=dest, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial commit"], cwd=dest, check=True)
    return dest


@pytest.fixture
def librarian_config() -> dict:
    """Minimal in-memory config dict — avoids reading disk files in unit tests."""
    return {
        "ollama": {
            "base_url": "http://localhost:11434",
            "chat_model": "qwen3:4b-instruct",
            "large_model": "llama3.1:8b",
            "embed_model": "nomic-embed-text",
            "timeout_s": 60,
        }
    }
