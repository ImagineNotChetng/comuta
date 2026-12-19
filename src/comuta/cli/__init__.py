# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""Command line: `comuta [FILE]` starts the app; `comuta check|setup|purge|prompt` run a command."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .. import __version__
from ..paths import tilde
from ..registry import Registry, migrate_legacy_config, migrate_registry
from . import check, prompt, purge, setup

COMMANDS = {
    "check": "validate workspace files and show what comuta detected",
    "setup": "create the starter workspace and an app menu entry (run it once after installing)",
    "purge": "delete the app menu entry, settings, recent workspaces and cache (run it before uninstalling)",
    "prompt": "print a guide for AI agents that write workspace files, with this system's details",
}

EPILOG = "commands:\n" + "\n".join(f"  {name:<8}{help}" for name, help in COMMANDS.items()) + """

Run `comuta COMMAND --help` for a command's options. Without a workspace file, a
picker opens: recent workspaces, search, or create a new one. To open a file
whose name is also a command, write its path: comuta ./setup"""


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in COMMANDS:
        _command(argv[0], argv[1:])
        return

    parser = argparse.ArgumentParser(
        prog="comuta",
        usage="comuta [FILE]\n       comuta COMMAND [options]",
        description="Keyboard-driven command launcher for the terminal.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("workspace", nargs="?", type=Path, metavar="FILE", help="workspace YAML file to open")
    parser.add_argument("--version", action="version", version=f"comuta {__version__}")
    args = parser.parse_args(argv)

    workspace = args.workspace.expanduser().resolve() if args.workspace else None
    if workspace is not None and not workspace.is_file():
        sys.exit(f"comuta: {tilde(workspace)} not found (run comuta without arguments to create one)")

    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        # Started from an app menu or autostart entry without a terminal: without this
        # check the app draws into nowhere and one thread spins at 100% CPU.
        sys.exit("comuta: needs a terminal. In an app menu or autostart entry set Terminal=true, "
                 "or start it inside a terminal, for example: gnome-terminal -- comuta")

    from ..ui.app import Comuta  # Only the interactive path needs Textual.

    registry = _registry()
    Comuta(registry, workspace).run()


def _registry() -> Registry:
    """The registry, after moving settings of older versions into place."""
    migrate_legacy_config()
    registry = Registry()
    migrate_registry(registry=registry)
    return registry


def _command(name: str, argv: list[str]) -> None:
    description = COMMANDS[name][0].upper() + COMMANDS[name][1:] + "."
    parser = argparse.ArgumentParser(prog=f"comuta {name}", description=description)
    if name == "check":
        parser.add_argument("files", nargs="*", type=Path, metavar="FILE",
                            help="workspace files to check (default: the starter workspace). "
                                 "Exits with status 1 if any has an error.")
        args = parser.parse_args(argv)
        check.run([p.expanduser() for p in args.files], _registry())  # shown as typed
    elif name == "setup":
        parser.parse_args(argv)
        setup.run(_registry())
    elif name == "prompt":
        parser.epilog = "Example: comuta prompt > comuta-guide.md, or ask your agent to run it."
        parser.parse_args(argv)
        prompt.run()
    elif name == "purge":
        parser.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
        args = parser.parse_args(argv)
        purge.run(args.yes)  # no migrations first: they would only create files to delete
