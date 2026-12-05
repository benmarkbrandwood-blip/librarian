# Widget Rollout — Implementation Plan

**Status:** Stage 2 — Dry run
**Started:** 2026-11-01

## Goal

Roll out the new widget pipeline to production with full test coverage.

## Acceptance criteria

- All existing tests pass
- Widget count accuracy >= 0.80

## Stage 1 — Standalone prototype

- [ ] Prototype written in isolation
- [ ] Happy path produces correct output
**Result:** PASS — 2026-11-05

## Stage 2 — Dry run

- [ ] Dry-run log shows expected actions without executing
- [ ] No unhandled exceptions

## Stage 3 — Tests and metrics

Baseline: accuracy 0.78 (previous pipeline)
- [ ] New tests added
- [ ] Accuracy >= 0.80

## Code insertion points

| File | Change | Stage |
|---|---|---|
| src/feeds/widget_store.py | Add new widget type | 4 |
| src/models/widget_trainer.py | Add training step | 4 |
