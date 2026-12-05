"""Tests for scaffolding.py — project structure creation."""

from __future__ import annotations

from pathlib import Path

import pytest

from librarian.scaffolding import apply_scaffold, scaffold_plan


# ---------------------------------------------------------------------------
# scaffold_plan — dry-run
# ---------------------------------------------------------------------------

def test_scaffold_plan_empty_dir(tmp_path):
    plan = scaffold_plan(tmp_path)
    names = [d.name for d, _ in plan["to_create"]]
    assert "project-guide.md" in names
    assert "staged_implementation.md" in names
    assert "_docs_index.md" in names
    assert "CLAUDE.md" in names
    assert ".gitignore" in names
    assert plan["to_skip"] == []


def test_scaffold_plan_skips_existing_claude(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# existing", encoding="utf-8")
    plan = scaffold_plan(tmp_path)
    create_names = [d.name for d, _ in plan["to_create"]]
    skip_names = [d.name for d, _ in plan["to_skip"]]
    assert "CLAUDE.md" not in create_names
    assert "CLAUDE.md" in skip_names


def test_scaffold_plan_skips_existing_docs(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "project-guide.md").write_text("# existing", encoding="utf-8")
    plan = scaffold_plan(tmp_path)
    create_names = [d.name for d, _ in plan["to_create"]]
    skip_names = [d.name for d, _ in plan["to_skip"]]
    assert "project-guide.md" not in create_names
    assert "project-guide.md" in skip_names


# ---------------------------------------------------------------------------
# apply_scaffold
# ---------------------------------------------------------------------------

def test_apply_scaffold_creates_all_files(tmp_path):
    result = apply_scaffold(tmp_path, "MyProject")
    created_names = [p.name for p in result["created"]]
    assert "project-guide.md" in created_names
    assert "staged_implementation.md" in created_names
    assert "_docs_index.md" in created_names
    assert "CLAUDE.md" in created_names
    assert ".gitignore" in created_names


def test_apply_scaffold_substitutes_project_name(tmp_path):
    apply_scaffold(tmp_path, "MyProject")
    claude = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert "MyProject" in claude
    assert "{{project_name}}" not in claude


def test_apply_scaffold_creates_docs_index_with_name(tmp_path):
    apply_scaffold(tmp_path, "MyProject")
    index = (tmp_path / "docs" / "_docs_index.md").read_text(encoding="utf-8")
    assert "MyProject" in index


def test_apply_scaffold_does_not_overwrite_existing_claude(tmp_path):
    original = "# My custom CLAUDE.md\n\nDo not overwrite me."
    (tmp_path / "CLAUDE.md").write_text(original, encoding="utf-8")
    apply_scaffold(tmp_path, "MyProject")
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == original


def test_apply_scaffold_adds_gitignore_entry_to_existing(tmp_path):
    existing_gitignore = "node_modules/\n*.log\n"
    (tmp_path / ".gitignore").write_text(existing_gitignore, encoding="utf-8")
    apply_scaffold(tmp_path, "MyProject")
    content = (tmp_path / ".gitignore").read_text(encoding="utf-8")
    assert ".llm_index/" in content
    assert "node_modules/" in content  # original preserved


def test_apply_scaffold_does_not_duplicate_gitignore_entry(tmp_path):
    (tmp_path / ".gitignore").write_text(".llm_index/\n", encoding="utf-8")
    apply_scaffold(tmp_path, "MyProject")
    content = (tmp_path / ".gitignore").read_text(encoding="utf-8")
    assert content.count(".llm_index/") == 1


def test_apply_scaffold_project_guide_has_session_protocol(tmp_path):
    apply_scaffold(tmp_path, "MyProject")
    guide = (tmp_path / "docs" / "project-guide.md").read_text(encoding="utf-8")
    assert "INDEX.md" in guide
    assert "STATUS.md" in guide


def test_apply_scaffold_project_guide_has_git_protocol(tmp_path):
    apply_scaffold(tmp_path, "MyProject")
    guide = (tmp_path / "docs" / "project-guide.md").read_text(encoding="utf-8")
    assert "git add" in guide
    assert "gitignore" in guide.lower()
    assert "credential" in guide.lower()


def test_apply_scaffold_respects_custom_docs_dir(tmp_path):
    apply_scaffold(tmp_path, "MyProject", docs_dir="documentation")
    assert (tmp_path / "documentation" / "project-guide.md").exists()
    assert (tmp_path / "documentation" / "_docs_index.md").exists()
