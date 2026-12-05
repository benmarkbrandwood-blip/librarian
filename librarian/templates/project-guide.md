# Project Guide

> **Re-read this file and `CLAUDE.md` at the start of every session, and again
> immediately after any context compaction.** A compaction summary carries the
> thread of the work; it does not carry the constraints or conventions. Losing
> either is how rules get broken or hard-won decisions get repeated.

This guide is generic. Every project that uses Librarian gets a copy. The
project-specific constraints live in `CLAUDE.md` at the repository root; this
file holds the conventions that transfer between projects. When this guide and
`CLAUDE.md` conflict, `CLAUDE.md` wins — it was written after the hardware was
in hand.

---

## 1. How to start every session

1. **Read `CLAUDE.md`** at the repository root. It carries the live state of
   the project: architecture, constraints, known issues, and working conventions
   specific to this build. Never begin work without it.
2. **Read `.llm_index/INDEX.md`** (or run `librarian read_index <project>` via
   MCP). It lists all docs, rules, open plans, and recent changes.
3. **Read `.llm_index/STATUS.md`** (or `librarian read_status <project>`). It
   shows open tasks from staged plans, stale doc flags, and recent commits.
4. If anything in STATUS.md says ⚠⚠ Likely stale, read that doc before
   touching the code it covers.

After a context compaction, re-read both `CLAUDE.md` and this guide in full.
The compaction summary preserves the thread of the work — it does not preserve
"never do X" or "the reason we chose Y". Those only live here and in `CLAUDE.md`.

---

## 2. Setting up CLAUDE.md on a new project

**This is the first thing to do, before any code.** It is also the step most
likely to be skipped.

Create `CLAUDE.md` at the repository root with these sections:

1. **Project overview** — what the project does, in two or three sentences.
2. **Current status** — what works, what is placeholder, what is unverified.
3. **Architecture** — directory layout, key files, how components connect.
4. **Build and development workflow** — exact command lines for build, test, run.
5. **Key files** — one row per file saying what it is for.
6. **Constraints and engineering notes** — the things that are true of this
   build and cannot be inferred from the code.
7. **Known issues and TODOs** — start this table on day one, even if the first
   row says "nothing verified yet". This is the most valuable section and the
   one people leave until last.
8. **Working conventions** — the rules for this project. Use §5 of this guide
   as a starting set and add project-specific ones.

**Update `CLAUDE.md` when the understanding changes**, at the moment it
changes, not at the end of a work session. A "Known Issues" row written the day
a fault is diagnosed is worth ten written from memory a fortnight later.

Three kinds of entry earn their place:

- **A fault, with the symptom it presented as.** Not "fixed the stall" but "uploads
  stalled at exactly 3–6 kB and looked like a network fault; it was 963 bytes of
  DMA-capable memory". The symptom is what a future session will have; the cause
  is what it needs.
- **Something tried that did not work**, with the mechanism. Without the
  mechanism the same idea returns, because it is still a good idea in the
  abstract.
- **An operator correction.** When the person you are working for tells you a
  premise you were reasoning from is wrong, that correction is more valuable
  than any code you wrote that day.

After creating `CLAUDE.md`, write one memory file pointing at it:

```markdown
---
name: project-claude-md
description: This project keeps its live constraints in CLAUDE.md at the repo root; re-read it every session and after every compaction.
type: project
---

The authoritative, continuously updated record of architecture, constraints,
known issues, and working conventions is `CLAUDE.md` at the repository root.
Read it at the start of every session and again immediately after any context
compaction. Add the pointer to `MEMORY.md`.
```

Add the pointer to `MEMORY.md` so it loads every session.

---

## 3. Plan documents

Every substantial feature or change gets a plan document in `docs/` **before
any code is written**. This is the working practice that pays off most
consistently.

**If `docs/` already exists, write the plan there immediately** — `docs/plan-<feature>.md`. Never place a plan document at the project root. If you find one there, move it to `docs/` and update `docs/_docs_index.md` before doing anything else.

### Shape of a plan document

1. **What is being asked for**, in the operator's words, before any
   interpretation. Write it first — it is startling how often the first
   paragraph you write is already a different problem from the one you were
   given.
2. **The two or three things that decide whether this is buildable at all.**
   Put these second, not last. If there is a fatal constraint, find it before
   writing any code.
3. **The architecture**, including what it deliberately does *not* do.
4. **Numbered stages, each with its own acceptance test**, chosen so that the
   early stages can be completed with minimal risk and no irreversible changes.
5. **What cannot be built, and what not to fake.** The plan is where this is
   recorded before anyone builds the workaround.
6. **Results appended to the same document as each stage completes**, with
   dates. The document becomes the record, and a stage that failed stays in it.

**Mark a plan as a plan in its first line.** Without that marker a six-month-old
design document is indistinguishable from a description of what the code does.

**When reality contradicts the plan, supersede it — do not rewrite it.** Add a
"Bring-up findings (supersedes conflicting details below)" section at the top,
and leave the original reasoning underneath, wrong. A correction is worth more
when the thing it corrects is still visible.

### A test at every stage, not a test at the end

Each stage ends with something you can observe, and you do not begin the next
stage until you have observed it. "It builds" is not observation.

### The rejected-ideas sibling

Every plan needs a sibling document recording what was tried, what it scored,
and **the mechanism by which it failed**. Not "we tried X and it did not work",
but "X fails because Y, and here is the evidence". Without the mechanism the
idea comes back, because it is still a good idea in the abstract.

### Staged implementation protocol

This project uses a five-stage safety process for all substantive changes.
See `docs/staged_implementation.md` for the full protocol.

The rule that cannot be skipped: **dry-run before the first write, check the
output, then commit before moving to the next stage.** Each stage that modifies
data or files should be committed before the next stage begins, so there is a
clean rollback point.

---

## 4. Document types

Every document in `docs/` should be one of these types:

| Type | When to use |
|---|---|
| **skill** | A numbered checklist or staged procedure — how to do a specific thing |
| **plan** | A feature or change written before the code — has `**Status:**` and acceptance criteria |
| **reference** | Facts about the system — schema, API, architecture, hardware |
| **rules** | Constraints and pitfalls — things that must not be violated |

Add `**Librarian type:** <type>` near the top of each document so Librarian
can classify it automatically.

For plan documents, also add `**Status:** Stage N — <description>` and update
it as work progresses.

**Update the docs index** (`docs/_docs_index.md`) when you add, remove, or
significantly change a document. The index has an "Update when editing" column
that maps source files to docs — keep it accurate so Librarian can track
staleness.

---

## 5. Working conventions

These transfer between projects. Record project-specific exceptions in `CLAUDE.md`.

**Don't commit unless asked.** Check, explain, and confirm before committing or
pushing anything. The exception is a commit explicitly requested by the operator.

**Dry-run before the first write.** For any operation that modifies files,
databases, or external state, show what will happen and get confirmation before
doing it.

**Keep diffs small.** Make one change at a time. A diff that is too large to
read is a diff that cannot be reviewed. Extract one thing at a time, and prefer
many small commits over one large one.

**Read the code before making architectural claims.** Do not assume a module
does something — open the file. Do not assume a function exists — grep for it.

**Understand before proceeding.** If a task is ambiguous, ask. A five-minute
clarification is cheaper than a day of work in the wrong direction.

**Don't add features that weren't asked for.** A bug fix doesn't need
surrounding cleanup. A one-shot operation doesn't need a helper. Three similar
lines is better than a premature abstraction.

**Prefer editing existing files** over creating new ones.

**Write comments only when the why is non-obvious.** A comment that describes
what the code does (which the code already describes) adds noise. A comment that
explains a hidden constraint, a subtle invariant, or a workaround for a known
bug earns its place.

---

## 6. Git, GitHub, and version control

These are the git conventions for every project.

### Before you commit

**Run `git status` before every commit**, not `git diff` alone. `git status`
shows untracked files; `git diff` does not.

**Add paths explicitly.** Never use `git add -A` or `git add .` in a
repository that holds data, build outputs, or secrets. Add named files or
directories only. Use `git add -u` to stage modifications to already-tracked
files if you are confident nothing untracked should be included.

**Check what a commit contains before pushing:**

```bash
git diff --cached --stat | tail -1
git diff --cached --name-only
```

A commit that is larger than expected — in file count or in bytes — should be
inspected before it goes anywhere.

### Commit messages

Write commit messages that say *why*, not just *what*. "Fix stale doc detection"
says what; "Fix stale doc detection — flag_doc was downgrading ⚠⚠ back to ⚠
when a second commit arrived" says why.

Use a short subject line (under 72 characters) and a body paragraph when the
reason needs explanation. Reference the stage or feature the commit belongs to.

**Don't amend published commits.** If a commit is already on a shared remote,
create a new one instead of amending.

### .gitignore: write it before the first commit

Include at minimum:

- Build outputs (`build/`, `*.bin`, `*.elf`, `*.map`, `__pycache__/`, `*.pyc`)
- Virtual environments (`.venv/`, `venv/`, `env/`)
- Generated files that can be rebuilt from source
- Data files and large binaries that don't belong in version history
- Local config and secrets (`.env`, `*.toml.local`, credentials files)

A `.gitignore` written after data has already been committed is too late — the
data is in the history. Write it on day one.

### Credentials and secrets

**Never commit credentials.** A personal access token, API key, password, or
private key embedded in a commit cannot be removed by deleting the file — the
history keeps it. Treat any committed secret as compromised and rotate it
immediately.

If a personal access token is needed to push to GitHub, use it on the command
line for the push only and do not write it into any file:

```bash
git push https://<token>@github.com/<user>/<repo>.git
```

Do not persist the token in the remote URL (`git remote set-url`) where it
appears in `git remote -v` output and in error messages.

### Pushing to GitHub

**Check what will be pushed before pushing:**

```bash
git log origin/main..HEAD --oneline     # commits not yet on remote
git diff origin/main..HEAD --stat       # files and size
```

**Push to feature branches** for any change that has not been reviewed. Only
push to `main` when the change is confirmed working and you have been asked to.

**Never force-push to `main`** unless explicitly instructed. A force-push to a
shared branch rewrites history that others may have already pulled.

### Personal data

Subject names, ages, measurements, and contact details must not be committed to
version control. Keep them in ignored files, refer to subjects by initials or
codes in anything committed, and do not paste them into documents intended for
sharing.

### Pre-send secret scanning

Before any text is sent to an external AI provider, scan it for accidental
credentials. The same accident that embeds a key in a commit can embed it in a
prompt. Add the following to any project that sends outbound prompts:

```python
import re

# Patterns sourced from gitleaks, detect-secrets, GitHub docs, AWS IAM docs,
# and RFC 6750. Compiled once at import time.
_SECRET_PATTERNS = {
    "generic_prefixed_key":  re.compile(r"\b(?:sk|ak|pk|rk)[-_][A-Za-z0-9][A-Za-z0-9_-]{19,}"),
    "anthropic_key":         re.compile(r"\bsk-ant-(?:api03|admin01)-[A-Za-z0-9_\-]{93}AA"),
    "openai_legacy_key":     re.compile(r"\bsk-[A-Za-z0-9]{20}T3BlbkFJ[A-Za-z0-9]{20}"),
    "aws_access_key_id":     re.compile(r"\b(?:A3T[A-Z0-9]|AKIA|ASIA|ABIA|ACCA)[A-Z2-7]{16}\b"),
    "private_key_header":    re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|PuTTY-User-Key-File-\d"),
    "github_token":          re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}"),
    "github_app_token_new":  re.compile(r"\bghs_[A-Za-z0-9_.\-]{36,}"),
    "github_fine_grained":   re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}"),
    "bearer_token":          re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]{20,}=*"),
}

def find_secrets(text: str) -> list[str]:
    """Return rule names that matched. Never return the matched text itself."""
    return [name for name, rx in _SECRET_PATTERNS.items() if rx.search(text)]
```

**Report only the rule name in any refusal message, never the matched text** —
logging the matched string defeats the purpose.

The generic `sk-/ak-` pattern has the highest false-positive rate. The
`generic_prefixed_key` line fires on any hyphenated slug starting with those
prefixes that is 20+ characters. The `\b` stops it matching inside words like
`task-` or `ask-`.

What these patterns do not cover: current formats for Google, Slack, Stripe and
other vendors. Extend from the [gitleaks rules file](https://github.com/gitleaks/gitleaks/blob/master/config/gitleaks.toml)
when adding new providers. See `docs/Pre-send Secret Scan Regex Patterns.md`
in free-workers for the full research notes and known false-positive analysis.

---

## 7. Using AI tools: research protocol

When Claude is about to build on an assumption about domain knowledge — a
published standard, an established method, a normal range, an accepted
algorithm — stop and check the assumption before proceeding.

For non-trivial domain questions, run a literature search on Perplexity.ai or a
similar tool. Draft the prompt; that is the part that takes skill. A good
research prompt includes:

1. **Instructions on form** — Markdown, inline citations (author, year, journal,
   DOI), primary sources over vendor material.
2. **Permission to disagree and find nothing** — "Where the literature
   disagrees, say so. Where you find nothing, say that explicitly — a clearly
   stated absence of evidence is a useful answer."
3. **Your specific setup**, in enough detail to judge relevance.
4. **The specific question**, with your own numbers or constraints.
5. **What you have already established**, so the answer doesn't repeat it.
6. **What a useful answer would change** — the decision that hangs on it.

After the answer comes back, record what it changed — and what it did not —
in the project's own documents, with the date.

---

## 8. First-week checklist

Roughly in order. The first few are about an hour and would have saved most of
a typical first week.

1. **Create `CLAUDE.md`**, write the memory file, add the `MEMORY.md` pointer,
   and put the re-read-after-compaction instruction at the top. §2
2. **Write `.gitignore`** before the first commit. §6
3. **Create `docs/`** with the four standard files from §4:
   `_docs_index.md`, `project-guide.md` (this file), `staged_implementation.md`.
4. **Run `librarian index <project>`** to generate `INDEX.md`. Install the
   post-commit hook so STATUS.md stays current.
5. **Write a plan document** before the first substantial feature. §3
6. **Record the first Known Issue** in `CLAUDE.md` — even if the row says
   "nothing verified yet". Start the habit.
7. **Commit the scaffolding** before writing any application code. A clean
   initial state is a free rollback point.

---

*This document is part of the Librarian project scaffolding. It is generic —
the project-specific constraints live in `CLAUDE.md`. When this guide and
`CLAUDE.md` conflict, `CLAUDE.md` wins.*
