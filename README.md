# Librarian

[![PyPI](https://img.shields.io/pypi/v/librarian-index)](https://pypi.org/project/librarian-index/)

A local service that watches your git repositories, maintains a machine-generated index document per project, and flags stale documentation to Claude AI sessions — without overwriting anything without your approval.

## What it does

After every commit, Librarian checks which files changed, looks up which docs are listed as covering those files, and writes a staleness flag to a `STATUS.md` file. At the start of a Claude session, Claude reads `INDEX.md` and `STATUS.md` instead of browsing the whole project — getting context in seconds rather than minutes.

```
git commit
    │
    ▼  (post-commit hook)
Librarian detects changed files
    │
    ├─► flags docs that may be stale  → STATUS.md
    └─► regenerates INDEX.md on request (with LLM summaries via Ollama)
```

Each project gets two generated files in `.llm_index/`:

- **`INDEX.md`** — rules/pitfalls, skill docs, plan docs, reference docs, recent changes, hotspot files
- **`STATUS.md`** — recent commits, ⚠ stale doc flags, open tasks

## Install

```bash
pip install librarian-index
# or
uv tool install librarian-index
```

## Requirements

- Python 3.10+
- [Git](https://git-scm.com/downloads) — Git for Windows includes the sh runtime needed for hooks
- [Ollama](https://ollama.com/download) running locally with:
  - `qwen3:4b-instruct` (summaries)
  - `nomic-embed-text` (embeddings)

## Setup

**Linux / macOS**

```bash
# 1. Pull required Ollama models
ollama pull qwen3:4b-instruct
ollama pull nomic-embed-text

# 2. Check everything is in place
librarian doctor

# 3. Set up your first project
librarian init
librarian add-project /path/to/your/project

# 4. Install git hooks
librarian install-hooks --all

# 5. (Optional) Add a desktop launcher
librarian install-desktop
```

**Windows** (run in PowerShell or Command Prompt)

```bat
:: 1. Pull required Ollama models
ollama pull qwen3:4b-instruct
ollama pull nomic-embed-text

:: 2. Check everything is in place
librarian doctor

:: 3. Set up your first project
librarian init
librarian add-project C:\path\to\your\project

:: 4. Install git hooks (requires Git for Windows)
librarian install-hooks --all
```

## Configuration

After `librarian init`, configuration lives in:

- **`~/.config/librarian/projects.toml`** — list of monitored projects
- **`~/.config/librarian/librarian.toml`** — Ollama settings and index tuning (optional; defaults are sensible)

Override the directory with `LIBRARIAN_HOME=/path/to/dir`. When running from a source checkout, `config/projects.toml` in the repo root is used as a fallback if the user config file doesn't exist.

```toml
[[project]]
name = "MyProject"
path = "/home/user/dev/MyProject"
docs_dir = "docs"
index_file = "docs/_docs_index.md"   # optional pre-existing manual index
rules_files = ["CLAUDE.md"]          # files holding session-critical rules
watch = true
```

`rules_files` is optional. Projects where rules are embedded in docs under "Known limitations / Gotchas" headings (rather than a central rules file) can leave it empty — Librarian's heading scanner picks them up automatically.

## Usage

```bash
# Check status of all projects
librarian status

# Generate INDEX.md for a project (calls Ollama; subsequent runs are cached)
librarian index Stock

# Install git hooks into all monitored projects
librarian install-hooks --all

# Check which docs are stale (runs LLM comparison)
librarian check-docs Stock

# Produce a rewritten draft for a stale doc
librarian draft-update Stock databases.md

# Apply or revert a draft
librarian apply-patch Stock databases.md
librarian revert-patch Stock databases.md

# Show open tasks from staged implementation plans
librarian track-stages Stock

# Install a desktop launcher (Linux only — adds to application menu)
librarian install-desktop

# Start the MCP server (use with Claude's MCP config)
librarian mcp-serve
```

## MCP server (Claude integration)

Add to `~/.claude.json`:

```json
{
  "mcpServers": {
    "librarian": {
      "type": "stdio",
      "command": "/path/to/Librarian/.venv/bin/librarian-mcp"
    }
  }
}
```

Install the MCP extra first: `pip install -e ".[mcp]"`

Available tools: `index_status`, `read_index`, `read_status`, `file_summary`, `get_chunk`, `search`, `draft_update_tool`

## Project guide (directing Claude sessions)

Every project Librarian manages gets a `docs/project-guide.md` created by
`librarian add-project`. It is a generic, portable guide — the project-specific
constraints live in `CLAUDE.md` at the repo root. Together, these two files tell
Claude how to work in a project without reading the entire codebase.

### Session startup

Each guide instructs Claude to do four things at the start of every session:

1. Read `CLAUDE.md` — live project constraints, architecture, known issues.
2. Read `.llm_index/INDEX.md` — all docs, rules, open plans, recent changes.
3. Read `.llm_index/STATUS.md` — open tasks, stale doc flags, recent commits.
4. If anything is flagged ⚠⚠ Likely stale, read that doc before touching its code.

After any context compaction, the guide instructs Claude to re-read both
`CLAUDE.md` and `project-guide.md` in full — the compaction summary preserves
the thread of the work but not the constraints.

### Plan documents and staged implementation

Every substantial feature or change gets a plan document in `docs/` **before
any code is written**. Each plan document has:

- Numbered stages with acceptance criteria at each stage.
- A `**Status:** Stage N — <description>` line that Librarian tracks.
- Results appended in-place as each stage completes, so the document becomes
  the record.

The five-stage safety process (see `docs/staged_implementation.md`):

| Stage | What happens | Regression gate |
|---|---|---|
| 1 — Prototype | Build in isolation, no production dependencies | Code runs, happy path matches intent |
| 2 — Dry run | Run against real data, all writes disabled | Log shows expected actions; no exceptions |
| 3 — Test and measure | Automated tests + metrics vs baseline | All existing tests pass; new tests cover core logic |
| 4 — Implement in copy | Integrate into branch or backup | Main tests still pass on the copy; diff reviewed |
| 5 — Implement in main | Merge only after Stage 4 sign-off | Backup exists; all tests pass on main |

The rule that cannot be skipped: **dry-run before the first write, commit
before moving to the next stage.** Each stage commit is a free rollback point.

Librarian scans plan docs for unchecked `[ ]` items in the current stage and
surfaces them in STATUS.md. When all items in a stage are ticked, Librarian
flags the stage as complete and ready for review — but it never advances stages
automatically.

### Working conventions

The guide carries a standard set of conventions into every project:

- **Don't commit unless asked.** Check, explain, and confirm first.
- **Dry-run before the first write.** Show what will happen and get confirmation.
- **Keep diffs small.** One change at a time; a diff too large to read cannot
  be reviewed.
- **Read the code before making architectural claims.** Open the file; grep for
  the function.

Project-specific overrides go in `CLAUDE.md`. When the two conflict, `CLAUDE.md`
wins.

### Free Workers (§8 of the guide)

The guide includes a §8 "Free Workers" section covering how to delegate small,
routine tasks (docstrings, type hints, renames, summaries) to free-tier AI APIs
rather than consuming Claude tokens. The router enforces privacy gates (P0–P2)
and quota limits automatically; Claude writes the task, reads the diff, and
decides what to apply. See `docs/project-guide.md §8` in any project, or
`librarian/templates/project-guide.md` for the canonical template.

---

## How INDEX.md sections work

| Section | Source | LLM? |
|---|---|---|
| Rules and pitfalls | Headings matching "Known limitations / Gotchas / Warning / Do not" in docs and rules_files | No |
| Skill documents | Docs with numbered checklists or Stage/Step headings | 1–2 sentence summary |
| Plan documents | Docs with `**Status:**` line + acceptance criteria | 1–2 sentence summary |
| Reference documents | Everything else | 1–2 sentence summary |
| Recent changes | `git log` last 14 days | No |
| Module hotspots | Most-committed files from `git log` | No |

## Development

```bash
# Run all unit tests (no Ollama needed)
.venv/bin/pytest tests/ -k "not integration"

# Run integration tests (requires Ollama)
.venv/bin/pytest tests/ -m integration
```

## Project status

| Phase | Description | Status |
|---|---|---|
| 0 | Prerequisites (Ollama, Python, git) | Done |
| 1 | LLM client + project registry | Done |
| 2 | Git hooks + change detection | Done |
| 3 | INDEX.md generation | Done |
| 4 | Rules/pitfalls extraction | Merged into Phase 3 |
| 5 | Doc staleness detection (LLM-assisted diff comparison) | Done |
| 6 | Expand to NMM\_ollama and Gaetano | Done |
| 7 | MCP server for Claude integration | Done |
| 8 | Staged implementation tracker | Done |
| 9 | Cross-platform distribution + project scaffolding | Done |
| 10 | Kivy dashboard | Done |

See `docs/phases.md` for the full plan.
