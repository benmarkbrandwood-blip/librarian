# Librarian — Phased Rollout Plan

**Librarian type:** skill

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

**Known limitations (bring-up findings):**

- **False positives from example sections.** If a doc contains a section heading that matches a real heading in production code (e.g. `## Recent changes (last 14 days)` appears as an _example_ inside `index_format.md`), the LLM can flag the doc as stale when that section heading matches the reason inferred from a commit. The doc's actual content is still correct — the LLM matched the heading, not the content. Workaround: clear the flag manually from `flagged_docs.json` and re-run `librarian index`. Future fix: pass the doc's `**Librarian type:**` field to `check_doc` and skip the LLM check entirely for `type: reference` docs that contain only examples/format specs (or add a `no-stale-check` marker).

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

---

## Phase 9 — Cross-platform distribution + project scaffolding

Package Librarian so anyone on Windows, Linux, or macOS can install it with a single command and use it for their own projects. Every new project gets the same standard structure automatically.

**Goals:**
- No dependency on a specific Python environment path or existing venv
- Works with any Ollama installation (local or remote URL override)
- Every project Librarian manages starts with the same guide, doc types, index, and CLAUDE.md

**Standard project structure (created by `librarian add-project`):**
```
<project>/
  CLAUDE.md                    # project-specific, references project-guide.md
  docs/
    project-guide.md           # generic portable guide (shipped with Librarian)
    _docs_index.md             # initially empty; "Update when editing" table
    staged_implementation.md   # the 5-stage safety process
```
`project-guide.md` is the canonical doc all projects share. It contains:
- The staged implementation protocol (never skip a stage)
- Standard doc types and when to create each
- How to start a session (read INDEX.md, check STATUS.md)
- Working conventions (do not commit unless asked, dry-run before first write, etc.)
When a project already has conventions in CLAUDE.md or memory.md, `librarian add-project` reads those and merges them into the new structure rather than overwriting.

**Deliverables:**
- `librarian/templates/project-guide.md` — the portable generic guide (shipped with the package)
- `librarian/templates/CLAUDE.md` — CLAUDE.md template (references INDEX.md + project-guide.md)
- `librarian/scaffolding.py` — `init_project(path)`: creates the standard structure, runs first index
- `librarian add-project <path>` command: interactive — detects existing docs, asks before overwriting
- `librarian init` command: global setup — detects Ollama, pulls models, creates `config/projects.toml`
- `librarian doctor` command: checks all prerequisites
- `pyproject.toml` updated: classifiers, `python_requires`, entry point published to PyPI as `librarian-index`
- Windows: test hook installation
- README.md install section: `pip install librarian-index` / `uv tool install librarian-index`

**Acceptance test:**
1. `librarian add-project /path/to/new/project` creates the standard structure.
2. `docs/project-guide.md` is present and contains the staged implementation protocol.
3. `CLAUDE.md` references INDEX.md and project-guide.md.
4. `librarian index <project>` runs immediately after `add-project` with no errors.
5. `pip install librarian-index` on a clean Python 3.10+ environment (Linux, macOS, Windows).
6. `librarian doctor` passes on each platform.

**Prerequisites:** Phases 1–8 complete and stable. Ollama must be installed separately (not bundled).

**Completed: 2026-12-05.** Core deliverables built: `librarian/scaffolding.py`, `librarian add-project`, `librarian init`, `librarian doctor`, all templates (`project-guide.md`, `CLAUDE.md`, `staged_implementation.md`, `_docs_index.md`). Also built beyond plan: `librarian install-watch` / `uninstall-watch` — systemd user timer for nightly `--all` indexing. **Published to PyPI as `librarian-index` 2026-12-08.** Windows hook testing remains unverified.

---

## Phase 10 — Project Doc Status (Kivy dashboard)

A lightweight desktop app called **Project Doc Status** that shows the state of all monitored projects at a glance. Reads directly from `.llm_index/INDEX.md` and `.llm_index/STATUS.md` — no server required.

**Screen layout:**

```
┌─────────────────────────────────────────────────┐
│  Librarian                      Ollama: ● OK    │
├──────────┬──────────┬────────────┬──────────────┤
│  Stock   │  NMM     │  Gaetano   │  Librarian   │
│  2 ⚠     │  0 ⚠     │  1 ⚠       │  0 ⚠         │
│  22 docs │  37 docs │  32 docs   │  5 docs      │
│  Last: 5m│  Last: 2h│  Last: 2h  │  Last: 5m    │
└──────────┴──────────┴────────────┴──────────────┘
│ Activity feed                                   │
│  12:04  Stock — commit 3a4b1f2 → databases.md ⚠│
│  12:03  Gaetano — indexed 32 docs               │
└─────────────────────────────────────────────────┘
```

Clicking a project card opens a detail pane showing the project's STATUS.md content, stale docs, and recent commits.

**Deliverables:**
- `librarian/gui/app.py` — Kivy `App` subclass; `librarian dashboard` CLI command launches "Project Doc Status"
- `librarian/gui/project_card.py` — card widget; reads INDEX.md token count + stale doc count
- `librarian/gui/activity_feed.py` — tails `logs/changes.jsonl`
- `librarian/gui/detail_pane.py` — renders STATUS.md as scrollable text
- Polling interval: 30s refresh of all project cards

**Acceptance test:**
1. `librarian dashboard` opens window without errors.
2. All 4 project cards visible with correct doc counts.
3. ⚠ count on each card matches the number of stale docs in that project's STATUS.md.
4. Activity feed updates within 35s of a new commit to any monitored project.
5. Clicking a project card shows its STATUS.md content.

**Prerequisites:** Phases 1–5 complete (staleness detection needed for ⚠ counts). `kivy` added to `pyproject.toml` optional deps: `librarian[gui]`.

**Completed: 2026-12-05.** Core deliverables built: `librarian/gui/app.py`, `librarian/gui/project_card.py`, `librarian/gui/detail_pane.py`, `librarian dashboard` CLI command, 30s polling. Also built beyond plan: remove-project button (unregisters projects), Index button per card, drag-and-drop project add, detail pane shows structured stale-doc rows with coloured status badges rather than raw STATUS.md text.

---

---

## Post-phase additions (beyond original scope)

Features built after all 10 phases were complete:

| Feature | Added | Description |
|---|---|---|
| Python source indexing | 2026-12-08 | `librarian/py_indexer.py` — AST docstring extraction for `.py` files; no LLM, cached in `index.db` with `doc_type="source"` |
| Sub-nightly scheduling | 2026-12-08 | `librarian install-watch --interval N` — systemd timer at 15 or 60 min instead of nightly |
| Dashboard schedule button | 2026-12-08 | Kivy header button: 15 min / 60 min / Nightly / Off; calls `install-watch` in background thread |
| Free-workers bridge | 2026-12-09 | `_try_fw_summarise()` in `summariser.py` — routes summaries to fw CLI (P1: Groq/local only) with Ollama fallback; enabled via `USE_FREE_WORKERS=1` |
| Dashboard workers toggle | 2026-12-09 | ⚡ Workers On/Off button in header; persists to `~/.config/librarian/settings.json` |
| Desktop launcher installer | 2026-12-09 | `librarian install-desktop` — creates `~/.local/share/applications/librarian-dashboard.desktop` using the installed binary path |

---

## Deferreds (not in scope for initial build)

- `librarian watch` — continuous file-watcher daemon (use git hook for now)
- Embedding-based semantic search (Phase 3 uses heading-based chunking and FTS5 only)
- Delegated GUI/chart edits (from `Local LLM Assistant Plan for Claude.md` §6)
- Cross-project search ("which project has a doc about isotonic calibration?")
