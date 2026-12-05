# Implementation Plan: Local LLM Assistant for Claude

Audience: Claude (or Claude Code) implementing this on the user's Linux PC with one 8 GB NVIDIA GPU.
Goal: A Python interface to a local LLM that (1) keeps a searchable index of project docs so Claude reads summaries and snippets instead of whole files, and (2) takes on small, low-risk tasks (for example GUI colour changes, simple chart tweaks) so Claude spends fewer tokens.

## 1. Principles

1. Claude stays the decision-maker. The local model drafts, summarises and retrieves. Anything it writes is reviewed before it is accepted.
2. Retrieval is mostly not an LLM job. Use embeddings and keyword search for finding things. Use the LLM only to write short summaries.
3. Never overwrite without a backup. All LLM-written changes go to a patch or a git branch first.
4. Keep it simple: one process, one model, a local SQLite file, no cloud dependencies.

## 2. Components

| Component | Choice | Notes |
|---|---|---|
| Model server | Ollama or llama.cpp server | Exposes an OpenAI-compatible HTTP API on localhost. |
| Chat model | Qwen3-8B or Qwen2.5-Coder-7B, Q4 quantised | Fits in 8 GB with roughly 8k to 16k context. |
| Embedding model | nomic-embed-text or bge-small | Tiny, fast, can run on CPU. |
| Store | SQLite file in `.llm_index/` | Tables for files, chunks, summaries, embeddings. Use FTS5 for keyword search and sqlite-vec (or numpy brute force) for vectors. |
| Interface | Python package `localllm` with a CLI and an MCP server | The CLI works for scripts. The MCP server lets Claude call it as tools. |
| Change detection | File hash (SHA-256) plus mtime, optionally a git hook | Only re-process changed files. |

## 3. Directory layout

```
project/
  .llm_index/
    index.db          # SQLite store
    INDEX.md          # human and Claude readable index (generated)
    config.toml
  tools/localllm/
    __init__.py
    client.py         # thin wrapper over the model server
    indexer.py        # scan, chunk, summarise, embed
    search.py         # hybrid keyword and vector search
    tasks.py          # delegated tasks (see section 6)
    patches.py        # diff creation, backups, apply and revert
    cli.py            # `localllm ...` commands
    mcp_server.py     # exposes tools to Claude
  tests/
```

## 4. Phase 1: LLM client

1. Write `client.py` with `chat(messages, max_tokens, temperature)` and `embed(texts)` against the local OpenAI-compatible endpoint.
2. Read the base URL, model names and context limit from `config.toml`.
3. Add retries, a timeout, and a clear error if the server is not running.
4. Count tokens approximately (characters divided by 4 is acceptable) so prompts never exceed the context window.
5. Acceptance test: a simple prompt returns a response and an embedding call returns a vector.

## 5. Phase 2: Document index

### 5.1 Scanning
- Walk the project, honour `.gitignore` plus an `ignore` list in config. Include `.md`, `.txt`, `.py`, `.json`, `.toml`, `.yaml`, and skill files. Skip binaries and large generated files.
- Store path, hash, size and mtime. Mark files as new, changed, deleted or unchanged.

### 5.2 Chunking
- Markdown: split by heading. Code: split by top-level function or class. Other text: about 400 tokens with a small overlap.
- Store chunk text, start and end line numbers, and parent file.

### 5.3 Summaries (the only generative step)
- Per chunk: one to two sentence summary.
- Per file: a summary of at most 60 words, plus a list of key symbols, headings and topics.
- Prompt the model to be literal and short, and to say "unclear" rather than guess. Temperature 0.1.
- Store the model name and prompt version with each summary so they can be regenerated if either changes.

### 5.4 Embeddings and keyword index
- Embed each chunk summary plus the first 200 tokens of the chunk.
- Populate FTS5 on chunk text for exact keyword and identifier matches.

### 5.5 INDEX.md generation
- Generate `.llm_index/INDEX.md`: one line per file with path, file summary and last updated date. Keep it under about 3,000 tokens, and group by folder. If it grows beyond that, split per folder and link them.
- This is the first thing Claude reads each session instead of opening individual files.

### 5.6 Incremental updates
- `localllm index` re-processes only changed files and deletes entries for removed files.
- `localllm watch` (optional) uses `watchdog` to update on save, with a debounce of a few seconds.
- Acceptance test: edit one file, run the indexer, confirm only that file's chunks change.

## 6. Phase 3: Search

1. `search(query, k=5)` runs FTS5 and vector search, merges the two ranked lists (reciprocal rank fusion), and returns for each hit the path, line range, a short summary and a snippet of at most about 25 lines.
2. `get_file_summary(path)` returns the stored summary and symbol list.
3. `get_chunk(path, start, end)` returns the exact lines on request.
4. Enforce an output cap (for example 1,500 tokens per call) so results never flood Claude's context.
5. Acceptance test: ten hand-written questions about the project each return the right file in the top 3 results.

## 7. Phase 4: Delegated tasks

Implement these in `tasks.py`. Each task builds a tightly scoped prompt, asks for a unified diff or a replacement block, and writes it to a patch file for review rather than editing directly.

| Task | Examples | Safeguard |
|---|---|---|
| Summarise or re-summarise a file | Refresh a skill doc summary | Compare the new summary to the old; flag large changes. |
| Draft doc updates | Add a new function to a README table | Output a diff only. |
| Simple GUI edits | Change a button colour, label, font size, padding, window title | Restrict to one file and a stated line range. |
| Simple chart edits | Change matplotlib or plotly colours, axis labels, titles, legend position | Same restriction. Re-render and compare. |
| Boilerplate | Docstrings, type hints, renames | Run linter and tests after. |

Rules for every task:
1. Create a backup copy or git stash first (`patches.py`).
2. Validate the result: for Python, run `python -m py_compile` and the project's linter. For GUI or chart code, run a headless smoke test if available (for example import the module, or save a figure with the Agg backend).
3. If validation fails, retry once with the error message. If it still fails, revert and report back to Claude, which should do the change itself.
4. Write the diff to `.llm_index/patches/<timestamp>_<task>.diff` and return it to Claude with a one-line summary.
5. Never touch files outside the scope given in the request, and never run shell commands generated by the model.

## 8. Phase 5: Claude integration

Expose these tools through the MCP server and CLI:

- `index_status()`: counts, last run, stale files.
- `read_index(path=None)`: returns INDEX.md or a folder section.
- `search(query, k)`
- `file_summary(path)`
- `get_chunk(path, start, end)`
- `delegate(task, path, instructions, line_range=None)`: runs a Phase 4 task and returns the diff.
- `apply_patch(patch_id)` and `revert_patch(patch_id)`: only used after review.

Add a short `CLAUDE.md` (or equivalent instructions file) to the project containing the working rules below. Claude should follow them every session.

### Working rules for Claude
1. At the start of a session, read `.llm_index/INDEX.md` instead of browsing the tree.
2. Before opening a file in full, call `search` or `file_summary`. Open full files only when editing them.
3. Use `get_chunk` for exact lines rather than reading whole files.
4. Delegate small mechanical changes (colour, label, size, simple chart styling, docstrings) with `delegate`. Review the diff, then apply it.
5. Do not delegate logic changes, multi-file refactors, security-sensitive code or anything the tests cover poorly.
6. After editing files, run `localllm index` so the index stays current.
7. If the local model server is down, fall back to normal behaviour and tell the user.

## 9. Phase 6: Project tracking

1. Maintain `.llm_index/STATUS.md`, generated from the index plus a manually edited `TODO.md`: open tasks, files changed in the last 7 days (from git), and any files whose summaries changed substantially.
2. At the end of each Claude session, Claude appends a three-line entry (what changed, what is next, open questions). The local model can tidy and condense old entries once the file exceeds about 150 lines.
3. Claude reads `STATUS.md` next to `INDEX.md` at session start. This keeps projects on track without re-reading history.

## 10. Testing and measurement

- Unit tests for the chunker, hashing, search ranking and patch apply/revert, using a small fixture project.
- A benchmark script that logs: indexing time, tokens per summary, search latency and the size of each tool response.
- Track token savings: record the size of INDEX.md plus search results against the size of the full files they replace.
- Spot-check 10 summaries manually after the first full index. If more than one in ten is wrong, adjust the prompt or move to a larger model.

## 11. Order of work

1. Phase 1 (client) and the CLI skeleton.
2. Phase 2 (scan, chunk, summarise, embed, INDEX.md) on one small project.
3. Phase 3 (search) and the MCP server with read-only tools.
4. Add the working rules and `CLAUDE.md`, then use it for a few days to see what is missing.
5. Phase 4 (delegated tasks) starting with the safest: summaries, then docstrings, then colour and label edits.
6. Phase 6 (status tracking).

## 12. Constraints and risks

- 8 GB VRAM limits context to roughly 8k to 16k tokens, so always chunk and never pass whole large files.
- Small models can hallucinate. Keep prompts narrow, outputs as diffs, and always validate and review.
- Keep the index and patches out of version control (add `.llm_index/` to `.gitignore`), except for `INDEX.md` and `STATUS.md` if the user wants them shared.
- Everything runs locally, so no document content leaves the machine unless Claude reads it.
- If the index and files drift apart, `localllm index --full` rebuilds from scratch.
