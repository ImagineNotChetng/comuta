# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""Known workspaces: trust decisions (config) and recently opened ones (state)."""
from __future__ import annotations

import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import yaml

from . import paths
from .paths import tilde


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

    def __init__(self, trust_file: Path = paths.TRUST_FILE, recent_file: Path = paths.RECENT_FILE) -> None:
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


def migrate_legacy_config(old: Path = paths.LEGACY_CONFIG_DIR, new: Path = paths.OLD_REGISTRY_FILE.parent) -> bool:
    """Move settings from the pre-release name (~/.config/cmdpanel) to ~/.config/comuta, once.

    Workspaces registered inside the old folder are re-pointed to the new one.
    """
    if not old.is_dir() or new.exists():
        return False
    old_prefix = str(old.resolve()) + os.sep  # the registry stores resolved paths
    new_prefix = str(new.parent.resolve() / new.name) + os.sep
    shutil.move(str(old), str(new))
    registry_file = new / paths.OLD_REGISTRY_FILE.name
    if registry_file.is_file():
        registry_file.write_text(registry_file.read_text().replace(old_prefix, new_prefix))
    print(f"comuta: moved your settings from {tilde(old)} to {tilde(new)}", file=sys.stderr)
    return True


def migrate_registry(old: Path = paths.OLD_REGISTRY_FILE, registry: Registry | None = None) -> bool:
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
