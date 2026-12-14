# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""`comuta --check`: validate a workspace file and show what comuta detected."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .. import paths
from .. import terminals
from ..config import Config, ConfigError, load_config
from ..paths import tilde
from ..registry import Registry


def run(workspace: Path | None, registry: Registry) -> None:
    """--check: validate a workspace file and show what comuta detected."""
    path = workspace or paths.DEFAULT_CONFIG
    config: Config | None = None
    if workspace is None and not path.exists():
        print(f"No starter workspace at {tilde(path)}. That is fine: pip, pipx and uv do not create one.")
        print("  check a workspace file:  comuta --check path/to/workspace.yaml")
        print("  create the starter:      comuta --setup")
        print("  or start comuta and use the New tab of the workspace picker.")
        print()
    else:
        try:
            config = load_config(path)
        except (OSError, ConfigError) as exc:
            sys.exit(f"{path}: {exc}")
        print(f"{path}: OK, workspace \"{config.name}\", {len(config.commands)} commands")
        trusted = {True: "trusted", False: "restricted", None: "not asked yet"}[registry.trusted(path.resolve())]
        print(f"trust:             {trusted}")
    shell = config.shell if config else os.environ.get("SHELL") or "/bin/bash"
    recorder = {"util-linux": "util-linux script", "bsd": "BSD script"}.get(
        terminals.script_flavor() or "", "none (output of terminal-mode commands is not recorded)")
    configured = config.terminal if config else None
    terminal = configured or " ".join(terminals.detect_terminal() or ["none found - set settings.terminal"])
    print(f"shell:             {shell}")
    print(f"terminal recorder: {recorder}")
    print(f"window terminal:   {terminal}{'' if configured else '  (auto-detected)'}")
