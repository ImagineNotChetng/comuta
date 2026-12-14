# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""`comuta purge`: delete what comuta and `comuta setup` created."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from .. import paths
from ..paths import tilde


def purge_targets() -> list[Path]:
    """Everything comuta and `comuta setup` create outside the program itself."""
    return [
        paths.DESKTOP_FILE, paths.ICON_FILE,
        paths.CONFIG_HOME / "comuta", paths.STATE_HOME / "comuta", paths.CACHE_HOME / "comuta",
    ]


def run(yes: bool = False) -> None:
    """comuta purge: delete the menu entry, settings, state and cache. The program stays."""
    existing = [t for t in purge_targets() if t.exists() or t.is_symlink()]
    if not existing:
        print("Nothing to delete - comuta has no menu entry, settings or cache here.")
        return
    print("This deletes:")
    for target in existing:
        print(f"  {tilde(target)}")
    print("Your workspace files in other folders, such as a project's comuta.yaml, are not touched.")
    if not yes:
        if not sys.stdin.isatty():
            sys.exit("comuta: not deleting anything without confirmation - add --yes")
        if input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
            sys.exit("Cancelled.")
    for target in existing:
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            target.unlink()
    print("Deleted. To remove the program too, uninstall it the way you installed it.")
