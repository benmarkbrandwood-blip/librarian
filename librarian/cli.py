"""librarian CLI — entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from librarian.client import OllamaClient
from librarian.registry import load_registry


_LIBRARIAN_ROOT = Path(__file__).parent.parent
_DEFAULT_PROJECTS = _LIBRARIAN_ROOT / "config" / "projects.toml"
_DEFAULT_CONFIG = _LIBRARIAN_ROOT / "config" / "librarian.toml"


def cmd_status(args: list[str]) -> None:
    """Print project count and Ollama availability."""
    registry = load_registry(_DEFAULT_PROJECTS)
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))

    ollama_ok = client.is_available()
    ollama_status = "OK" if ollama_ok else "UNAVAILABLE — run 'ollama serve'"

    print(f"Ollama: {ollama_status}")
    print(f"Projects: {len(registry.projects)}")
    for proj in registry.projects:
        watch = "watching" if proj.watch else "not watching"
        index_exists = "index exists" if proj.index_md_path.exists() else "not yet indexed"
        print(f"  {proj.name}  {proj.path}  [{watch}]  [{index_exists}]")


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print("Usage: librarian <command> [args]")
        print("Commands: status")
        sys.exit(1)

    command = args[0]
    rest = args[1:]

    if command == "status":
        cmd_status(rest)
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
