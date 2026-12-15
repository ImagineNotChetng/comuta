# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""Workspace files: the data model, loading and recognizing them."""
from __future__ import annotations

import difflib
import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

import yaml

MODES = ("terminal", "background", "detach", "window")


MODE_TAGS = {"terminal": ">_", "background": "bg", "detach": "↗", "window": "⧉"}


PROBE_MAX_BYTES = 256_000


class ConfigError(Exception):
    def __init__(self, message: str, problems: list[Problem] | None = None) -> None:
        super().__init__(message)
        self.problems = problems or []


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
    single: bool = True  # a second press shows the running job instead of starting another one
    cwd: str | None = None
    base_dir: Path = field(default_factory=Path.cwd)  # the group's cwd, else the workspace file's folder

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

    @property
    def key(self) -> tuple[str, str]:
        """Identifies the button across reloads: its jobs carry this key."""
        return (self.group, self.name)

    def workdir(self) -> str:
        """`cwd` if set (relative to the group's folder), else the group's folder."""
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


# Every key a workspace file may use, per level. Anything else is reported, so a
# typo like `confim: true` cannot silently turn a safety feature off.
TOP_KEYS = ("name", "settings", "groups")
SETTINGS_KEYS = ("shell", "terminal", "status_interval")
GROUP_KEYS = ("name", "cwd", "buttons")
BUTTON_KEYS = ("name", "cmd", "steps", "parallel", "mode", "status", "confirm", "single", "cwd")
LEVELS = {"the top level": TOP_KEYS, "settings": SETTINGS_KEYS, "a group": GROUP_KEYS, "a button": BUTTON_KEYS}


@dataclass
class Problem:
    """One finding in a workspace file. Errors stop the file from loading; warnings do not."""

    line: int  # 1-based; 0 = the file as a whole
    message: str
    error: bool = True

    def __str__(self) -> str:
        return f"line {self.line}: {self.message}" if self.line else self.message


class _Checker:
    """Walks the YAML node tree, so every problem comes with its line number."""

    def __init__(self, loader: yaml.SafeLoader) -> None:
        self.loader = loader
        self.problems: list[Problem] = []

    def error(self, node: yaml.Node | None, message: str) -> None:
        self.problems.append(Problem(node.start_mark.line + 1 if node is not None else 0, message))

    def warn(self, node: yaml.Node | None, message: str) -> None:
        self.problems.append(Problem(node.start_mark.line + 1 if node is not None else 0, message, error=False))

    def value(self, node: yaml.Node):
        return self.loader.construct_object(node, deep=True)

    @staticmethod
    def peek_name(node: yaml.Node) -> str | None:
        """The `name:` of a group or button, before its other keys are checked."""
        if isinstance(node, yaml.MappingNode):
            for key_node, value_node in node.value:
                if getattr(key_node, "value", None) == "name" and isinstance(value_node, yaml.ScalarNode):
                    return value_node.value or None
        return None

    def mapping(self, node: yaml.Node, level: str, where: str = "") -> dict[str, tuple[yaml.Node, yaml.Node]] | None:
        """The keys of a mapping node; reports unknown and repeated keys."""
        if not isinstance(node, yaml.MappingNode):
            self.error(node, f"{where}{level} must be a mapping (key: value lines)")
            return None
        allowed = LEVELS[level]
        keys: dict[str, tuple[yaml.Node, yaml.Node]] = {}
        for key_node, value_node in node.value:
            key = key_node.value if isinstance(key_node, yaml.ScalarNode) else None
            if not isinstance(key, str):
                self.error(key_node, f"{where}keys must be plain names")
                continue
            if key in keys:
                self.error(key_node, f"{where}'{key}' appears twice; only the last one would count")
            elif key not in allowed:
                self.error(key_node, f"{where}unknown key '{key}'{self._hint(key, level)}")
            keys[key] = (key_node, value_node)
        return keys

    @staticmethod
    def _hint(key: str, level: str) -> str:
        allowed = LEVELS[level]
        close = difflib.get_close_matches(key, allowed, n=1, cutoff=0.6)
        if close:
            return f" (did you mean '{close[0]}'?)"
        owners = [name for name, keys in LEVELS.items() if key in keys and name != level]
        if owners:
            return f" ('{key}' belongs in {owners[0]})"
        return f" (known keys here: {', '.join(allowed)})"

    def text(self, keys: dict, key: str, where: str) -> str | None:
        """A text value, or None when the key is missing or empty."""
        if key not in keys:
            return None
        _, node = keys[key]
        if not isinstance(node, yaml.ScalarNode):
            kind = "list" if isinstance(node, yaml.SequenceNode) else "mapping"
            self.error(node, f"{where}'{key}' must be text, not a {kind}")
            return None
        value = self.value(node)
        return None if value is None or value == "" else str(value)

    def text_list(self, keys: dict, key: str, where: str) -> list[str] | None:
        if key not in keys:
            return None
        _, node = keys[key]
        items = node.value if isinstance(node, yaml.SequenceNode) else None
        if not items or not all(isinstance(i, yaml.ScalarNode) and isinstance(self.value(i), str) and self.value(i)
                                for i in items):
            self.error(node, f"{where}'{key}' must be a non-empty list of strings"
                             " (one command per line, each with '- ')")
            return None
        return [self.value(i) for i in items]


def check_config(path: Path) -> tuple[Config | None, list[Problem]]:
    """Validate a workspace file. Returns the config (None if there are errors) and every problem found.

    Raises OSError if the file cannot be read.
    """
    text = path.read_text()
    loader = yaml.SafeLoader(text)
    try:
        root = loader.get_single_node()
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        detail = " ".join(x for x in (getattr(exc, "context", None), getattr(exc, "problem", None)) if x) or str(exc)
        return None, [Problem(mark.line + 1 if mark else 0, f"YAML syntax error: {detail}")]
    c = _Checker(loader)
    if root is None:
        return None, [Problem(0, "the file is empty - a workspace needs 'groups:' with buttons")]
    top = c.mapping(root, "the top level")
    if top is None:
        c.problems[-1].message = "top level must be a mapping with 'groups:'"
        return None, c.problems

    declared = c.text(top, "name", "")
    shell, terminal, interval = os.environ.get("SHELL") or "/bin/bash", None, 10.0
    if "settings" in top:
        settings = c.mapping(top["settings"][1], "settings", "settings: ")
        if settings:
            shell = c.text(settings, "shell", "settings: ") or shell
            terminal = c.text(settings, "terminal", "settings: ")
            if "status_interval" in settings:
                node = settings["status_interval"][1]
                value = c.value(node) if isinstance(node, yaml.ScalarNode) else None
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                    c.error(node, "settings: 'status_interval' must be a number of seconds above 0")
                else:
                    interval = float(value)

    base_dir = path.resolve().parent
    commands: list[Command] = []
    seen: dict[tuple[str, str], int] = {}
    if "groups" not in top:
        c.error(None, "no 'groups:' - a workspace lists its buttons under groups:")
    elif not isinstance(top["groups"][1], yaml.SequenceNode):
        c.error(top["groups"][1], "'groups' must be a list of groups, each starting with '- name:'")
    elif not top["groups"][1].value:
        c.warn(top["groups"][1], "'groups' is empty, so there are no buttons")
    else:
        for gi, group_node in enumerate(top["groups"][1].value, 1):
            peeked = c.peek_name(group_node)
            gwhere = f"group '{peeked}': " if peeked else f"group #{gi}: "
            group = c.mapping(group_node, "a group", gwhere)
            if group is None:
                continue
            gname = c.text(group, "name", gwhere) or f"Group {gi}"
            # A group's cwd is the folder of its buttons; their own cwd is relative to it.
            gcwd = c.text(group, "cwd", gwhere)
            gdir = base_dir / os.path.expanduser(gcwd) if gcwd else base_dir
            if gcwd and not gdir.is_dir():
                c.warn(group["cwd"][1], f"{gwhere}folder '{gcwd}' does not exist (yet)")
            buttons_node = group["buttons"][1] if "buttons" in group else None
            if buttons_node is None or (isinstance(buttons_node, yaml.SequenceNode) and not buttons_node.value):
                c.warn(buttons_node or group_node, f"{gwhere}no buttons")
                continue
            if not isinstance(buttons_node, yaml.SequenceNode):
                c.error(buttons_node, f"{gwhere}'buttons' must be a list, each button starting with '- name:'")
                continue
            for bi, button_node in enumerate(buttons_node.value, 1):
                command = _check_button(c, button_node, gname, bi, gdir)
                if command is None:
                    continue
                # Equal names in different groups are fine: jobs show the group then.
                if command.key in seen:
                    c.warn(button_node, f"'{command.name}': another button in group '{gname}' "
                                        f"has the same name (line {seen[command.key]})")
                else:
                    seen[command.key] = button_node.start_mark.line + 1
                commands.append(command)

    c.problems.sort(key=lambda p: p.line)
    if any(p.error for p in c.problems):
        return None, c.problems
    config = Config(
        name=workspace_name(path, declared),
        commands=commands,
        shell=shell,
        terminal=terminal,
        status_interval=interval,
    )
    return config, c.problems


def _check_button(c: _Checker, node: yaml.Node, gname: str, index: int, base_dir: Path) -> Command | None:
    peeked = c.peek_name(node)
    where = f"'{peeked}': " if peeked else f"group '{gname}', button #{index}: "
    keys = c.mapping(node, "a button", where)
    if keys is None:
        return None
    name = c.text(keys, "name", where)
    if name:
        where = f"'{name}': "
    else:
        c.error(node, f"{where}missing 'name'")
    present = [k for k in ("cmd", "steps", "parallel") if k in keys and c.value(keys[k][1]) not in (None, "", [])]
    if len(present) != 1:
        c.error(node, f"{where}needs exactly one of cmd / steps / parallel"
                + (f" (it has {', '.join(present)})" if present else ""))
    cmd = c.text(keys, "cmd", where)
    steps = c.text_list(keys, "steps", where)
    parallel = c.text_list(keys, "parallel", where)
    mode = c.text(keys, "mode", where) or "terminal"
    if mode not in MODES:
        c.error(keys["mode"][1], f"{where}unknown mode '{mode}' (use one of {', '.join(MODES)})")
    status = c.text(keys, "status", where)
    confirm = _flag(c, keys, "confirm", where, default=False)
    single = _flag(c, keys, "single", where, default=True)
    cwd = c.text(keys, "cwd", where)
    if cwd and not (base_dir / os.path.expanduser(cwd)).is_dir():
        c.warn(keys["cwd"][1], f"{where}folder '{cwd}' does not exist (yet)")
    if not name:
        return None
    return Command(name=name, group=gname, mode=mode, cmd=cmd, steps=steps, parallel=parallel, status=status,
                   confirm=confirm, single=single, cwd=cwd, base_dir=base_dir)


def _flag(c: _Checker, keys: dict, key: str, where: str, default: bool) -> bool:
    """A true/false key. Wrong values are errors; the default stands in for them."""
    if key not in keys:
        return default
    node = keys[key][1]
    value = c.value(node) if isinstance(node, yaml.ScalarNode) else "?"
    if value is None:
        return default
    if not isinstance(value, bool):
        c.error(node, f"{where}'{key}' must be true or false")
        return default
    return value


def load_config(path: Path) -> Config:
    """Load a workspace file. Raises ConfigError for the first error (and counts the others)."""
    config, problems = check_config(path)
    errors = [p for p in problems if p.error]
    if errors:
        more = f" (and {len(errors) - 1} more - run comuta check for all)" if len(errors) > 1 else ""
        raise ConfigError(f"{errors[0]}{more}", problems)
    assert config is not None
    return config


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
