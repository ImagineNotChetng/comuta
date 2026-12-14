# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""Where comuta keeps its files (XDG Base Directory Specification), and path helpers.

Other modules read these as `paths.NAME`, so tests can point them elsewhere.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


CACHE_HOME = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")


STATE_HOME = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")


DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


DEFAULT_CONFIG = CONFIG_HOME / "comuta" / "commands.yaml"


TRUST_FILE = CONFIG_HOME / "comuta" / "trust.yaml"  # trust decisions: a setting


RECENT_FILE = STATE_HOME / "comuta" / "recent.yaml"  # recently opened workspaces: state


DESKTOP_FILE = DATA_HOME / "applications" / "comuta.desktop"
ICON_FILE = DATA_HOME / "icons" / "hicolor" / "scalable" / "apps" / "comuta.svg"


OLD_REGISTRY_FILE = CONFIG_HOME / "comuta" / "workspaces.yaml"  # 0.1.0 kept both in one file


LOG_DIR = CACHE_HOME / "comuta"


LAUNCH_DIR = Path.cwd()  # where comuta was started: default for Search and New


LEGACY_CONFIG_DIR = CONFIG_HOME / "cmdpanel"  # comuta was called cmdpanel before 0.1.0


def tilde(path: Path | str) -> str:
    text, home = str(path), str(Path.home())
    return "~" + text[len(home):] if text == home or text.startswith(home + os.sep) else text


def ago(timestamp: float) -> str:
    if not timestamp:
        return ""
    delta = time.time() - timestamp
    for unit, seconds in (("d", 86400), ("h", 3600), ("m", 60)):
        if delta >= seconds:
            return f"{int(delta // seconds)}{unit} ago"
    return "just now"
