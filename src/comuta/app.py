#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""comuta - a keyboard-driven command launcher that lives in your terminal.

A workspace is a YAML file with commands, in any folder. Start comuta with a
workspace file, or without one to pick from recent workspaces, search a folder
for them, or create a new one. Every command runs as you, with your shell and
environment, exactly as if you had typed it yourself.

Run modes:
  terminal    the UI steps aside, the command gets the full terminal (input,
              sudo password, Ctrl+C, TUIs). Output is recorded and shown later.
  background  runs without a terminal; output streams into the output pane.
  detach      fire and forget (GUI apps); survives comuta exiting.
  window      opens in a new terminal window.
"""
from __future__ import annotations

__version__ = "0.1.0"

import argparse
import asyncio
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml
from rich.cells import cell_len
from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import (
    Button, DirectoryTree, Footer, Header, Input, Label, ListItem, ListView, OptionList, RichLog, Static,
    TabbedContent, TabPane,
)
from textual.widgets.option_list import Option
from textual.worker import get_current_worker

CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
CACHE_HOME = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
STATE_HOME = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
DEFAULT_CONFIG = CONFIG_HOME / "comuta" / "commands.yaml"
TRUST_FILE = CONFIG_HOME / "comuta" / "trust.yaml"  # trust decisions: a setting
RECENT_FILE = STATE_HOME / "comuta" / "recent.yaml"  # recently opened workspaces: state
DESKTOP_FILE = DATA_HOME / "applications" / "comuta.desktop"
OLD_REGISTRY_FILE = CONFIG_HOME / "comuta" / "workspaces.yaml"  # 0.1.0 kept both in one file
LOG_DIR = CACHE_HOME / "comuta"
LAUNCH_DIR = Path.cwd()  # where comuta was started: default for Search and New
LEGACY_CONFIG_DIR = CONFIG_HOME / "cmdpanel"  # comuta was called cmdpanel before 0.1.0

MODES = ("terminal", "background", "detach", "window")
MODE_TAGS = {"terminal": ">_", "background": "bg", "detach": "↗", "window": "⧉"}
MAX_LINES = 5000

# Workspace search: folders that are never worth descending into, and limits.
SEARCH_SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".nox",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".cache", ".npm", ".cargo", ".rustup",
    ".gradle", ".m2", ".idea", ".vscode", "target", "build", "dist", "snap", ".local",
    ".Trash", "Library",
}
SEARCH_MAX_DEPTH = 8
SEARCH_MAX_DIRS = 50_000
SEARCH_MAX_SECONDS = 20
PROBE_MAX_BYTES = 256_000

NEW_WORKSPACE_TEMPLATE = """\
# comuta workspace. All options are described in docs/configuration.md
# in the comuta repository. Commands run in this file's folder unless a
# button sets `cwd`.
name: {name}

groups:
  - name: General
    buttons:
      - name: List files
        cmd: ls -la
        mode: background
      - name: Shell here
        cmd: $SHELL
"""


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


# --------------------------------------------------------------------------- config


class ConfigError(Exception):
    pass


@dataclass
class Command:
    name: str
    group: str
    mode: str = "terminal"
    cmd: str | None = None
    steps: list[str] | None = None
    parallel: list[str] | None = None
    status: str | None = None
    confirm: bool = False
    cwd: str | None = None
    base_dir: Path = field(default_factory=Path.cwd)  # the workspace file's folder

    def script(self) -> str:
        """The whole command as one shell script."""
        if self.cmd:
            return self.cmd
        if self.steps:
            # Print each step before running it; stop at the first failure.
            return " && ".join(
                f"printf '\\033[1;34m$ %s\\033[0m\\n' {shlex.quote(s)} && ( {s} )" for s in self.steps
            )
        assert self.parallel
        return " & ".join(f"( {s} )" for s in self.parallel) + " & wait"

    def display(self) -> str:
        """Human-readable form of the command, for headers."""
        if self.cmd:
            return self.cmd
        if self.steps:
            return "  →  ".join(self.steps)
        return "  &  ".join(self.parallel or [])

    def workdir(self) -> str:
        """`cwd` if set (relative to the workspace folder), else the workspace folder."""
        if not self.cwd:
            return str(self.base_dir)
        return str(self.base_dir / os.path.expanduser(self.cwd))  # an absolute cwd wins over base_dir


@dataclass
class Config:
    name: str
    commands: list[Command]
    shell: str
    terminal: str | None  # None = auto-detect
    status_interval: float


def workspace_name(path: Path, declared: str | None = None) -> str:
    """`name:` from the file, else the folder name for comuta.yaml/commands.yaml, else the file name."""
    if declared:
        return declared
    if path.name in ("comuta.yaml", "comuta.yml", "cmdpanel.yaml", "cmdpanel.yml", "commands.yaml", "commands.yml"):
        return path.parent.name or str(path.parent)
    return path.stem


def _str_list(value, what: str) -> list[str]:
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{what} must be a non-empty list of strings")
    return value


def load_config(path: Path) -> Config:
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML syntax error: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("top level must be a mapping with 'groups:'")

    base_dir = path.resolve().parent
    settings = data.get("settings") or {}
    commands: list[Command] = []
    for gi, group in enumerate(data.get("groups") or [], 1):
        gname = str(group.get("name") or f"Group {gi}")
        for bi, b in enumerate(group.get("buttons") or [], 1):
            name = b.get("name")
            if not name:
                raise ConfigError(f"group '{gname}', button #{bi}: missing 'name'")
            where = f"'{name}'"
            kinds = [k for k in ("cmd", "steps", "parallel") if b.get(k)]
            if len(kinds) != 1:
                raise ConfigError(f"{where}: needs exactly one of cmd / steps / parallel")
            mode = b.get("mode", "terminal")
            if mode not in MODES:
                raise ConfigError(f"{where}: unknown mode '{mode}' (use one of {', '.join(MODES)})")
            commands.append(
                Command(
                    name=str(name),
                    group=gname,
                    mode=mode,
                    cmd=str(b["cmd"]) if b.get("cmd") else None,
                    steps=_str_list(b["steps"], f"{where}: steps") if b.get("steps") else None,
                    parallel=_str_list(b["parallel"], f"{where}: parallel") if b.get("parallel") else None,
                    status=str(b["status"]) if b.get("status") else None,
                    confirm=bool(b.get("confirm", False)),
                    cwd=str(b["cwd"]) if b.get("cwd") else None,
                    base_dir=base_dir,
                )
            )
    return Config(
        name=workspace_name(path, str(data["name"]) if data.get("name") else None),
        commands=commands,
        shell=str(settings.get("shell") or os.environ.get("SHELL") or "/bin/bash"),
        terminal=str(settings["terminal"]) if settings.get("terminal") else None,
        status_interval=float(settings.get("status_interval", 10)),
    )


def probe_workspace(path: Path) -> str | None:
    """Cheap check used by Search and Recent: the workspace name if `path` looks like a comuta file."""
    try:
        if path.stat().st_size > PROBE_MAX_BYTES:
            return None
        text = path.read_text(errors="replace")
    except OSError:
        return None
    if not re.search(r"^groups\s*:", text, re.MULTILINE):
        return None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        data = None
    declared = data.get("name") if isinstance(data, dict) else None
    return workspace_name(path, str(declared) if declared else None)


# --------------------------------------------------------------------------- workspaces


@dataclass
class WorkspaceEntry:
    path: Path
    trusted: bool | None  # None = never asked, False = restricted mode
    last_used: float


class Registry:
    """Known workspaces. Trust decisions are settings and live in
    ~/.config/comuta/trust.yaml; when each workspace was last opened is state
    and lives in ~/.local/state/comuta/recent.yaml.

    Every change re-reads the file first, so several comuta windows can share them.
    """

    def __init__(self, trust_file: Path = TRUST_FILE, recent_file: Path = RECENT_FILE) -> None:
        self.trust_file = trust_file
        self.recent_file = recent_file

    @staticmethod
    def _read(file: Path, key: str) -> dict[str, object]:
        """{path: value of `key`} for every entry of a registry file."""
        try:
            data = yaml.safe_load(file.read_text()) or {}
        except (OSError, yaml.YAMLError):
            return {}
        items = data.get("workspaces") if isinstance(data, dict) else None
        return {str(i["path"]): i.get(key) for i in items or [] if isinstance(i, dict) and i.get("path")}

    @staticmethod
    def _write(file: Path, header: str, entries: list[dict]) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        tmp = file.with_name(file.name + ".tmp")
        tmp.write_text(f"# {header} - managed by comuta.\n" + yaml.safe_dump({"workspaces": entries}, sort_keys=False))
        tmp.replace(file)

    def _trust(self) -> dict[str, bool]:
        return {p: v for p, v in self._read(self.trust_file, "trusted").items() if isinstance(v, bool)}

    def _recent(self) -> dict[str, float]:
        out = {}
        for p, v in self._read(self.recent_file, "last_used").items():
            try:
                out[p] = float(v or 0)
            except (TypeError, ValueError):
                out[p] = 0.0
        return out

    def _save_trust(self, trust: dict[str, bool]) -> None:
        self._write(self.trust_file, "Workspaces you trusted (true) or opened in restricted mode (false)",
                    [{"path": p, "trusted": v} for p, v in sorted(trust.items())])

    def _save_recent(self, recent: dict[str, float]) -> None:
        ordered = sorted(recent.items(), key=lambda kv: -kv[1])
        self._write(self.recent_file, "Recently opened workspaces",
                    [{"path": p, "last_used": round(t)} for p, t in ordered])

    def exists(self) -> bool:
        return self.trust_file.exists() or self.recent_file.exists()

    def entries(self) -> list[WorkspaceEntry]:
        trust, recent = self._trust(), self._recent()
        paths = sorted(set(trust) | set(recent), key=lambda p: -recent.get(p, 0.0))
        return [WorkspaceEntry(Path(p), trust.get(p), recent.get(p, 0.0)) for p in paths]

    def trusted(self, path: Path) -> bool | None:
        return self._trust().get(str(path))

    def touch(self, path: Path) -> None:
        recent = self._recent()
        recent[str(path)] = time.time()
        self._save_recent(recent)

    def set_trusted(self, path: Path, trusted: bool) -> None:
        trust = self._trust()
        trust[str(path)] = trusted
        self._save_trust(trust)

    def forget(self, path: Path) -> None:
        """Remove a workspace from the recent list and forget its trust decision."""
        trust, recent = self._trust(), self._recent()
        if trust.pop(str(path), None) is not None:
            self._save_trust(trust)
        if recent.pop(str(path), None) is not None:
            self._save_recent(recent)


# --------------------------------------------------------------------------- platform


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


@lru_cache(maxsize=None)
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


# --------------------------------------------------------------------------- jobs


@dataclass
class Job:
    id: int
    name: str
    mode: str
    started: float = field(default_factory=time.monotonic)
    ended: float | None = None
    state: str = "running"  # running | ok | failed | launched | killed
    rc: int | None = None
    lines: list[str] = field(default_factory=list)
    proc: asyncio.subprocess.Process | None = None

    ICONS = {"running": "⏳", "ok": "✅", "failed": "❌", "launched": "🚀", "killed": "⛔"}

    def finish(self, rc: int) -> None:
        self.rc = rc
        self.ended = time.monotonic()
        if self.state != "killed":
            self.state = "ok" if rc == 0 else "failed"

    def label(self) -> Text:
        end = self.ended or time.monotonic()
        secs = int(end - self.started)
        t = Text(f"{self.ICONS[self.state]} #{self.id} {self.name}")
        if self.state != "launched":
            t.append(f"  {secs // 60}:{secs % 60:02d}", style="dim")
        if self.rc not in (None, 0):
            t.append(f"  exit {self.rc}", style="red")
        return t


class JobItem(ListItem):
    def __init__(self, job: Job) -> None:
        self.job = job
        self.text = Label(job.label())
        super().__init__(self.text)

    def refresh_label(self) -> None:
        self.text.update(self.job.label())


# --------------------------------------------------------------------------- widgets


class CommandItem(Static, can_focus=True):
    """One clickable command. Click = run, Ctrl/Shift+click or Space = mark."""

    BINDINGS = [
        Binding("enter", "run", "Run"),
        Binding("space", "toggle_mark", "Mark"),
        Binding("x", "app.run_marked", "Run marked"),
        Binding("down", "move(1)", show=False),
        Binding("up", "move(-1)", show=False),
    ]

    class Activated(Message):
        def __init__(self, item: CommandItem) -> None:
            super().__init__()
            self.item = item

    def __init__(self, command: Command) -> None:
        super().__init__()
        self.command = command
        self.marked = False
        self.status: bool | None = None

    def render(self) -> Text:
        t = Text()
        t.append(" ● " if self.marked else " ○ ", style="bold yellow" if self.marked else "dim")
        t.append(self.command.name)
        t.append(f"  {MODE_TAGS[self.command.mode]}", style="dim")
        if self.command.status:
            if self.status is None:
                t.append("  ?" if getattr(self.app, "restricted", False) else "  …", style="dim")
            else:
                t.append("  ● up" if self.status else "  ● down", style="green" if self.status else "red")
        return t

    def set_status(self, ok: bool | None) -> None:
        self.status = ok
        self.refresh()

    def action_toggle_mark(self) -> None:
        self.marked = not self.marked
        self.refresh()

    def action_run(self) -> None:
        self.post_message(self.Activated(self))

    def action_move(self, step: int) -> None:
        items = [i for i in self.app.query(CommandItem) if not i.has_class("hidden")]
        if self in items:
            items[max(0, min(len(items) - 1, items.index(self) + step))].focus()

    def on_focus(self) -> None:
        self.app.last_command = self

    def on_click(self, event: events.Click) -> None:
        event.stop()
        if event.ctrl or event.shift:
            self.action_toggle_mark()
        else:
            self.action_run()


class JobList(ListView):
    """The Jobs panel. `k` (kill) only exists here, and only while the highlighted job is running."""

    BINDINGS = [Binding("k", "kill", "Kill job")]

    def running_job(self) -> Job | None:
        item = self.highlighted_child
        if isinstance(item, JobItem) and item.job.state == "running" and item.job.proc:
            return item.job
        return None

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "kill":
            return self.running_job() is not None  # False hides it from the footer
        return True

    def on_focus(self) -> None:
        # Entering the panel jumps to the newest running job, so it is ready to kill.
        if self.running_job() is None:
            running = [n for n, item in enumerate(self.children)
                       if isinstance(item, JobItem) and item.job.state == "running" and item.job.proc]
            if running:
                self.index = running[-1]
        self.refresh_bindings()

    def action_kill(self) -> None:
        if job := self.running_job():
            self.app.kill_job(job)


class OutputLog(RichLog):
    """The Output panel."""


class CommandList(VerticalScroll, can_focus=False):
    """The command panel. Clicking anywhere in it (a group title, empty space)
    puts the focus back on the last used command instead of on the container."""

    def on_click(self) -> None:
        self.app.focus_commands()


# --------------------------------------------------------------------------- dialogs


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [("y", "answer(True)", "Yes"), ("n", "answer(False)", "No"), ("escape", "answer(False)", "No")]

    def __init__(self, question: str) -> None:
        super().__init__()
        self.question = question

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(self.question)
            with Horizontal(classes="buttons"):
                yield Button("Yes (y)", variant="warning", id="yes")
                yield Button("No (n)", id="no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_answer(self, value: bool) -> None:
        self.dismiss(value)


@dataclass
class Choice:
    id: str  # "cancel" dismisses with None
    label: str
    key: str  # single key, or "escape"
    variant: str = "default"


class ChoiceScreen(ModalScreen[Optional[str]]):
    """A question with a few buttons, each with its own key. Esc always cancels (None)."""

    def __init__(self, title: str, question: str, choices: list[Choice]) -> None:
        super().__init__()
        self.title_text = title
        self.question = question
        self.choices = choices

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(self.title_text, classes="dialog-title")
            yield Static(self.question)
            with Horizontal(classes="buttons"):
                for choice in self.choices:
                    key = "esc" if choice.key == "escape" else choice.key
                    yield Button(f"{choice.label} ({key})", id=choice.id, variant=choice.variant)

    def answer(self, choice_id: str) -> None:
        self.dismiss(None if choice_id == "cancel" else choice_id)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.answer(event.button.id or "cancel")

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            event.stop()
            event.prevent_default()
            self.dismiss(None)
            return
        for choice in self.choices:
            if event.key == choice.key:
                event.stop()
                event.prevent_default()
                self.answer(choice.id)
                return


class WorkspaceTree(DirectoryTree):
    """Folder browser for the picker: folders and YAML files only, workspace files marked."""

    BINDINGS = [
        Binding("backspace", "parent", "Parent folder"),
        Binding("full_stop", "toggle_hidden", "Show hidden"),
    ]

    class RootChanged(Message):
        def __init__(self, path: Path) -> None:
            super().__init__()
            self.path = path

    def __init__(self, path: Path, **kwargs) -> None:
        super().__init__(path, **kwargs)
        self.show_hidden = False
        self._probe_cache: dict[Path, str | None] = {}

    def filter_paths(self, paths):
        shown = []
        for path in paths:
            if path.name.startswith(".") and not self.show_hidden:
                continue
            try:
                if path.is_dir() or (path.suffix in (".yaml", ".yml") and path.is_file()):
                    shown.append(path)
            except OSError:
                continue
        return shown

    def workspace_at(self, path: Path) -> str | None:
        if path not in self._probe_cache:
            self._probe_cache[path] = probe_workspace(path)
        return self._probe_cache[path]

    def render_label(self, node, base_style, style) -> Text:
        label = super().render_label(node, base_style, style)
        entry = node.data
        if entry is not None and not node.allow_expand and self.workspace_at(Path(entry.path)):
            label.append("  ✓ workspace", style="green")
        return label

    def go_to(self, path: Path) -> None:
        self._probe_cache.clear()
        self.path = path
        self.post_message(self.RootChanged(path))

    def action_parent(self) -> None:
        current = Path(self.path).resolve()
        if current.parent != current:
            self.go_to(current.parent)

    def action_toggle_hidden(self) -> None:
        self.show_hidden = not self.show_hidden
        self.reload()


@dataclass
class PickResult:
    path: Path
    created: bool = False


class PickerScreen(ModalScreen[Optional[PickResult]]):
    """Pick a workspace: Recent, Search (a folder and its subfolders), Browse (folder tree) or New."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("ctrl+r", "tab('recent')", "Recent", priority=True),
        Binding("ctrl+f", "tab('search')", "Search", priority=True),
        Binding("ctrl+b", "tab('browse')", "Browse", priority=True),
        Binding("ctrl+n", "tab('new')", "New", priority=True),
        Binding("down", "move(1)", show=False, priority=True),
        Binding("up", "move(-1)", show=False, priority=True),
        Binding("ctrl+d", "forget", "Forget", priority=True),
    ]

    def __init__(self, registry: Registry, start_dir: Path, current: Path | None, startup: bool) -> None:
        super().__init__()
        self.registry = registry
        self.start_dir = start_dir
        self.current = current
        self.startup = startup
        self.recent: list[tuple[WorkspaceEntry, str, bool]] = []  # entry, name, file exists
        self.recent_shown: list[Path] = []
        self.found: list[tuple[str, Path]] = []
        self.found_shown: list[Path] = []
        self.search_root: Path | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="picker"):
            yield Label("Open workspace", classes="dialog-title")
            with TabbedContent(initial="recent", id="tabs"):
                with TabPane("Recent", id="recent"):
                    yield Input(placeholder="type to filter…", id="recent-filter")
                    yield OptionList(id="recent-list")
                with TabPane("Search", id="search"):
                    yield Input(value=tilde(self.start_dir), placeholder="folder to search (Enter to search)", id="search-root")
                    yield Input(placeholder="type to filter…", id="search-filter")
                    yield OptionList(id="search-list")
                    yield Label("", id="search-status")
                with TabPane("Browse", id="browse"):
                    yield Input(value=tilde(self.start_dir), placeholder="folder (Enter to go there)", id="browse-path")
                    yield WorkspaceTree(self.start_dir, id="browse-tree")
                    yield Label(
                        "Enter: open file / expand folder · Backspace: parent folder · .: show hidden",
                        id="browse-status",
                    )
                with TabPane("New", id="new"):
                    yield Label("Folder")
                    yield Input(value=tilde(self.start_dir), id="new-folder")
                    yield Label("File name")
                    yield Input(value="comuta.yaml", id="new-file")
                    with Horizontal(classes="buttons"):
                        yield Button("Create workspace", variant="primary", id="create")
                    yield Label("", id="new-status")
            quit_hint = "Esc quit" if self.startup else "Esc cancel"
            yield Label(
                f"Enter open · ↑↓ move · Ctrl+R Recent · Ctrl+F Search · Ctrl+B Browse · Ctrl+N New · Ctrl+D forget recent · {quit_hint}",
                id="picker-hint",
            )

    def on_mount(self) -> None:
        self.load_recent()
        if self.recent:
            self.query_one("#recent-filter").focus()
        else:
            self.action_tab("search")

    # ---------------------------------------------------------------- tabs

    def action_tab(self, tab: str) -> None:
        self.query_one("#tabs", TabbedContent).active = tab
        self.after_tab_change(tab)

    @on(TabbedContent.TabActivated, "#tabs")
    def on_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        self.after_tab_change(event.pane.id or "recent")

    def after_tab_change(self, tab: str) -> None:
        focus = {"recent": "#recent-filter", "search": "#search-filter", "browse": "#browse-tree", "new": "#new-folder"}[tab]
        self.query_one(focus).focus()
        if tab == "search" and self.search_root is None:
            self.start_search()
        self.refresh_bindings()

    def active_tab(self) -> str:
        return self.query_one("#tabs", TabbedContent).active or "recent"

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "forget":
            return self.active_tab() == "recent"
        return True

    def action_move(self, step: int) -> None:
        tab = self.active_tab()
        if tab == "new":
            self.focus_next() if step > 0 else self.focus_previous()
            return
        if tab == "browse":
            tree = self.query_one("#browse-tree", WorkspaceTree)
            tree.focus()
            tree.action_cursor_down() if step > 0 else tree.action_cursor_up()
            return
        options = self.query_one(f"#{tab}-list", OptionList)
        if options.option_count:
            if options.highlighted is None:
                options.highlighted = 0
            else:
                options.highlighted = max(0, min(options.option_count - 1, options.highlighted + step))

    def action_cancel(self) -> None:
        self.dismiss(None)

    # ---------------------------------------------------------------- recent

    def load_recent(self) -> None:
        self.recent = []
        for entry in self.registry.entries():
            exists = entry.path.is_file()
            name = (probe_workspace(entry.path) if exists else None) or workspace_name(entry.path)
            self.recent.append((entry, name, exists))
        self.show_recent()

    def show_recent(self) -> None:
        needle = self.query_one("#recent-filter", Input).value.lower().strip()
        options = self.query_one("#recent-list", OptionList)
        options.clear_options()
        self.recent_shown = []
        for entry, name, exists in self.recent:
            if needle and needle not in f"{name} {entry.path}".lower():
                continue
            prompt = Text()
            prompt.append(name, style="bold" if exists else "dim strike")
            prompt.append(f"   {tilde(entry.path)}", style="dim")
            if entry.path == self.current:
                prompt.append("   (open)", style="green")
            if not exists:
                prompt.append("   missing", style="red")
            elif entry.trusted is False:
                prompt.append("   restricted", style="yellow")
            prompt.append(f"   {ago(entry.last_used)}", style="dim italic")
            options.add_option(Option(prompt))
            self.recent_shown.append(entry.path)
        if options.option_count:
            options.highlighted = 0
        if not self.recent:
            options.add_option(Option(Text("No recent workspaces yet - use Search or New.", style="dim"), disabled=True))

    @on(Input.Changed, "#recent-filter")
    def on_recent_filter(self) -> None:
        self.show_recent()

    @on(Input.Submitted, "#recent-filter")
    def on_recent_submit(self) -> None:
        self.open_highlighted("recent")

    def action_forget(self) -> None:
        options = self.query_one("#recent-list", OptionList)
        if options.highlighted is None or options.highlighted >= len(self.recent_shown):
            return
        path = self.recent_shown[options.highlighted]
        self.registry.forget(path)
        self.notify(f"Removed {tilde(path)} from recent workspaces")
        self.load_recent()

    # ---------------------------------------------------------------- search

    @on(Input.Submitted, "#search-root")
    def on_search_root(self) -> None:
        self.start_search()
        self.query_one("#search-filter").focus()

    def start_search(self) -> None:
        raw = self.query_one("#search-root", Input).value.strip() or "."
        root = Path(os.path.expanduser(raw))
        if not root.is_absolute():
            root = self.start_dir / root
        root = root.resolve()
        status = self.query_one("#search-status", Label)
        if not root.is_dir():
            status.update(Text(f"Not a folder: {tilde(root)}", style="red"))
            return
        self.search_root = root
        self.found = []
        self.show_found()
        status.update(f"Searching {tilde(root)} …")
        self.search(root)

    @work(thread=True, exclusive=True, group="search")
    def search(self, root: Path) -> None:
        worker = get_current_worker()
        started = time.monotonic()
        folders = found = 0
        limit = ""
        base_depth = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            if worker.is_cancelled:
                return
            folders += 1
            if len(Path(dirpath).parts) - base_depth >= SEARCH_MAX_DEPTH:
                dirnames[:] = []
            else:
                dirnames[:] = sorted(d for d in dirnames if d not in SEARCH_SKIP_DIRS and not d.endswith(".egg-info"))
            for filename in sorted(filenames):
                if filename.endswith((".yaml", ".yml")):
                    path = Path(dirpath) / filename
                    name = probe_workspace(path)
                    if name:
                        found += 1
                        self.app.call_from_thread(self.add_found, name, path)
            if folders % 300 == 0:
                self.app.call_from_thread(self.set_search_status, f"Searching… {folders} folders, {found} found")
            if folders >= SEARCH_MAX_DIRS or time.monotonic() - started > SEARCH_MAX_SECONDS:
                limit = " - stopped early (limit reached), try a smaller folder"
                break
        took = time.monotonic() - started
        self.app.call_from_thread(
            self.set_search_status, f"{found} workspace(s) in {folders} folders, {took:.1f}s{limit}"
        )

    def set_search_status(self, text: str) -> None:
        self.query_one("#search-status", Label).update(text)

    def add_found(self, name: str, path: Path) -> None:
        self.found.append((name, path))
        self.show_found(append_only=(name, path))

    def show_found(self, append_only: tuple[str, Path] | None = None) -> None:
        needle = self.query_one("#search-filter", Input).value.lower().strip()
        options = self.query_one("#search-list", OptionList)
        if append_only is None:
            options.clear_options()
            self.found_shown = []
        candidates = [append_only] if append_only else self.found
        for name, path in candidates:
            rel = path.relative_to(self.search_root) if self.search_root and path.is_relative_to(self.search_root) else path
            if needle and needle not in f"{name} {rel}".lower():
                continue
            prompt = Text()
            prompt.append(name, style="bold")
            prompt.append(f"   {rel}", style="dim")
            options.add_option(Option(prompt))
            self.found_shown.append(path)
        if options.option_count and options.highlighted is None:
            options.highlighted = 0

    @on(Input.Changed, "#search-filter")
    def on_search_filter(self) -> None:
        self.show_found()

    @on(Input.Submitted, "#search-filter")
    def on_search_submit(self) -> None:
        self.open_highlighted("search")

    # ---------------------------------------------------------------- browse

    @on(Input.Submitted, "#browse-path")
    def on_browse_path(self, event: Input.Submitted) -> None:
        folder = Path(os.path.expanduser(event.value.strip() or "."))
        if not folder.is_absolute():
            folder = self.start_dir / folder
        folder = folder.resolve()
        if not folder.is_dir():
            self.query_one("#browse-status", Label).update(Text(f"Not a folder: {tilde(folder)}", style="red"))
            return
        tree = self.query_one("#browse-tree", WorkspaceTree)
        tree.go_to(folder)
        tree.focus()

    @on(WorkspaceTree.RootChanged)
    def on_browse_root(self, event: WorkspaceTree.RootChanged) -> None:
        self.query_one("#browse-path", Input).value = tilde(event.path)

    @on(DirectoryTree.FileSelected, "#browse-tree")
    def on_browse_file(self, event: DirectoryTree.FileSelected) -> None:
        path = Path(event.path).resolve()
        if probe_workspace(path):
            self.dismiss(PickResult(path))
        else:
            self.query_one("#browse-status", Label).update(
                Text(f"{path.name} is not a comuta workspace (no top-level groups:)", style="red")
            )

    # ---------------------------------------------------------------- open / new

    @on(OptionList.OptionSelected)
    def on_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.open_highlighted("recent" if event.option_list.id == "recent-list" else "search", event.option_index)

    def open_highlighted(self, tab: str, index: int | None = None) -> None:
        options = self.query_one(f"#{tab}-list", OptionList)
        shown = self.recent_shown if tab == "recent" else self.found_shown
        index = options.highlighted if index is None else index
        if index is None or index >= len(shown):
            return
        path = shown[index]
        if not path.is_file():
            self.notify(f"{tilde(path)} no longer exists (Ctrl+D removes it from the list)", severity="warning")
            return
        self.dismiss(PickResult(path))

    @on(Button.Pressed, "#create")
    @on(Input.Submitted, "#new-folder, #new-file")
    def on_create(self) -> None:
        status = self.query_one("#new-status", Label)
        folder = Path(os.path.expanduser(self.query_one("#new-folder", Input).value.strip() or "."))
        if not folder.is_absolute():
            folder = self.start_dir / folder
        folder = folder.resolve()
        filename = self.query_one("#new-file", Input).value.strip() or "comuta.yaml"
        if not filename.endswith((".yaml", ".yml")):
            filename += ".yaml"
        path = folder / filename
        if path.exists():
            status.update(Text(f"{tilde(path)} already exists - open it from Search.", style="red"))
            return
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(NEW_WORKSPACE_TEMPLATE.format(name=json.dumps(folder.name)))
        except OSError as exc:
            status.update(Text(str(exc), style="red"))
            return
        self.dismiss(PickResult(path, created=True))


# --------------------------------------------------------------------------- app


class Comuta(App):
    TITLE = "comuta"
    CSS = """
    #left { width: 40; max-width: 60%; border-right: solid $primary-darken-2; }
    #right { width: 1fr; }
    #filter { display: none; margin: 0 1; }
    #filter.visible { display: block; }
    .group { padding: 1 1 0 1; text-style: bold; color: $accent; }
    .hidden { display: none; }
    CommandItem { height: 1; padding: 0 1; }
    CommandItem:hover { background: $boost; }
    CommandItem:focus { background: $accent 30%; }
    #left:focus-within { border-right: solid $accent; }
    #jobs { height: 10; border: round $primary; }
    #log { border: round $primary; }
    #jobs:focus, #log:focus { border: round $accent; }
    ConfirmScreen, ChoiceScreen, PickerScreen { align: center middle; }
    .dialog { width: 72; height: auto; border: thick $warning; padding: 1 2; background: $surface; }
    .dialog-title { text-style: bold; color: $accent; margin-bottom: 1; }
    .buttons { height: auto; align-horizontal: right; margin-top: 1; }
    .buttons Button { margin-left: 2; }
    #picker { width: 110; max-width: 95%; height: 85%; border: thick $accent; padding: 1 2; background: $surface; }
    #tabs { height: 1fr; }
    #tabs ContentSwitcher { height: 1fr; }
    #tabs TabPane { height: 1fr; padding: 1 0 0 0; }
    #recent-list, #search-list { height: 1fr; margin-top: 1; }
    #search-status, #new-status, #browse-status { margin-top: 1; color: $text-muted; }
    #browse-tree { height: 1fr; margin-top: 1; }
    #picker-hint { color: $text-muted; margin-top: 1; }
    """
    BINDINGS = [
        Binding("tab", "cycle_panel(1)", "Next panel", priority=True),
        Binding("shift+tab", "cycle_panel(-1)", "Prev panel", show=False, priority=True),
        Binding("slash", "filter", "Filter"),
        Binding("w", "workspaces", "Workspaces"),
        Binding("t", "trust", "Trust workspace"),
        Binding("c", "clear_jobs", "Clear done"),
        Binding("e", "edit", "Edit config"),
        Binding("r", "reload", "Reload"),
        Binding("escape", "escape", show=False),
        Binding("q", "quit", "Quit"),
    ]
    # Actions of the main screen that must not fire while a dialog is open.
    MAIN_SCREEN_ACTIONS = {"filter", "workspaces", "trust", "clear_jobs", "edit", "reload", "escape", "quit"}

    def __init__(self, registry: Registry, workspace: Path | None = None) -> None:
        super().__init__()
        self.registry = registry
        self.initial_workspace = workspace
        self.config_path: Path | None = None
        self.config: Config | None = None
        self.restricted = False
        self.config_mtime = 0.0
        self.jobs: list[Job] = []
        self.job_items: dict[int, JobItem] = {}
        self.shown_job: Job | None = None
        self.next_job_id = 1
        self.status_timer = None
        self.last_command: CommandItem | None = None

    # ------------------------------------------------------------------ layout

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="left"):
                yield Input(placeholder="filter…  (Esc to close)", id="filter")
                yield CommandList(id="commands")
            with Vertical(id="right"):
                yield JobList(id="jobs")
                yield OutputLog(id="log", wrap=True, markup=False, highlight=False, max_lines=MAX_LINES)
        yield Footer()

    async def on_mount(self) -> None:
        self.query_one("#jobs").border_title = "Jobs"
        self.query_one("#log").border_title = "Output"
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self.set_interval(2, self.watch_config_file)
        self.set_interval(1, self.tick_jobs)
        self.open_workspace(self.initial_workspace)

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action in self.MAIN_SCREEN_ACTIONS and self.screen is not self.screen_stack[0]:
            return False
        if action == "trust":
            return self.restricted  # only offered in restricted mode
        return True

    # ------------------------------------------------------------------ workspaces

    @work(exclusive=True, group="workspace")
    async def open_workspace(self, path: Path | None = None) -> None:
        """Pick (if no path) → validate → trust → this/new window → open."""
        startup = self.config is None
        while True:
            created = False
            if path is None:
                result = await self.push_screen_wait(
                    PickerScreen(self.registry, LAUNCH_DIR, self.config_path, startup)
                )
                if result is None:
                    if startup:
                        self.exit()
                    return
                path, created = result.path, result.created
            path = path.expanduser().resolve()
            try:
                config = load_config(path)
            except (OSError, ConfigError) as exc:
                self.notify(f"Cannot open {tilde(path)}: {exc}", severity="error", timeout=10)
                path = None
                continue
            if path == self.config_path:
                self.notify(f'"{config.name}" is already open.')
                return

            if created:
                self.registry.set_trusted(path, True)
            trusted = self.registry.trusted(path)
            if trusted is None:
                answer = await self.push_screen_wait(ChoiceScreen(
                    "New workspace",
                    f'Do you trust "{config.name}"?\n{tilde(path)}\n\n'
                    "Trust: status checks run automatically, like in your other workspaces.\n"
                    "Restricted mode: no status checks, and every command asks before it runs.",
                    [Choice("trust", "Trust", "t", "success"), Choice("restricted", "Restricted mode", "r", "warning"),
                     Choice("cancel", "Cancel", "escape")],
                ))
                if answer is None:
                    if startup:
                        path = None
                        continue
                    return
                trusted = answer == "trust"
                self.registry.set_trusted(path, trusted)
            break

        if not startup:
            where = await self.push_screen_wait(ChoiceScreen(
                "Open workspace",
                f'Open "{config.name}" ({tilde(path)}) in:',
                [Choice("this", "This window", "t", "primary"), Choice("new", "New window", "n"),
                 Choice("cancel", "Cancel", "escape")],
            ))
            if where is None:
                return
            running = self.running_jobs()
            if where == "this" and running:
                where = await self.push_screen_wait(ChoiceScreen(
                    "Jobs still running",
                    f'{len(running)} job(s) are still running in "{self.config.name}". '
                    "Switching in this window kills them.",
                    [Choice("cancel", "Go back", "escape"), Choice("kill", "Kill all and switch", "k", "error"),
                     Choice("new", "Open in new window", "n", "primary")],
                ))
                if where is None:
                    return
                if where == "kill":
                    for job in running:
                        self.kill_job(job)
            if where == "new":
                self.open_in_new_window(path, config.name)
                return

        await self.load_workspace(path, config, bool(trusted))

    async def load_workspace(self, path: Path, config: Config, trusted: bool) -> None:
        self.config_path = path
        self.restricted = not trusted
        self.registry.touch(path)
        await self.clear_jobs(everything=True)
        await self.apply_config(config)
        self.notify(f'Workspace "{config.name}"' + (" (restricted mode)" if self.restricted else ""))

    def open_in_new_window(self, path: Path, name: str) -> None:
        payload = [sys.executable, "-m", "comuta", str(path)]
        scratch = LOG_DIR / f"workspace-{int(time.time() * 1000)}.command"
        try:
            argv = new_window_argv(self.config.terminal if self.config else None, payload, str(path.parent), scratch)
            subprocess.Popen(
                argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                cwd=path.parent, start_new_session=True,
            )
        except (OSError, LookupError) as exc:
            self.notify(f"Cannot open a new window: {exc}", severity="error", timeout=10)
            return
        self.registry.touch(path)
        self.notify(f'Opened "{name}" in a new window')

    def update_header(self) -> None:
        if not self.config or not self.config_path:
            return
        self.title = f"comuta · {self.config.name}"
        self.sub_title = tilde(self.config_path) + ("  ·  RESTRICTED (t to trust)" if self.restricted else "")

    async def action_workspaces(self) -> None:
        self.open_workspace(None)

    @work(exclusive=True, group="trust")
    async def action_trust(self) -> None:
        if not self.restricted or not self.config_path:
            return
        answer = await self.push_screen_wait(ChoiceScreen(
            "Trust workspace",
            f'Trust "{self.config.name}"?\nIts status checks will run automatically and commands '
            "will run without asking (unless they have confirm: true).",
            [Choice("trust", "Trust", "t", "success"), Choice("cancel", "Cancel", "escape")],
        ))
        if answer == "trust":
            self.registry.set_trusted(self.config_path, True)
            self.restricted = False
            self.update_header()
            self.refresh_bindings()
            for item in self.query(CommandItem):
                item.refresh()
            self.refresh_status()

    # ------------------------------------------------------------------ config

    async def apply_config(self, config: Config) -> None:
        self.config = config
        self.config_mtime = self.config_path.stat().st_mtime
        self.update_header()
        await self.populate()
        if self.status_timer:
            self.status_timer.stop()
        self.status_timer = self.set_interval(config.status_interval, self.refresh_status)
        self.refresh_status()
        self.refresh_bindings()

    async def reload_config(self) -> None:
        if not self.config_path:
            return
        try:
            self.config_mtime = self.config_path.stat().st_mtime
            config = load_config(self.config_path)
        except (OSError, ConfigError) as exc:
            self.notify(f"Config not loaded: {exc}", severity="error", timeout=10)
            return
        await self.apply_config(config)
        self.notify(f"Config reloaded ({len(config.commands)} commands)")

    async def watch_config_file(self) -> None:
        if not self.config_path:
            return
        try:
            mtime = self.config_path.stat().st_mtime
        except OSError:
            return
        if mtime != self.config_mtime:
            await self.reload_config()

    async def populate(self) -> None:
        box = self.query_one("#commands", VerticalScroll)
        await box.remove_children()
        self.last_command = None
        widgets: list = []
        group = None
        for command in self.config.commands:
            if command.group != group:
                group = command.group
                widgets.append(Label(group, classes="group", name=group))
            widgets.append(CommandItem(command))
        if not widgets:
            widgets.append(Label("No commands yet - press e to edit the config.", classes="group"))
        await box.mount_all(widgets)
        self.fit_left_panel()
        items = list(self.query(CommandItem))
        if items:
            items[0].focus()

    def fit_left_panel(self) -> None:
        """Make the command panel just wide enough for its longest line."""
        widest = cell_len("filter…  (Esc to close)")
        for command in self.config.commands:
            line = f" ○ {command.name}  {MODE_TAGS[command.mode]}"
            if command.status:
                line += "  ● down"
            widest = max(widest, cell_len(line), cell_len(command.group))
        # + item padding (2) + border (1) + scrollbar (2)
        self.query_one("#left").styles.width = widest + 5

    # ------------------------------------------------------------------ status

    @work(exclusive=True, group="status")
    async def refresh_status(self) -> None:
        items = [i for i in self.query(CommandItem) if i.command.status]
        if self.restricted:  # never run anything on its own in an untrusted workspace
            for item in items:
                item.set_status(None)
            return
        shell = self.config.shell

        async def check(item: CommandItem) -> None:
            proc = await asyncio.create_subprocess_exec(
                shell, "-c", item.command.status,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                cwd=item.command.workdir(), start_new_session=True,
            )
            try:
                rc = await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                os.killpg(proc.pid, signal.SIGKILL)
                rc = 1
            item.set_status(rc == 0)

        await asyncio.gather(*(check(i) for i in items), return_exceptions=True)

    # ------------------------------------------------------------------ jobs

    def running_jobs(self) -> list[Job]:
        return [j for j in self.jobs if j.state == "running"]

    def new_job(self, name: str, mode: str) -> Job:
        job = Job(self.next_job_id, name, mode)
        self.next_job_id += 1
        self.jobs.append(job)
        item = JobItem(job)
        self.job_items[job.id] = item
        jobs_view = self.query_one("#jobs", ListView)
        jobs_view.append(item)
        self.call_after_refresh(lambda: setattr(jobs_view, "index", len(jobs_view.children) - 1))
        self.show_job(job)
        return job

    def update_job(self, job: Job) -> None:
        if item := self.job_items.get(job.id):
            item.refresh_label()

    def tick_jobs(self) -> None:
        for job in self.jobs:
            if job.state == "running":
                self.update_job(job)

    def add_line(self, job: Job, line: str) -> None:
        job.lines.append(line)
        if len(job.lines) > MAX_LINES:
            del job.lines[: len(job.lines) - MAX_LINES]
        if self.shown_job is job:
            self.query_one("#log", RichLog).write(Text.from_ansi(line))

    def show_job(self, job: Job) -> None:
        self.shown_job = job
        log = self.query_one("#log", RichLog)
        log.border_title = f"Output · #{job.id} {job.name}"
        log.clear()
        for line in job.lines:
            log.write(Text.from_ansi(line))

    def job_done(self, job: Job, rc: int) -> None:
        job.finish(rc)
        if job not in self.jobs:  # belonged to a workspace that was closed in this window
            return
        self.update_job(job)
        self.query_one("#jobs").refresh_bindings()
        if self.shown_job is job:
            self.add_line(job, "")
            self.add_line(job, f"\x1b[{'32' if rc == 0 else '31'}m■ exit {rc}\x1b[0m")
        elif job.state != "killed":
            self.notify(f"{job.name}: exit {rc}", severity="information" if rc == 0 else "error")
        self.refresh_status()

    @on(ListView.Highlighted, "#jobs")
    def on_job_highlighted(self, event: ListView.Highlighted) -> None:
        self.query_one("#jobs").refresh_bindings()
        if isinstance(event.item, JobItem) and event.item.job is not self.shown_job:
            self.show_job(event.item.job)

    # ------------------------------------------------------------------ running

    @on(CommandItem.Activated)
    def on_command_activated(self, message: CommandItem.Activated) -> None:
        self.request_run([message.item.command])

    def request_run(self, commands: list[Command]) -> None:
        risky = [c.name for c in commands if c.confirm or self.restricted]
        if risky:
            question = f"Run {', '.join(risky)}?"
            if self.restricted:
                question += "\n(restricted workspace - press t in the main window to trust it)"
            self.push_screen(ConfirmScreen(question), lambda ok: ok and self.run_commands(commands))
        else:
            self.run_commands(commands)

    def run_commands(self, commands: list[Command]) -> None:
        # Start everything that does not need the terminal first ...
        for command in commands:
            if command.mode == "background":
                for name, script, shown in self.split_parallel(command):
                    self.run_background(name, script, shown, command.workdir())
            elif command.mode == "detach":
                for name, script, shown in self.split_parallel(command):
                    self.run_detached(name, script, shown, command.workdir())
            elif command.mode == "window":
                self.run_window(command)
        # ... then hand the terminal over, one interactive command at a time.
        for command in commands:
            if command.mode == "terminal":
                self.run_in_terminal(command)

    @staticmethod
    def split_parallel(command: Command) -> list[tuple[str, str, str]]:
        """(job name, script, display text) - one entry per process to start."""
        if command.parallel:
            return [(f"{command.name} [{i}]", s, s) for i, s in enumerate(command.parallel, 1)]
        return [(command.name, command.script(), command.display())]

    def run_in_terminal(self, command: Command) -> None:
        shell = self.config.shell
        script = command.script()
        job = self.new_job(command.name, "terminal")
        typescript = LOG_DIR / f"job-{job.id}.typescript"
        # `script` records everything while keeping a real tty for the command.
        argv = terminal_argv(shell, script, typescript)

        def restore_sigint() -> None:
            signal.signal(signal.SIGINT, signal.SIG_DFL)

        try:
            with self.suspend():
                print(f"\x1b[1;36m▶ {command.name}\x1b[0m  \x1b[2m{command.display()}\x1b[0m\n", flush=True)
                old = signal.signal(signal.SIGINT, signal.SIG_IGN)
                try:
                    rc = subprocess.call(argv, cwd=command.workdir(), preexec_fn=restore_sigint)
                except OSError as exc:
                    print(exc)
                    rc = 127
                finally:
                    signal.signal(signal.SIGINT, old)
                color = "32" if rc == 0 else "31"
                print(f"\n\x1b[1;{color}m■ exit {rc}\x1b[0m  - press Enter to return to comuta", end="", flush=True)
                try:
                    input()
                except (EOFError, KeyboardInterrupt):
                    pass
        except Exception as exc:  # e.g. suspend not supported (headless / web)
            self.notify(f"Cannot hand over the terminal: {exc}", severity="error")
            job.lines.append(str(exc))
            self.job_done(job, 1)
            return
        job.lines = read_typescript(typescript) if typescript.exists() else ["(output not recorded)"]
        typescript.unlink(missing_ok=True)
        self.show_job(job)
        self.job_done(job, rc)

    def run_background(self, name: str, script: str, shown: str, cwd: str) -> None:
        job = self.new_job(name, "background")
        self.add_line(job, f"\x1b[2m$ {shown}\x1b[0m")
        self.run_worker(self._background(job, script, cwd), group="jobs")

    async def _background(self, job: Job, script: str, cwd: str) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                self.config.shell, "-c", script,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                cwd=cwd, start_new_session=True,
            )
        except OSError as exc:
            self.add_line(job, f"\x1b[31m{exc}\x1b[0m")
            self.job_done(job, 127)
            return
        job.proc = proc
        buffer = b""
        while chunk := await proc.stdout.read(4096):
            buffer += chunk
            *complete, buffer = buffer.split(b"\n")
            for raw in complete:
                self.add_line(job, raw.decode(errors="replace").rstrip("\r"))
        if buffer:
            self.add_line(job, buffer.decode(errors="replace").rstrip("\r"))
        self.job_done(job, await proc.wait())

    def run_detached(self, name: str, script: str, shown: str, cwd: str) -> None:
        job = self.new_job(name, "detach")
        logfile = LOG_DIR / "detached.log"
        try:
            with open(logfile, "ab") as out:
                out.write(f"\n=== {time.strftime('%F %T')} {name}: {shown}\n".encode())
                out.flush()
                proc = subprocess.Popen(
                    [self.config.shell, "-c", script],
                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                    cwd=cwd, start_new_session=True,
                )
        except OSError as exc:
            self.add_line(job, f"\x1b[31m{exc}\x1b[0m")
            self.job_done(job, 127)
            return
        job.state = "launched"
        self.update_job(job)
        self.add_line(job, f"\x1b[2m$ {shown}\x1b[0m")
        self.add_line(job, f"started, pid {proc.pid} - output goes to {logfile}")

    def run_window(self, command: Command) -> None:
        job = self.new_job(command.name, "window")
        scratch = LOG_DIR / f"window-{job.id}.command"
        try:
            argv = window_argv(self.config.terminal, self.config.shell, command.script(), command.workdir(), scratch)
            subprocess.Popen(
                argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                cwd=command.workdir(), start_new_session=True,
            )
        except (OSError, LookupError) as exc:
            self.add_line(job, f"\x1b[31m{exc}\x1b[0m  (check settings.terminal)")
            self.job_done(job, 127)
            return
        job.state = "launched"
        self.update_job(job)
        self.add_line(job, f"\x1b[2m$ {command.display()}\x1b[0m")
        self.add_line(job, f"opened in a new window ({shlex.join(argv[:3])} ...)")

    def kill_job(self, job: Job) -> None:
        if job.state == "running" and job.proc and job.proc.returncode is None:
            job.state = "killed"
            try:
                os.killpg(job.proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            self.update_job(job)
            self.query_one("#jobs").refresh_bindings()

    # ------------------------------------------------------------------ actions

    def focus_commands(self) -> None:
        items = [i for i in self.query(CommandItem) if not i.has_class("hidden")]
        if self.last_command in items:
            self.last_command.focus()
        elif items:
            items[0].focus()

    def action_cycle_panel(self, step: int) -> None:
        if self.screen is not self.screen_stack[0]:  # inside a dialog: normal Tab
            self.screen.focus_next() if step > 0 else self.screen.focus_previous()
            return
        jobs_view = self.query_one("#jobs", JobList)
        log = self.query_one("#log", OutputLog)
        focused = self.focused
        current = 1 if focused is jobs_view else 2 if focused is log else 0
        target = (current + step) % 3
        if target == 0:
            self.focus_commands()
        elif target == 1:
            jobs_view.focus()
        else:
            log.focus()

    def action_run_marked(self) -> None:
        marked = [i for i in self.query(CommandItem) if i.marked]
        if not marked:
            self.notify("Nothing marked - use Space or Ctrl+click to mark commands.")
            return
        for item in marked:
            item.marked = False
            item.refresh()
        self.request_run([i.command for i in marked])

    def action_filter(self) -> None:
        box = self.query_one("#filter", Input)
        box.add_class("visible")
        box.focus()

    @on(Input.Changed, "#filter")
    def on_filter_changed(self, event: Input.Changed) -> None:
        needle = event.value.lower().strip()
        visible_groups: set[str] = set()
        for item in self.query(CommandItem):
            c = item.command
            show = not needle or needle in c.name.lower() or needle in c.group.lower()
            item.set_class(not show, "hidden")
            if show:
                visible_groups.add(c.group)
        for label in self.query(".group"):
            label.set_class(bool(needle) and label.name not in visible_groups, "hidden")

    @on(Input.Submitted, "#filter")
    def on_filter_submitted(self) -> None:
        visible = [i for i in self.query(CommandItem) if not i.has_class("hidden")]
        if visible:
            visible[0].focus()

    def action_escape(self) -> None:
        if isinstance(self.focused, (JobList, OutputLog)):
            self.focus_commands()
            return
        box = self.query_one("#filter", Input)
        if box.has_class("visible"):
            box.value = ""
            box.remove_class("visible")
            items = list(self.query(CommandItem))
            if items:
                items[0].focus()
            return
        for item in self.query(CommandItem):
            if item.marked:
                item.marked = False
                item.refresh()

    async def clear_jobs(self, everything: bool = False) -> None:
        """Remove finished jobs - or all jobs (when the workspace changes)."""
        for job in [j for j in self.jobs if everything or j.state != "running"]:
            self.jobs.remove(job)
            item = self.job_items.pop(job.id)
            await item.remove()
            if self.shown_job is job:
                self.shown_job = None
                self.query_one("#log", RichLog).clear()
                self.query_one("#log").border_title = "Output"

    async def action_clear_jobs(self) -> None:
        await self.clear_jobs()

    async def action_edit(self) -> None:
        if not self.config_path:
            return
        editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "nano"
        try:
            with self.suspend():
                subprocess.call(shlex.split(editor) + [str(self.config_path)])
        except Exception as exc:
            self.notify(f"Cannot open editor: {exc}", severity="error")
            return
        await self.watch_config_file()

    async def action_reload(self) -> None:
        await self.reload_config()

    async def action_quit(self) -> None:
        if not self.running_jobs():
            self.exit()
            return
        self.confirm_quit()

    @work(exclusive=True, group="quit")
    async def confirm_quit(self) -> None:
        running = self.running_jobs()
        answer = await self.push_screen_wait(ChoiceScreen(
            "Jobs still running",
            f"{len(running)} job(s) are still running.",
            [Choice("cancel", "Go back", "escape"), Choice("kill", "Kill all and quit", "k", "error")],
        ))
        if answer == "kill":
            for job in self.running_jobs():
                self.kill_job(job)
            self.exit()


# --------------------------------------------------------------------------- main


def migrate_legacy_config(old: Path = LEGACY_CONFIG_DIR, new: Path = OLD_REGISTRY_FILE.parent) -> bool:
    """Move settings from the pre-release name (~/.config/cmdpanel) to ~/.config/comuta, once.

    Workspaces registered inside the old folder are re-pointed to the new one.
    """
    if not old.is_dir() or new.exists():
        return False
    old_prefix = str(old.resolve()) + os.sep  # the registry stores resolved paths
    new_prefix = str(new.parent.resolve() / new.name) + os.sep
    shutil.move(str(old), str(new))
    registry_file = new / OLD_REGISTRY_FILE.name
    if registry_file.is_file():
        registry_file.write_text(registry_file.read_text().replace(old_prefix, new_prefix))
    print(f"comuta: moved your settings from {tilde(old)} to {tilde(new)}", file=sys.stderr)
    return True


def migrate_registry(old: Path = OLD_REGISTRY_FILE, registry: Registry | None = None) -> bool:
    """Split 0.1.0's workspaces.yaml into trust decisions (config) and recents (state), once."""
    registry = registry or Registry()
    if not old.is_file() or registry.exists():
        return False
    trust = {p: v for p, v in Registry._read(old, "trusted").items() if isinstance(v, bool)}
    recent = {}
    for p, v in Registry._read(old, "last_used").items():
        try:
            recent[p] = float(v or 0)
        except (TypeError, ValueError):
            recent[p] = 0.0
    registry._save_trust(trust)
    registry._save_recent(recent)
    old.unlink()
    print(f"comuta: moved your recent workspaces to {tilde(registry.recent_file)}", file=sys.stderr)
    return True


def starter_text(mac: bool | None = None) -> str:
    """The starter workspace that ships with comuta, for this system (or for macOS if `mac`)."""
    from importlib.resources import files

    mac = IS_MAC if mac is None else mac
    return files("comuta").joinpath("starter-macos.yaml" if mac else "starter-linux.yaml").read_text()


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


def setup(registry: Registry, desktop: Path = DESKTOP_FILE, starter: Path = DEFAULT_CONFIG) -> None:
    """--setup: the starter workspace and the app menu entry, for every install method."""
    if starter.exists():
        print(f"starter workspace: kept {tilde(starter)}")
    else:
        starter.parent.mkdir(parents=True, exist_ok=True)
        starter.write_text(starter_text())
        registry.set_trusted(starter.resolve(), True)  # comuta wrote it, like the New tab does
        registry.touch(starter.resolve())
        print(f"starter workspace: created {tilde(starter)}")
    if IS_MAC:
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


def purge_targets() -> list[Path]:
    """Everything comuta and `comuta --setup` create outside the program itself."""
    return [DESKTOP_FILE, CONFIG_HOME / "comuta", STATE_HOME / "comuta", CACHE_HOME / "comuta"]


def purge(yes: bool = False) -> None:
    """--purge: delete the menu entry, settings, state and cache. The program stays."""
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


def check(workspace: Path | None, registry: Registry) -> None:
    """--check: validate a workspace file and show what comuta detected."""
    path = workspace or DEFAULT_CONFIG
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
        script_flavor() or "", "none (output of terminal-mode commands is not recorded)")
    configured = config.terminal if config else None
    terminal = configured or " ".join(detect_terminal() or ["none found - set settings.terminal"])
    print(f"shell:             {shell}")
    print(f"terminal recorder: {recorder}")
    print(f"window terminal:   {terminal}{'' if configured else '  (auto-detected)'}")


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
        purge(args.yes)  # before the migrations below, which would only create files to delete
        return

    migrate_legacy_config()
    registry = Registry()
    migrate_registry(registry=registry)
    if args.setup:
        setup(registry)
        return

    workspace: Path | None = args.workspace or args.config
    if workspace is not None:
        workspace = workspace.expanduser().resolve()
        if not workspace.is_file():
            sys.exit(f"comuta: {tilde(workspace)} not found (run comuta without arguments to create one)")

    if args.check:
        check(workspace, registry)
        return

    Comuta(registry, workspace).run()


if __name__ == "__main__":
    main()
