# Librarian — Architecture

**Librarian type:** reference

## What it is

A central background service that watches N git repositories, maintains a machine-generated index document per project, and flags stale documentation to Claude AI sessions — without overwriting anything without human approval.

The existing `Local LLM Assistant Plan for Claude.md` covers the LLM client, chunking, embedding, and MCP server in detail. This document covers the architecture decisions specific to the multi-project, git-driven design.

---

## System layout

```
~/Documents/dev/Librarian/          ← this repo; the central service
  librarian/                        ← Python package
    __init__.py
    registry.py                     ← project list + config
    watcher.py                      ← git hook installer / change consumer
    indexer.py                      ← per-project index builder
    doc_mapper.py                   ← file → doc dependency lookup
    summariser.py                   ← Ollama summaries + optional fw CLI bridge
    py_indexer.py                   ← AST docstring extraction for .py files
    rules_tracker.py                ← memory/rules doc extraction
    staleness.py                    ← stale-doc detection, patch apply/revert
    scaffolding.py                  ← new-project scaffold (add-project)
    stage_tracker.py                ← plan-doc stage progress scanner
    startup.py                      ← shared startup helpers
    mcp_server.py                   ← MCP server entry point
    cli.py                          ← `librarian` CLI
    gui/                            ← Kivy dashboard (librarian dashboard)
  config/
    projects.toml                   ← one entry per monitored project
  logs/
    changes.jsonl                   ← one entry per commit processed
  docs/                             ← this planning folder

~/Documents/dev/<project>/
  .llm_index/
    INDEX.md                        ← generated; Claude reads this first
    STATUS.md                       ← generated; recent changes + open tasks
    index.db                        ← SQLite: files, chunks, summaries
    patches/                        ← LLM-proposed diffs awaiting review
    config.toml                     ← per-project overrides
```

Each project directory is otherwise untouched. Librarian adds only `.llm_index/` and one git hook.

---

## Central config (config/projects.toml)

```toml
[[project]]
name = "Stock"
path = "/home/benbrandwood/Documents/dev/Stock"
docs_dir = "docs"
index_file = "docs/_docs_index.md"      # pre-existing manual index to seed from
rules_files = []                        # Stock's CLAUDE.md is permissions-only;
                                        # rules live inside docs under "Known
                                        # limitations/Gotchas" headings and are
                                        # picked up by the generic scanner
watch = true

[[project]]
name = "NMM_ollama"
path = "/home/benbrandwood/Documents/dev/NMM_ollama"
docs_dir = "docs"
index_file = ""                         # no pre-existing index
rules_files = ["memory.md", "claude.md"]
watch = true

[[project]]
name = "Gaetano-waveshare"
path = "/home/benbrandwood/Documents/dev/Gaetano/ADS1293-only-waveshare"
docs_dir = "docs"
index_file = ""
rules_files = ["CLAUDE.md", "new-project-guide.md"]  # CLAUDE.md §1 says
                                                     # "RE-READ THIS FILE AND
                                                     # new-project-guide.md" —
                                                     # both are session-critical
watch = true
```

`rules_files` is a hint, not a requirement. Projects that centralize rules (Gaetano, NMM) list them explicitly. Projects where rules are spread across docs (Stock) leave it empty and rely on the heading-based scanner (see `index_format.md` §Section rules).

---

## Data flow

```
git commit
    │
    ▼
.git/hooks/post-commit  (installed by: librarian install-hooks)
    │  calls: librarian post-commit <project> <hash>
    ▼
watcher.py / process_commit()
    │
    ├─► doc_mapper.py
    │       reads "Update when editing" column from INDEX.md / index.db
    │       returns: list of docs that may be stale
    │
    ├─► logs/changes.jsonl  ← append commit entry
    │
    └─► .llm_index/STATUS.md + flagged_docs.json
            appends: commit hash, timestamp, changed files, stale docs flagged
            (Claude reads STATUS.md at session start)

librarian index <project>  (run on demand or by systemd timer)
    │
    ├─► summariser.py  (Ollama qwen3:4b-instruct, or fw CLI if USE_FREE_WORKERS=1)
    │       summarises each doc (1–2 sentences); result cached in index.db
    │
    ├─► py_indexer.py  (AST; no LLM)
    │       extracts module/class/function docstrings from .py files
    │
    └─► .llm_index/INDEX.md  ← regenerated
```

---

## Model assignments

| Task | Model | Why |
|---|---|---|
| Short summaries (1–2 sentences) | qwen3:4b-instruct (2.5 GB) | Fits in VRAM with room to spare; fast |
| Short summaries via free-tier API | fw CLI (`summarise` task, P1 sensitivity) | Optional; set `USE_FREE_WORKERS=1` or toggle in dashboard — Groq/local only, never Gemini |
| Complex reasoning (e.g. determine which docs cover a changed module) | llama3.1:8b (4.9 GB) | Larger context window for multi-file analysis |
| Embeddings | nomic-embed-text via Ollama | CPU-only; frees GPU for chat model |
| Python source summaries | AST docstring extraction (`py_indexer.py`) | No LLM; stdlib only; zero cost |

The 4b model is the default for Ollama summaries. The free-workers bridge tries the fw CLI first (when enabled) and falls back to Ollama silently on any failure. The 8b model is used only for the initial doc-to-code mapping setup.

---

## What the local LLM does and does not do

**Does:**
- Write 1–2 sentence summaries of changed files and doc sections
- Compare a changed doc section to the diff of the files it covers, and produce a "this section may be stale: consider updating X" note
- Generate a draft update (as a diff) for doc sections that describe code that changed

**Does not:**
- Apply any change without human approval (all outputs are diffs in `patches/`)
- Run shell commands from model output
- Access the internet
- Touch files outside the project path
