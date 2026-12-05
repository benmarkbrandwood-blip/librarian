"""Tests for registry.py — fully deterministic, no LLM or network."""

import pytest
import tempfile
from pathlib import Path

from librarian.registry import load_registry, ProjectConfig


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
