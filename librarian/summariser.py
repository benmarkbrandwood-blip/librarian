"""Generate short LLM summaries for project docs."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from librarian.client import OllamaClient

_SYSTEM = (
    "You are a documentation indexer. "
    "Be literal and brief. Say 'unclear' rather than guess. "
    "Never add information not present in the text."
)

_DOC_PROMPT = """\
Summarise this documentation file in 1-2 sentences. Focus on what a developer \
would need to know to decide whether to read it. File: {name}

---
{content}
---

Summary (1-2 sentences only):"""

_RULE_PROMPT = """\
Restate this rule or gotcha in one short sentence suitable for a quick-reference table. \
Preserve any specific values, file names, or commands mentioned.

Rule text:
{text}

One-sentence restatement:"""


def _try_fw_summarise(file_path: Path) -> str | None:
    """Try to summarise a file via the fw CLI (free-workers). Returns text or None on any failure.

    Enable by setting USE_FREE_WORKERS=1 in the environment.  The fw state dir is
    derived from the fw binary location (<project>/.venv/bin/fw → <project>/state)
    or overridden with FW_STATE_DIR.
    """
    fw = shutil.which("fw")
    if not fw:
        return None

    state_dir_env = os.environ.get("FW_STATE_DIR")
    if state_dir_env:
        state_dir = Path(state_dir_env)
    else:
        # fw lives at <fw-project>/.venv/bin/fw; state is <fw-project>/state
        state_dir = Path(fw).resolve().parent.parent.parent / "state"

    if not state_dir.is_dir():
        return None

    try:
        r = subprocess.run(
            [fw, "run", "summarise", str(file_path),
             "--sensitivity", "P1", "--state-dir", str(state_dir)],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    if r.returncode != 0:
        return None

    m = re.search(r"run_id=(\S+)", r.stdout)
    if not m:
        return None
    run_id = m.group(1)

    try:
        r2 = subprocess.run(
            [fw, "review", run_id, "--state-dir", str(state_dir)],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    text = r2.stdout.strip()
    return text if text else None


def summarise_doc(client: OllamaClient, name: str, content: str, max_chars: int = 4000,
                  file_path: Path | None = None) -> str:
    """Return a 1-2 sentence summary of a doc. Truncates content to max_chars.

    If USE_FREE_WORKERS=1 and file_path is provided, tries fw CLI first and falls
    back to Ollama on any failure.
    """
    if file_path is not None and os.environ.get("USE_FREE_WORKERS"):
        fw_result = _try_fw_summarise(file_path)
        if fw_result:
            return fw_result

    truncated = content[:max_chars]
    prompt = _DOC_PROMPT.format(name=name, content=truncated)
    result = client.chat(prompt, system=_SYSTEM, temperature=0.1, max_tokens=120)
    # Strip any "Summary:" prefix the model might add
    result = result.strip()
    for prefix in ("Summary:", "summary:", "1-2 sentences:", "Here is"):
        if result.startswith(prefix):
            result = result[len(prefix):].strip()
    return result


def condense_rule(client: OllamaClient, rule_text: str) -> str:
    """Condense a multi-line rule/gotcha to one sentence for the rules table."""
    prompt = _RULE_PROMPT.format(text=rule_text.strip()[:800])
    result = client.chat(prompt, system=_SYSTEM, temperature=0.1, max_tokens=80)
    return result.strip()
