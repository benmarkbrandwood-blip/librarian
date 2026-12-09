"""Librarian MCP server — exposes project index tools to Claude.

Start with: librarian mcp-serve
Or add to Claude's MCP config as:
  {"command": "/path/to/.venv/bin/librarian-mcp"}
"""

from __future__ import annotations

import asyncio
import re
import sqlite3
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from librarian.config import config_files as _config_files

_DEFAULT_PROJECTS, _DEFAULT_CONFIG = _config_files()

server = MCPServer(
    "Librarian",
    version="0.1.0",
    description="Project documentation index — read INDEX.md before each session",
)


def _registry():
    from librarian.registry import load_registry
    return load_registry(_DEFAULT_PROJECTS)


def _project(name: str):
    return _registry().get(name)  # raises KeyError if not found


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@server.tool(description=(
    "Call this FIRST at the start of every session for a project. "
    "Returns a prioritised brief: unfilled CLAUDE.md, missing index, unregistered plan docs, "
    "open implementation tasks, and stale docs — everything that needs attention before work begins. "
    "If this returns ⛔ items, address them before proceeding."
))
def session_start(project: str) -> str:
    try:
        proj = _project(project)
    except KeyError:
        return f"Unknown project '{project}'. Available: {', '.join(_registry().names())}"
    from librarian.startup import render_session_brief
    return render_session_brief(proj)


@server.tool(description=(
    "Returns a summary of all monitored projects: names, doc counts, stale counts, "
    "and when each index was last updated. Call this for a quick overview."
))
def index_status() -> str:
    from librarian.staleness import load_flagged_docs
    reg = _registry()
    lines = ["# Librarian — Index Status", ""]
    for proj in reg.projects:
        last_updated = "not indexed"
        if proj.index_md_path.exists():
            for line in proj.index_md_path.read_text(encoding="utf-8").splitlines()[:4]:
                m = re.search(r"Last updated: ([\d-]+ [\d:]+)", line)
                if m:
                    last_updated = m.group(1)
                    break

        flagged = load_flagged_docs(proj)
        likely_stale = sum(1 for d in flagged.values() if "⚠⚠" in d.get("status", ""))
        needs_review = sum(1 for d in flagged.values() if d.get("status") == "⚠ Review")

        lines.append(f"## {proj.name}")
        lines.append(f"- Index: {last_updated}")
        lines.append(f"- ⚠⚠ Likely stale: {likely_stale}")
        lines.append(f"- ⚠ Needs review: {needs_review}")
        lines.append("")
    return "\n".join(lines)


@server.tool(description=(
    "Returns the INDEX.md for a named project — rules, skill docs, plans, reference docs, "
    "and hotspots. Call session_start first, then read_index to load project context."
))
def read_index(project: str) -> str:
    try:
        proj = _project(project)
    except KeyError:
        return f"Unknown project '{project}'. Available: {', '.join(_registry().names())}"
    if not proj.index_md_path.exists():
        return f"No INDEX.md for '{project}'. Run: librarian index {project}"
    return proj.index_md_path.read_text(encoding="utf-8")


@server.tool(description=(
    "Returns the STATUS.md for a named project — open tasks, stale doc flags, and recent commits. "
    "Use after session_start for a deeper look at current project state."
))
def read_status(project: str) -> str:
    try:
        proj = _project(project)
    except KeyError:
        return f"Unknown project '{project}'. Available: {', '.join(_registry().names())}"
    if not proj.status_md_path.exists():
        return f"No STATUS.md for '{project}' yet — no commits have been processed."
    return proj.status_md_path.read_text(encoding="utf-8")


@server.tool(description=(
    "Returns the stored LLM summary for a specific file in a project. "
    "Faster than reading the whole file — use this to orient before opening a module."
))
def file_summary(project: str, path: str) -> str:
    try:
        proj = _project(project)
    except KeyError:
        return f"Unknown project '{project}'."
    if not proj.index_db_path.exists():
        return f"No index database for '{project}'. Run: librarian index {project}"
    con = sqlite3.connect(proj.index_db_path)
    row = con.execute(
        "SELECT summary, doc_type FROM doc_summaries WHERE path LIKE ?",
        (f"%{path}",),
    ).fetchone()
    con.close()
    if not row:
        return f"No summary found for '{path}' in '{project}'."
    summary, doc_type = row
    return f"**{path}** ({doc_type})\n\n{summary}"


@server.tool(description=(
    "Returns lines start..end (1-indexed, inclusive) from a file in a project. "
    "Use to read a specific function or section without loading the whole file."
))
def get_chunk(project: str, path: str, start: int, end: int) -> str:
    try:
        proj = _project(project)
    except KeyError:
        return f"Unknown project '{project}'."
    target = proj.path / path
    if not target.exists():
        return f"File not found: {path} in '{project}'"
    all_lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    chunk = all_lines[max(0, start - 1):end]
    if not chunk:
        return f"No lines {start}–{end} in {path} (file has {len(all_lines)} lines)"
    numbered = "\n".join(f"{start + i:4d}  {line}" for i, line in enumerate(chunk))
    return f"**{path}** lines {start}–{end}:\n```\n{numbered}\n```"


@server.tool(description=(
    "Keyword search over doc summaries in a project. "
    "Returns the top k docs whose summary or filename matches the query. "
    "Supports multi-word queries. Use to find which docs cover a topic."
))
def search(project: str, query: str, k: int = 5) -> str:
    try:
        proj = _project(project)
    except KeyError:
        return f"Unknown project '{project}'."
    if not proj.index_db_path.exists():
        return f"No index database for '{project}'. Run: librarian index {project}"

    words = re.findall(r"\w+", query.lower())
    if not words:
        return f"No results for '{query}' in '{project}'."

    con = sqlite3.connect(proj.index_db_path)
    rows = _fts_search(con, words, k) or _fallback_search(con, words, k)
    con.close()

    if not rows:
        return f"No results for '{query}' in '{project}'."
    lines = [f"# Search: '{query}' in {project}", ""]
    for path, doc_type, summary in rows:
        lines.append(f"## {Path(path).name} ({doc_type})")
        lines.append((summary or "")[:300])
        lines.append("")
    return "\n".join(lines)


def _fts_search(con: sqlite3.Connection, words: list[str], k: int):
    """Try FTS5 in-memory search. Returns None if FTS5 unavailable."""
    try:
        mem = sqlite3.connect(":memory:")
        mem.execute("CREATE VIRTUAL TABLE fts USING fts5(path, summary, doc_type)")
        all_rows = con.execute(
            "SELECT path, summary, doc_type FROM doc_summaries WHERE summary IS NOT NULL"
        ).fetchall()
        mem.executemany("INSERT INTO fts VALUES (?, ?, ?)", all_rows)
        match_expr = " OR ".join(words)
        result = mem.execute(
            "SELECT path, doc_type, summary FROM fts WHERE fts MATCH ? ORDER BY rank LIMIT ?",
            (match_expr, k),
        ).fetchall()
        mem.close()
        return result
    except (sqlite3.OperationalError, sqlite3.DatabaseError):
        return None


def _fallback_search(con: sqlite3.Connection, words: list[str], k: int):
    """Per-word LIKE fallback when FTS5 is unavailable."""
    # AND semantics: every word must appear in summary or path
    clauses = " AND ".join(
        ["(lower(summary) LIKE ? OR lower(path) LIKE ?)"] * len(words)
    )
    params = [v for w in words for v in (f"%{w}%", f"%{w}%")]
    return con.execute(
        f"SELECT path, doc_type, summary FROM doc_summaries WHERE {clauses} LIMIT ?",
        (*params, k),
    ).fetchall()


@server.tool(description=(
    "Triggers an LLM-assisted draft update for a stale doc in a project. "
    "The doc must already be flagged (⚠⚠ Likely stale) by check-docs. "
    "Returns the path to the .proposed.md file for review."
))
def draft_update_tool(project: str, doc: str) -> str:
    try:
        proj = _project(project)
    except KeyError:
        return f"Unknown project '{project}'."
    from librarian.staleness import load_flagged_docs, draft_update
    from librarian.client import OllamaClient
    flagged = load_flagged_docs(proj)
    if doc not in flagged:
        return f"'{doc}' is not flagged in '{project}'. Run: librarian check-docs {project}"
    if "⚠⚠" not in flagged[doc].get("status", ""):
        return f"'{doc}' is not marked Likely stale (status: {flagged[doc].get('status')}). Run check-docs first."
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))
    proposed_path = draft_update(proj, client, doc)
    return f"Draft written: {proposed_path}\nReview it, then run: librarian apply-patch {project} {doc}"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    asyncio.run(server.run_stdio_async())


if __name__ == "__main__":
    main()
