"""
Tests for indexer.py.

Deterministic tests (classification, rules, git helpers): no LLM.
Integration test (build_index): calls real Ollama — pytest -m integration.
"""

from pathlib import Path
from unittest.mock import MagicMock
import pytest

from librarian.indexer import (
    classify_doc,
    extract_rules,
    extract_protocols,
    build_index,
    _render_index,
    _token_estimate,
    _auto_register_new_docs,
    _registered_doc_names,
)
from librarian.registry import ProjectConfig

FIXTURE_DOCS = Path(__file__).parent / "fixtures" / "sample_project" / "docs"


# ---------------------------------------------------------------------------
# classify_doc
# ---------------------------------------------------------------------------

def test_classify_skill_by_checklist():
    content = (FIXTURE_DOCS / "adding_a_widget.md").read_text()
    assert classify_doc("adding_a_widget.md", content) == "skill"


def test_classify_plan_by_status_and_stages():
    content = (FIXTURE_DOCS / "widget_rollout_plan.md").read_text()
    assert classify_doc("widget_rollout_plan.md", content) == "plan"


def test_classify_reference_plain():
    content = (FIXTURE_DOCS / "schema.md").read_text()
    assert classify_doc("schema.md", content) == "reference"


def test_classify_skill_stage_headings():
    content = "## Stage 1 — Prototype\nDo things.\n## Stage 2 — Deploy\nDo more."
    assert classify_doc("test.md", content) == "skill"


def test_classify_plan_needs_both_markers():
    # Status alone (no stage headings, no "acceptance criteria" phrase) is not plan
    content = "**Status:** Active\n\nSome text with no stages and no milestone gates."
    assert classify_doc("test.md", content) != "plan"


# ---------------------------------------------------------------------------
# extract_rules
# ---------------------------------------------------------------------------

def test_extract_rules_finds_known_limitations():
    content = (FIXTURE_DOCS / "adding_a_widget.md").read_text()
    rules = extract_rules("adding_a_widget.md", content)
    assert len(rules) >= 1
    texts = [r["rule_text"] for r in rules]
    assert any("dry-run" in t.lower() or "5-year" in t.lower() for t in texts)


def test_extract_rules_source_doc_set():
    content = "## Known limitations\n\n- Do not skip this step\n- Always verify first\n"
    rules = extract_rules("test.md", content)
    assert all(r["source_doc"] == "test.md" for r in rules)


def test_extract_rules_section_captured():
    content = "## Gotchas\n\n- Watch out for X\n"
    rules = extract_rules("test.md", content)
    assert len(rules) >= 1
    assert "Gotchas" in rules[0]["section"]


def test_extract_rules_no_headings_returns_empty():
    content = "# My Doc\n\nThis is just normal content with no warnings.\n"
    rules = extract_rules("test.md", content)
    assert rules == []


def test_extract_rules_deduplication_in_build(fixture_project_path):
    """Identical rules from different docs should be deduped in build_index output."""
    from unittest.mock import MagicMock
    proj = ProjectConfig(
        name="TestProject", path=fixture_project_path, docs_dir="docs",
        index_file="docs/_docs_index.md", rules_files=[], watch=True,
    )
    # Add a second doc with the EXACT same warning text (copy-paste between docs)
    dup_doc = fixture_project_path / "docs" / "also_warns.md"
    dup_doc.write_text("## Known limitations\n\n- Always dry-run before writing: `--dry-run` flag prevents DB writes\n")
    mock_client = MagicMock()
    mock_client.chat.return_value = "Summary."
    index_path = build_index(proj, mock_client)
    text = index_path.read_text()
    # The duplicated rule text should appear in the table once, not twice
    assert text.count("--dry-run") == 1


# ---------------------------------------------------------------------------
# INDEX.md rendering (mocked summaries — tests structure, not content)
# ---------------------------------------------------------------------------

def _make_project(path: Path) -> ProjectConfig:
    return ProjectConfig(
        name="TestProject", path=path, docs_dir="docs",
        index_file="docs/_docs_index.md", rules_files=[], watch=True,
    )


def test_render_index_has_all_sections(fixture_project_path):
    proj = _make_project(fixture_project_path)
    mock_client = MagicMock()
    mock_client.chat.return_value = "A short mock summary."
    index_path = build_index(proj, mock_client)
    text = index_path.read_text()
    assert "## Rules and pitfalls" in text
    assert "## Skill documents" in text
    assert "## Plan documents" in text
    assert "## Reference documents" in text
    assert "## Recent changes" in text


def test_render_index_under_token_budget(fixture_project_path):
    proj = _make_project(fixture_project_path)
    mock_client = MagicMock()
    mock_client.chat.return_value = "A short mock summary."
    index_path = build_index(proj, mock_client)
    tokens = _token_estimate(index_path.read_text())
    assert tokens < 3000, f"INDEX.md too large: {tokens} tokens"


def test_render_index_skill_doc_appears(fixture_project_path):
    proj = _make_project(fixture_project_path)
    mock_client = MagicMock()
    mock_client.chat.return_value = "A short mock summary."
    index_path = build_index(proj, mock_client)
    assert "adding_a_widget.md" in index_path.read_text()


def test_render_index_plan_doc_appears(fixture_project_path):
    proj = _make_project(fixture_project_path)
    mock_client = MagicMock()
    mock_client.chat.return_value = "A short mock summary."
    index_path = build_index(proj, mock_client)
    assert "widget_rollout_plan.md" in index_path.read_text()


def test_render_index_caches_summaries(fixture_project_path):
    """Second run should not call the LLM again for unchanged files."""
    proj = _make_project(fixture_project_path)
    mock_client = MagicMock()
    mock_client.chat.return_value = "Cached summary."
    build_index(proj, mock_client)
    first_call_count = mock_client.chat.call_count
    mock_client.chat.reset_mock()
    build_index(proj, mock_client)
    assert mock_client.chat.call_count == 0, (
        f"Expected 0 LLM calls on second run (all cached), got {mock_client.chat.call_count}"
    )


def test_render_index_resummaries_changed_file(fixture_project_path):
    """Changing a doc's content should trigger one new LLM call for that doc."""
    proj = _make_project(fixture_project_path)
    mock_client = MagicMock()
    mock_client.chat.return_value = "Summary v1."
    build_index(proj, mock_client)
    mock_client.chat.reset_mock()

    # Modify one doc
    target = fixture_project_path / "docs" / "schema.md"
    target.write_text(target.read_text() + "\n## New section\nNew content.\n")
    build_index(proj, mock_client)
    assert mock_client.chat.call_count == 1


# ---------------------------------------------------------------------------
# extract_protocols
# ---------------------------------------------------------------------------

def test_extract_protocols_finds_convention_heading():
    content = """\
# My Guide

## Working conventions
Always commit on a clean branch.
Run tests before merging.

## Other stuff
Nothing special here.
"""
    protocols = extract_protocols("guide.md", content)
    assert len(protocols) == 1
    assert "Working conventions" in protocols[0]["heading"]
    assert "clean branch" in protocols[0]["summary"]


def test_extract_protocols_finds_best_practice_heading():
    content = """\
# Dev Notes

## Best practices for memory allocation
Measure heap before and after each init.

## Normal section
Routine content.
"""
    protocols = extract_protocols("notes.md", content)
    assert any("Best practices" in p["heading"] for p in protocols)


def test_extract_protocols_empty_when_no_matching_headings():
    content = """\
# Schema Reference

## Tables
widget_id INTEGER PRIMARY KEY.

## Indexes
CREATE INDEX ...
"""
    protocols = extract_protocols("schema.md", content)
    assert protocols == []


def test_extract_protocols_source_doc_set():
    content = "## Good practices\nUse dependency injection.\n"
    protocols = extract_protocols("my_guide.md", content)
    assert protocols[0]["source_doc"] == "my_guide.md"


def test_render_index_includes_protocols_section(fixture_project_path):
    """When rules_files has a protocol-pattern heading, section appears in INDEX.md."""
    guide = fixture_project_path / "protocols.md"
    guide.write_text("# Project Guide\n\n## Working conventions\nAlways dry-run before commit.\n")
    proj = ProjectConfig(
        name="TestProject", path=fixture_project_path, docs_dir="docs",
        index_file="docs/_docs_index.md", rules_files=["protocols.md"], watch=True,
    )
    mock_client = MagicMock()
    mock_client.chat.return_value = "A short mock summary."
    index_path = build_index(proj, mock_client)
    text = index_path.read_text()
    assert "## Working protocols" in text
    assert "Working conventions" in text


# ---------------------------------------------------------------------------
# Integration test — real Ollama
# ---------------------------------------------------------------------------

@pytest.mark.integration
def test_integration_index_stock():
    """Full integration: index the real Stock project and check acceptance criteria."""
    from librarian.registry import load_registry
    from librarian.client import OllamaClient
    from pathlib import Path

    root = Path(__file__).parent.parent
    registry = load_registry(root / "config" / "projects.toml")

    try:
        proj = registry.get("Stock")
    except KeyError:
        pytest.skip("Stock not in projects.toml")

    client = OllamaClient(config_path=str(root / "config" / "librarian.toml"))
    if not client.is_available():
        pytest.skip("Ollama not running")

    index_path = build_index(proj, client)
    text = index_path.read_text()
    tokens = _token_estimate(text)

    # Acceptance criteria from phases.md Phase 3
    assert tokens < 3000, f"INDEX.md too large: {tokens} tokens"
    assert "adding_a_new_stock.md" in text
    assert "Buying_stock.md" in text
    assert "execution_implementation_report.md" in text
    assert "Fable_audit_findings.md" in text
    assert "improvement_plan.md" in text

    # adding_a_new_stock.md must be in skill section
    skill_section = text.split("## Plan documents")[0]
    assert "adding_a_new_stock.md" in skill_section

    # Rules section must exist and have at least one rule
    assert "## Rules and pitfalls" in text
    rules_section = text.split("## Skill documents")[0]
    assert "|" in rules_section  # has a table row


# ---------------------------------------------------------------------------
# _auto_register_new_docs
# ---------------------------------------------------------------------------

def test_auto_register_adds_new_doc(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    docs_index = docs / "_docs_index.md"
    docs_index.write_text(
        "# Test — Docs Index\n\n"
        "| Doc | Type | Update when editing |\n"
        "|---|---|\n"
        "| existing.md | reference | — |\n",
        encoding="utf-8",
    )
    new_doc = docs / "research_findings.md"
    new_doc.write_text("# Research\n\nSome findings.", encoding="utf-8")

    added = _auto_register_new_docs(docs_index, [new_doc], "Test")

    assert added == ["research_findings.md"]
    content = docs_index.read_text(encoding="utf-8")
    assert "research_findings.md" in content
    assert "existing.md" in content  # original row preserved


def test_auto_register_skips_already_registered(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    docs_index = docs / "_docs_index.md"
    docs_index.write_text(
        "# Test — Docs Index\n\n"
        "| Doc | Type | Update when editing |\n"
        "|---|---|---|\n"
        "| plan.md | plan | (always) |\n",
        encoding="utf-8",
    )
    plan_doc = docs / "plan.md"
    plan_doc.write_text("# Plan\n\n**Status:** Stage 1\n", encoding="utf-8")

    added = _auto_register_new_docs(docs_index, [plan_doc], "Test")

    assert added == []
    # Row count unchanged
    rows = [l for l in docs_index.read_text().splitlines() if l.startswith("| plan.md")]
    assert len(rows) == 1


def test_auto_register_creates_index_if_missing(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    docs_index = docs / "_docs_index.md"
    new_doc = docs / "guide.md"
    new_doc.write_text("# Guide\n\nSome steps.\n- [ ] step one\n", encoding="utf-8")

    added = _auto_register_new_docs(docs_index, [new_doc], "MyProj")

    assert docs_index.exists()
    content = docs_index.read_text(encoding="utf-8")
    assert "MyProj" in content
    assert "guide.md" in content
    assert added == ["guide.md"]


def test_auto_register_classifies_plan_correctly(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    docs_index = docs / "_docs_index.md"
    plan_doc = docs / "plan-feature.md"
    plan_doc.write_text(
        "# Plan\n\n**Status:** Stage 1\n\n## Acceptance criteria\nMust pass.\n",
        encoding="utf-8",
    )

    _auto_register_new_docs(docs_index, [plan_doc], "Test")

    content = docs_index.read_text(encoding="utf-8")
    assert "| plan-feature.md | plan |" in content
