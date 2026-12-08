"""AST-based docstring extraction for Python source files.

No LLM required — uses stdlib ast only. Reimplemented from free-workers/fw/context.py
to avoid a cross-project dependency; the extraction logic is identical.
"""

from __future__ import annotations

import ast
from pathlib import Path

# Directories that are never project source code
_SKIP_DIRS = {
    ".venv", "venv", "env",
    "build", "dist",
    "__pycache__", ".git",
    ".tox", ".mypy_cache", ".pytest_cache",
}


def extract_py_docstrings(file_path: Path) -> str:
    """Extract module + member docstrings from a Python file.

    Returns a compact newline-joined summary:
        <module docstring first line>
        ClassName: <class docstring first line>
        ClassName.method(): <method docstring first line>
        function(): <function docstring first line>

    Design choices (match free-workers reference implementation):
    - Only top-level definitions and their direct children.
    - Private names (_prefix) are included — they often carry key invariants.
    - Dunder methods (__prefix) are skipped.
    - Only the first line of each docstring (keeps summaries compact).
    - Returns "" if the file cannot be parsed or has no docstrings.
    """
    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, SyntaxError):
        return ""

    parts: list[str] = []

    mod_doc = ast.get_docstring(tree)
    if mod_doc:
        parts.append(mod_doc.splitlines()[0].strip())

    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("__"):
                continue
            doc = ast.get_docstring(node)
            if doc:
                parts.append(f"{node.name}(): {doc.splitlines()[0].strip()}")

        elif isinstance(node, ast.ClassDef):
            class_doc = ast.get_docstring(node)
            if class_doc:
                parts.append(f"{node.name}: {class_doc.splitlines()[0].strip()}")
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if child.name.startswith("__"):
                        continue
                    doc = ast.get_docstring(child)
                    if doc:
                        parts.append(
                            f"{node.name}.{child.name}(): {doc.splitlines()[0].strip()}"
                        )

    return "\n".join(parts)


def scan_py_files(root: Path) -> list[Path]:
    """Return sorted .py files under root, skipping noise directories."""
    results = []
    for p in sorted(root.rglob("*.py")):
        if any(
            part in _SKIP_DIRS or part.endswith(".egg-info")
            for part in p.parts
        ):
            continue
        results.append(p)
    return results
