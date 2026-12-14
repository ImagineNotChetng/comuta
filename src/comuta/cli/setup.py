# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""`comuta setup`: the starter workspace and the app menu entry."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from .. import paths
from .. import terminals
from ..paths import tilde
from ..registry import Registry


def starter_text(mac: bool | None = None) -> str:
    """The starter workspace that ships with comuta, for this system (or for macOS if `mac`)."""
    from importlib.resources import files

    mac = terminals.IS_MAC if mac is None else mac
    return files("comuta").joinpath("starters").joinpath("macos.yaml" if mac else "linux.yaml").read_text()


def desktop_quote(arg: str) -> str:
    """Quote one argument for the Exec key of a .desktop file."""
    if not re.search(r"""[\s"'\\><~|&;$*?#()`]""", arg):
        return arg
    return '"' + re.sub(r'(["`$\\])', r"\\\1", arg) + '"'


def own_command() -> list[str]:
    """How to start this comuta again: its command if it was started as one, else python -m comuta."""
    exe = Path(sys.argv[0])
    if exe.name == "comuta" and os.access(exe, os.X_OK):
        return [str(exe.absolute())]
    return [sys.executable, "-m", "comuta"]


def run(registry: Registry, desktop: Path = paths.DESKTOP_FILE, starter: Path = paths.DEFAULT_CONFIG) -> None:
    """comuta setup: the starter workspace and the app menu entry, for every install method."""
    if starter.exists():
        print(f"starter workspace: kept {tilde(starter)}")
    else:
        starter.parent.mkdir(parents=True, exist_ok=True)
        starter.write_text(starter_text())
        registry.set_trusted(starter.resolve(), True)  # comuta wrote it, like the New tab does
        registry.touch(starter.resolve())
        print(f"starter workspace: created {tilde(starter)}")
    if terminals.IS_MAC:
        print("app menu entry:    skipped (Linux only)")
    elif desktop.exists():
        print(f"app menu entry:    kept {tilde(desktop)}")
    else:
        desktop.parent.mkdir(parents=True, exist_ok=True)
        desktop.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=comuta\n"
            "Comment=Keyboard-driven command launcher for the terminal\n"
            f"Exec={' '.join(desktop_quote(a) for a in own_command())}\n"
            "Icon=utilities-terminal\n"
            "Terminal=true\n"
            "Categories=Utility;System;\n"
        )
        print(f"app menu entry:    created {tilde(desktop)}")
