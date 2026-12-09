"""LLM-assisted doc staleness detection (Phase 5)."""

from __future__ import annotations

import difflib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from librarian.client import OllamaClient
from librarian.registry import ProjectConfig

_PATCHES_DIR = "patches"

_ACTIVE_STATUSES = {"⚠ Review", "⚠⚠ Likely stale"}


def is_active_flag(entry: dict) -> bool:
    """True if the entry represents a currently-open staleness issue."""
    return entry.get("status") in _ACTIVE_STATUSES


# ---------------------------------------------------------------------------
# flagged_docs.json — source of truth for stale state
# ---------------------------------------------------------------------------

def load_flagged_docs(project: ProjectConfig) -> dict:
    """Load flagged_docs.json from .llm_index/. Returns {} if absent."""
    path = project.llm_index_path / "flagged_docs.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_flagged_docs(project: ProjectConfig, flagged: dict) -> None:
    project.llm_index_path.mkdir(exist_ok=True)
    path = project.llm_index_path / "flagged_docs.json"
    path.write_text(json.dumps(flagged, indent=2, ensure_ascii=False), encoding="utf-8")


def flag_doc(project: ProjectConfig, doc_name: str, commit_hash: str, files: list[str]) -> None:
    """Mark doc_name as ⚠ Review in flagged_docs.json.

    If the doc is already flagged, adds the new commit to its record.
    Does not downgrade a doc already at ⚠⚠ Likely stale.
    """
    flagged = load_flagged_docs(project)
    now = datetime.now(timezone.utc).isoformat()

    if doc_name not in flagged:
        flagged[doc_name] = {
            "status": "⚠ Review",
            "commits": {},
            "first_flagged": now,
            "last_checked": None,
            "affected_section": None,
            "reason": None,
            "patch_path": None,
        }

    existing_status = flagged[doc_name].get("status")
    if existing_status == "reviewed_ok":
        # New commit after a clean review — reopen and start fresh
        flagged[doc_name]["status"] = "⚠ Review"
        flagged[doc_name]["commits"] = {}
    elif existing_status != "⚠⚠ Likely stale":
        flagged[doc_name]["status"] = "⚠ Review"

    flagged[doc_name]["commits"][commit_hash] = files
    save_flagged_docs(project, flagged)


# ---------------------------------------------------------------------------
# Git helpers
# ---------------------------------------------------------------------------

def get_diff_for_files(project: ProjectConfig, commit_hash: str, files: list[str]) -> str:
    """Return git show output for specific files in a commit, capped at 8000 chars."""
    result = subprocess.run(
        ["git", "show", commit_hash, "--", *files],
        cwd=project.path,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return ""
    return result.stdout[:8000]


# ---------------------------------------------------------------------------
# LLM staleness check
# ---------------------------------------------------------------------------

def check_doc(
    client: OllamaClient,
    doc_name: str,
    doc_content: str,
    diff: str,
) -> tuple[bool, str, str]:
    """Ask LLM whether a doc needs updating given a diff.

    Returns (is_stale, affected_section, reason).
    """
    prompt = (
        "You are reviewing whether a documentation file needs updating after a code change.\n\n"
        f"Doc: {doc_name}\n"
        f"Doc content:\n---\n{doc_content[:4000]}\n---\n\n"
        f"Git diff:\n---\n{diff[:3000]}\n---\n\n"
        "Does any part of this doc need to be updated based on these code changes?\n\n"
        "Answer in exactly this format (no other text):\n"
        "STATUS: NO_UPDATE\n"
        "SECTION: unknown\n"
        "REASON: <one sentence>\n\n"
        "Or:\n"
        "STATUS: LIKELY_STALE\n"
        "SECTION: <most affected heading, e.g. '## Schema'>\n"
        "REASON: <one sentence explaining what changed>"
    )
    response = client.chat(prompt, temperature=0.0, max_tokens=256)

    is_stale = bool(re.search(r"^STATUS:\s*LIKELY_STALE\b", response, re.M))

    section = "unknown"
    m = re.search(r"SECTION:\s*(.+)", response)
    if m:
        section = m.group(1).strip()

    reason = ""
    m = re.search(r"REASON:\s*(.+)", response)
    if m:
        reason = m.group(1).strip()

    return is_stale, section, reason


def check_docs(project: ProjectConfig, client: OllamaClient) -> list[dict]:
    """For each ⚠ Review doc, run LLM comparison. Upgrade to ⚠⚠ Likely stale if mismatch.

    Returns list of {doc_name, status, section, reason} for each doc checked.
    """
    flagged = load_flagged_docs(project)
    results = []
    now = datetime.now(timezone.utc).isoformat()

    for doc_name, flag_data in list(flagged.items()):
        if flag_data.get("status") != "⚠ Review":
            continue

        doc_path = project.docs_path / doc_name
        if not doc_path.exists():
            continue
        doc_content = doc_path.read_text(encoding="utf-8", errors="replace")

        # Collect diffs from all commits that flagged this doc
        diff_parts = []
        for commit_hash, files in flag_data.get("commits", {}).items():
            if files:
                diff = get_diff_for_files(project, commit_hash, files)
                if diff:
                    diff_parts.append(diff)

        combined_diff = "\n\n".join(diff_parts)
        if not combined_diff:
            continue

        is_stale, section, reason = check_doc(client, doc_name, doc_content, combined_diff)

        if is_stale:
            flagged[doc_name]["status"] = "⚠⚠ Likely stale"
            flagged[doc_name]["affected_section"] = section
            flagged[doc_name]["reason"] = reason
            new_status = "⚠⚠ Likely stale"
        else:
            # Preserve audit trail: record the OK verdict with its evidence
            # so the next commit that touches mapped files re-opens the flag.
            flagged[doc_name].update({
                "status": "reviewed_ok",
                "reviewed_at": now,
                "reviewed_commits": list(flag_data.get("commits", {}).keys()),
                "commits": {},
            })
            new_status = "reviewed_ok"

        results.append({
            "doc_name": doc_name,
            "status": new_status,
            "section": section,
            "reason": reason,
        })

    save_flagged_docs(project, flagged)
    return results


# ---------------------------------------------------------------------------
# Draft update — LLM rewrites the doc
# ---------------------------------------------------------------------------

def draft_update(project: ProjectConfig, client: OllamaClient, doc_name: str) -> Path:
    """Produce a proposed rewrite of doc_name in .llm_index/patches/.

    Returns the path to the .proposed.md file.
    """
    flagged = load_flagged_docs(project)
    if doc_name not in flagged:
        raise FileNotFoundError(f"{doc_name} is not flagged — run check-docs first")

    doc_path = project.docs_path / doc_name
    if not doc_path.exists():
        raise FileNotFoundError(f"Doc not found: {doc_path}")

    doc_content = doc_path.read_text(encoding="utf-8", errors="replace")
    flag_data = flagged[doc_name]

    diff_parts = []
    for commit_hash, files in flag_data.get("commits", {}).items():
        if files:
            diff = get_diff_for_files(project, commit_hash, files)
            if diff:
                diff_parts.append(diff)
    combined_diff = "\n\n".join(diff_parts)

    prompt = (
        "You are updating technical documentation to match new code.\n\n"
        f"Doc: {doc_name}\n"
        f"Current content:\n---\n{doc_content[:5000]}\n---\n\n"
        f"Git diff that triggered the flag:\n---\n{combined_diff[:3000]}\n---\n\n"
        "Rewrite the doc to accurately reflect the current code. "
        "Keep the same structure, style, and voice. Only change what needs updating. "
        "Output the complete updated document and nothing else."
    )

    proposed_text = client.chat(prompt, temperature=0.1, max_tokens=2000)
    # Strip a bare `---` separator that some models prepend
    proposed_text = proposed_text.strip()
    if proposed_text.startswith("---\n"):
        proposed_text = proposed_text[4:].lstrip("\n")

    patches_dir = project.llm_index_path / _PATCHES_DIR
    patches_dir.mkdir(exist_ok=True)

    stem = Path(doc_name).stem
    proposed_path = patches_dir / f"{stem}.proposed.md"
    diff_path = patches_dir / f"{stem}.diff"

    proposed_path.write_text(proposed_text, encoding="utf-8")

    diff_lines = list(difflib.unified_diff(
        doc_content.splitlines(keepends=True),
        proposed_text.splitlines(keepends=True),
        fromfile=f"a/{doc_name}",
        tofile=f"b/{doc_name}",
    ))
    diff_path.write_text("".join(diff_lines), encoding="utf-8")

    flagged[doc_name]["patch_path"] = str(proposed_path)
    save_flagged_docs(project, flagged)

    return proposed_path


# ---------------------------------------------------------------------------
# Apply / revert patch
# ---------------------------------------------------------------------------

def apply_patch(project: ProjectConfig, doc_name: str) -> Path:
    """Apply the proposed patch for doc_name, backing up the original.

    Returns the path of the .original.md backup.
    """
    flagged = load_flagged_docs(project)
    if doc_name not in flagged:
        raise FileNotFoundError(f"{doc_name} not in flagged docs")

    patch_path = flagged[doc_name].get("patch_path")
    if not patch_path:
        raise FileNotFoundError(f"No draft exists for {doc_name} — run draft-update first")

    proposed_path = Path(patch_path)
    if not proposed_path.exists():
        raise FileNotFoundError(f"Proposed patch not found: {proposed_path}")

    doc_path = project.docs_path / doc_name
    if not doc_path.exists():
        raise FileNotFoundError(f"Doc not found: {doc_path}")

    stem = Path(doc_name).stem
    patches_dir = project.llm_index_path / _PATCHES_DIR
    original_path = patches_dir / f"{stem}.original.md"
    original_path.write_text(doc_path.read_text(encoding="utf-8"), encoding="utf-8")

    doc_path.write_text(proposed_path.read_text(encoding="utf-8"), encoding="utf-8")

    flagged[doc_name]["status"] = "Applied"
    save_flagged_docs(project, flagged)

    return original_path


def revert_patch(project: ProjectConfig, doc_name: str) -> Path:
    """Revert an applied patch, restoring from .original.md backup.

    Returns the path of the restored doc.
    """
    stem = Path(doc_name).stem
    patches_dir = project.llm_index_path / _PATCHES_DIR
    original_path = patches_dir / f"{stem}.original.md"

    if not original_path.exists():
        raise FileNotFoundError(f"No backup found for {doc_name} — was apply-patch run first?")

    doc_path = project.docs_path / doc_name
    doc_path.write_text(original_path.read_text(encoding="utf-8"), encoding="utf-8")

    flagged = load_flagged_docs(project)
    if doc_name in flagged:
        flagged[doc_name]["status"] = "⚠⚠ Likely stale"
        save_flagged_docs(project, flagged)

    return doc_path
