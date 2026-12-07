"""Tests for watcher.py — uses the fixture git repo (no network, no LLM)."""

import json
import subprocess
from pathlib import Path

import pytest

from librarian.watcher import process_commit, install_hook
from librarian.registry import ProjectConfig


def _make_project(path: Path, index_file: str = "docs/_docs_index.md") -> ProjectConfig:
    return ProjectConfig(
        name="SampleProject",
        path=path,
        docs_dir="docs",
        index_file=index_file,
        rules_files=[],
        watch=True,
    )


def _commit_change(repo: Path, file_path: str, content: str, message: str) -> str:
    """Write a file, stage and commit it. Returns the full commit hash."""
    target = repo / file_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    subprocess.run(["git", "add", file_path], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo, check=True)
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


# ---------------------------------------------------------------------------
# process_commit
# ---------------------------------------------------------------------------

def test_process_commit_flags_stale_doc(fixture_project_path):
    proj = _make_project(fixture_project_path)
    commit = _commit_change(
        fixture_project_path,
        "src/feeds/widget_store.py",
        "WIDGETS = ['foo', 'bar', 'baz']\n",
        "add baz widget",
    )
    entry = process_commit(proj, commit)
    assert "schema.md" in entry["stale_docs"]
    assert "adding_a_widget.md" in entry["stale_docs"]
    assert "rejected.md" not in entry["stale_docs"]


def test_process_commit_no_stale_for_untracked_file(fixture_project_path):
    proj = _make_project(fixture_project_path)
    commit = _commit_change(
        fixture_project_path,
        "src/unrelated/new_file.py",
        "x = 1\n",
        "add unrelated file",
    )
    entry = process_commit(proj, commit)
    assert entry["stale_docs"] == {}


def test_process_commit_writes_pending_changes(fixture_project_path):
    proj = _make_project(fixture_project_path)
    commit = _commit_change(
        fixture_project_path, "src/feeds/widget_store.py", "WIDGETS = []\n", "clear widgets"
    )
    process_commit(proj, commit)
    pending = fixture_project_path / ".llm_index" / "pending_changes.jsonl"
    assert pending.exists()
    lines = [json.loads(l) for l in pending.read_text().splitlines() if l.strip()]
    assert any(e["commit"] == commit for e in lines)


def test_process_commit_writes_status_md(fixture_project_path):
    proj = _make_project(fixture_project_path)
    commit = _commit_change(
        fixture_project_path, "src/feeds/widget_store.py", "WIDGETS = ['x']\n", "add x"
    )
    process_commit(proj, commit)
    status = fixture_project_path / ".llm_index" / "STATUS.md"
    assert status.exists()
    content = status.read_text()
    assert commit[:7] in content
    assert "⚠ schema.md" in content


def test_process_commit_appends_multiple_commits(fixture_project_path):
    proj = _make_project(fixture_project_path)
    c1 = _commit_change(fixture_project_path, "src/feeds/widget_store.py", "A=1\n", "commit 1")
    c2 = _commit_change(fixture_project_path, "src/feeds/widget_store.py", "A=2\n", "commit 2")
    process_commit(proj, c1)
    process_commit(proj, c2)
    pending = fixture_project_path / ".llm_index" / "pending_changes.jsonl"
    lines = [json.loads(l) for l in pending.read_text().splitlines() if l.strip()]
    commits = [e["commit"] for e in lines]
    assert c1 in commits
    assert c2 in commits


# ---------------------------------------------------------------------------
# install_hook
# ---------------------------------------------------------------------------

def test_install_hook_creates_executable(fixture_project_path, tmp_path, monkeypatch):
    # Patch shutil.which so the test doesn't depend on librarian being on PATH
    monkeypatch.setattr("librarian.watcher.shutil.which", lambda _: str(tmp_path / "librarian"))
    proj = _make_project(fixture_project_path)
    hook_path = install_hook(proj)
    assert hook_path.exists()
    import sys
    if sys.platform != "win32":
        assert hook_path.stat().st_mode & 0o111  # executable bit set
    content = hook_path.read_text()
    assert "SampleProject" in content
    assert "post-commit" in content


def test_install_hook_no_git_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("librarian.watcher.shutil.which", lambda _: str(tmp_path / "librarian"))
    non_git = tmp_path / "not_a_repo"
    non_git.mkdir()
    proj = ProjectConfig(
        name="Ghost", path=non_git, docs_dir="docs",
        index_file="", rules_files=[], watch=True,
    )
    with pytest.raises(FileNotFoundError):
        install_hook(proj)
