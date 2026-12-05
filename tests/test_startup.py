"""Tests for librarian/startup.py — session-start health checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from librarian.registry import ProjectConfig
from librarian.startup import (
    count_blank_placeholders,
    find_root_plan_docs,
    is_indexed,
    session_brief,
    render_session_brief,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_proj(tmp_path: Path, name: str = "TestProj") -> ProjectConfig:
    return ProjectConfig(
        name=name,
        path=tmp_path,
        docs_dir="docs",
        index_file="",
        rules_files=[],
        watch=True,
    )


_BLANK_CLAUDE = """\
# CLAUDE.md — TestProj

## 1. Project Overview
<!-- What this project does -->

## 2. Status
**What works:**
<!-- List working components. -->
"""

_FILLED_CLAUDE = """\
# CLAUDE.md — TestProj

## 1. Project Overview
This project does X.

## 2. Status
**What works:** Everything.
"""


# ---------------------------------------------------------------------------
# count_blank_placeholders
# ---------------------------------------------------------------------------

def test_blank_count_no_file(tmp_path):
    assert count_blank_placeholders(tmp_path / "CLAUDE.md") == 0


def test_blank_count_filled(tmp_path):
    p = tmp_path / "CLAUDE.md"
    p.write_text(_FILLED_CLAUDE, encoding="utf-8")
    assert count_blank_placeholders(p) == 0


def test_blank_count_with_placeholders(tmp_path):
    p = tmp_path / "CLAUDE.md"
    p.write_text(_BLANK_CLAUDE, encoding="utf-8")
    assert count_blank_placeholders(p) == 2


# ---------------------------------------------------------------------------
# find_root_plan_docs
# ---------------------------------------------------------------------------

def test_find_root_plan_docs_empty(tmp_path):
    proj = _make_proj(tmp_path)
    assert find_root_plan_docs(proj) == []


def test_find_root_plan_docs_ignores_standard(tmp_path):
    proj = _make_proj(tmp_path)
    (tmp_path / "CLAUDE.md").write_text("x", encoding="utf-8")
    (tmp_path / "README.md").write_text("x", encoding="utf-8")
    assert find_root_plan_docs(proj) == []


def test_find_root_plan_docs_finds_plan(tmp_path):
    proj = _make_proj(tmp_path)
    plan = tmp_path / "My Project Plan.md"
    plan.write_text("# Plan", encoding="utf-8")
    result = find_root_plan_docs(proj)
    assert len(result) == 1
    assert result[0].name == "My Project Plan.md"


def test_find_root_plan_docs_ignores_subdirs(tmp_path):
    proj = _make_proj(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "guide.md").write_text("x", encoding="utf-8")
    assert find_root_plan_docs(proj) == []


# ---------------------------------------------------------------------------
# is_indexed
# ---------------------------------------------------------------------------

def test_is_indexed_false(tmp_path):
    proj = _make_proj(tmp_path)
    assert is_indexed(proj) is False


def test_is_indexed_true(tmp_path):
    proj = _make_proj(tmp_path)
    proj.llm_index_path.mkdir()
    proj.index_md_path.write_text("# INDEX", encoding="utf-8")
    assert is_indexed(proj) is True


# ---------------------------------------------------------------------------
# session_brief — issue detection
# ---------------------------------------------------------------------------

def test_session_brief_blank_claude_flagged(tmp_path):
    proj = _make_proj(tmp_path)
    (tmp_path / "CLAUDE.md").write_text(_BLANK_CLAUDE, encoding="utf-8")
    brief = session_brief(proj)
    types = [i["type"] for i in brief["issues"]]
    assert "blank_claude_md" in types


def test_session_brief_not_indexed_flagged(tmp_path):
    proj = _make_proj(tmp_path)
    brief = session_brief(proj)
    types = [i["type"] for i in brief["issues"]]
    assert "not_indexed" in types


def test_session_brief_root_plan_doc_flagged(tmp_path):
    proj = _make_proj(tmp_path)
    (tmp_path / "Big Plan.md").write_text("# Plan", encoding="utf-8")
    brief = session_brief(proj)
    types = [i["type"] for i in brief["issues"]]
    assert "root_plan_docs" in types


def test_session_brief_stale_docs_flagged(tmp_path):
    proj = _make_proj(tmp_path)
    proj.llm_index_path.mkdir()
    flagged = {
        "api.md": {"status": "⚠ Review", "commits": {}, "first_flagged": "2026-01-01T00:00:00+00:00",
                   "last_checked": None, "affected_section": None, "reason": None, "patch_path": None}
    }
    (proj.llm_index_path / "flagged_docs.json").write_text(
        json.dumps(flagged), encoding="utf-8"
    )
    brief = session_brief(proj)
    types = [i["type"] for i in brief["issues"]]
    assert "stale_docs" in types


def test_session_brief_clean_project(tmp_path):
    proj = _make_proj(tmp_path)
    (tmp_path / "CLAUDE.md").write_text(_FILLED_CLAUDE, encoding="utf-8")
    proj.llm_index_path.mkdir()
    proj.index_md_path.write_text("# INDEX", encoding="utf-8")
    brief = session_brief(proj)
    assert brief["issues"] == []


# ---------------------------------------------------------------------------
# render_session_brief
# ---------------------------------------------------------------------------

def test_render_brief_clean_says_ready(tmp_path):
    proj = _make_proj(tmp_path)
    (tmp_path / "CLAUDE.md").write_text(_FILLED_CLAUDE, encoding="utf-8")
    proj.llm_index_path.mkdir()
    proj.index_md_path.write_text("# INDEX", encoding="utf-8")
    text = render_session_brief(proj)
    assert "Ready to work" in text


def test_render_brief_has_must_address_section(tmp_path):
    proj = _make_proj(tmp_path)
    (tmp_path / "CLAUDE.md").write_text(_BLANK_CLAUDE, encoding="utf-8")
    text = render_session_brief(proj)
    assert "Must address" in text
    assert "CLAUDE.md" in text


def test_render_brief_has_project_name(tmp_path):
    proj = _make_proj(tmp_path, name="MyProject")
    text = render_session_brief(proj)
    assert "MyProject" in text
