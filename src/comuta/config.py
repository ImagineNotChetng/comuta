# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""Workspace files: the data model, loading and recognizing them."""
from __future__ import annotations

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
