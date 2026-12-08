"""Tests for librarian/py_indexer.py."""

import textwrap
from pathlib import Path

import pytest

from librarian.py_indexer import extract_py_docstrings, scan_py_files


# ---------------------------------------------------------------------------
# extract_py_docstrings
# ---------------------------------------------------------------------------

def _write_py(tmp_path: Path, name: str, source: str) -> Path:
    p = tmp_path / name
    p.write_text(textwrap.dedent(source))
    return p


def test_module_docstring(tmp_path):
    f = _write_py(tmp_path, "mod.py", """\
        \"\"\"Module summary line.
        Second line ignored.
        \"\"\"
    """)
    assert extract_py_docstrings(f).startswith("Module summary line.")


def test_top_level_function(tmp_path):
    f = _write_py(tmp_path, "mod.py", """\
        def do_thing():
            \"\"\"Do the thing.\"\"\"
    """)
    assert "do_thing(): Do the thing." in extract_py_docstrings(f)


def test_class_and_method(tmp_path):
    f = _write_py(tmp_path, "mod.py", """\
        class Foo:
            \"\"\"Foo class.\"\"\"
            def bar(self):
                \"\"\"Bar method.\"\"\"
    """)
    result = extract_py_docstrings(f)
    assert "Foo: Foo class." in result
    assert "Foo.bar(): Bar method." in result


def test_dunder_methods_skipped(tmp_path):
    f = _write_py(tmp_path, "mod.py", """\
        class Foo:
            def __init__(self):
                \"\"\"Init docstring.\"\"\"
            def _private(self):
                \"\"\"Private method.\"\"\"
    """)
    result = extract_py_docstrings(f)
    assert "__init__" not in result
    assert "Foo._private(): Private method." in result


def test_private_functions_included(tmp_path):
    f = _write_py(tmp_path, "mod.py", """\
        def _helper():
            \"\"\"Internal helper.\"\"\"
    """)
    assert "_helper(): Internal helper." in extract_py_docstrings(f)


def test_no_docstrings_returns_empty(tmp_path):
    f = _write_py(tmp_path, "mod.py", """\
        def no_doc():
            pass
    """)
    assert extract_py_docstrings(f) == ""


def test_syntax_error_returns_empty(tmp_path):
    f = _write_py(tmp_path, "bad.py", "def (:")
    assert extract_py_docstrings(f) == ""


def test_only_first_docstring_line(tmp_path):
    f = _write_py(tmp_path, "mod.py", """\
        def fn():
            \"\"\"First line.
            Second line.
            \"\"\"
    """)
    result = extract_py_docstrings(f)
    assert "First line." in result
    assert "Second line." not in result


def test_async_function_included(tmp_path):
    f = _write_py(tmp_path, "mod.py", """\
        async def fetch():
            \"\"\"Fetch data.\"\"\"
    """)
    assert "fetch(): Fetch data." in extract_py_docstrings(f)


# ---------------------------------------------------------------------------
# scan_py_files
# ---------------------------------------------------------------------------

def test_scan_finds_py_files(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("")
    (tmp_path / "src" / "util.py").write_text("")
    result = scan_py_files(tmp_path)
    names = [p.name for p in result]
    assert "app.py" in names
    assert "util.py" in names


def test_scan_skips_venv(tmp_path):
    venv = tmp_path / ".venv" / "lib"
    venv.mkdir(parents=True)
    (venv / "site.py").write_text("")
    (tmp_path / "app.py").write_text("")
    result = scan_py_files(tmp_path)
    names = [p.name for p in result]
    assert "site.py" not in names
    assert "app.py" in names


def test_scan_skips_pycache(tmp_path):
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "mod.cpython-310.pyc").write_text("")
    (tmp_path / "mod.py").write_text("")
    result = scan_py_files(tmp_path)
    # .pyc files won't match *.py glob, but ensure __pycache__ dir itself is excluded
    for p in result:
        assert "__pycache__" not in p.parts


def test_scan_skips_egg_info(tmp_path):
    egg = tmp_path / "mypackage.egg-info"
    egg.mkdir()
    (egg / "PKG-INFO").write_text("")
    (tmp_path / "setup.py").write_text("")
    result = scan_py_files(tmp_path)
    for p in result:
        assert not any(part.endswith(".egg-info") for part in p.parts)
