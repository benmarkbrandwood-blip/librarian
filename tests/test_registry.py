"""Tests for registry.py — fully deterministic, no LLM or network."""

import pytest
import tempfile
from pathlib import Path

from librarian.registry import load_registry, register_project, unregister_project, ProjectConfig


def _write_toml(path: Path, content: str) -> None:
    path.write_text(content)


def test_load_registry_basic(fixture_project_path, tmp_path):
    toml_path = tmp_path / "projects.toml"
    _write_toml(toml_path, f"""
[[project]]
name = "SampleProject"
path = "{fixture_project_path}"
docs_dir = "docs"
index_file = "docs/_docs_index.md"
rules_files = []
watch = true
""")
    registry = load_registry(toml_path)
    assert registry.names() == ["SampleProject"]
    proj = registry.get("SampleProject")
    assert proj.name == "SampleProject"
    assert proj.path == fixture_project_path
    assert proj.docs_path == fixture_project_path / "docs"
    assert proj.llm_index_path == fixture_project_path / ".llm_index"


def test_load_registry_derived_paths(fixture_project_path, tmp_path):
    toml_path = tmp_path / "projects.toml"
    _write_toml(toml_path, f"""
[[project]]
name = "SampleProject"
path = "{fixture_project_path}"
""")
    proj = load_registry(toml_path).get("SampleProject")
    assert proj.index_md_path == fixture_project_path / ".llm_index" / "INDEX.md"
    assert proj.status_md_path == fixture_project_path / ".llm_index" / "STATUS.md"
    assert proj.index_db_path == fixture_project_path / ".llm_index" / "index.db"


def test_load_registry_defaults(fixture_project_path, tmp_path):
    toml_path = tmp_path / "projects.toml"
    _write_toml(toml_path, f"""
[[project]]
name = "SampleProject"
path = "{fixture_project_path}"
""")
    proj = load_registry(toml_path).get("SampleProject")
    assert proj.docs_dir == "docs"
    assert proj.index_file == ""
    assert proj.rules_files == []
    assert proj.watch is True


def test_load_registry_multiple_projects(fixture_project_path, tmp_path):
    toml_path = tmp_path / "projects.toml"
    _write_toml(toml_path, f"""
[[project]]
name = "Alpha"
path = "{fixture_project_path}"

[[project]]
name = "Beta"
path = "{fixture_project_path}"
""")
    registry = load_registry(toml_path)
    assert registry.names() == ["Alpha", "Beta"]


def test_load_registry_missing_config(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_registry(tmp_path / "nonexistent.toml")


def test_load_registry_missing_project_path(tmp_path):
    toml_path = tmp_path / "projects.toml"
    _write_toml(toml_path, """
[[project]]
name = "Ghost"
path = "/nonexistent/path/that/does/not/exist"
""")
    with pytest.raises(ValueError, match="does not exist"):
        load_registry(toml_path)


# ---------------------------------------------------------------------------
# register_project
# ---------------------------------------------------------------------------

def test_register_project_creates_file(tmp_path):
    toml_path = tmp_path / "projects.toml"
    register_project(toml_path, "Alpha", tmp_path)
    assert toml_path.exists()
    content = toml_path.read_text(encoding="utf-8")
    assert 'name = "Alpha"' in content
    assert f'path = "{tmp_path}"' in content
    assert 'docs_dir = "docs"' in content
    assert 'watch = true' in content


def test_register_project_appends_to_existing(tmp_path, fixture_project_path):
    toml_path = tmp_path / "projects.toml"
    toml_path.write_text(
        f'[[project]]\nname = "Existing"\npath = "{fixture_project_path}"\n',
        encoding="utf-8",
    )
    register_project(toml_path, "NewProj", tmp_path)
    content = toml_path.read_text(encoding="utf-8")
    assert 'name = "Existing"' in content
    assert 'name = "NewProj"' in content


def test_register_project_raises_on_duplicate(tmp_path):
    toml_path = tmp_path / "projects.toml"
    register_project(toml_path, "Alpha", tmp_path)
    with pytest.raises(ValueError, match="already registered"):
        register_project(toml_path, "Alpha", tmp_path)


def test_register_project_custom_docs_dir(tmp_path):
    toml_path = tmp_path / "projects.toml"
    register_project(toml_path, "MyProj", tmp_path, docs_dir="documentation")
    content = toml_path.read_text(encoding="utf-8")
    assert 'docs_dir = "documentation"' in content


def test_register_project_written_toml_is_valid(tmp_path, fixture_project_path):
    toml_path = tmp_path / "projects.toml"
    register_project(toml_path, "ValidProj", fixture_project_path)
    # Should parse back cleanly via load_registry
    registry = load_registry(toml_path)
    assert "ValidProj" in registry.names()


def test_register_project_creates_parent_dirs(tmp_path):
    toml_path = tmp_path / "nested" / "config" / "projects.toml"
    register_project(toml_path, "Alpha", tmp_path)
    assert toml_path.exists()


# ---------------------------------------------------------------------------
# unregister_project
# ---------------------------------------------------------------------------

def test_unregister_project_removes_block(tmp_path, fixture_project_path):
    toml_path = tmp_path / "projects.toml"
    register_project(toml_path, "Alpha", fixture_project_path)
    register_project(toml_path, "Beta", fixture_project_path)
    unregister_project(toml_path, "Alpha")
    content = toml_path.read_text(encoding="utf-8")
    assert 'name = "Alpha"' not in content
    assert 'name = "Beta"' in content


def test_unregister_project_toml_stays_valid(tmp_path, fixture_project_path):
    toml_path = tmp_path / "projects.toml"
    register_project(toml_path, "Alpha", fixture_project_path)
    register_project(toml_path, "Beta", fixture_project_path)
    unregister_project(toml_path, "Alpha")
    registry = load_registry(toml_path)
    assert registry.names() == ["Beta"]


def test_unregister_project_last_entry(tmp_path, fixture_project_path):
    toml_path = tmp_path / "projects.toml"
    register_project(toml_path, "OnlyOne", fixture_project_path)
    unregister_project(toml_path, "OnlyOne")
    content = toml_path.read_text(encoding="utf-8")
    assert 'name = "OnlyOne"' not in content


def test_unregister_project_raises_if_not_found(tmp_path, fixture_project_path):
    toml_path = tmp_path / "projects.toml"
    register_project(toml_path, "Alpha", fixture_project_path)
    with pytest.raises(ValueError, match="not found"):
        unregister_project(toml_path, "Ghost")


def test_get_unknown_project(fixture_project_path, tmp_path):
    toml_path = tmp_path / "projects.toml"
    _write_toml(toml_path, f"""
[[project]]
name = "SampleProject"
path = "{fixture_project_path}"
""")
    registry = load_registry(toml_path)
    with pytest.raises(KeyError, match="Unknown"):
        registry.get("Unknown")
