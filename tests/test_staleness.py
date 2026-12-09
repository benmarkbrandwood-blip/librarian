"""Tests for staleness.py — LLM-assisted staleness detection."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from librarian.registry import ProjectConfig
from librarian.staleness import (
    apply_patch,
    check_doc,
    check_docs,
    draft_update,
    flag_doc,
    load_flagged_docs,
    revert_patch,
    save_flagged_docs,
)


def _make_project(path: Path) -> ProjectConfig:
    return ProjectConfig(
        name="TestProject", path=path, docs_dir="docs",
        index_file="docs/_docs_index.md", rules_files=[], watch=True,
    )


def _commit_change(repo: Path, file_path: str, content: str, message: str) -> str:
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
# load_flagged_docs / save_flagged_docs
# ---------------------------------------------------------------------------

def test_load_flagged_docs_missing_returns_empty(fixture_project_path):
    proj = _make_project(fixture_project_path)
    assert load_flagged_docs(proj) == {}


def test_save_load_round_trip(fixture_project_path):
    proj = _make_project(fixture_project_path)
    data = {"schema.md": {"status": "⚠ Review", "commits": {}, "reason": None}}
    save_flagged_docs(proj, data)
    loaded = load_flagged_docs(proj)
    assert loaded["schema.md"]["status"] == "⚠ Review"


# ---------------------------------------------------------------------------
# flag_doc
# ---------------------------------------------------------------------------

def test_flag_doc_creates_entry(fixture_project_path):
    proj = _make_project(fixture_project_path)
    flag_doc(proj, "schema.md", "abc1234", ["src/feeds/widget_store.py"])
    flagged = load_flagged_docs(proj)
    assert "schema.md" in flagged
    assert flagged["schema.md"]["status"] == "⚠ Review"
    assert "abc1234" in flagged["schema.md"]["commits"]


def test_flag_doc_adds_commit_to_existing(fixture_project_path):
    proj = _make_project(fixture_project_path)
    flag_doc(proj, "schema.md", "aaa0001", ["src/feeds/widget_store.py"])
    flag_doc(proj, "schema.md", "bbb0002", ["src/feeds/widget_store.py"])
    flagged = load_flagged_docs(proj)
    assert "aaa0001" in flagged["schema.md"]["commits"]
    assert "bbb0002" in flagged["schema.md"]["commits"]


def test_flag_doc_does_not_downgrade_likely_stale(fixture_project_path):
    proj = _make_project(fixture_project_path)
    # Manually set to ⚠⚠ Likely stale
    save_flagged_docs(proj, {
        "schema.md": {
            "status": "⚠⚠ Likely stale",
            "commits": {"abc1234": ["src/feeds/widget_store.py"]},
            "first_flagged": "2026-12-05T00:00:00+00:00",
            "last_checked": None, "affected_section": None, "reason": None, "patch_path": None,
        }
    })
    flag_doc(proj, "schema.md", "ccc0003", ["src/feeds/widget_store.py"])
    flagged = load_flagged_docs(proj)
    assert flagged["schema.md"]["status"] == "⚠⚠ Likely stale"


# ---------------------------------------------------------------------------
# check_doc (mocked LLM)
# ---------------------------------------------------------------------------

def test_check_doc_likely_stale():
    mock_client = MagicMock()
    mock_client.chat.return_value = (
        "STATUS: LIKELY_STALE\n"
        "SECTION: ## 1. widget_store table\n"
        "REASON: Column 'value' was renamed to 'score'."
    )
    is_stale, section, reason = check_doc(
        mock_client, "schema.md", "## 1. widget_store table\nvalue REAL", "diff text"
    )
    assert is_stale is True
    assert "widget_store" in section
    assert "renamed" in reason.lower() or "score" in reason


def test_check_doc_no_update():
    mock_client = MagicMock()
    mock_client.chat.return_value = (
        "STATUS: NO_UPDATE\n"
        "SECTION: unknown\n"
        "REASON: Change only affected internal comments, not documented behaviour."
    )
    is_stale, section, reason = check_doc(
        mock_client, "schema.md", "doc content", "diff text"
    )
    assert is_stale is False
    assert "comments" in reason.lower() or "behaviour" in reason.lower()


def test_check_doc_passes_temperature_zero():
    mock_client = MagicMock()
    mock_client.chat.return_value = "STATUS: NO_UPDATE\nSECTION: unknown\nREASON: Fine."
    check_doc(mock_client, "schema.md", "content", "diff")
    _, kwargs = mock_client.chat.call_args
    assert kwargs.get("temperature") == 0.0


# ---------------------------------------------------------------------------
# check_docs (mocked LLM, real git diff via fixture)
# ---------------------------------------------------------------------------

def test_check_docs_upgrades_to_likely_stale(fixture_project_path):
    proj = _make_project(fixture_project_path)
    commit = _commit_change(
        fixture_project_path,
        "src/feeds/widget_store.py",
        "WIDGETS = ['foo', 'bar', 'baz']\ndef new_fn(): pass\n",
        "add baz and new_fn",
    )
    flag_doc(proj, "schema.md", commit, ["src/feeds/widget_store.py"])

    mock_client = MagicMock()
    mock_client.chat.return_value = (
        "STATUS: LIKELY_STALE\n"
        "SECTION: ## 1. widget_store table\n"
        "REASON: New column added."
    )

    results = check_docs(proj, mock_client)

    assert len(results) == 1
    assert results[0]["status"] == "⚠⚠ Likely stale"
    flagged = load_flagged_docs(proj)
    assert flagged["schema.md"]["status"] == "⚠⚠ Likely stale"
    assert flagged["schema.md"]["affected_section"] == "## 1. widget_store table"


def test_check_docs_clears_flag_when_no_update_needed(fixture_project_path):
    proj = _make_project(fixture_project_path)
    commit = _commit_change(
        fixture_project_path,
        "src/feeds/widget_store.py",
        "# comment only\n",
        "minor comment",
    )
    flag_doc(proj, "schema.md", commit, ["src/feeds/widget_store.py"])

    mock_client = MagicMock()
    mock_client.chat.return_value = "STATUS: NO_UPDATE\nSECTION: unknown\nREASON: Comment only."

    results = check_docs(proj, mock_client)

    assert results[0]["status"] == "reviewed_ok"
    # Flag stays as reviewed_ok (audit trail); a future commit will re-open it
    flagged = load_flagged_docs(proj)
    assert flagged["schema.md"]["status"] == "reviewed_ok"
    assert "reviewed_at" in flagged["schema.md"]
    assert flagged["schema.md"]["commits"] == {}


def test_reviewed_ok_reopens_on_new_commit(fixture_project_path):
    """A reviewed_ok doc re-opens to ⚠ Review when a new commit touches its mapped files."""
    proj = _make_project(fixture_project_path)
    # Seed a reviewed_ok entry directly
    save_flagged_docs(proj, {
        "schema.md": {
            "status": "reviewed_ok",
            "commits": {},
            "first_flagged": "2026-12-01T00:00:00+00:00",
            "reviewed_at": "2026-12-02T00:00:00+00:00",
            "reviewed_commits": ["abc1234"],
            "last_checked": None, "affected_section": None, "reason": None, "patch_path": None,
        }
    })
    new_commit = _commit_change(
        fixture_project_path,
        "src/feeds/widget_store.py",
        "# new change\n",
        "new change",
    )
    flag_doc(proj, "schema.md", new_commit, ["src/feeds/widget_store.py"])

    flagged = load_flagged_docs(proj)
    assert flagged["schema.md"]["status"] == "⚠ Review"
    # Only the new commit should be in commits — old ones were reset
    assert new_commit in flagged["schema.md"]["commits"]
    assert len(flagged["schema.md"]["commits"]) == 1


def test_check_docs_skips_already_likely_stale(fixture_project_path):
    proj = _make_project(fixture_project_path)
    save_flagged_docs(proj, {
        "schema.md": {
            "status": "⚠⚠ Likely stale",
            "commits": {"abc1234": ["src/feeds/widget_store.py"]},
            "first_flagged": "2026-12-05T00:00:00+00:00",
            "last_checked": None, "affected_section": None, "reason": None, "patch_path": None,
        }
    })
    mock_client = MagicMock()
    results = check_docs(proj, mock_client)
    assert results == []
    mock_client.chat.assert_not_called()


def test_check_docs_skips_doc_with_no_diff(fixture_project_path):
    """A doc flagged with an unknown commit hash gets no diff and is skipped."""
    proj = _make_project(fixture_project_path)
    # Flag with a bogus commit hash — git show will return nothing
    flag_doc(proj, "schema.md", "0000000000000000000000000000000000000000", ["src/feeds/widget_store.py"])
    mock_client = MagicMock()
    results = check_docs(proj, mock_client)
    assert results == []
    mock_client.chat.assert_not_called()


# ---------------------------------------------------------------------------
# draft_update (mocked LLM)
# ---------------------------------------------------------------------------

def test_draft_update_writes_proposed_md(fixture_project_path):
    proj = _make_project(fixture_project_path)
    # Flag without a real commit — empty diff is fine for unit test
    save_flagged_docs(proj, {
        "schema.md": {
            "status": "⚠⚠ Likely stale",
            "commits": {},
            "first_flagged": "2026-12-05T00:00:00+00:00",
            "last_checked": None,
            "affected_section": "## 1. widget_store table",
            "reason": "Column renamed.",
            "patch_path": None,
        }
    })
    mock_client = MagicMock()
    mock_client.chat.return_value = "# Database Schema\n\nUpdated content.\n"

    proposed_path = draft_update(proj, mock_client, "schema.md")

    assert proposed_path.exists()
    assert proposed_path.name == "schema.proposed.md"
    assert "Updated content" in proposed_path.read_text()


def test_draft_update_writes_diff_file(fixture_project_path):
    proj = _make_project(fixture_project_path)
    save_flagged_docs(proj, {
        "schema.md": {
            "status": "⚠⚠ Likely stale", "commits": {},
            "first_flagged": "2026-12-05T00:00:00+00:00",
            "last_checked": None, "affected_section": None, "reason": None, "patch_path": None,
        }
    })
    mock_client = MagicMock()
    mock_client.chat.return_value = "# Database Schema\n\nDifferent content here.\n"

    proposed_path = draft_update(proj, mock_client, "schema.md")

    diff_path = proposed_path.parent / "schema.diff"
    assert diff_path.exists()


def test_draft_update_records_patch_path(fixture_project_path):
    proj = _make_project(fixture_project_path)
    save_flagged_docs(proj, {
        "schema.md": {
            "status": "⚠⚠ Likely stale", "commits": {},
            "first_flagged": "2026-12-05T00:00:00+00:00",
            "last_checked": None, "affected_section": None, "reason": None, "patch_path": None,
        }
    })
    mock_client = MagicMock()
    mock_client.chat.return_value = "# Updated\n"

    proposed_path = draft_update(proj, mock_client, "schema.md")

    flagged = load_flagged_docs(proj)
    assert flagged["schema.md"]["patch_path"] == str(proposed_path)


def test_draft_update_raises_if_not_flagged(fixture_project_path):
    proj = _make_project(fixture_project_path)
    mock_client = MagicMock()
    with pytest.raises(FileNotFoundError, match="not flagged"):
        draft_update(proj, mock_client, "nonexistent.md")


# ---------------------------------------------------------------------------
# apply_patch / revert_patch
# ---------------------------------------------------------------------------

def _setup_patch(fixture_project_path: Path) -> tuple[ProjectConfig, Path]:
    """Create a proposed patch and return (proj, proposed_path)."""
    proj = _make_project(fixture_project_path)
    patches_dir = proj.llm_index_path / "patches"
    patches_dir.mkdir(parents=True, exist_ok=True)
    proposed_path = patches_dir / "schema.proposed.md"
    proposed_path.write_text("# Updated Schema\n\nNew content.\n", encoding="utf-8")
    save_flagged_docs(proj, {
        "schema.md": {
            "status": "⚠⚠ Likely stale",
            "commits": {},
            "first_flagged": "2026-12-05T00:00:00+00:00",
            "last_checked": None,
            "affected_section": None,
            "reason": None,
            "patch_path": str(proposed_path),
        }
    })
    return proj, proposed_path


def test_apply_patch_overwrites_doc(fixture_project_path):
    proj, _ = _setup_patch(fixture_project_path)
    apply_patch(proj, "schema.md")
    content = (proj.docs_path / "schema.md").read_text()
    assert "Updated Schema" in content


def test_apply_patch_writes_original_backup(fixture_project_path):
    proj, _ = _setup_patch(fixture_project_path)
    original_path = apply_patch(proj, "schema.md")
    assert original_path.exists()
    assert original_path.name == "schema.original.md"
    # Original backup has the old content
    assert "widget_store table" in original_path.read_text()


def test_apply_patch_sets_status_applied(fixture_project_path):
    proj, _ = _setup_patch(fixture_project_path)
    apply_patch(proj, "schema.md")
    flagged = load_flagged_docs(proj)
    assert flagged["schema.md"]["status"] == "Applied"


def test_revert_patch_restores_original(fixture_project_path):
    proj, _ = _setup_patch(fixture_project_path)
    apply_patch(proj, "schema.md")
    revert_patch(proj, "schema.md")
    content = (proj.docs_path / "schema.md").read_text()
    assert "widget_store table" in content
    assert "Updated Schema" not in content


def test_revert_patch_sets_status_back_to_likely_stale(fixture_project_path):
    proj, _ = _setup_patch(fixture_project_path)
    apply_patch(proj, "schema.md")
    revert_patch(proj, "schema.md")
    flagged = load_flagged_docs(proj)
    assert flagged["schema.md"]["status"] == "⚠⚠ Likely stale"


def test_revert_patch_raises_if_no_backup(fixture_project_path):
    proj = _make_project(fixture_project_path)
    with pytest.raises(FileNotFoundError, match="No backup found"):
        revert_patch(proj, "schema.md")


def test_apply_patch_raises_if_no_proposed(fixture_project_path):
    proj = _make_project(fixture_project_path)
    save_flagged_docs(proj, {
        "schema.md": {
            "status": "⚠⚠ Likely stale", "commits": {},
            "first_flagged": "2026-12-05T00:00:00+00:00",
            "last_checked": None, "affected_section": None, "reason": None,
            "patch_path": None,  # no patch
        }
    })
    with pytest.raises(FileNotFoundError, match="No draft"):
        apply_patch(proj, "schema.md")
