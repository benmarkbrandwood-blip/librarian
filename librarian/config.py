"""Resolve Librarian's configuration and project registry paths.

Resolution order (first match wins):
  1. $LIBRARIAN_HOME/ if the env var is set
  2. ~/.config/librarian/ if projects.toml already exists there
  3. <package_root>/config/ — dev/editable-install fallback
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_PACKAGE_DIR = Path(__file__).parent
_DEV_CONFIG_DIR = _PACKAGE_DIR.parent / "config"


def _user_config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "librarian"


def config_files() -> tuple[Path, Path]:
    """Return (projects_toml, librarian_toml) for the current environment."""
    env = os.environ.get("LIBRARIAN_HOME")
    if env:
        d = Path(env)
        return d / "projects.toml", d / "librarian.toml"

    user = _user_config_dir()
    if (user / "projects.toml").exists():
        return user / "projects.toml", user / "librarian.toml"

    return _DEV_CONFIG_DIR / "projects.toml", _DEV_CONFIG_DIR / "librarian.toml"


def init_config_dir() -> Path:
    """Directory where 'librarian init' should write new config files.

    Always the user config dir (or $LIBRARIAN_HOME), never the package directory.
    """
    env = os.environ.get("LIBRARIAN_HOME")
    if env:
        return Path(env)
    return _user_config_dir()
