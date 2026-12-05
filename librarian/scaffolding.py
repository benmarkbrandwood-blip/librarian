"""Project scaffolding — create standard doc structure for a new project."""

from __future__ import annotations

import importlib.resources
import shutil
from pathlib import Path

from librarian.registry import ProjectConfig


_TEMPLATES_PKG = "librarian.templates"

# Files that go into docs/
_DOCS_FILES = ["project-guide.md", "staged_implementation.md"]

# Files that go into the repo root
_ROOT_FILES = ["CLAUDE.md"]

# Content for the docs index stub
_DOCS_INDEX_CONTENT = """\
# {project_name} — Docs Index

| Doc | Type | Update when editing |
|---|---|---|
| project-guide.md | reference | (always) |
| staged_implementation.md | skill | (always) |
"""

_GITIGNORE_ADDITIONS = """\
# Librarian generated index
.llm_index/

# Common build outputs and local state
__pycache__/
*.pyc
*.pyo
.venv/
venv/
env/
build/
dist/
*.egg-info/

# Secrets and local config
.env
*.local
credentials*
secrets*
"""


def _read_template(filename: str) -> str:
    """Read a template file from the installed package."""
    ref = importlib.resources.files(_TEMPLATES_PKG) / filename
    return ref.read_text(encoding="utf-8")


def _render_template(content: str, project_name: str) -> str:
    return content.replace("{{project_name}}", project_name)


def scaffold_plan(project_path: Path, docs_dir: str = "docs") -> dict:
    """Return a dry-run plan: lists files to create and files to skip.

    Returns:
        {
            "to_create": [(dest_path, template_name), ...],
            "to_skip":   [(dest_path, reason), ...],
        }
    """
    docs_path = project_path / docs_dir
    to_create: list[tuple[Path, str]] = []
    to_skip: list[tuple[Path, str]] = []

    # docs/ directory files
    for filename in _DOCS_FILES:
        dest = docs_path / filename
        if dest.exists():
            to_skip.append((dest, "already exists"))
        else:
            to_create.append((dest, filename))

    # docs/_docs_index.md
    index_dest = docs_path / "_docs_index.md"
    if index_dest.exists():
        to_skip.append((index_dest, "already exists"))
    else:
        to_create.append((index_dest, "_docs_index.md"))

    # CLAUDE.md at root
    claude_dest = project_path / "CLAUDE.md"
    if claude_dest.exists():
        to_skip.append((claude_dest, "already exists"))
    else:
        to_create.append((claude_dest, "CLAUDE.md"))

    # .gitignore additions (always offered, never overwrite — append only)
    gitignore_dest = project_path / ".gitignore"
    if gitignore_dest.exists():
        to_skip.append((gitignore_dest, "already exists — will append Librarian entries if missing"))
    else:
        to_create.append((gitignore_dest, ".gitignore"))

    return {"to_create": to_create, "to_skip": to_skip}


def apply_scaffold(
    project_path: Path,
    project_name: str,
    docs_dir: str = "docs",
) -> dict:
    """Create the standard project structure.

    Does NOT overwrite existing files. Returns the same plan dict
    as scaffold_plan(), plus a "created" list of paths actually written.
    """
    docs_path = project_path / docs_dir
    docs_path.mkdir(parents=True, exist_ok=True)

    plan = scaffold_plan(project_path, docs_dir)
    created: list[Path] = []

    for dest, template_name in plan["to_create"]:
        dest.parent.mkdir(parents=True, exist_ok=True)

        if template_name == "_docs_index.md":
            dest.write_text(
                _DOCS_INDEX_CONTENT.format(project_name=project_name),
                encoding="utf-8",
            )
        elif template_name == ".gitignore":
            dest.write_text(_GITIGNORE_ADDITIONS, encoding="utf-8")
        else:
            content = _render_template(
                _read_template(template_name), project_name
            )
            dest.write_text(content, encoding="utf-8")

        created.append(dest)

    # For .gitignore that already exists, append Librarian's entries if missing
    gitignore_path = project_path / ".gitignore"
    if gitignore_path.exists() and gitignore_path not in created:
        existing = gitignore_path.read_text(encoding="utf-8")
        if ".llm_index/" not in existing:
            with open(gitignore_path, "a", encoding="utf-8") as f:
                f.write("\n# Librarian generated index\n.llm_index/\n")

    plan["created"] = created
    return plan
