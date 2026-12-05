"""librarian CLI — entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from librarian.client import OllamaClient
from librarian.indexer import build_index
from librarian.registry import load_registry
from librarian.staleness import apply_patch, check_docs, draft_update, revert_patch
from librarian.watcher import install_hook, process_commit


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


def cmd_install_hooks(args: list[str]) -> None:
    """Install post-commit hooks into one or all monitored projects."""
    registry = load_registry(_DEFAULT_PROJECTS)

    if args and args[0] == "--all":
        targets = registry.projects
    elif args:
        targets = [registry.get(args[0])]
    else:
        print("Usage: librarian install-hooks <ProjectName> | --all")
        sys.exit(1)

    for proj in targets:
        try:
            hook_path = install_hook(proj, _LIBRARIAN_ROOT)
            print(f"  {proj.name}: hook installed at {hook_path}")
        except FileNotFoundError as e:
            print(f"  {proj.name}: SKIP — {e}")


def cmd_index(args: list[str]) -> None:
    """Scan and index projects.

    Usage:
      librarian index <ProjectName> [--annotate] [--reannotate] [--all]

    --annotate    write **Librarian type:** into docs that don't have it yet
    --reannotate  overwrite existing type annotations with fresh heuristics
    --all         index every project in projects.toml
    """
    annotate = "--annotate" in args
    reannotate = "--reannotate" in args
    do_all = "--all" in args
    names = [a for a in args if not a.startswith("--")]

    if not names and not do_all:
        print("Usage: librarian index <ProjectName> [--annotate] [--reannotate] [--all]")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))

    targets = registry.projects if do_all else [registry.get(names[0])]

    for proj in targets:
        print(f"Indexing {proj.name}…")
        index_path = build_index(proj, client, annotate=annotate, reannotate=reannotate)
        tokens = len(index_path.read_text(encoding="utf-8")) // 4
        print(f"  Done — {tokens} tokens: {index_path}")


def cmd_mcp_serve(args: list[str]) -> None:
    """Start the Librarian MCP server over stdio.

    Usage: librarian mcp-serve
    Add to Claude's MCP config as: {"command": "/path/to/.venv/bin/librarian-mcp"}
    """
    from librarian.mcp_server import main as mcp_main
    mcp_main()


def cmd_check_docs(args: list[str]) -> None:
    """Run LLM staleness check on ⚠ Review docs.

    Usage: librarian check-docs <ProjectName>
    """
    if not args:
        print("Usage: librarian check-docs <ProjectName>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))

    results = check_docs(proj, client)
    if not results:
        print(f"[librarian] {proj.name} — no ⚠ Review docs to check")
        return
    for r in results:
        section = r.get("section") or "unknown"
        reason = r.get("reason") or "—"
        print(f"  {r['doc_name']} — {r['status']} (section: {section}) — {reason}")


def cmd_draft_update(args: list[str]) -> None:
    """Produce an LLM-rewritten draft for a stale doc.

    Usage: librarian draft-update <ProjectName> <doc_name>
    """
    if len(args) < 2:
        print("Usage: librarian draft-update <ProjectName> <doc_name>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])
    doc_name = args[1]
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))

    proposed_path = draft_update(proj, client, doc_name)
    print(f"[librarian] Draft written: {proposed_path}")
    diff_path = proposed_path.with_suffix("").with_suffix(".diff")
    if diff_path.exists():
        print(f"[librarian] Diff: {diff_path}")


def cmd_apply_patch(args: list[str]) -> None:
    """Apply an LLM-proposed draft to the actual doc.

    Usage: librarian apply-patch <ProjectName> <doc_name>
    """
    if len(args) < 2:
        print("Usage: librarian apply-patch <ProjectName> <doc_name>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])
    doc_name = args[1]

    original_path = apply_patch(proj, doc_name)
    print(f"[librarian] Patch applied. Original backed up to: {original_path}")


def cmd_revert_patch(args: list[str]) -> None:
    """Revert an applied patch, restoring the original doc.

    Usage: librarian revert-patch <ProjectName> <doc_name>
    """
    if len(args) < 2:
        print("Usage: librarian revert-patch <ProjectName> <doc_name>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])
    doc_name = args[1]

    doc_path = revert_patch(proj, doc_name)
    print(f"[librarian] Reverted: {doc_path}")


def cmd_track_stages(args: list[str]) -> None:
    """Scan plan docs for open tasks and completed stages.

    Usage: librarian track-stages <ProjectName>
    """
    if not args:
        print("Usage: librarian track-stages <ProjectName>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])

    from librarian.stage_tracker import scan_plan_docs
    result = scan_plan_docs(proj)

    open_tasks = result["open_tasks"]
    complete_stages = result["complete_stages"]

    if not open_tasks and not complete_stages:
        print(f"[librarian] {proj.name} — no staged plan docs found")
        return

    if open_tasks:
        print(f"[librarian] {proj.name} — open tasks:")
        for task in open_tasks:
            print(f"  Stage {task['stage']} ({task['doc']}): {task['task']}")

    if complete_stages:
        print(f"[librarian] {proj.name} — stages ready to advance:")
        for item in complete_stages:
            print(f"  {item['doc']} — Stage {item['stage']} complete")


def cmd_post_commit(args: list[str]) -> None:
    """Called by the git post-commit hook: librarian post-commit <project> <hash>."""
    if len(args) < 2:
        print("Usage: librarian post-commit <ProjectName> <commit_hash>")
        sys.exit(1)

    project_name, commit_hash = args[0], args[1]
    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(project_name)
    entry = process_commit(proj, commit_hash)

    stale = entry.get("stale_docs", {})
    if stale:
        print(f"[librarian] {project_name} — {len(stale)} doc(s) flagged ⚠: {', '.join(stale)}")
    else:
        print(f"[librarian] {project_name} — no stale docs detected")


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print("Usage: librarian <command> [args]")
        print("Commands: status, install-hooks, index, post-commit, check-docs, draft-update, apply-patch, revert-patch, track-stages")
        sys.exit(1)

    command = args[0]
    rest = args[1:]

    commands = {
        "status": cmd_status,
        "install-hooks": cmd_install_hooks,
        "index": cmd_index,
        "post-commit": cmd_post_commit,
        "check-docs": cmd_check_docs,
        "draft-update": cmd_draft_update,
        "apply-patch": cmd_apply_patch,
        "revert-patch": cmd_revert_patch,
        "mcp-serve": cmd_mcp_serve,
        "track-stages": cmd_track_stages,
    }

    if command in commands:
        commands[command](rest)
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
