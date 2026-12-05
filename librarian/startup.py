"""Session-start health checks — surfaces what needs attention before Claude begins work."""

from __future__ import annotations

from pathlib import Path

from librarian.registry import ProjectConfig


# ---------------------------------------------------------------------------
# Detectors (pure, testable)
# ---------------------------------------------------------------------------

def count_blank_placeholders(claude_md_path: Path) -> int:
    """Count unfilled <!-- --> placeholder comments in CLAUDE.md."""
    if not claude_md_path.exists():
        return 0
    return claude_md_path.read_text(encoding="utf-8").count("<!-- ")


def find_root_plan_docs(proj: ProjectConfig) -> list[Path]:
    """Find .md files at project root that aren't in docs/ and aren't standard files."""
    _STANDARD = {"CLAUDE.md", "README.md", "CHANGELOG.md", "LICENSE.md"}
    return [
        p for p in proj.path.glob("*.md")
        if p.name not in _STANDARD
    ]


def is_indexed(proj: ProjectConfig) -> bool:
    return proj.index_md_path.exists()


# ---------------------------------------------------------------------------
# Brief builder
# ---------------------------------------------------------------------------

def session_brief(proj: ProjectConfig) -> dict:
    """Return a structured brief of what needs attention at session start.

    Returns:
        {
            "issues": [{"type": str, "severity": "high"|"medium", "message": str}, ...],
            "open_tasks": [...],
            "complete_stages": [...],
            "stale_docs": {...},
        }
    """
    issues: list[dict] = []

    # 1. Blank CLAUDE.md
    blank = count_blank_placeholders(proj.path / "CLAUDE.md")
    if blank > 0:
        root_docs = find_root_plan_docs(proj)
        hint = ""
        if root_docs:
            hint = f" (plan doc at root: {', '.join(p.name for p in root_docs)})"
        issues.append({
            "type": "blank_claude_md",
            "severity": "high",
            "message": f"CLAUDE.md has {blank} unfilled placeholder section(s).{hint} "
                       f"Fill it in before starting work.",
        })

    # 2. Not indexed
    if not is_indexed(proj):
        issues.append({
            "type": "not_indexed",
            "severity": "high",
            "message": f"LLM-generated index not found (.llm_index/INDEX.md — different from "
                       f"docs/_docs_index.md which is the docs table). "
                       f"Run: librarian index {proj.name}",
        })

    # 3. Root-level plan docs outside docs/
    root_docs = find_root_plan_docs(proj)
    if root_docs:
        names = ", ".join(p.name for p in root_docs)
        issues.append({
            "type": "root_plan_docs",
            "severity": "medium",
            "message": f"Plan doc(s) found at project root (not in docs/ or _docs_index.md): "
                       f"{names}. Move to docs/ and register in _docs_index.md.",
        })

    # 4. Stale docs
    from librarian.staleness import load_flagged_docs
    flagged = load_flagged_docs(proj)
    if flagged:
        likely = [d for d, v in flagged.items() if "⚠⚠" in v.get("status", "")]
        review = [d for d, v in flagged.items() if v.get("status") == "⚠ Review"]
        parts = []
        if likely:
            parts.append(f"{len(likely)} likely stale (⚠⚠): {', '.join(likely)}")
        if review:
            parts.append(f"{len(review)} needs review (⚠): {', '.join(review)}")
        issues.append({
            "type": "stale_docs",
            "severity": "medium",
            "message": "Stale docs: " + "; ".join(parts),
        })

    # 5. Open tasks from staged implementation
    from librarian.stage_tracker import scan_plan_docs
    stage_data = scan_plan_docs(proj)

    return {
        "issues": issues,
        "open_tasks": stage_data["open_tasks"],
        "complete_stages": stage_data["complete_stages"],
        "stale_docs": flagged,
    }


def render_session_brief(proj: ProjectConfig) -> str:
    """Render a session brief as a markdown string suitable for the MCP tool."""
    brief = session_brief(proj)
    issues = brief["issues"]
    open_tasks = brief["open_tasks"]
    complete_stages = brief["complete_stages"]

    lines = [f"# {proj.name} — Session Brief", ""]

    if not issues and not open_tasks and not complete_stages:
        lines.append("No issues. Ready to work.")
        return "\n".join(lines)

    high = [i for i in issues if i["severity"] == "high"]
    medium = [i for i in issues if i["severity"] == "medium"]

    if high:
        lines.append("## ⛔ Must address before starting")
        lines.append("")
        for i, item in enumerate(high, 1):
            lines.append(f"{i}. {item['message']}")
        lines.append("")

    if medium:
        lines.append("## ⚠ Worth noting")
        lines.append("")
        for i, item in enumerate(medium, 1):
            lines.append(f"{i}. {item['message']}")
        lines.append("")

    if open_tasks:
        lines.append("## Open tasks")
        lines.append("")
        for task in open_tasks:
            lines.append(f"- [ ] **{task['doc']}** (Stage {task['stage']}): {task['task']}")
        lines.append("")

    if complete_stages:
        lines.append("## Stages ready to advance")
        lines.append("")
        for item in complete_stages:
            lines.append(f"- {item['doc']} — Stage {item['stage']} complete")
        lines.append("")

    return "\n".join(lines)
