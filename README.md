# Librarian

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

## Requirements

- Python 3.10+
- [Ollama](https://ollama.com/) running locally with:
  - `qwen3:4b-instruct` (summaries)
  - `nomic-embed-text` (embeddings, Phase 7+)

## Setup

```bash
# 1. Create venv and install
python3 -m venv .venv
.venv/bin/pip install -e .

# 2. Pull required Ollama models
ollama pull nomic-embed-text   # qwen3:4b-instruct assumed already present

# 3. Edit config/projects.toml to add your projects (see below)

# 4. Install git hooks
.venv/bin/librarian install-hooks --all

# 5. Check everything
.venv/bin/librarian status
```

## Configuration

**`config/projects.toml`** — list of monitored projects:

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

**`config/librarian.toml`** — Ollama settings and index tuning (defaults are sensible).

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
| 9 | Cross-platform distribution + project scaffolding | Next |
| 10 | Kivy dashboard | Pending |

See `docs/phases.md` for the full plan.
