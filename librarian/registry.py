"""Load and validate the project registry from projects.toml."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


@dataclass
class ProjectConfig:
    name: str
    path: Path
    docs_dir: str
    index_file: str           # path to pre-existing manual index, relative to project root; "" if none
    rules_files: list[str]    # top-level files that hold session-critical rules
    watch: bool

    @property
    def docs_path(self) -> Path:
        return self.path / self.docs_dir

    @property
    def llm_index_path(self) -> Path:
        return self.path / ".llm_index"

    @property
    def index_db_path(self) -> Path:
        return self.llm_index_path / "index.db"

    @property
    def index_md_path(self) -> Path:
        return self.llm_index_path / "INDEX.md"

    @property
    def status_md_path(self) -> Path:
        return self.llm_index_path / "STATUS.md"


@dataclass
class Registry:
    projects: list[ProjectConfig] = field(default_factory=list)

    def get(self, name: str) -> ProjectConfig:
        for p in self.projects:
            if p.name == name:
                return p
        raise KeyError(f"Project '{name}' not found in registry")

    def names(self) -> list[str]:
        return [p.name for p in self.projects]


def load_registry(projects_toml: str | Path) -> Registry:
    path = Path(projects_toml)
    if not path.exists():
        raise FileNotFoundError(f"Projects config not found: {path}")

    with open(path, "rb") as f:
        raw = tomllib.load(f)

    projects = []
    for entry in raw.get("project", []):
        project_path = Path(entry["path"])
        if not project_path.exists():
            raise ValueError(f"Project path does not exist: {project_path}")
        if not project_path.is_dir():
            raise ValueError(f"Project path is not a directory: {project_path}")

        projects.append(ProjectConfig(
            name=entry["name"],
            path=project_path,
            docs_dir=entry.get("docs_dir", "docs"),
            index_file=entry.get("index_file", ""),
            rules_files=entry.get("rules_files", []),
            watch=entry.get("watch", True),
        ))

    return Registry(projects=projects)
