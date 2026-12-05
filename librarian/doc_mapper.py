"""Parse the 'Update when editing' column from an index doc to build a file→doc map."""

from __future__ import annotations

import re
from pathlib import Path


# Matches a markdown table row with 3 pipe-separated cells:
# | doc_name.md | some description | file1.py, file2.py |
_TABLE_ROW = re.compile(
    r"^\|\s*([^\|]+\.(?:md|txt))\s*\|[^\|]*\|([^\|]+)\|",
    re.IGNORECASE,
)


def parse_index(index_path: Path) -> dict[str, list[str]]:
    """Return {code_path: [doc_name, ...]} from an existing _docs_index.md.

    Reads the 'Update when editing' column (third column).
    Code paths are stored as the bare relative path as written in the doc
    (e.g. 'src/feeds/social_store.py').
    """
    file_to_docs: dict[str, list[str]] = {}

    if not index_path.exists():
        return file_to_docs

    for line in index_path.read_text(encoding="utf-8").splitlines():
        m = _TABLE_ROW.match(line.strip())
        if not m:
            continue
        doc_name = m.group(1).strip()
        code_cell = m.group(2).strip()
        if not code_cell or code_cell in ("—", "-", ""):
            continue

        for raw_path in re.split(r"[,\s]+", code_cell):
            raw_path = raw_path.strip()
            if raw_path:
                file_to_docs.setdefault(raw_path, []).append(doc_name)

    return file_to_docs


def find_stale_docs(
    changed_files: list[str],
    file_to_docs: dict[str, list[str]],
) -> dict[str, list[str]]:
    """Return {doc_name: [changed_files_that_triggered_it]} for each stale doc.

    Matching is suffix-based: 'src/feeds/social_store.py' in the index matches
    a changed path of 'src/feeds/social_store.py' or any path ending in that
    suffix. This handles repos where git reports absolute paths differently.
    """
    stale: dict[str, list[str]] = {}

    for changed in changed_files:
        for index_path, docs in file_to_docs.items():
            if changed == index_path or changed.endswith(index_path):
                for doc in docs:
                    stale.setdefault(doc, []).append(changed)

    return stale
