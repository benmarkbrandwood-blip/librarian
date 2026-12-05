"""Tests for stage_tracker.py — staged implementation plan scanning."""

from __future__ import annotations

from pathlib import Path

import pytest

from librarian.registry import ProjectConfig
from librarian.stage_tracker import (
    _STATUS_RE,
    get_open_tasks,
    is_stage_complete,
    scan_plan_docs,
)

FIXTURE_DOCS = Path(__file__).parent / "fixtures" / "sample_project" / "docs"


def _make_project(path: Path) -> ProjectConfig:
    return ProjectConfig(
        name="TestProject", path=path, docs_dir="docs",
        index_file="docs/_docs_index.md", rules_files=[], watch=True,
    )


# ---------------------------------------------------------------------------
# _STATUS_RE — regex against real fixture content
# ---------------------------------------------------------------------------

def test_status_re_matches_stage_line():
    content = "**Status:** Stage 2 — Dry run\n"
    m = _STATUS_RE.search(content)
    assert m is not None
    assert m.group(1) == "2"


def test_status_re_matches_stage_no_suffix():
    content = "**Status:** Stage 1\n"
    m = _STATUS_RE.search(content)
    assert m is not None
    assert m.group(1) == "1"


def test_status_re_no_match_non_stage_status():
    content = "**Status:** Design — not yet implemented\n"
    assert _STATUS_RE.search(content) is None


def test_status_re_case_insensitive():
    content = "**status:** stage 3 — something\n"
    m = _STATUS_RE.search(content)
    assert m is not None
    assert m.group(1) == "3"


# ---------------------------------------------------------------------------
# get_open_tasks — against fixture widget_rollout_plan.md
# ---------------------------------------------------------------------------

def test_get_open_tasks_fixture_stage2():
    content = (FIXTURE_DOCS / "widget_rollout_plan.md").read_text(encoding="utf-8")
    tasks = get_open_tasks("widget_rollout_plan.md", content)
    assert len(tasks) == 2
    assert all(t["stage"] == 2 for t in tasks)
    assert all(t["doc"] == "widget_rollout_plan.md" for t in tasks)
    task_texts = [t["task"] for t in tasks]
    assert any("Dry-run log" in t for t in task_texts)
    assert any("unhandled exceptions" in t for t in task_texts)


def test_get_open_tasks_no_status():
    content = "# Just a document\n\n- [ ] Some task\n"
    assert get_open_tasks("plain.md", content) == []


def test_get_open_tasks_stage_not_in_doc():
    # Status says Stage 5 but no ## Stage 5 heading
    content = "**Status:** Stage 5\n\n## Stage 1\n- [ ] Task A\n"
    assert get_open_tasks("bad.md", content) == []


def test_get_open_tasks_all_checked():
    content = (
        "**Status:** Stage 1\n\n"
        "## Stage 1 — Done\n\n"
        "- [x] Task A\n"
        "- [x] Task B\n"
    )
    assert get_open_tasks("done.md", content) == []


# ---------------------------------------------------------------------------
# is_stage_complete
# ---------------------------------------------------------------------------

def test_is_stage_complete_all_checked():
    content = (
        "**Status:** Stage 1\n\n"
        "## Stage 1 — Prototype\n\n"
        "- [x] Build it\n"
        "- [X] Test it\n"
    )
    result = is_stage_complete("plan.md", content)
    assert result == {"doc": "plan.md", "stage": 1}


def test_is_stage_complete_has_unchecked():
    content = (FIXTURE_DOCS / "widget_rollout_plan.md").read_text(encoding="utf-8")
    assert is_stage_complete("widget_rollout_plan.md", content) is None


def test_is_stage_complete_no_checkboxes_returns_none():
    # A stage with no checkboxes at all is NOT considered complete
    content = (
        "**Status:** Stage 2\n\n"
        "## Stage 2 — Design\n\n"
        "Just some prose, no checkboxes.\n"
    )
    assert is_stage_complete("design.md", content) is None


def test_is_stage_complete_no_status():
    content = "## Stage 1\n\n- [x] Done\n"
    assert is_stage_complete("no_status.md", content) is None


def test_is_stage_complete_mixed():
    content = (
        "**Status:** Stage 1\n\n"
        "## Stage 1\n\n"
        "- [x] Done\n"
        "- [ ] Not done\n"
    )
    assert is_stage_complete("mixed.md", content) is None


# ---------------------------------------------------------------------------
# scan_plan_docs — integration over fixture project
# ---------------------------------------------------------------------------

def test_scan_plan_docs_finds_open_tasks(fixture_project_path):
    proj = _make_project(fixture_project_path)
    result = scan_plan_docs(proj)
    assert "open_tasks" in result
    assert "complete_stages" in result
    # widget_rollout_plan.md Stage 2 should have 2 open tasks
    tasks = result["open_tasks"]
    assert len(tasks) == 2
    assert all(t["doc"] == "widget_rollout_plan.md" for t in tasks)


def test_scan_plan_docs_non_stage_docs_skipped(fixture_project_path):
    proj = _make_project(fixture_project_path)
    result = scan_plan_docs(proj)
    docs = {t["doc"] for t in result["open_tasks"]}
    assert "schema.md" not in docs
    assert "adding_a_widget.md" not in docs


def test_scan_plan_docs_no_complete_stages(fixture_project_path):
    # fixture Stage 2 is not complete (has unchecked items)
    proj = _make_project(fixture_project_path)
    result = scan_plan_docs(proj)
    assert result["complete_stages"] == []


def test_scan_plan_docs_empty_docs_dir(tmp_path):
    proj = ProjectConfig(
        name="Empty", path=tmp_path, docs_dir="docs",
        index_file=None, rules_files=[], watch=False,
    )
    result = scan_plan_docs(proj)
    assert result == {"open_tasks": [], "complete_stages": []}


def test_scan_plan_docs_complete_stage(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "plan.md").write_text(
        "**Status:** Stage 1\n\n"
        "## Stage 1 — Build\n\n"
        "- [x] Write code\n"
        "- [x] Run tests\n",
        encoding="utf-8",
    )
    proj = ProjectConfig(
        name="Proj", path=tmp_path, docs_dir="docs",
        index_file=None, rules_files=[], watch=False,
    )
    result = scan_plan_docs(proj)
    assert result["open_tasks"] == []
    assert result["complete_stages"] == [{"doc": "plan.md", "stage": 1}]
