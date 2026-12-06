"""Scan plan docs for stage progress and extract open tasks (Phase 8)."""

from __future__ import annotations

import re
from pathlib import Path

from librarian.registry import ProjectConfig

# Matches: **Status:** Stage 2 — Dry run  (em-dash, en-dash, or plain hyphen)
_STATUS_RE = re.compile(r"\*\*Status:\*\*\s*Stage\s+(\d+)", re.IGNORECASE)

# Matches a Stage heading at ## or ### level: ## Stage 2 — Dry run
_STAGE_HEADING_RE = re.compile(
    r"^(#{2,3})\s+Stage\s+(\d+)\s*[—–-]?\s*(.*?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)

_UNCHECKED_RE = re.compile(r"^\s*[-*]\s+\[ \]\s*(.+)$", re.MULTILINE)
_CHECKED_RE = re.compile(r"^\s*[-*]\s+\[[xX]\]\s*(.+)$", re.MULTILINE)


# ---------------------------------------------------------------------------
# Low-level parsers
# ---------------------------------------------------------------------------

def _current_stage(content: str) -> int | None:
    """Return stage number from **Status:** Stage N line, or None."""
    m = _STATUS_RE.search(content)
    return int(m.group(1)) if m else None


def _stage_section(content: str, stage_num: int) -> str | None:
    """Return body text under ## Stage N, up to the next same-or-higher heading."""
    stage_pat = re.compile(
        rf"^(#{{2,3}})\s+Stage\s+{stage_num}\b",
        re.IGNORECASE | re.MULTILINE,
    )
    m = stage_pat.search(content)
    if not m:
        return None

    hashes = m.group(1)  # ## or ###
    body_start = m.end()

    # Next heading at same depth or higher
    next_re = re.compile(rf"^#{{1,{len(hashes)}}}\s", re.MULTILINE)
    nxt = next_re.search(content, body_start)
    body_end = nxt.start() if nxt else len(content)

    return content[body_start:body_end]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_open_tasks(doc_name: str, content: str) -> list[dict]:
    """Return unchecked items from the doc's current stage.

    Returns list of {doc, stage, task} dicts.
    Docs whose **Status:** does not match 'Stage N' are skipped.
    """
    stage_num = _current_stage(content)
    if stage_num is None:
        return []

    section = _stage_section(content, stage_num)
    if not section:
        return []

    return [
        {"doc": doc_name, "stage": stage_num, "task": m.group(1).strip()}
        for m in _UNCHECKED_RE.finditer(section)
    ]


def is_stage_complete(doc_name: str, content: str) -> dict | None:
    """Return completion info if all checkboxes in the current stage are ticked.

    Returns {doc, stage} or None.
    Stages with no checkboxes at all return None (not "complete").
    """
    stage_num = _current_stage(content)
    if stage_num is None:
        return None

    section = _stage_section(content, stage_num)
    if not section:
        return None

    unchecked = _UNCHECKED_RE.findall(section)
    checked = _CHECKED_RE.findall(section)

    if checked and not unchecked:
        return {"doc": doc_name, "stage": stage_num}
    return None


def scan_plan_docs(project: ProjectConfig) -> dict:
    """Scan all plan docs in a project for open tasks and completed stages.

    Returns:
        {
            "open_tasks":      [{doc, stage, task}, ...],
            "complete_stages": [{doc, stage}, ...],
        }
    """
    docs_path = project.docs_path
    if not docs_path.exists():
        return {"open_tasks": [], "complete_stages": []}

    open_tasks: list[dict] = []
    complete_stages: list[dict] = []

    for md_file in sorted(docs_path.rglob("*.md")):
        if "archive" in md_file.parts or md_file.name.startswith("_"):
            continue
        content = md_file.read_text(encoding="utf-8", errors="replace")
        if not _STATUS_RE.search(content):
            continue  # not a stage-tracked plan doc
        if re.search(r"\*\*Librarian type:\*\*\s*reference", content, re.IGNORECASE):
            continue  # reference/template docs are not active plans

        open_tasks.extend(get_open_tasks(md_file.name, content))
        done = is_stage_complete(md_file.name, content)
        if done:
            complete_stages.append(done)

    return {"open_tasks": open_tasks, "complete_stages": complete_stages}
