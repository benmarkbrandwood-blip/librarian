"""Generate short LLM summaries for project docs."""

from __future__ import annotations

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


def summarise_doc(client: OllamaClient, name: str, content: str, max_chars: int = 4000) -> str:
    """Return a 1-2 sentence summary of a doc. Truncates content to max_chars."""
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
