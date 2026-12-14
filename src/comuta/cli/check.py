# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""`comuta --check`: validate workspace files and show what comuta detected."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .. import paths
from .. import terminals
from ..config import Config, check_config
from ..paths import tilde
from ..registry import Registry


def run(workspaces: list[Path], registry: Registry) -> None:
    """--check: validate workspace files; for one file, also show what comuta detected.

    Exits with status 1 if any file has errors, so it can run in CI or a pre-commit hook.
    """
    if not workspaces and not paths.DEFAULT_CONFIG.exists():
        print(f"No starter workspace at {tilde(paths.DEFAULT_CONFIG)}. That is fine: pip, pipx and uv do not create one.")
        print("  check a workspace file:  comuta --check path/to/workspace.yaml")
        print("  create the starter:      comuta --setup")
        print("  or start comuta and use the New tab of the workspace picker.")
        print()
        _environment(None)
        return
    files = workspaces or [paths.DEFAULT_CONFIG]
    configs = [_check_file(path) for path in files]
    if not all(configs):
        sys.exit(1)
    if len(files) == 1:
        trusted = {True: "trusted", False: "restricted", None: "not asked yet"}[registry.trusted(files[0].resolve())]
        print(f"trust:             {trusted}")
        _environment(configs[0])


def _check_file(path: Path) -> Config | None:
    """Print every problem of one file as `file:line: error: ...`, then a summary line."""
    shown = tilde(path)
    try:
        config, problems = check_config(path)
    except OSError as exc:
        print(f"{shown}: error: cannot read it ({exc.strerror or exc})")
        return None
    for problem in problems:
        place = f"{shown}:{problem.line}" if problem.line else shown
        print(f"{place}: {'error' if problem.error else 'warning'}: {problem.message}")
    errors = sum(p.error for p in problems)
    warnings = len(problems) - errors
    note = f", {warnings} warning{'s' * (warnings != 1)}" if warnings else ""
    if config is None:
        print(f"{shown}: {errors} error{'s' * (errors != 1)}{note} - comuta will not load this file")
    else:
        print(f'{shown}: OK, workspace "{config.name}", {len(config.commands)} commands{note}')
    return config


def _environment(config: Config | None) -> None:
    shell = config.shell if config else os.environ.get("SHELL") or "/bin/bash"
    recorder = {"util-linux": "util-linux script", "bsd": "BSD script"}.get(
        terminals.script_flavor() or "", "none (output of terminal-mode commands is not recorded)")
    configured = config.terminal if config else None
    terminal = configured or " ".join(terminals.detect_terminal() or ["none found - set settings.terminal"])
    print(f"shell:             {shell}")
    print(f"terminal recorder: {recorder}")
    print(f"window terminal:   {terminal}{'' if configured else '  (auto-detected)'}")
