# Librarian — Staged Implementation Process

**Librarian type:** reference

## Overview

This document formalises the 5-step safety ladder the user has been applying informally. The intent: new code and new procedures are implemented in stages that increase confidence incrementally, with human sign-off between stages. No stage is skipped. No stage N+1 begins until stage N is confirmed.

Librarian's role: plan documents live in the project's `docs/` folder with a stage table. STATUS.md tracks which stage the work is in. The local LLM can compare the stage acceptance criteria to the code/test state and report readiness for human review.

**Note:** This is a process template. The acceptance criteria below are generic examples. Active implementation plans live in each project's own `docs/plan-*.md` files.

---

## The 5 stages

### Stage 1 — Standalone prototype
Build the new code in isolation: a separate file, notebook, or branch with no dependency on the main codebase.

**Acceptance criteria:**
- [ ] The code runs without import errors.
- [ ] The happy path produces output matching the design intent.
- [ ] No connections to production databases, live feeds, or hardware.

**Librarian action:** None. The engineer works freely.

---

### Stage 2 — Dry run
Run the prototype against real (or representative) data with all writes and side-effects disabled.

**Acceptance criteria:**
- [ ] All reads succeed against the real data source.
- [ ] The dry-run log shows the expected actions (would write, would flash, would trade) without executing them.
- [ ] No unhandled exceptions on the representative dataset.

**Librarian action:** None automated. The engineer ticks the checklist items and updates the `**Status:**` line in the plan doc; Librarian scans for it on the next `librarian index`.

---

### Stage 3 — Test and measure
Run automated tests and collect performance metrics. Compare to an established baseline.

**Acceptance criteria:**
- [ ] All existing tests pass.
- [ ] New tests cover the core logic of the new feature.
- [ ] Metrics (accuracy, latency, Sharpe, F1, etc.) meet or exceed the established baseline documented in the plan.
- [ ] Any regression from the baseline is explicitly noted and either accepted or resolved.

**Librarian action:** Flags the plan doc as "ready for Stage 4 review" in STATUS.md. The engineer must explicitly advance to Stage 4 — this does not happen automatically.

---

### Stage 4 — Implement in a copy
Integrate the new code into a copy (branch or backup) of the main codebase.

**Acceptance criteria:**
- [ ] The main tests still pass with the integrated code.
- [ ] The copy runs end-to-end without errors.
- [ ] A diff of the copy vs main is reviewed by the engineer.

**Librarian action:** Can draft a doc update using `librarian draft-update <project> <doc>`. The engineer reviews the diff with `librarian apply-patch` / `revert-patch`.

---

### Stage 5 — Implement in main
Merge to main only after all prior stages are confirmed.

**Acceptance criteria:**
- [ ] Engineer explicitly confirms Stage 4 sign-off in STATUS.md or git commit message.
- [ ] A backup of the pre-merge state exists (zip, branch, or stash).
- [ ] All tests pass on main after merge.
- [ ] The plan doc is updated to reflect the final implementation.

**Librarian action:** After the merge commit, Librarian detects the changed files, flags any docs listed in "Update when editing", and can draft doc updates on request.

---

## Plan document template

Each new feature should have a plan doc in the project's `docs/` folder. Example filename: `macro_data_plan.md`.

```markdown
# <Feature name> — Implementation Plan

**Status:** Stage 2 — Dry run  
**Engineer:** [name]  
**Started:** YYYY-MM-DD  
**Last updated:** YYYY-MM-DD

## Goal
One paragraph: what this adds and why.

## Acceptance criteria
_(copied from the stage table above, specific to this feature)_

## Stage 1 — Standalone prototype
- [ ] ...
**Result:** PASS / FAIL — [date] [notes]

## Stage 2 — Dry run
- [ ] ...
**Result:** PASS / FAIL — [date] [notes]

## Stage 3 — Tests and metrics
Baseline: [metric and value from established results doc]
- [ ] ...
**Result:** PASS / FAIL — metric: X (baseline: Y)

## Stage 4 — Implement in copy
- [ ] ...
**Result:** PASS / FAIL — [date] [diff reviewed: yes/no]

## Stage 5 — Implement in main
- [ ] Engineer sign-off on Stage 4
- [ ] Backup created: [path]
- [ ] All tests pass on main
- [ ] Plan doc updated
**Result:** MERGED — [date] [commit hash]

## Code insertion points
_(All files and line ranges that need changing — prevents missed edits)_

| File | Change | Stage |
|---|---|---|
| src/models/feature_builder.py | Add VIX column to feature matrix | 4 |
| src/models/trainer.py | Add `macro_trend` to feature list | 4 |
| scripts/daily_pipeline.sh | Add step for macro_trend.py | 5 |

## Models, databases, or hardware affected
_(Anything that needs retraining, schema migration, or flashing)_

| Component | Change needed | When |
|---|---|---|
| direction model | Retrain after VIX added | Stage 5 |
```

---

## How Librarian tracks stage progress

STATUS.md's "Open tasks" section is seeded from plan docs by scanning for unchecked `[ ]` items in the highest incomplete stage. The engineer advances stages by ticking off items and setting the **Status:** line.

Librarian does not advance stages automatically. The only automatic action is flagging when all items in a stage are ticked and reporting "Stage N complete — ready for engineer review" in STATUS.md.

---

## Working conventions

These rules apply to all implementation work in this project:

- **Never skip a stage.** Each stage exists because the previous one has caught real problems.
- **Stage N+1 never begins until Stage N is explicitly confirmed.** Saying "it looks fine" is not confirmation; running the acceptance criteria is.
- **Every non-trivial feature gets a plan doc before coding starts.** The plan is the commitment; the code is the execution. If you can't write the acceptance criteria before you write the code, you don't understand the feature yet.
- **Dry-run before first real write.** Stage 2 is not optional for anything that touches a database, live feed, hardware, or external API.
- **The engineer advances stages; Librarian reports readiness.** Automation is a signal, not a gate.
