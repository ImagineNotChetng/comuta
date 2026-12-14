# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""The system side of running commands: terminals for new windows, the `script`
recorder for terminal mode, and the command lines built for them."""
from __future__ import annotations

import platform
import shlex
import shutil
import subprocess
import sys
from functools import cache
from pathlib import Path

IS_MAC = sys.platform == "darwin"

# Terminals for new windows, in order of preference, with the arguments that
# make them run a command (argv appended after them).
LINUX_TERMINALS: list[list[str]] = [
    ["x-terminal-emulator", "-e"],  # Debian/Ubuntu/Pop!_OS default terminal
    ["gnome-terminal", "--"],
    ["konsole", "-e"],
    ["xfce4-terminal", "-x"],
    ["kitty"],
    ["alacritty", "-e"],
    ["wezterm", "start", "--"],
    ["foot"],
    ["terminator", "-x"],
    ["mate-terminal", "-x"],
    ["xterm", "-e"],
]

MAC_TERMINALS: list[list[str]] = [
    ["kitty"],
    ["alacritty", "-e"],
    ["wezterm", "start", "--"],
]


MAC_APP_TERMINAL = "Terminal"  # fallback on macOS: open a .command file in Terminal.app


@cache
def script_flavor() -> str | None:
    """Which `script` (terminal recorder) is installed: 'util-linux', 'bsd' or None."""
    exe = shutil.which("script")
    if not exe:
        return None
    if IS_MAC or "bsd" in sys.platform:
        return "bsd"
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    # BusyBox and others have a different interface: run unrecorded instead.
    return "util-linux" if "util-linux" in (out.stdout + out.stderr) else None


def terminal_argv(shell: str, script: str, typescript: Path) -> list[str]:
    """argv that runs `script` interactively in this terminal, recording it if possible."""
    flavor = script_flavor()
    if flavor == "util-linux":
        inner = f"{shlex.quote(shell)} -i -c {shlex.quote(script)}"
        return ["script", "-q", "-e", "-c", inner, str(typescript)]
    if flavor == "bsd":  # macOS / BSD: script [-q] file command...
        return ["script", "-q", str(typescript), shell, "-i", "-c", script]
    return [shell, "-i", "-c", script]


def detect_terminal() -> list[str] | None:
    for candidate in MAC_TERMINALS if IS_MAC else LINUX_TERMINALS:
        if shutil.which(candidate[0]):
            return candidate
    return ["open", "-a", MAC_APP_TERMINAL] if IS_MAC else None


# Keeps the window open after the command and shows its exit code. Runs under
# /bin/sh so it works whatever the user's shell is (bash, zsh, fish...).
WINDOW_WRAPPER = '"$1" -i -c "$2"; rc=$?; echo; printf "[exit %s] Press Enter to close " "$rc"; read _'


def new_window_argv(terminal: str | None, payload: list[str], cwd: str | None, scratch: Path) -> list[str]:
    """argv that runs `payload` in a new terminal window. Raises LookupError if no terminal is found."""
    term = shlex.split(terminal) if terminal else detect_terminal()
    if not term:
        raise LookupError("no terminal emulator found - set settings.terminal in the config")
    if term[:2] == ["open", "-a"]:
        # Terminal.app cannot take a command on its command line: hand it a .command file.
        scratch.parent.mkdir(parents=True, exist_ok=True)
        cd = f"cd {shlex.quote(cwd)} || exit 1\n" if cwd else ""
        scratch.write_text(f"#!/bin/sh\n{cd}exec {shlex.join(payload)}\n")
        scratch.chmod(0o755)
        return [*term, str(scratch)]
    return [*term, *payload]


def window_argv(terminal: str | None, shell: str, script: str, cwd: str | None, scratch: Path) -> list[str]:
    """argv that opens `script` in a new terminal window that stays open afterwards."""
    return new_window_argv(terminal, ["/bin/sh", "-c", WINDOW_WRAPPER, "sh", shell, script], cwd, scratch)


def read_typescript(path: Path) -> list[str]:
    """Read a `script` recording, dropping its header/footer lines."""
    try:
        raw = path.read_bytes().decode(errors="replace")
    except OSError:
        return []
    lines = raw.replace("\r\n", "\n").split("\n")
    return [
        line.rstrip("\r")
        for line in lines
        if not line.startswith(("Script started on", "Script done on"))
    ][-MAX_LINES:]


MAX_LINES = 5000


def recorder_label() -> str:
    """How the output of terminal-mode commands is recorded, in words."""
    return {"util-linux": "util-linux script", "bsd": "BSD script"}.get(
        script_flavor() or "", "none (output of terminal-mode commands is not recorded)")


def window_terminal_label(configured: str | None = None) -> str:
    """The terminal window mode opens, in words."""
    if configured:
        return configured
    return " ".join(detect_terminal() or ["none found - set settings.terminal"]) + "  (auto-detected)"


def os_label() -> str:
    """The operating system, e.g. "Pop!_OS 24.04 LTS (Linux)" or "macOS 15.2"."""
    if IS_MAC:
        return f"macOS {platform.mac_ver()[0]}".strip()
    try:
        release = platform.freedesktop_os_release()
    except OSError:
        return platform.system() or sys.platform
    name = release.get("PRETTY_NAME") or release.get("NAME") or ""
    system = platform.system()
    return f"{name} ({system})" if name and name != system else (name or system)
