"""Scan project docs, classify them, extract rules, and generate INDEX.md."""

from __future__ import annotations

import hashlib
import re
import sqlite3
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Literal

from librarian.client import OllamaClient
from librarian.doc_mapper import parse_index
from librarian.registry import ProjectConfig
from librarian.summariser import summarise_doc

DocType = Literal["skill", "plan", "reference"]

# Reads the explicit annotation written by --annotate
_TYPE_ANNOTATION = re.compile(
    r"^\*\*Librarian type:\*\*\s*(skill|plan|reference)", re.IGNORECASE | re.MULTILINE
)

# Headings that signal a rules/pitfalls section
_RULES_HEADINGS = re.compile(
    r"^#{1,4}\s+.*(known limitation|gotcha|warning|do not|pitfall|important note|caveat)",
    re.IGNORECASE,
)

# Headings that signal working protocols / good practices in rules_files
_PROTOCOL_HEADINGS = re.compile(
    r"^#{1,4}\s+.*(?:convention|best practice|good practice|protocol|workflow|how to|"
    r"first thing|working habit|working practice|hygiene|preference|architecture principle|"
    r"key code fact|key fact|working note|development setup)",
    re.IGNORECASE,
)

# Skill doc: numbered checkbox checklist OR numbered stage/step headings
_SKILL_CHECKLIST = re.compile(r"^\s*[-*]\s+\[[ x]\]", re.MULTILINE)
_SKILL_STAGES = re.compile(
    r"^#{2,3}\s+(?:Stage|Step|Phase)\s+\d+", re.IGNORECASE | re.MULTILINE
)

# Plan doc: has a **Status:** line AND stage headings with acceptance criteria
_PLAN_STATUS = re.compile(r"\*\*Status:\*\*", re.IGNORECASE)
_PLAN_ACCEPTANCE = re.compile(r"acceptance criteria", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Classification (no LLM)
# ---------------------------------------------------------------------------

def classify_doc(name: str, content: str) -> DocType:
    """Classify a doc as skill, plan, or reference.

    Reads the explicit **Librarian type:** annotation first (written by
    `librarian index --annotate`). Falls back to heuristics when absent.
    """
    m = _TYPE_ANNOTATION.search(content)
    if m:
        return m.group(1).lower()  # type: ignore[return-value]
    if _PLAN_STATUS.search(content) and (
        _PLAN_ACCEPTANCE.search(content) or _SKILL_STAGES.search(content)
    ):
        return "plan"
    if _SKILL_CHECKLIST.search(content) or _SKILL_STAGES.search(content):
        return "skill"
    return "reference"


def annotate_doc(path: Path, doc_type: DocType, *, overwrite: bool = False) -> bool:
    """Write **Librarian type:** into a doc after its first heading.

    Returns True if the file was modified, False if already annotated (and
    overwrite=False) or if no heading was found to anchor the annotation.
    """
    content = path.read_text(encoding="utf-8", errors="replace")

    if _TYPE_ANNOTATION.search(content):
        if not overwrite:
            return False
        # Remove existing annotation before re-inserting
        content = _TYPE_ANNOTATION.sub("", content).lstrip("\n")

    # Find first heading line to insert after
    lines = content.splitlines(keepends=True)
    insert_at = None
    for i, line in enumerate(lines):
        if line.startswith("#"):
            insert_at = i + 1
            break

    if insert_at is None:
        return False  # no heading — don't touch the file

    annotation = f"\n**Librarian type:** {doc_type}\n"
    lines.insert(insert_at, annotation)
    path.write_text("".join(lines), encoding="utf-8")
    return True


# ---------------------------------------------------------------------------
# Rules extraction (no LLM)
# ---------------------------------------------------------------------------

def extract_rules(name: str, content: str) -> list[dict]:
    """Extract rules/gotchas under known-pattern headings.

    Returns list of {rule_text, source_doc, section} dicts.
    rule_text is the paragraph(s) immediately following the heading, up to
    the next heading or 600 chars — whichever comes first.
    """
    rules = []
    lines = content.splitlines()
    i = 0
    while i < len(lines):
        if _RULES_HEADINGS.match(lines[i]):
            section = lines[i].lstrip("#").strip()
            # Collect body lines until next heading or blank run > 1
            body_lines = []
            j = i + 1
            blank_count = 0
            while j < len(lines):
                if lines[j].startswith("#"):
                    break
                if not lines[j].strip():
                    blank_count += 1
                    if blank_count > 1:
                        break
                else:
                    blank_count = 0
                    body_lines.append(lines[j])
                j += 1

            # Split body into individual bullet items or paragraphs
            body = "\n".join(body_lines).strip()
            if body:
                # Each markdown list item becomes its own rule
                items = re.split(r"\n(?=[-*]|\d+\.)", body)
                for item in items:
                    item = item.strip().lstrip("-* \t")
                    if len(item) > 8:  # skip trivially short fragments
                        rules.append({
                            "rule_text": item[:600],
                            "source_doc": name,
                            "section": section,
                        })
            i = j
        else:
            i += 1
    return rules


def extract_protocols(name: str, content: str) -> list[dict]:
    """Extract working protocols from positive-pattern headings.

    Used on rules_files (new-project-guide.md, memory.md, etc.) to populate
    the 'Working protocols' section in INDEX.md.
    Returns list of {heading, summary, source_doc} dicts.
    """
    protocols = []
    lines = content.splitlines()
    i = 0
    while i < len(lines):
        if _PROTOCOL_HEADINGS.match(lines[i]):
            heading = lines[i].lstrip("#").strip()
            body_lines = []
            j = i + 1
            while j < len(lines):
                if lines[j].startswith("#"):
                    break
                stripped = lines[j].strip()
                if stripped:
                    body_lines.append(stripped)
                    if len(body_lines) >= 3:  # first 3 non-blank lines
                        break
                j += 1
            summary = " ".join(body_lines)[:160].strip()
            if summary:
                protocols.append({
                    "heading": heading,
                    "summary": summary,
                    "source_doc": name,
                })
            i = j
        else:
            i += 1
    return protocols


# ---------------------------------------------------------------------------
# Git helpers
# ---------------------------------------------------------------------------

def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def get_recent_commits(project: ProjectConfig, days: int = 14) -> list[dict]:
    """Return commits from the last N days as list of {date, hash, summary}."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    raw = _git(project.path, "log", f"--since={since}", "--format=%H|%as|%s")
    commits = []
    for line in raw.splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            commits.append({"hash": parts[0][:7], "date": parts[1], "summary": parts[2]})
    return commits


def get_hotspot_files(project: ProjectConfig, n: int = 8) -> list[tuple[str, int]]:
    """Return the N most-committed files in the project as (path, commit_count)."""
    raw = _git(project.path, "log", "--name-only", "--format=")
    counts: dict[str, int] = {}
    for line in raw.splitlines():
        line = line.strip()
        if line:
            counts[line] = counts.get(line, 0) + 1
    return sorted(counts.items(), key=lambda x: -x[1])[:n]


# ---------------------------------------------------------------------------
# SQLite cache
# ---------------------------------------------------------------------------

def _init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(db_path)
    con.execute("""
        CREATE TABLE IF NOT EXISTS doc_summaries (
            path TEXT PRIMARY KEY,
            content_hash TEXT,
            doc_type TEXT,
            summary TEXT,
            updated_at TEXT
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_doc TEXT,
            section TEXT,
            rule_text TEXT,
            condensed TEXT,
            content_hash TEXT
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS doc_triggers (
            path TEXT PRIMARY KEY,
            content_hash TEXT,
            triggers TEXT,
            updated_at TEXT
        )
    """)
    con.commit()
    return con


def _file_hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()[:16]


def _get_cached_summary(con: sqlite3.Connection, path: str, content_hash: str) -> str | None:
    row = con.execute(
        "SELECT summary FROM doc_summaries WHERE path=? AND content_hash=?",
        (path, content_hash),
    ).fetchone()
    return row[0] if row else None


def _cache_summary(con: sqlite3.Connection, path: str, content_hash: str,
                   doc_type: str, summary: str) -> None:
    con.execute(
        "INSERT OR REPLACE INTO doc_summaries VALUES (?,?,?,?,?)",
        (path, content_hash, doc_type, summary,
         datetime.now(timezone.utc).isoformat()),
    )
    con.commit()


# ---------------------------------------------------------------------------
# INDEX.md rendering
# ---------------------------------------------------------------------------

_MAX_TOKENS = 3000  # ~chars / 4


def _token_estimate(text: str) -> int:
    return len(text) // 4


def _render_index(
    project: ProjectConfig,
    skill_docs: list[dict],
    plan_docs: list[dict],
    ref_docs: list[dict],
    rules: list[dict],
    protocols: list[dict],
    recent_commits: list[dict],
    hotspots: list[tuple[str, int]],
    file_to_docs: dict[str, list[str]],
    stale_flags: dict[str, str],
) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# {project.name} — Project Index",
        f"_Generated by Librarian. Last updated: {now}._",
        "_Do not edit directly — run `librarian index <project>` to regenerate._",
        "",
    ]

    # Rules and pitfalls
    lines += ["## Rules and pitfalls",
              "> Read this section every session. These constraints burn time when forgotten.",
              ""]
    if rules:
        lines.append("| Rule | Source | Section |")
        lines.append("|---|---|---|")
        for r in rules[:20]:  # cap at 20 to stay within token budget
            rule = r.get("condensed") or r["rule_text"]
            rule = rule.replace("|", "\\|").replace("\n", " ")[:120]
            lines.append(f"| {rule} | {r['source_doc']} | {r['section']} |")
    else:
        lines.append("_No rules extracted yet._")
    lines.append("")

    # Working protocols
    if protocols:
        lines += ["## Working protocols",
                  "> Conventions and practices specific to this project. Build this list over time.",
                  ""]
        lines.append("| Protocol | Source | Notes |")
        lines.append("|---|---|---|")
        for p in protocols[:15]:
            heading = p["heading"].replace("|", "\\|")[:80]
            summary = p["summary"].replace("|", "\\|").replace("\n", " ")[:100]
            lines.append(f"| {heading} | {p['source_doc']} | {summary} |")
        lines.append("")

    # Skill docs
    lines += ["## Skill documents",
              "> Step-by-step procedures for recurring tasks.",
              ""]
    if skill_docs:
        lines.append("| Doc | Summary | Key code paths |")
        lines.append("|---|---|---|")
        for d in skill_docs:
            paths = ", ".join(file_to_docs.get(d["name"], [d["name"]]))
            # get "Update when editing" from the inverse map
            triggers = [p for p, docs in file_to_docs.items() if d["name"] in docs]
            trigger_str = ", ".join(triggers[:3]) or "—"
            summary = (d.get("summary") or "").replace("|", "\\|")[:100]
            stale = " ⚠" if d["name"] in stale_flags else ""
            lines.append(f"| {d['name']}{stale} | {summary} | {trigger_str} |")
    else:
        lines.append("_None identified yet._")
    lines.append("")

    # Plan docs
    lines += ["## Plan documents",
              "> Active implementation plans. Read the relevant one before starting a feature.",
              ""]
    if plan_docs:
        lines.append("| Doc | Summary | Status |")
        lines.append("|---|---|---|")
        for d in plan_docs:
            summary = (d.get("summary") or "").replace("|", "\\|")[:100]
            stale = " ⚠" if d["name"] in stale_flags else ""
            status = d.get("status", "Active")
            lines.append(f"| {d['name']}{stale} | {summary} | {status} |")
    else:
        lines.append("_None identified yet._")
    lines.append("")

    # Reference docs
    lines += ["## Reference documents",
              "> Architecture, decisions, audit findings.",
              ""]
    if ref_docs:
        lines.append("| Doc | Summary | Update when editing |")
        lines.append("|---|---|---|")
        for d in ref_docs:
            triggers = [p for p, docs in file_to_docs.items() if d["name"] in docs]
            trigger_str = ", ".join(triggers[:2]) or "—"
            summary = (d.get("summary") or "").replace("|", "\\|")[:100]
            stale = " ⚠" if d["name"] in stale_flags else ""
            lines.append(f"| {d['name']}{stale} | {summary} | {trigger_str} |")
    else:
        lines.append("_None identified yet._")
    lines.append("")

    # Recent changes
    lines += ["## Recent changes (last 14 days)", ""]
    if recent_commits:
        lines.append("| Date | Hash | Summary | Stale docs |")
        lines.append("|---|---|---|---|")
        for c in recent_commits[:20]:
            lines.append(f"| {c['date']} | {c['hash']} | {c['summary'][:60]} | — |")
    else:
        lines.append("_No recent commits._")
    lines.append("")

    # Module hotspots
    if hotspots:
        lines += ["## Module hotspots",
                  "> Most frequently changed files — read their summaries before editing.",
                  ""]
        lines.append("| File | Commits | Docs that cover it |")
        lines.append("|---|---|---|")
        for path, count in hotspots:
            docs = file_to_docs.get(path, [])
            docs_str = ", ".join(docs[:3]) or "—"
            lines.append(f"| {path} | {count} | {docs_str} |")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Trigger extraction — ask Ollama which source files each doc covers
# ---------------------------------------------------------------------------

_TRIGGER_SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "node_modules",
    "build", "dist", ".llm_index", "docs",
}
_TRIGGER_SOURCE_EXTS = {
    ".py", ".js", ".ts", ".c", ".h", ".cpp", ".cc",
    ".go", ".rs", ".toml", ".yaml", ".yml", ".sh",
}
_TRIGGER_SYSTEM = (
    "You are a documentation analyst. "
    "Reply with file paths only. No explanation. No markdown."
)


def _get_cached_triggers(con: sqlite3.Connection, path: str, content_hash: str) -> str | None:
    row = con.execute(
        "SELECT triggers FROM doc_triggers WHERE path=? AND content_hash=?",
        (path, content_hash),
    ).fetchone()
    return row[0] if row else None


def _cache_triggers(con: sqlite3.Connection, path: str, content_hash: str, triggers: str) -> None:
    con.execute(
        "INSERT OR REPLACE INTO doc_triggers VALUES (?,?,?,?)",
        (path, content_hash, triggers, datetime.now(timezone.utc).isoformat()),
    )
    con.commit()


def _get_project_source_files(project: ProjectConfig, max_files: int = 80) -> list[str]:
    """Return relative paths of source code files, excluding docs and generated dirs."""
    files = []
    for path in sorted(project.path.rglob("*")):
        if not path.is_file() or path.suffix not in _TRIGGER_SOURCE_EXTS:
            continue
        parts = path.relative_to(project.path).parts
        if any(p.startswith(".") or p in _TRIGGER_SKIP_DIRS for p in parts):
            continue
        files.append(str(path.relative_to(project.path)))
    return files[:max_files]


def _ask_triggers(
    client: "OllamaClient",
    doc_name: str,
    content: str,
    source_files: list[str],
) -> list[str] | None:
    """Ask Ollama which source files a doc covers. Returns paths or None (keep (always))."""
    file_list = "\n".join(source_files)
    prompt = (
        f"Source files in this project:\n{file_list}\n\n"
        f"Documentation file: {doc_name}\n---\n{content[:2500]}\n---\n\n"
        "List only the source files from the list above that this documentation "
        "directly describes or covers. One path per line, exact match only.\n"
        "If no specific files apply (whole-project doc, process guide, etc.), "
        "reply with exactly: NONE"
    )
    response = client.chat(
        prompt, system=_TRIGGER_SYSTEM, temperature=0.0, max_tokens=200
    ).strip()

    if not response or response.upper() == "NONE":
        return None

    valid = set(source_files)
    result = []
    for line in response.splitlines():
        line = line.strip().lstrip("- `").rstrip("`")
        if line in valid and line not in result:
            result.append(line)
    return result or None


def _parse_docs_index_rows(docs_index: Path) -> dict[str, tuple[str, str]]:
    """Return {doc_name: (type, trigger)} for every row in _docs_index.md."""
    if not docs_index.exists():
        return {}
    rows: dict[str, tuple[str, str]] = {}
    for line in docs_index.read_text(encoding="utf-8").splitlines():
        m = re.match(
            r"^\|\s*([^\|]+\.md)\s*\|\s*([^\|]*?)\s*\|\s*([^\|]*?)\s*\|",
            line.strip(), re.IGNORECASE,
        )
        if m:
            rows[m.group(1).strip()] = (m.group(2).strip(), m.group(3).strip())
    return rows


def _update_trigger_in_index(docs_index: Path, doc_name: str, new_trigger: str) -> bool:
    """Replace (always) trigger for doc_name. Returns True if the file changed."""
    text = docs_index.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(\|\s*" + re.escape(doc_name) + r"\s*\|[^|]*\|)\s*\(always\)\s*(\|)",
        re.IGNORECASE,
    )
    new_text, count = pattern.subn(
        lambda m: f"{m.group(1)} {new_trigger} {m.group(2)}", text, count=1
    )
    if count:
        docs_index.write_text(new_text, encoding="utf-8")
    return bool(count)


def _extract_doc_triggers(
    project: ProjectConfig,
    client: "OllamaClient",
    docs_index: Path,
    md_files: list[Path],
    con: sqlite3.Connection,
) -> int:
    """For docs with (always) trigger, ask Ollama which source files they cover.

    Updates _docs_index.md in place. Returns count of rows updated.
    Only touches rows where the trigger is still exactly (always) — human-set
    entries and previously extracted entries are left alone.
    """
    rows = _parse_docs_index_rows(docs_index)
    source_files = _get_project_source_files(project)
    if not source_files:
        return 0

    updated = 0
    for md_file in md_files:
        name = md_file.name
        entry = rows.get(name)
        if not entry:
            continue
        _, trigger = entry
        if trigger.strip().lower() != "(always)":
            continue  # human-specified or already extracted — leave it

        content = md_file.read_text(encoding="utf-8", errors="replace")
        h = _file_hash(content)

        cached = _get_cached_triggers(con, str(md_file), h)
        if cached is not None:
            # "" means Ollama previously said NONE — keep (always), nothing to do
            if cached:
                if _update_trigger_in_index(docs_index, name, cached):
                    updated += 1
            continue

        print(f"  mapping triggers for {name}…", flush=True)
        paths = _ask_triggers(client, name, content, source_files)
        trigger_str = ", ".join(paths) if paths else ""
        _cache_triggers(con, str(md_file), h, trigger_str)

        if paths:
            if _update_trigger_in_index(docs_index, name, trigger_str):
                print(f"    → {trigger_str}", flush=True)
                updated += 1

    return updated


# ---------------------------------------------------------------------------
# _docs_index.md auto-registration (append-only — deleted files stay until
# a human removes them)
# ---------------------------------------------------------------------------

def _registered_doc_names(docs_index: Path) -> set[str]:
    """Return the set of doc filenames already listed in _docs_index.md."""
    if not docs_index.exists():
        return set()
    names: set[str] = set()
    for line in docs_index.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*([^\|]+\.md)\s*\|", line.strip(), re.IGNORECASE)
        if m:
            names.add(m.group(1).strip())
    return names


_DOCS_INDEX_NOTE = (
    "> **Claude sessions:** you may edit the \"Update when editing\" column directly.\n"
    "> Replace `(always)` with the specific source file(s) a doc covers\n"
    "> (e.g. `src/router.py`) so Librarian can flag it stale when those files change.\n"
    "> Keep `(always)` if the doc should be re-read every session regardless.\n"
    "\n"
)


def _ensure_docs_index(docs_index: Path, project_name: str) -> None:
    """Create _docs_index.md with its header table if it doesn't exist."""
    if docs_index.exists():
        return
    docs_index.write_text(
        f"# {project_name} — Docs Index\n\n"
        + _DOCS_INDEX_NOTE
        + "| Doc | Type | Update when editing |\n"
        "|---|---|---|\n",
        encoding="utf-8",
    )


def _inject_docs_index_note(docs_index: Path) -> None:
    """Add the Claude-session instruction note if it isn't already present."""
    text = docs_index.read_text(encoding="utf-8")
    if "Claude sessions" in text:
        return
    # Insert after the first heading line
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("#"):
            lines.insert(i + 1, "\n" + _DOCS_INDEX_NOTE)
            break
    docs_index.write_text("".join(lines), encoding="utf-8")


def _auto_register_new_docs(
    docs_index: Path,
    md_files: list[Path],
    project_name: str,
) -> list[str]:
    """Append rows for any md_files not already in _docs_index.md.

    Returns the list of filenames that were added.
    """
    _ensure_docs_index(docs_index, project_name)
    _inject_docs_index_note(docs_index)
    registered = _registered_doc_names(docs_index)

    new_rows: list[tuple[str, str]] = []
    for md_file in md_files:
        name = md_file.name
        if name not in registered:
            content = md_file.read_text(encoding="utf-8", errors="replace")
            doc_type = classify_doc(name, content)
            new_rows.append((name, doc_type))

    if new_rows:
        existing = docs_index.read_text(encoding="utf-8")
        lines_to_add = "".join(
            f"| {name} | {doc_type} | (always) |\n"
            for name, doc_type in new_rows
        )
        # Guarantee a newline before the new rows
        separator = "" if existing.endswith("\n") else "\n"
        docs_index.write_text(existing + separator + lines_to_add, encoding="utf-8")

    return [name for name, _ in new_rows]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _extract_plan_status(content: str) -> str:
    """Pull the **Status:** value from a plan doc."""
    m = re.search(r"\*\*Status:\*\*\s*(.+)", content)
    return m.group(1).strip() if m else "Active"


def build_index(
    project: ProjectConfig,
    client: OllamaClient,
    *,
    annotate: bool = False,
    reannotate: bool = False,
) -> Path:
    """Scan docs, generate summaries, write INDEX.md. Returns the INDEX.md path.

    annotate=True  — write **Librarian type:** into docs that don't have it yet
    reannotate=True — overwrite existing type annotations with fresh heuristics
    """
    project.llm_index_path.mkdir(exist_ok=True)
    con = _init_db(project.index_db_path)

    docs_path = project.docs_path
    if not docs_path.exists():
        raise FileNotFoundError(f"docs_dir not found: {docs_path}")

    # Load file→doc dependency map from pre-existing index
    file_to_docs: dict[str, list[str]] = {}
    if project.index_file:
        file_to_docs = parse_index(project.path / project.index_file)

    # Scan markdown files
    md_files = sorted(
        f for f in docs_path.rglob("*.md")
        if "archive" not in f.parts and not f.name.startswith("_")
    )

    # Auto-register any doc not yet in _docs_index.md
    docs_index_path = docs_path / "_docs_index.md"
    added = _auto_register_new_docs(docs_index_path, md_files, project.name)
    for name in added:
        print(f"  auto-registered {name} in docs/_docs_index.md", flush=True)

    # Also scan top-level rules_files (CLAUDE.md, memory.md etc.) for rules,
    # but do NOT classify/summarise them as project docs
    annotated_count = 0
    skill_docs, plan_docs, ref_docs = [], [], []
    all_rules: list[dict] = []

    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8", errors="replace")
        name = md_file.name
        h = _file_hash(content)
        doc_type = classify_doc(name, content)

        # Write type annotation into the doc if requested
        if annotate or reannotate:
            modified = annotate_doc(md_file, doc_type, overwrite=reannotate)
            if modified:
                annotated_count += 1
                # Re-read content so the hash reflects the new annotation
                content = md_file.read_text(encoding="utf-8", errors="replace")
                h = _file_hash(content)

        # Try cache first; only call LLM on changed/new files
        summary = _get_cached_summary(con, str(md_file), h)
        if summary is None:
            print(f"  summarising {name}…", flush=True)
            summary = summarise_doc(client, name, content, file_path=md_file)
            _cache_summary(con, str(md_file), h, doc_type, summary)

        entry = {"name": name, "path": md_file, "summary": summary, "doc_type": doc_type}

        if doc_type == "skill":
            skill_docs.append(entry)
        elif doc_type == "plan":
            entry["status"] = _extract_plan_status(content)
            plan_docs.append(entry)
        else:
            ref_docs.append(entry)

        # Rules extraction (no LLM)
        rules = extract_rules(name, content)
        all_rules.extend(rules)

    # Rules and protocols from explicit rules_files (CLAUDE.md, memory.md, etc.)
    all_protocols: list[dict] = []
    for rules_file in project.rules_files:
        rf_path = project.path / rules_file
        if rf_path.exists():
            content = rf_path.read_text(encoding="utf-8", errors="replace")
            all_rules.extend(extract_rules(rf_path.name, content))
            all_protocols.extend(extract_protocols(rf_path.name, content))

    # Scan Python source files (AST docstring extraction — no LLM)
    from librarian.py_indexer import extract_py_docstrings, scan_py_files
    py_files = scan_py_files(project.path)
    source_indexed = 0
    for py_file in py_files:
        content = py_file.read_text(encoding="utf-8", errors="replace")
        h = _file_hash(content)
        if _get_cached_summary(con, str(py_file), h) is None:
            summary = extract_py_docstrings(py_file)
            if summary:
                _cache_summary(con, str(py_file), h, "source", summary)
                source_indexed += 1
    if source_indexed:
        print(f"  indexed {source_indexed} Python source file(s)", flush=True)

    # Deduplicate rules by rule_text prefix
    seen: set[str] = set()
    unique_rules = []
    for r in all_rules:
        key = r["rule_text"][:60]
        if key not in seen:
            seen.add(key)
            unique_rules.append(r)

    # Map (always) triggers to specific source files via LLM
    triggers_updated = _extract_doc_triggers(
        project, client, docs_index_path, md_files, con
    )

    # LLM-review flagged docs — clears flags for docs that are already correct
    from librarian.staleness import check_docs as _check_docs
    from librarian.watcher import _regenerate_status_md
    checked = _check_docs(project, client)
    _regenerate_status_md(project)
    for result in checked:
        if result["status"] == "cleared":
            print(f"  cleared stale flag for {result['doc_name']} — doc still correct", flush=True)
        elif result["status"] == "⚠⚠ Likely stale":
            print(f"  ⚠⚠ {result['doc_name']} likely stale — {result['reason']}", flush=True)

    # Reload file→doc map after trigger extraction may have updated _docs_index.md
    file_to_docs = parse_index(docs_index_path)

    # Stale flags from latest STATUS.md
    stale_flags = _read_stale_flags(project)

    # Git data
    recent_commits = get_recent_commits(project)
    hotspots = get_hotspot_files(project)

    # Render and write INDEX.md
    index_text = _render_index(
        project, skill_docs, plan_docs, ref_docs,
        unique_rules, all_protocols, recent_commits, hotspots,
        file_to_docs, stale_flags,
    )

    project.index_md_path.write_text(index_text, encoding="utf-8")
    con.close()
    if annotated_count:
        print(f"  annotated {annotated_count} doc(s) with **Librarian type:**")
    if triggers_updated:
        print(f"  mapped triggers for {triggers_updated} doc(s) in docs/_docs_index.md")
    return project.index_md_path


def _read_stale_flags(project: ProjectConfig) -> dict[str, str]:
    """Read active (non-reviewed_ok) doc stale statuses from flagged_docs.json."""
    from librarian.staleness import is_active_flag, load_flagged_docs
    flagged = load_flagged_docs(project)
    return {doc: data["status"] for doc, data in flagged.items() if is_active_flag(data)}
