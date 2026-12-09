"""librarian CLI — entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from librarian.client import OllamaClient
from librarian.indexer import build_index
from librarian.registry import load_registry
from librarian.staleness import apply_patch, check_docs, draft_update, revert_patch
from librarian.watcher import install_hook, process_commit


from librarian.config import config_files, init_config_dir

_DEFAULT_PROJECTS, _DEFAULT_CONFIG = config_files()


def cmd_status(args: list[str]) -> None:
    """Print project count and Ollama availability."""
    registry = load_registry(_DEFAULT_PROJECTS)
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))

    ollama_ok = client.is_available()
    ollama_status = "OK" if ollama_ok else "UNAVAILABLE — run 'ollama serve'"

    print(f"Ollama: {ollama_status}")
    print(f"Projects: {len(registry.projects)}")
    for proj in registry.projects:
        watch = "watching" if proj.watch else "not watching"
        index_exists = "index exists" if proj.index_md_path.exists() else "not yet indexed"
        print(f"  {proj.name}  {proj.path}  [{watch}]  [{index_exists}]")


def cmd_install_hooks(args: list[str]) -> None:
    """Install post-commit hooks into one or all monitored projects."""
    registry = load_registry(_DEFAULT_PROJECTS)

    if args and args[0] == "--all":
        targets = registry.projects
    elif args:
        targets = [registry.get(args[0])]
    else:
        print("Usage: librarian install-hooks <ProjectName> | --all")
        sys.exit(1)

    for proj in targets:
        try:
            hook_path = install_hook(proj)
            print(f"  {proj.name}: hook installed at {hook_path}")
        except FileNotFoundError as e:
            print(f"  {proj.name}: SKIP — {e}")


def cmd_index(args: list[str]) -> None:
    """Scan and index projects.

    Usage:
      librarian index <ProjectName> [--annotate] [--reannotate] [--all]

    --annotate    write **Librarian type:** into docs that don't have it yet
    --reannotate  overwrite existing type annotations with fresh heuristics
    --all         index every project in projects.toml
    """
    annotate = "--annotate" in args
    reannotate = "--reannotate" in args
    do_all = "--all" in args
    names = [a for a in args if not a.startswith("--")]

    if not names and not do_all:
        print("Usage: librarian index <ProjectName> [--annotate] [--reannotate] [--all]")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))

    targets = registry.projects if do_all else [registry.get(names[0])]

    for proj in targets:
        print(f"Indexing {proj.name}…")
        index_path = build_index(proj, client, annotate=annotate, reannotate=reannotate)
        tokens = len(index_path.read_text(encoding="utf-8")) // 4
        print(f"  Done — {tokens} tokens: {index_path}")


def cmd_dashboard(args: list[str]) -> None:
    """Launch the Kivy dashboard GUI.

    Usage: librarian dashboard
    Requires: pip install -e ".[gui]"
    """
    try:
        from librarian.gui.app import run_dashboard
    except ImportError:
        print('Error: Kivy not installed. Run: pip install -e ".[gui]"')
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))
    run_dashboard(registry, projects_toml=_DEFAULT_PROJECTS, ollama_client=client)


def cmd_mcp_serve(args: list[str]) -> None:
    """Start the Librarian MCP server over stdio.

    Usage: librarian mcp-serve
    Add to Claude's MCP config as: {"command": "/path/to/.venv/bin/librarian-mcp"}
    """
    from librarian.mcp_server import main as mcp_main
    mcp_main()


def cmd_check_docs(args: list[str]) -> None:
    """Run LLM staleness check on ⚠ Review docs.

    Usage: librarian check-docs <ProjectName>
    """
    if not args:
        print("Usage: librarian check-docs <ProjectName>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))

    results = check_docs(proj, client)
    if not results:
        print(f"[librarian] {proj.name} — no ⚠ Review docs to check")
        return
    for r in results:
        section = r.get("section") or "unknown"
        reason = r.get("reason") or "—"
        print(f"  {r['doc_name']} — {r['status']} (section: {section}) — {reason}")


def cmd_draft_update(args: list[str]) -> None:
    """Produce an LLM-rewritten draft for a stale doc.

    Usage: librarian draft-update <ProjectName> <doc_name>
    """
    if len(args) < 2:
        print("Usage: librarian draft-update <ProjectName> <doc_name>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])
    doc_name = args[1]
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))

    proposed_path = draft_update(proj, client, doc_name)
    print(f"[librarian] Draft written: {proposed_path}")
    diff_path = proposed_path.with_suffix("").with_suffix(".diff")
    if diff_path.exists():
        print(f"[librarian] Diff: {diff_path}")


def cmd_apply_patch(args: list[str]) -> None:
    """Apply an LLM-proposed draft to the actual doc.

    Usage: librarian apply-patch <ProjectName> <doc_name>
    """
    if len(args) < 2:
        print("Usage: librarian apply-patch <ProjectName> <doc_name>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])
    doc_name = args[1]

    original_path = apply_patch(proj, doc_name)
    print(f"[librarian] Patch applied. Original backed up to: {original_path}")


def cmd_revert_patch(args: list[str]) -> None:
    """Revert an applied patch, restoring the original doc.

    Usage: librarian revert-patch <ProjectName> <doc_name>
    """
    if len(args) < 2:
        print("Usage: librarian revert-patch <ProjectName> <doc_name>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])
    doc_name = args[1]

    doc_path = revert_patch(proj, doc_name)
    print(f"[librarian] Reverted: {doc_path}")


def cmd_track_stages(args: list[str]) -> None:
    """Scan plan docs for open tasks and completed stages.

    Usage: librarian track-stages <ProjectName>
    """
    if not args:
        print("Usage: librarian track-stages <ProjectName>")
        sys.exit(1)

    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(args[0])

    from librarian.stage_tracker import scan_plan_docs
    result = scan_plan_docs(proj)

    open_tasks = result["open_tasks"]
    complete_stages = result["complete_stages"]

    if not open_tasks and not complete_stages:
        print(f"[librarian] {proj.name} — no staged plan docs found")
        return

    if open_tasks:
        print(f"[librarian] {proj.name} — open tasks:")
        for task in open_tasks:
            print(f"  Stage {task['stage']} ({task['doc']}): {task['task']}")

    if complete_stages:
        print(f"[librarian] {proj.name} — stages ready to advance:")
        for item in complete_stages:
            print(f"  {item['doc']} — Stage {item['stage']} complete")


_REQUIRED_MODELS = ["qwen3:4b-instruct"]

_INSTALL_INSTRUCTIONS = """\
Librarian requires the following external dependencies (not installed by pip):

  Python 3.10+   https://www.python.org/downloads/
  Git            https://git-scm.com/downloads  (Git for Windows includes sh, needed for hooks)
  Ollama         https://ollama.com/download

After installing Ollama, pull the required model:
  ollama pull qwen3:4b-instruct

Then start the server (or enable the system service):
  ollama serve
"""


def cmd_doctor(args: list[str]) -> None:
    """Check all prerequisites for Librarian.

    Usage: librarian doctor
    """
    import shutil

    print(_INSTALL_INSTRUCTIONS)
    print("Checking installed dependencies...\n")

    ok = True

    # Python version
    major, minor = sys.version_info[:2]
    if (major, minor) >= (3, 10):
        print(f"  OK    Python {major}.{minor}")
    else:
        print(f"  FAIL  Python {major}.{minor} — requires 3.10+  →  https://www.python.org/downloads/")
        ok = False

    # Git
    git_bin = shutil.which("git")
    if git_bin:
        print(f"  OK    git found at {git_bin}")
    else:
        print("  FAIL  git not found in PATH — required for hooks  →  https://git-scm.com/downloads")
        ok = False

    # Ollama CLI
    ollama_bin = shutil.which("ollama")
    if ollama_bin:
        print(f"  OK    ollama CLI found at {ollama_bin}")
    else:
        print("  WARN  ollama CLI not found in PATH  →  https://ollama.com/download")

    # Ollama server reachable
    from librarian.client import OllamaClient
    client = OllamaClient(config_path=str(_DEFAULT_CONFIG))
    server_ok = client.is_available()
    if server_ok:
        print("  OK    Ollama server responding at localhost:11434")
    else:
        print("  FAIL  Ollama server not responding  →  run: ollama serve")
        ok = False

    # Required models
    if server_ok:
        try:
            import httpx as _httpx
            resp = _httpx.get("http://localhost:11434/api/tags", timeout=5)
            installed_tags = {m["name"] for m in resp.json().get("models", [])}
            for model in _REQUIRED_MODELS:
                # Match exact name or any tagged variant (e.g. qwen3:4b-instruct-q4_K_M)
                if any(t == model or t.startswith(model + ":") or t.startswith(model + "-") for t in installed_tags):
                    print(f"  OK    model {model}")
                else:
                    print(f"  FAIL  model {model} not found  →  run: ollama pull {model}")
                    ok = False
        except Exception:
            print("  SKIP  model check — could not query Ollama tags endpoint")
    else:
        for model in _REQUIRED_MODELS:
            print(f"  SKIP  model {model} — Ollama server not running")

    # config paths (resolved at startup — show source)
    import os as _os
    if _os.environ.get("LIBRARIAN_HOME"):
        _cfg_src = "LIBRARIAN_HOME"
    elif _DEFAULT_PROJECTS.exists() and str(_DEFAULT_PROJECTS).startswith(str(Path.home())):
        _cfg_src = "~/.config/librarian"
    else:
        _cfg_src = "package default"
    if _DEFAULT_PROJECTS.exists():
        print(f"  OK    projects.toml  [{_cfg_src}]  {_DEFAULT_PROJECTS}")
    else:
        print(f"  WARN  no projects.toml  →  run: librarian init")
        print(f"        will create at: {init_config_dir() / 'projects.toml'}")

    # MCP package
    try:
        import mcp  # noqa: F401
        print("  OK    mcp package installed")
    except ImportError:
        print("  WARN  mcp package not installed  →  run: pip install \"librarian-index[mcp]\"")

    print()
    if ok:
        print("[librarian] doctor: all checks passed")
    else:
        print("[librarian] doctor: some checks failed — see above")
        sys.exit(1)


def cmd_add_project(args: list[str]) -> None:
    """Add a project to Librarian with standard doc structure.

    Usage: librarian add-project <path> [--docs-dir <dir>] [--force]

    Creates docs/, CLAUDE.md, project-guide.md, staged_implementation.md,
    _docs_index.md, and .gitignore entries if they don't exist.
    Then adds the project to projects.toml and runs the initial index.
    """
    import shutil

    force = "--force" in args
    args = [a for a in args if a != "--force"]

    docs_dir = "docs"
    if "--docs-dir" in args:
        idx = args.index("--docs-dir")
        docs_dir = args[idx + 1]
        args = args[:idx] + args[idx + 2:]

    if not args:
        print("Usage: librarian add-project <path> [--docs-dir <dir>] [--force]")
        sys.exit(1)

    project_path = Path(args[0]).resolve()
    if not project_path.exists():
        print(f"Error: path does not exist: {project_path}")
        sys.exit(1)

    project_name = project_path.name

    from librarian.scaffolding import scaffold_plan, apply_scaffold

    plan = scaffold_plan(project_path, docs_dir)

    print(f"\n[librarian] add-project: {project_name} at {project_path}")
    print(f"  docs dir: {docs_dir}/\n")

    if plan["to_create"]:
        print("  Will create:")
        for dest, _ in plan["to_create"]:
            print(f"    + {dest.relative_to(project_path)}")
    if plan["to_skip"]:
        print("  Will skip (already exist):")
        for dest, reason in plan["to_skip"]:
            print(f"    - {dest.relative_to(project_path)}  ({reason})")

    if not force:
        answer = input("\n  Proceed? [y/N] ").strip().lower()
        if answer != "y":
            print("  Cancelled.")
            return

    result = apply_scaffold(project_path, project_name, docs_dir)
    print(f"\n  Created {len(result['created'])} file(s):")
    for path in result["created"]:
        print(f"    {path.relative_to(project_path)}")

    from librarian.registry import register_project
    try:
        register_project(_DEFAULT_PROJECTS, project_name, project_path, docs_dir)
        print(f"\n  Registered '{project_name}' in {_DEFAULT_PROJECTS}")
    except ValueError as e:
        print(f"\n  Note: {e}")

    print(f"\n[librarian] Next steps:")
    print(f"  1. librarian install-hooks {project_name}")
    print(f"  2. librarian index {project_name}")
    print(f"  3. Edit CLAUDE.md with project-specific constraints")


_WATCH_SERVICE = """\
[Unit]
Description=Librarian — periodic index and stale-doc review for all watched projects
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart={librarian_bin} index --all
StandardOutput=journal
StandardError=journal
"""

_WATCH_TIMER_INTERVAL = """\
[Unit]
Description=Librarian index timer — fires every {interval_min} minute(s)

[Timer]
OnBootSec=1min
OnUnitActiveSec={interval_min}min
RandomizedDelaySec=30
Persistent=true

[Install]
WantedBy=timers.target
"""

_WATCH_TIMER_NIGHTLY = """\
[Unit]
Description=Librarian nightly index — reviews all watched projects for stale docs

[Timer]
OnCalendar=*-*-* {hour:02d}:00:00 UTC
RandomizedDelaySec=600
Persistent=true

[Install]
WantedBy=timers.target
"""


def cmd_install_watch(args: list[str]) -> None:
    """Install a systemd user timer that re-indexes all watched projects.

    Usage: librarian install-watch [--interval N] [--hour N]

    --interval N   Re-index every N minutes (e.g. 15). Idle runs cost nothing
                   because unchanged files are served from cache with no LLM calls.
    --hour N       Nightly mode: run once daily at this UTC hour (default: 2).
                   Cannot be combined with --interval.

    If neither flag is given, defaults to nightly at 02:00 UTC.
    """
    import shutil
    import subprocess

    interval_min: int | None = None
    hour = 2

    if "--interval" in args:
        idx = args.index("--interval")
        try:
            interval_min = int(args[idx + 1])
            if interval_min < 1:
                raise ValueError
        except (IndexError, ValueError):
            print("Error: --interval requires a positive integer (minutes)")
            sys.exit(1)
    elif "--hour" in args:
        idx = args.index("--hour")
        try:
            hour = int(args[idx + 1])
        except (IndexError, ValueError):
            print("Error: --hour requires an integer argument")
            sys.exit(1)

    librarian_bin = shutil.which("librarian") or str(_LIBRARIAN_ROOT / ".venv" / "bin" / "librarian")
    systemd_dir = Path.home() / ".config" / "systemd" / "user"
    systemd_dir.mkdir(parents=True, exist_ok=True)

    service_path = systemd_dir / "librarian-watch.service"
    timer_path   = systemd_dir / "librarian-watch.timer"

    service_path.write_text(
        _WATCH_SERVICE.format(librarian_bin=librarian_bin),
        encoding="utf-8",
    )

    if interval_min is not None:
        timer_text = _WATCH_TIMER_INTERVAL.format(interval_min=interval_min)
        schedule_desc = f"every {interval_min} minute(s)"
    else:
        timer_text = _WATCH_TIMER_NIGHTLY.format(hour=hour)
        schedule_desc = f"nightly at {hour:02d}:00 UTC"

    timer_path.write_text(timer_text, encoding="utf-8")
    print(f"  wrote {service_path}")
    print(f"  wrote {timer_path}")

    for cmd in [
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", "--now", "librarian-watch.timer"],
    ]:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  ERROR running {' '.join(cmd)}:\n{result.stderr.strip()}")
            sys.exit(1)

    print(f"[librarian] watch timer installed — runs {schedule_desc}")
    print("  Next fire: run 'systemctl --user list-timers librarian-watch.timer' to check")


def cmd_uninstall_watch(args: list[str]) -> None:
    """Remove the Librarian systemd watch timer.

    Usage: librarian uninstall-watch
    """
    import subprocess

    systemd_dir = Path.home() / ".config" / "systemd" / "user"
    for cmd in [
        ["systemctl", "--user", "disable", "--now", "librarian-watch.timer"],
    ]:
        subprocess.run(cmd, capture_output=True)  # ignore errors if not installed

    for name in ("librarian-watch.service", "librarian-watch.timer"):
        path = systemd_dir / name
        if path.exists():
            path.unlink()
            print(f"  removed {path}")

    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
    print("[librarian] watch timer uninstalled")


def cmd_init(args: list[str]) -> None:
    """Global setup: check Ollama, create projects.toml if missing.

    Usage: librarian init
    """
    print("[librarian] init: checking setup...")

    # Run doctor checks
    cmd_doctor([])

    # Create default projects.toml in the user config directory
    target = init_config_dir() / "projects.toml"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_text(
            "# Librarian project registry\n"
            "# Add projects here using [[project]] sections.\n"
            "# Example:\n"
            "#\n"
            "# [[project]]\n"
            '# name = "MyProject"\n'
            '# path = "/home/user/dev/MyProject"\n'
            '# docs_dir = "docs"\n'
            '# watch = true\n',
            encoding="utf-8",
        )
        print(f"[librarian] Created {target}")
    else:
        print(f"[librarian] {target} already exists")

    print("[librarian] init complete. Run 'librarian add-project <path>' to add your first project.")


def cmd_install_desktop(args: list[str]) -> None:
    """Install a desktop launcher for 'librarian dashboard' (Linux only).

    Creates ~/.local/share/applications/librarian-dashboard.desktop using the
    currently-active librarian binary so the launcher works for pip, pipx, or
    dev installs equally.
    """
    import shutil
    import subprocess

    if sys.platform != "linux":
        print("[librarian] install-desktop: only supported on Linux (XDG desktop)")
        sys.exit(1)

    librarian_exe = shutil.which("librarian")
    if not librarian_exe:
        print("[librarian] install-desktop: 'librarian' not found in PATH")
        sys.exit(1)

    desktop_dir = Path.home() / ".local" / "share" / "applications"
    desktop_dir.mkdir(parents=True, exist_ok=True)
    desktop_path = desktop_dir / "librarian-dashboard.desktop"

    content = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Librarian\n"
        "Comment=Documentation index dashboard\n"
        f"Exec={librarian_exe} dashboard\n"
        "Icon=accessories-text-editor\n"
        "Terminal=false\n"
        "Categories=Development;Utility;\n"
        "StartupNotify=true\n"
    )
    desktop_path.write_text(content, encoding="utf-8")
    print(f"[librarian] Created {desktop_path}")

    # Refresh the desktop database so the launcher appears immediately
    for tool in ("update-desktop-database", "xdg-desktop-menu"):
        if shutil.which(tool):
            try:
                subprocess.run([tool, str(desktop_dir)], capture_output=True, timeout=10)
            except Exception:
                pass
            break

    print("[librarian] Launcher installed — look for 'Librarian' in your application menu.")


def cmd_post_commit(args: list[str]) -> None:
    """Called by the git post-commit hook: librarian post-commit <project> <hash>."""
    if len(args) < 2:
        print("Usage: librarian post-commit <ProjectName> <commit_hash>")
        sys.exit(1)

    project_name, commit_hash = args[0], args[1]
    registry = load_registry(_DEFAULT_PROJECTS)
    proj = registry.get(project_name)
    entry = process_commit(proj, commit_hash)

    stale = entry.get("stale_docs", {})
    if stale:
        print(f"[librarian] {project_name} — {len(stale)} doc(s) flagged ⚠: {', '.join(stale)}")
    else:
        print(f"[librarian] {project_name} — no stale docs detected")


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print("Usage: librarian <command> [args]")
        print("Commands: status, init, doctor, add-project, install-hooks, install-watch,")
        print("          uninstall-watch, install-desktop, index, post-commit, check-docs,")
        print("          draft-update, apply-patch, revert-patch, track-stages, mcp-serve, dashboard")
        sys.exit(1)

    command = args[0]
    rest = args[1:]

    commands = {
        "status": cmd_status,
        "init": cmd_init,
        "doctor": cmd_doctor,
        "add-project": cmd_add_project,
        "install-hooks": cmd_install_hooks,
        "install-watch": cmd_install_watch,
        "uninstall-watch": cmd_uninstall_watch,
        "index": cmd_index,
        "post-commit": cmd_post_commit,
        "check-docs": cmd_check_docs,
        "draft-update": cmd_draft_update,
        "apply-patch": cmd_apply_patch,
        "revert-patch": cmd_revert_patch,
        "mcp-serve": cmd_mcp_serve,
        "track-stages": cmd_track_stages,
        "dashboard": cmd_dashboard,
        "install-desktop": cmd_install_desktop,
    }

    if command in commands:
        commands[command](rest)
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
