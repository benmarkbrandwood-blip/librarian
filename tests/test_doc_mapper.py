"""Tests for doc_mapper.py — deterministic, no LLM or network."""

from pathlib import Path
import pytest

from librarian.doc_mapper import parse_index, find_stale_docs


# ---------------------------------------------------------------------------
# parse_index
# ---------------------------------------------------------------------------

def test_parse_index_basic(fixture_project_path):
    index = fixture_project_path / "docs" / "_docs_index.md"
    result = parse_index(index)
    # widget_store.py should map to two docs
    assert "src/feeds/widget_store.py" in result
    docs = result["src/feeds/widget_store.py"]
    assert "adding_a_widget.md" in docs
    assert "schema.md" in docs


def test_parse_index_trainer_maps_only_to_its_docs(fixture_project_path):
    index = fixture_project_path / "docs" / "_docs_index.md"
    result = parse_index(index)
    trainer_docs = result.get("src/models/widget_trainer.py", [])
    assert "adding_a_widget.md" in trainer_docs
    assert "rejected.md" in trainer_docs
    # schema.md does NOT list widget_trainer.py
    assert "schema.md" not in trainer_docs


def test_parse_index_missing_file():
    result = parse_index(Path("/nonexistent/path/_docs_index.md"))
    assert result == {}


def test_parse_index_no_update_column(tmp_path):
    # An index with no "Update when editing" column should return empty
    index = tmp_path / "_docs_index.md"
    index.write_text("| Doc | Purpose |\n|---|---|\n| foo.md | bar |\n")
    result = parse_index(index)
    assert result == {}


# ---------------------------------------------------------------------------
# find_stale_docs
# ---------------------------------------------------------------------------

def test_find_stale_docs_exact_match(fixture_project_path):
    index = fixture_project_path / "docs" / "_docs_index.md"
    file_to_docs = parse_index(index)
    stale = find_stale_docs(["src/feeds/widget_store.py"], file_to_docs)
    assert "adding_a_widget.md" in stale
    assert "schema.md" in stale
    assert "rejected.md" not in stale


def test_find_stale_docs_no_match(fixture_project_path):
    index = fixture_project_path / "docs" / "_docs_index.md"
    file_to_docs = parse_index(index)
    stale = find_stale_docs(["src/unrelated/something.py"], file_to_docs)
    assert stale == {}


def test_find_stale_docs_multiple_changed(fixture_project_path):
    index = fixture_project_path / "docs" / "_docs_index.md"
    file_to_docs = parse_index(index)
    stale = find_stale_docs(
        ["src/feeds/widget_store.py", "src/models/widget_trainer.py"],
        file_to_docs,
    )
    assert "adding_a_widget.md" in stale
    assert "schema.md" in stale
    assert "rejected.md" in stale
    # adding_a_widget.md triggered by both files
    assert len(stale["adding_a_widget.md"]) == 2


def test_find_stale_docs_suffix_match(fixture_project_path):
    # Git sometimes reports paths with a leading prefix
    index = fixture_project_path / "docs" / "_docs_index.md"
    file_to_docs = parse_index(index)
    stale = find_stale_docs(["some/prefix/src/feeds/widget_store.py"], file_to_docs)
    assert "schema.md" in stale
