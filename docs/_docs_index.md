# Librarian — Docs Index

> **Claude sessions:** you may edit the "Update when editing" column directly.
> Replace `(always)` with the specific source file(s) a doc covers
> (e.g. `src/router.py`) so Librarian can flag it stale when those files change.
> Keep `(always)` if the doc should be re-read every session regardless.

| Doc | Type | Update when editing |
|---|---|---|
| architecture.md | reference | librarian/watcher.py, librarian/indexer.py, librarian/doc_mapper.py, librarian/summariser.py, config/projects.toml |
| improvement_commentary.md | reference | librarian/staleness.py, librarian/mcp_server.py, librarian/client.py, librarian/config.py, librarian/gpu_lock.py, librarian/py_indexer.py, librarian/startup.py |
| git_monitoring.md | skill | librarian/watcher.py, librarian/doc_mapper.py, librarian/indexer.py, librarian/registry.py, librarian/templates/__init__.py, librarian/mcp_server.py, librarian/startup.py, librarian/stage_tracker.py, librarian/staleness.py |
| index_format.md | reference | librarian/indexer.py, librarian/summariser.py, librarian/doc_mapper.py, librarian/registry.py, librarian/stage_tracker.py, librarian/staleness.py, librarian/watcher.py |
| phases.md | skill | librarian/client.py, config/projects.toml, librarian/registry.py, librarian/watcher.py, librarian/doc_mapper.py, librarian/indexer.py, librarian/summariser.py |
| staged_implementation.md | plan | librarian/startup.py, librarian/registry.py, librarian/indexer.py, librarian/mcp_server.py, librarian/doc_mapper.py, librarian/stage_tracker.py, librarian/staleness.py, librarian/watcher.py, librarian/client.py, librarian/scaffolding.py, librarian/gui/app.py, librarian/gui/data.py, librarian/gui/detail_pane.py, librarian/gui/project_card.py, librarian/summariser.py, scripts/test_llm_rewrite.py, tests/test_client.py, tests/test_doc_mapper.py, tests/test_gui_data.py, tests/test_indexer.py, tests/test_mcp_server.py, tests/test_registry.py, tests/test_scaffolding.py, tests/test_stage_tracker.py, tests/test_staleness.py, tests/test_startup.py, tests/test_watcher.py |
