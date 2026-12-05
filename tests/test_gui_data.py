"""Tests for librarian/gui/data.py — pure data layer, no Kivy needed."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from librarian.gui.data import (
    activity_feed,
    doc_count,
    last_indexed,
    project_summary,
    stale_count,
)
from librarian.registry import ProjectConfig, Registry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_project(tmp_path: Path, name: str = "TestProj") -> ProjectConfig:
    return ProjectConfig(
        name=name,
        path=tmp_path,
        docs_dir="docs",
        index_file="",
        rules_files=[],
        watch=True,
    )


def _write_flagged(proj: ProjectConfig, docs: list[str]) -> None:
    proj.llm_index_path.mkdir(exist_ok=True)
    flagged = {
        d: {"status": "⚠ Review", "commits": {}, "first_flagged": "2026-01-01T00:00:00+00:00",
            "last_checked": None, "affected_section": None, "reason": None, "patch_path": None}
        for d in docs
    }
    (proj.llm_index_path / "flagged_docs.json").write_text(
        json.dumps(flagged), encoding="utf-8"
    )


def _write_pending(proj: ProjectConfig, entries: list[dict]) -> None:
    proj.llm_index_path.mkdir(exist_ok=True)
    lines = [json.dumps(e) for e in entries]
    (proj.llm_index_path / "pending_changes.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# stale_count
# ---------------------------------------------------------------------------

def test_stale_count_no_index_dir(tmp_path):
    proj = _make_project(tmp_path)
    assert stale_count(proj) == 0


def test_stale_count_empty_flagged(tmp_path):
    proj = _make_project(tmp_path)
    _write_flagged(proj, [])
    assert stale_count(proj) == 0


def test_stale_count_two_flagged(tmp_path):
    proj = _make_project(tmp_path)
    _write_flagged(proj, ["arch.md", "api.md"])
    assert stale_count(proj) == 2


# ---------------------------------------------------------------------------
# doc_count
# ---------------------------------------------------------------------------

def test_doc_count_no_docs_dir(tmp_path):
    proj = _make_project(tmp_path)
    assert doc_count(proj) == 0


def test_doc_count_some_docs(tmp_path):
    proj = _make_project(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "one.md").write_text("x", encoding="utf-8")
    (docs / "two.md").write_text("x", encoding="utf-8")
    (docs / "ignore.txt").write_text("x", encoding="utf-8")
    assert doc_count(proj) == 2


def test_doc_count_nested(tmp_path):
    proj = _make_project(tmp_path)
    docs = tmp_path / "docs"
    sub = docs / "sub"
    sub.mkdir(parents=True)
    (docs / "top.md").write_text("x", encoding="utf-8")
    (sub / "nested.md").write_text("x", encoding="utf-8")
    assert doc_count(proj) == 2


# ---------------------------------------------------------------------------
# last_indexed
# ---------------------------------------------------------------------------

def test_last_indexed_no_index(tmp_path):
    proj = _make_project(tmp_path)
    assert last_indexed(proj) is None


def test_last_indexed_returns_iso_string(tmp_path):
    proj = _make_project(tmp_path)
    proj.llm_index_path.mkdir()
    proj.index_md_path.write_text("# INDEX", encoding="utf-8")
    result = last_indexed(proj)
    assert result is not None
    assert "T" in result  # ISO 8601 format


# ---------------------------------------------------------------------------
# activity_feed
# ---------------------------------------------------------------------------

def test_activity_feed_empty_registry(tmp_path):
    registry = Registry(projects=[])
    assert activity_feed(registry) == []


def test_activity_feed_no_pending_files(tmp_path):
    proj = _make_project(tmp_path)
    registry = Registry(projects=[proj])
    assert activity_feed(registry) == []


def test_activity_feed_includes_project_name(tmp_path):
    proj = _make_project(tmp_path)
    _write_pending(proj, [
        {"commit": "abc1234", "timestamp": "2026-06-01T10:00:00+00:00",
         "changed_files": ["src/main.py"], "stale_docs": {}}
    ])
    registry = Registry(projects=[proj])
    feed = activity_feed(registry)
    assert len(feed) == 1
    assert feed[0]["project"] == "TestProj"
    assert feed[0]["commit"] == "abc1234"


def test_activity_feed_sorted_most_recent_first(tmp_path):
    proj = _make_project(tmp_path)
    _write_pending(proj, [
        {"commit": "aaa", "timestamp": "2026-01-01T00:00:00+00:00",
         "changed_files": [], "stale_docs": {}},
        {"commit": "bbb", "timestamp": "2026-06-01T00:00:00+00:00",
         "changed_files": [], "stale_docs": {}},
    ])
    registry = Registry(projects=[proj])
    feed = activity_feed(registry)
    assert feed[0]["commit"] == "bbb"
    assert feed[1]["commit"] == "aaa"


def test_activity_feed_merges_multiple_projects(tmp_path):
    p1 = _make_project(tmp_path / "p1", name="Alpha")
    p2 = _make_project(tmp_path / "p2", name="Beta")
    (tmp_path / "p1").mkdir()
    (tmp_path / "p2").mkdir()
    _write_pending(p1, [
        {"commit": "a1", "timestamp": "2026-03-01T00:00:00+00:00",
         "changed_files": [], "stale_docs": {}}
    ])
    _write_pending(p2, [
        {"commit": "b1", "timestamp": "2026-05-01T00:00:00+00:00",
         "changed_files": [], "stale_docs": {}}
    ])
    registry = Registry(projects=[p1, p2])
    feed = activity_feed(registry)
    assert len(feed) == 2
    assert feed[0]["project"] == "Beta"
    assert feed[1]["project"] == "Alpha"


def test_activity_feed_respects_limit(tmp_path):
    proj = _make_project(tmp_path)
    entries = [
        {"commit": f"c{i:03d}", "timestamp": f"2026-01-{i:02d}T00:00:00+00:00",
         "changed_files": [], "stale_docs": {}}
        for i in range(1, 26)
    ]
    _write_pending(proj, entries)
    registry = Registry(projects=[proj])
    assert len(activity_feed(registry, limit=5)) == 5
    assert len(activity_feed(registry, limit=20)) == 20


def test_activity_feed_skips_malformed_lines(tmp_path):
    proj = _make_project(tmp_path)
    proj.llm_index_path.mkdir()
    (proj.llm_index_path / "pending_changes.jsonl").write_text(
        '{"commit":"ok","timestamp":"2026-01-01T00:00:00+00:00","changed_files":[],"stale_docs":{}}\n'
        "not valid json\n"
        "\n",
        encoding="utf-8",
    )
    registry = Registry(projects=[proj])
    feed = activity_feed(registry)
    assert len(feed) == 1
    assert feed[0]["commit"] == "ok"


# ---------------------------------------------------------------------------
# project_summary
# ---------------------------------------------------------------------------

def test_project_summary_shape(tmp_path):
    proj = _make_project(tmp_path)
    summary = project_summary(proj)
    assert summary["name"] == "TestProj"
    assert summary["stale"] == 0
    assert summary["docs"] == 0
    assert summary["last_indexed"] is None
    assert summary["watching"] is True
