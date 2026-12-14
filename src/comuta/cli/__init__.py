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
    parser.add_argument("workspace", nargs="*", type=Path, help="workspace YAML file to open (--check takes several)")
    parser.add_argument("-c", "--config", type=Path, help=argparse.SUPPRESS)  # old name of the argument
    parser.add_argument("--check", action="store_true",
                        help="validate workspace files (every problem, with line numbers) and show what comuta will use")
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

    given = [p.expanduser() for p in args.workspace + ([args.config] if args.config else [])]
    if args.check:
        check.run(given, registry)  # shown as typed
        return
    files = [p.resolve() for p in given]
    if len(files) > 1:
        parser.error("open one workspace at a time (only --check takes several files)")
    workspace = files[0] if files else None
    if workspace is not None and not workspace.is_file():
        sys.exit(f"comuta: {tilde(workspace)} not found (run comuta without arguments to create one)")

    Comuta(registry, workspace).run()
