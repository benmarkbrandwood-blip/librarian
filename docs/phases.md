# Librarian — Phased Rollout Plan

## Pilot: Stock project

The Stock project is the pilot because it already has a manually maintained `docs/_docs_index.md` with the "Update when editing" column. The first build targets Stock alone and validates the core loop before expanding to NMM_ollama and Gaetano.

---

## Phase 0 — Foundation (prerequisite checks)
_No code written. Verify prerequisites._

- [ ] `ollama serve` running and responding: `curl http://localhost:11434/api/tags`
- [ ] `qwen3:4b-instruct` model available: `ollama list`
- [ ] `nomic-embed-text` pulled: `ollama pull nomic-embed-text`
- [ ] Stock project has a `.git` directory
- [ ] Python 3.10+ available in Librarian venv

**Acceptance:** All checks pass on a clean machine boot.

---

## Phase 1 — LLM client + project registry
_Reference: `Local LLM Assistant Plan for Claude.md` §4_

**Deliverables:**
- `librarian/client.py`: `chat()` and `embed()` against Ollama localhost
- `config/projects.toml` with Stock entry
- `librarian/registry.py`: load config, resolve paths, validate project dirs

**Acceptance test:**
```bash
librarian status          # prints: Stock — 1 project loaded, Ollama: OK
python -c "from librarian.client import chat; print(chat('say hello'))"
```

---

## Phase 2 — Git hook + change detection (Stock)

**Deliverables:**
- `librarian/watcher.py`: post-commit handler, `pending_changes.jsonl` writer
- `librarian install-hooks Stock`
- `librarian/doc_mapper.py`: parse Stock's `_docs_index.md`, build `doc_deps` table in `index.db`

**Acceptance test:**
1. Make a trivial change to `src/feeds/social_store.py` and commit.
2. `librarian status Stock` shows the commit in pending changes.
3. `librarian process-changes Stock` outputs: "social_store.py → databases.md flagged ⚠ Review"
4. Stock's `.llm_index/STATUS.md` contains the entry.

---

## Phase 3 — INDEX.md generation (Stock)
_Reference: `Local LLM Assistant Plan for Claude.md` §5_

**Deliverables:**
- `librarian/indexer.py`: scan docs dir, chunk by heading, summarise with qwen3:4b, write index.db
- `librarian/summariser.py`: Ollama wrapper for chunk summaries (temperature 0.1)
- INDEX.md generator: rules section, skill docs, plans, reference docs, recent changes, hotspots

**Acceptance test:**
1. `librarian index Stock` runs without error.
2. `Stock/.llm_index/INDEX.md` exists and is under 3,000 tokens.
3. Rules section contains at least the "always use 10y period" rule from `adding_a_new_stock.md`.
4. All 5 priority docs from the existing `_docs_index.md` appear in the index.
5. `adding_a_new_stock.md` is classified as a skill document (has numbered checklist).

---

## Phase 4 — Rules/pitfalls extraction

**Deliverables:**
- `librarian/rules_tracker.py`: scan CLAUDE.md, memory.md, and "Known limitations/Gotchas/Warning/Do not" headings in docs
- Write extracted rules to INDEX.md "Rules and pitfalls" section
- Deduplication: don't repeat a rule already in the section

**Acceptance test:**
1. Run `librarian index Stock` after adding a new warning to `adding_a_new_stock.md`.
2. INDEX.md "Rules and pitfalls" section includes the new warning.
3. The rule links to its source doc and section.

---

## Phase 5 — Doc staleness detection (LLM-assisted)

**Deliverables:**
- `librarian check-docs Stock`: for each ⚠ Review doc, run LLM comparison of diff vs doc section
- Upgrade ⚠ Review → ⚠⚠ Likely stale when LLM finds a mismatch
- `librarian draft-update <doc>`: produce diff in `patches/`

**Acceptance test:**
1. Change a function in `src/feeds/social_store.py` that is documented in `databases.md`.
2. `librarian check-docs Stock` outputs: "databases.md — section 2.3 likely stale (schema changed)".
3. `librarian draft-update databases.md` produces a readable diff.
4. `librarian apply-patch <id>` applies it cleanly to a copy of the doc.
5. `librarian revert-patch <id>` restores the original.

---

## Phase 6 — Expand to NMM_ollama and Gaetano

After Phase 5 is stable on Stock for at least 2 weeks:

1. Add NMM_ollama to `projects.toml`. Seed rules from top-level `memory.md` and `claude.md` (both lowercase).
2. Add Gaetano-waveshare. Seed rules from BOTH `CLAUDE.md` AND `new-project-guide.md` — the latter holds the portable embedded-firmware rules (LVGL PSRAM pool §4.2, USB PHY pin conflict, pins, screens, buttons). CLAUDE.md §1 explicitly says to re-read both every session.
3. Run `librarian index --all`.
4. Install hooks for both new projects.

No new code needed — the Phase 1–5 implementation handles all three projects.

---

## Phase 7 — MCP server (Claude integration)
_Reference: `Local LLM Assistant Plan for Claude.md` §8_

Expose as MCP tools:
- `index_status()` — counts, last run, stale docs
- `read_index(project)` — returns INDEX.md
- `read_status(project)` — returns STATUS.md
- `search(project, query, k)` — hybrid search
- `file_summary(project, path)` — stored summary
- `get_chunk(project, path, start, end)` — exact lines
- `draft_update(project, doc)` — triggers draft; returns patch path

Add `CLAUDE.md` to each project with the working rules (see `Local LLM Assistant Plan for Claude.md` §8).

---

## Phase 8 — Staged implementation tracker

Scan plan docs for stage tables. Add "In progress at Stage N" items to STATUS.md. Report when a stage's checklist is complete.

This is the final phase because the earlier phases must be stable before adding plan-tracking on top.

---

## Deferreds (not in scope for initial build)

- `librarian watch` — continuous file-watcher daemon (use git hook for now)
- Embedding-based semantic search (Phase 3 uses heading-based chunking and FTS5 only)
- Delegated GUI/chart edits (from `Local LLM Assistant Plan for Claude.md` §6)
- Cross-project search ("which project has a doc about isotonic calibration?")
