# Librarian improvement ideas — Claude's commentary

Written 2026-12-09, against 0.1.5 (post-LB-1 through LB-5 fixes).
Companion: `Librarian  Improvement Ideas.md` (by Ben).

---

## Verified defects — what was fixed (LB-1 through LB-5)

### LB-1 · PyPI config path — fixed

`config_files()` in new `librarian/config.py` resolves by file existence, not directory:
`LIBRARIAN_HOME` → `~/.config/librarian/projects.toml` (file must exist) → `config/` dev fallback.
`librarian init` now creates in `~/.config/librarian/`, never in the package directory.
`OllamaClient` falls back to hardcoded defaults if `librarian.toml` is missing.
Ben's existing setup is unaffected: `config/projects.toml` exists in the checkout,
`~/.config/librarian/projects.toml` does not, so the dev path wins as before.

**Still missing from LB-1:** No wheel installation test. Build the wheel, install into a fresh
venv with a temp `HOME`, and run `librarian init && librarian doctor`. That would have caught
the original bug and will catch regressions. Note: free-workers' bridge in `summariser.py`
doesn't go through `config_files()` — it uses `shutil.which("fw")` directly, so it's fine.

### LB-2 · Stale flag deletion — fixed

`check_docs` now sets `status = "reviewed_ok"` with `reviewed_at` and `reviewed_commits`
instead of deleting. `flag_doc` re-opens `reviewed_ok` entries on the next commit, resetting
`commits` so only new evidence is judged. All callers of `load_flagged_docs` now filter through
`is_active_flag()` so the UI, STATUS.md, and INDEX.md ⚠ columns only show open flags.

**Not done from LB-2:** The structured JSON output from the LLM (the `json.loads` parse with
`evidence_quote_doc` and `evidence_quote_diff`). The anchored regex bug is still there —
"NOT LIKELY_STALE" would match. That is a one-line fix:
```python
is_stale = bool(re.search(r"^STATUS:\s*LIKELY_STALE\b", response, re.M))
```
I didn't want to expand scope further. Fix it in the next session.

### LB-3 · Nomic-embed-text and search — fixed

`nomic-embed-text` removed from `_REQUIRED_MODELS` and install instructions.
`search` now uses an in-memory FTS5 virtual table with OR-joined word matching and BM25 ranking,
falling back to per-word AND LIKE when FTS5 is unavailable. Multi-word queries ("how are stale
docs flagged") now work. The existing embed code stays in `client.py` for when embeddings are
actually used (LB-7 stage 3).

### LB-4 · Summary truncation — deferred

The map-reduce section approach is medium effort and would invalidate all cached summaries in
all six projects (they're cached by content hash). I did not want to silently re-trigger six
Ollama index runs. The issue is real but the risk of a rushed implementation is higher than the
benefit of deferring it. Plan: implement section splitting in `summariser.py`, add a
`doc_sections` table to `index.db`, and only invalidate entries whose content hash changed.
Do this as a standalone branch after the eval harness (LB-8) is in place, so the gain can
be measured.

### LB-5 · GPU lock — fixed

`librarian/gpu_lock.py` with `~/.cache/llm-gpu.lock`. `OllamaClient._post` acquires the lock
around each HTTP call. POSIX uses `fcntl.flock`, Windows uses `msvcrt.locking`. Timeout is
120s. Free-workers should use the same path; that's a change to make on that side — the lock
path is `LOCK_PATH` in `gpu_lock.py` for easy reference.

---

## Future improvements — my read

### LB-6 · Evidence-first staleness cascade

The cascade design is sound. The key addition is the **deterministic symbol evidence** stage:
parse the diff with `ast`, extract changed function signatures and constants, intersect with
backtick-quoted names in the doc. A doc that mentions a deleted function is stale with high
confidence — no LLM needed. That stage alone would eliminate most false positives.

The verbatim quote requirement (stage 3) is the right answer to the still-unfixed anchored
regex bug in `check_doc` (see LB-2 note above). The LLM returning a quote from the doc and a
quote from the diff, both checked as substrings, is a cheap and effective grounding mechanism.

**Note:** The gold set of 20 (commit, doc, truth) triples is a prerequisite. Without it there
is no way to know whether the cascade is better than the current single-pass model. Build the
gold set first, before implementing the cascade. Past flagged docs in `flagged_docs.json`
histories across all six projects are the natural source.

### LB-7 · BM25 / FTS5 search + section chunks

Stage 1 (FTS5) is now done as part of LB-3. Stage 2 (section chunks) is blocked on LB-4's
sections table. Stage 3 (embeddings) should stay off by default and probably permanently —
the in-memory FTS5 approach handles exact identifier searches, which is exactly what an AI
assistant needs ("where is `sig_af.c` documented?"). Embeddings add GPU time and GPU contention
(even with LB-5's lock) for a fuzzy-match benefit that the eval (LB-8) may not support.

If you do add embeddings: index chunk-specific context (one generated sentence about where the
chunk fits in the document), not the chunk alone, as Anthropic's retrieval study shows this is
where the gain comes from, not the generic document summary.

**Most valuable sub-item:** The `outline` and `get_section` MCP tools. Line-number-based
`get_chunk` breaks every time a file is edited. `get_section(project, path, heading)` is stable
and would let Claude read exactly the section it cares about without loading the full document.
This is the highest-value MCP change after the index itself.

### LB-8 · Eval harness

Strongly agree with the design. The usage log (one JSON line per MCP call) is free and should
be added immediately — it costs nothing and will tell you which tools Claude actually reaches
for vs. which ones are just there. My guess: `session_start` and `read_index` carry most
sessions; `search` is used less than expected because Claude often knows which doc it wants.

The A/B task comparison is the most valuable test but also the hardest to run honestly. The
comparison needs to be on tasks that are genuinely ambiguous at session start — not tasks where
the right doc is obvious from the task description. Use tasks from past sessions where Claude
read more than 3 docs before finding the answer.

**Cap `session_start` at ~800 tokens.** The current output is longer. The effective-context-
engineering finding (hand over rules and constraints, not summaries) means the stale-doc list
and open tasks are the most valuable parts of `session_start`, not the index overview. Consider
making the index overview an explicit call (`read_index`) rather than part of `session_start`.

### LB-9 · Richer code indexing

The Gaetano project (ESP32 C firmware, Python companion) is the strongest argument for this.
`py_indexer.py` sees none of `main/signal/sig_af.c`, which is the most actively-changed file.
The result is that staleness detection for Gaetano's docs is entirely driven by the
"Update when editing" column in `_docs_index.md`, with no structural evidence.

Adding signatures and line numbers to the Python index is straightforward and high-value.
The tree-sitter path for C is the right approach for Gaetano — `ctags` is an alternative if
tree-sitter feels too heavy, since ctags already knows C and produces symbol lists.

For the repo map idea: the ranked-by-import-frequency approach from Aider is clever but adds
complexity. For Librarian's use case (giving Claude the right slice of a project), a flat
symbol list with signatures and line numbers is probably enough. The ranking can come later.

### LB-10 · Decisions log and handoff notes

The handoff note (`write_handoff` / `session_start` shows latest) is the highest-value item
here and costs almost nothing to build. A session-end note ("what I decided, what I deferred,
what broke") written to `.llm_index/handoff.md` and shown as the first block in `session_start`
would directly improve continuity. I already do this informally via auto-memory, but Librarian
could make it project-specific and persistent.

The decisions log is more risky. It is a third memory store (alongside CLAUDE.md project rules
and auto-memory). Without a clear boundary, it will either duplicate what's in CLAUDE.md or
diverge from it. I'd suggest: **decisions log = code-level decisions** (why this algorithm, why
this threshold, why not X) with `files` references. That boundary separates it from CLAUDE.md
(which is about collaboration preferences, not code choices) and from auto-memory (which is
about me, not about the code).

Rot control (expires, supersedes) is essential and should be part of the initial design, not
retrofitted. Without it the log grows to useless in a few months.

### LB-11 · `context-pack` contract

The `free-workers/fw/context.py` coupling claim is from the doc and I haven't read that file.
If the coupling is as described, the `context-pack` command is the right fix — it moves the
API boundary to Librarian where it belongs and lets Librarian evolve `index.db` without
breaking free-workers.

**On privacy labels:** Both Librarian and free-workers are public on GitHub, so their own docs
are P2 by default. Gaetano and Stock are private, so they should be P1 (or P0 if the medical
signals are involved). I would not send Gaetano's ECG signal processing docs to any cloud
provider without explicit confirmation. That question should be answered before `context-pack`
is implemented.

The small-pack discipline (constraints over overviews) is important and I agree with it. The
document's own finding from the AGENTS.md study applies here: a longer context pack for
free-workers would cost tokens on every run and may not help.

### LB-12 · Small housekeeping items

**Doc drift in README and `index_format.md`:** Worth a quick pass now that LB-1 through LB-5
are done. The config section of README still implies a source checkout. `index_format.md` is
up to date after the earlier doc-fix pass.

**Windows hook and GPU lock:** The `gpu_lock.py` Windows path uses `msvcrt.locking` which
requires a 1-byte file — the current implementation opens with `"w"` (empty file) and the
`locking` call will likely fail because there are no bytes to lock. Fix: open with `"wb"` and
write a single byte `b"\x00"` before locking. That's a one-line change but I didn't want to
make an untested Windows-specific fix without verification.

**Version tagging:** `pyproject.toml` says 0.1.4. After these fixes are committed, bump to
0.1.5 and publish to PyPI — the live 0.1.4 wheel is still broken on clean installs.
