"""Tests for librarian/summariser.py — free-workers bridge and fallback."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from librarian.summariser import _try_fw_summarise, summarise_doc


# ---------------------------------------------------------------------------
# _try_fw_summarise
# ---------------------------------------------------------------------------

def _make_run(monkeypatch, tmp_path, fw_returncode=0, fw_stdout="ok  run_id=abc123  provider=groq",
              review_stdout="Summary of the doc.", state_exists=True):
    """Set up mocks for a _try_fw_summarise call."""
    monkeypatch.setenv("FW_STATE_DIR", str(tmp_path / "state"))
    if state_exists:
        (tmp_path / "state").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("shutil.which", lambda name: "/fake/bin/fw" if name == "fw" else None)

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        result = MagicMock()
        if "run" in cmd:
            result.returncode = fw_returncode
            result.stdout = fw_stdout
        else:  # review
            result.returncode = 0
            result.stdout = review_stdout
        return result

    monkeypatch.setattr("subprocess.run", fake_run)
    return calls


def test_fw_summarise_success(monkeypatch, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("# Title\nContent.")
    _make_run(monkeypatch, tmp_path)

    result = _try_fw_summarise(doc)

    assert result == "Summary of the doc."


def test_fw_summarise_fallback_on_nonzero_exit(monkeypatch, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("# Title\nContent.")
    _make_run(monkeypatch, tmp_path, fw_returncode=1, fw_stdout="failed [quota]: no quota")

    result = _try_fw_summarise(doc)

    assert result is None


def test_fw_summarise_fallback_when_fw_missing(monkeypatch, tmp_path):
    monkeypatch.setattr("shutil.which", lambda name: None)

    result = _try_fw_summarise(tmp_path / "doc.md")

    assert result is None


def test_fw_summarise_fallback_when_state_dir_missing(monkeypatch, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("content")
    _make_run(monkeypatch, tmp_path, state_exists=False)

    result = _try_fw_summarise(doc)

    assert result is None


def test_fw_summarise_fallback_on_timeout(monkeypatch, tmp_path):
    import subprocess
    doc = tmp_path / "doc.md"
    doc.write_text("content")
    monkeypatch.setenv("FW_STATE_DIR", str(tmp_path / "state"))
    (tmp_path / "state").mkdir()
    monkeypatch.setattr("shutil.which", lambda name: "/fake/bin/fw" if name == "fw" else None)
    monkeypatch.setattr("subprocess.run", lambda *a, **kw: (_ for _ in ()).throw(subprocess.TimeoutExpired("fw", 60)))

    result = _try_fw_summarise(doc)

    assert result is None


def test_fw_summarise_fallback_on_empty_review(monkeypatch, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("content")
    _make_run(monkeypatch, tmp_path, review_stdout="   ")

    result = _try_fw_summarise(doc)

    assert result is None


# ---------------------------------------------------------------------------
# summarise_doc — env var gate and fallback
# ---------------------------------------------------------------------------

def _mock_ollama(monkeypatch, return_value="Ollama summary."):
    client = MagicMock()
    client.chat.return_value = return_value
    return client


def test_summarise_doc_uses_ollama_when_fw_disabled(monkeypatch, tmp_path):
    monkeypatch.delenv("USE_FREE_WORKERS", raising=False)
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\nContent.")
    client = _mock_ollama(monkeypatch)

    result = summarise_doc(client, "doc.md", "# Doc\nContent.", file_path=doc)

    assert result == "Ollama summary."
    client.chat.assert_called_once()


def test_summarise_doc_uses_fw_when_enabled(monkeypatch, tmp_path):
    monkeypatch.setenv("USE_FREE_WORKERS", "1")
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\nContent.")
    _make_run(monkeypatch, tmp_path, review_stdout="FW summary.")
    client = _mock_ollama(monkeypatch)

    result = summarise_doc(client, "doc.md", "# Doc\nContent.", file_path=doc)

    assert result == "FW summary."
    client.chat.assert_not_called()


def test_summarise_doc_falls_back_to_ollama_on_fw_failure(monkeypatch, tmp_path):
    monkeypatch.setenv("USE_FREE_WORKERS", "1")
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\nContent.")
    _make_run(monkeypatch, tmp_path, fw_returncode=1, fw_stdout="failed: quota")
    client = _mock_ollama(monkeypatch)

    result = summarise_doc(client, "doc.md", "# Doc\nContent.", file_path=doc)

    assert result == "Ollama summary."
    client.chat.assert_called_once()


def test_summarise_doc_no_file_path_skips_fw(monkeypatch, tmp_path):
    monkeypatch.setenv("USE_FREE_WORKERS", "1")
    client = _mock_ollama(monkeypatch)
    subprocess_called = []
    monkeypatch.setattr("subprocess.run", lambda *a, **kw: subprocess_called.append(a))

    result = summarise_doc(client, "doc.md", "content")

    assert result == "Ollama summary."
    assert subprocess_called == []
