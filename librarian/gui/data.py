"""Pure data-access functions for the Librarian dashboard.

All functions are side-effect-free reads — no Kivy dependency — so they
can be unit-tested in a headless environment.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from librarian.registry import ProjectConfig, Registry
from librarian.staleness import is_active_flag, load_flagged_docs


def stale_count(proj: ProjectConfig) -> int:
    """Number of docs currently flagged ⚠ or ⚠⚠ (excludes reviewed_ok)."""
    return sum(1 for v in load_flagged_docs(proj).values() if is_active_flag(v))


def reviewed_ok_count(proj: ProjectConfig) -> int:
    """Number of docs that passed LLM review and are waiting for a new commit."""
    return sum(
        1 for v in load_flagged_docs(proj).values()
        if v.get("status") == "reviewed_ok"
    )


def doc_count(proj: ProjectConfig) -> int:
    """Number of .md files in the project's docs directory."""
    if not proj.docs_path.exists():
        return 0
    return sum(1 for p in proj.docs_path.rglob("*.md"))


def last_indexed(proj: ProjectConfig) -> str | None:
    """ISO timestamp of when INDEX.md was last written, or None."""
    index = proj.index_md_path
    if not index.exists():
        return None
    mtime = index.stat().st_mtime
    return datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()


def activity_feed(registry: Registry, limit: int = 20) -> list[dict]:
    """Merge-sorted activity entries from all projects, most recent first.

    Each entry is the raw pending_changes.jsonl dict plus a "project" key.
    """
    all_entries: list[dict] = []

    for proj in registry.projects:
        pending = proj.llm_index_path / "pending_changes.jsonl"
        if not pending.exists():
            continue
        for line in pending.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            entry["project"] = proj.name
            all_entries.append(entry)

    all_entries.sort(key=lambda e: e.get("timestamp", ""), reverse=True)
    return all_entries[:limit]


def project_summary(proj: ProjectConfig) -> dict:
    """Convenience bundle of counts for a single project card."""
    return {
        "name": proj.name,
        "path": str(proj.path),
        "stale": stale_count(proj),
        "reviewed_ok": reviewed_ok_count(proj),
        "docs": doc_count(proj),
        "last_indexed": last_indexed(proj),
        "watching": proj.watch,
    }
