"""
Manual integration test: does the LLM rewrite schema.md correctly after a code change?

Run from the project root:
    .venv/bin/python scripts/test_llm_rewrite.py
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from librarian.client import OllamaClient
from librarian.registry import ProjectConfig
from librarian.staleness import (
    check_docs,
    draft_update,
    flag_doc,
    load_flagged_docs,
)

FIXTURE = Path(__file__).parent.parent / "tests" / "fixtures" / "sample_project"
CONFIG = Path(__file__).parent.parent / "config" / "librarian.toml"

WIDGET_STORE_V2 = '''\
# widget_store.py — revised schema
# Added: category TEXT column, retired: value REAL (now named score)
# Added: last_seen TIMESTAMP column

WIDGETS = ["foo", "bar"]

SCHEMA_VERSION = 2

CREATE_TABLE = """
    CREATE TABLE widget_store (
        id       INTEGER PRIMARY KEY,
        name     TEXT    NOT NULL,
        category TEXT    DEFAULT 'general',
        score    REAL,          -- renamed from 'value'
        last_seen TIMESTAMP
    )
"""

def count(name: str) -> int:
    return 42

def by_category(cat: str) -> list:
    """Return widgets filtered by category."""
    return [w for w in WIDGETS if w.startswith(cat)]
'''


def run(cmd: list[str], cwd: Path) -> str:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def setup_project(tmp: Path) -> tuple[ProjectConfig, str]:
    dest = tmp / "sample_project"
    shutil.copytree(FIXTURE, dest)
    run(["git", "init", "-q"], dest)
    run(["git", "config", "user.email", "test@test.com"], dest)
    run(["git", "config", "user.name", "Test"], dest)
    run(["git", "add", "-A"], dest)
    run(["git", "commit", "-q", "-m", "initial commit"], dest)

    # Make a meaningful change to widget_store.py
    ws = dest / "src" / "feeds" / "widget_store.py"
    ws.write_text(WIDGET_STORE_V2)
    run(["git", "add", "src/feeds/widget_store.py"], dest)
    run(["git", "commit", "-q", "-m", "schema v2: add category, rename value→score, add last_seen"], dest)
    commit = run(["git", "rev-parse", "HEAD"], dest)

    proj = ProjectConfig(
        name="TestProject", path=dest, docs_dir="docs",
        index_file="docs/_docs_index.md", rules_files=[], watch=True,
    )
    return proj, commit


def print_divider(label: str) -> None:
    width = 70
    print(f"\n{'=' * width}")
    print(f"  {label}")
    print('=' * width)


def main() -> None:
    client = OllamaClient(config_path=str(CONFIG))

    if not client.is_available():
        print("ERROR: Ollama not running. Start with 'ollama serve'.")
        sys.exit(1)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        print("Setting up fixture project with schema-change commit…")
        proj, commit = setup_project(tmp_path)

        # Read and display the original doc
        schema_path = proj.docs_path / "schema.md"
        original_content = schema_path.read_text()

        print_divider("ORIGINAL schema.md")
        print(original_content)

        print_divider(f"CODE CHANGE committed ({commit[:7]})")
        print(WIDGET_STORE_V2)

        # Flag schema.md as needing review
        flag_doc(proj, "schema.md", commit, ["src/feeds/widget_store.py"])
        print_divider("STEP 1: check_docs — LLM decides if schema.md is stale")
        results = check_docs(proj, client)
        if results:
            r = results[0]
            print(f"  Status:  {r['status']}")
            print(f"  Section: {r['section']}")
            print(f"  Reason:  {r['reason']}")
        else:
            # check_docs skips if no diff — shouldn't happen with real commit
            print("  (no results — check_docs skipped)")

        # Regardless of check_docs result, run draft_update
        # (force status to ⚠⚠ Likely stale if check_docs cleared it)
        from librarian.staleness import load_flagged_docs, save_flagged_docs
        flagged = load_flagged_docs(proj)
        if "schema.md" not in flagged or flagged["schema.md"]["status"] == "⚠ Reviewed: OK":
            flagged["schema.md"] = {
                "status": "⚠⚠ Likely stale",
                "commits": {commit: ["src/feeds/widget_store.py"]},
                "first_flagged": "2026-12-05T00:00:00+00:00",
                "last_checked": None,
                "affected_section": None,
                "reason": "Manual override for test",
                "patch_path": None,
            }
            save_flagged_docs(proj, flagged)

        print_divider("STEP 2: draft_update — LLM rewrites schema.md")
        print("  (calling LLM — may take a few seconds…)")
        proposed_path = draft_update(proj, client, "schema.md")
        proposed_content = proposed_path.read_text()

        print_divider("PROPOSED schema.md (LLM rewrite)")
        print(proposed_content)

        diff_path = proposed_path.parent / "schema.diff"
        if diff_path.exists():
            print_divider("DIFF (original → proposed)")
            diff_text = diff_path.read_text()
            print(diff_text if diff_text.strip() else "  (no diff — identical content)")

        print_divider("VERDICT")
        expected_mentions = ["category", "score", "last_seen"]
        found = [t for t in expected_mentions if t.lower() in proposed_content.lower()]
        missing = [t for t in expected_mentions if t.lower() not in proposed_content.lower()]
        print(f"  Code changes mentioned in rewrite: {found}")
        if missing:
            print(f"  MISSING from rewrite: {missing}")
        else:
            print("  All expected changes reflected in the rewrite.")


if __name__ == "__main__":
    main()
