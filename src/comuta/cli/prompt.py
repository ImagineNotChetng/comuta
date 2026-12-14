# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""`comuta prompt`: a guide for AI agents that write workspace files, filled in for this system."""
from __future__ import annotations

import os
import re
from importlib.resources import files
from pathlib import Path

from .. import __version__, paths, terminals
from ..config import GROUP_KEYS, MODES, SETTINGS_KEYS, TOP_KEYS
from ..paths import tilde


def _codes(names) -> str:
    return ", ".join(f"`{n}`" for n in names)


def prompt_text() -> str:
    values = {
        "version": __version__,
        "os": terminals.os_label(),
        "shell": os.environ.get("SHELL") or "/bin/bash",
        "window_terminal": terminals.window_terminal_label(),
        "recorder": terminals.recorder_label(),
        "personal_workspace": tilde(paths.DEFAULT_CONFIG),
        "cwd": tilde(Path.cwd()),
        "top_keys": _codes(TOP_KEYS),
        "settings_keys": _codes(SETTINGS_KEYS),
        "group_keys": _codes(GROUP_KEYS),
        "modes": _codes(MODES),
    }
    template = files("comuta").joinpath("prompt.md").read_text()
    # Only {name} placeholders listed above; any other brace is left alone.
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), template)


def run() -> None:
    """comuta prompt: print the guide, ready to give to an AI agent."""
    print(prompt_text(), end="")
