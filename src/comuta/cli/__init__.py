# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""Command line: start the app, or run --check, --setup or --purge."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .. import __version__
from ..paths import tilde
from ..registry import Registry, migrate_legacy_config, migrate_registry
from ..ui.app import Comuta
from . import check, purge, setup


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Keyboard-driven command launcher for the terminal.",
        epilog="Without a workspace file, a picker opens: recent workspaces, search, or create a new one.",
    )
    parser.add_argument("workspace", nargs="?", type=Path, help="workspace YAML file to open")
    parser.add_argument("-c", "--config", type=Path, help=argparse.SUPPRESS)  # old name of the argument
    parser.add_argument("--check", action="store_true", help="validate a workspace file and show what comuta will use")
    parser.add_argument("--setup", action="store_true",
                        help="create the starter workspace and an app menu entry (run it once after installing)")
    parser.add_argument("--purge", action="store_true",
                        help="delete the app menu entry, settings, recent workspaces and cache (run it before uninstalling)")
    parser.add_argument("-y", "--yes", action="store_true", help="with --purge: do not ask for confirmation")
    parser.add_argument("--version", action="version", version=f"comuta {__version__}")
    args = parser.parse_args()

    if args.purge:
        purge.run(args.yes)  # before the migrations below, which would only create files to delete
        return

    migrate_legacy_config()
    registry = Registry()
    migrate_registry(registry=registry)
    if args.setup:
        setup.run(registry)
        return

    workspace: Path | None = args.workspace or args.config
    if workspace is not None:
        workspace = workspace.expanduser().resolve()
        if not workspace.is_file():
            sys.exit(f"comuta: {tilde(workspace)} not found (run comuta without arguments to create one)")

    if args.check:
        check.run(workspace, registry)
        return

    Comuta(registry, workspace).run()
