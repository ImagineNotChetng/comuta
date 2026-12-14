"""Shared fixtures.

Every test runs with its own config and cache folders, so the tests never touch
your real ~/.config/comuta. The environment is set before comuta is imported
because the module computes its default paths at import time.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import textwrap
from pathlib import Path

_SESSION_HOME = Path(tempfile.mkdtemp(prefix="comuta-tests-"))
os.environ["XDG_CONFIG_HOME"] = str(_SESSION_HOME / "config")
os.environ["XDG_CACHE_HOME"] = str(_SESSION_HOME / "cache")
os.environ["XDG_STATE_HOME"] = str(_SESSION_HOME / "state")
os.environ["XDG_DATA_HOME"] = str(_SESSION_HOME / "data")
os.environ["SHELL"] = "/bin/bash"

import pytest  # noqa: E402

from comuta import paths  # noqa: E402
from comuta import registry as comuta_registry  # noqa: E402
from comuta import terminals  # noqa: E402

STUB_TERMINAL = """#!/bin/sh
# Fake terminal emulator: record argv, then run the command without a tty
# (Enter supplied) unless STUB_NORUN is set.
printf '%s\\n' "$@" > "$STUB_OUT.argv"
[ -n "$STUB_NORUN" ] && exit 0
printf '\\n' | "$@" > "$STUB_OUT.out" 2>&1
"""


def run(coro) -> None:
    """Run an async test body."""
    asyncio.run(coro)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Per-test folders for logs and the launch folder."""
    monkeypatch.setattr(paths, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(paths, "LAUNCH_DIR", tmp_path)
    yield


@pytest.fixture
def registry(tmp_path):
    return comuta_registry.Registry(tmp_path / "trust.yaml", tmp_path / "recent.yaml")


@pytest.fixture
def workspace(tmp_path, registry):
    """Write a workspace file and trust it: workspace(yaml_text, name=...) -> Path."""

    def make(text: str, name: str = "comuta.yaml", trusted: bool | None = True) -> Path:
        path = (tmp_path / name).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text))
        if trusted is not None:
            registry.set_trusted(path, trusted)
        return path

    return make


@pytest.fixture
def wsroot(tmp_path, monkeypatch):
    """A folder tree with workspaces, a non-workspace YAML file and folders Search must skip."""
    root = tmp_path / "wsroot"
    alpha = """\
        name: Alpha
        groups:
          - name: A
            buttons:
              - {name: Where, cmd: pwd, mode: background}
              - {name: Sub, cmd: pwd, mode: background, cwd: sub}
              - {name: Long, cmd: "sleep 30", mode: background}
        """
    files = {
        "alpha/comuta.yaml": alpha,
        ".hidden/secret.yaml": alpha,
        "node_modules/pkg/comuta.yaml": alpha,
        "beta/deep/tools.yaml": """\
            groups:
              - name: B
                buttons:
                  - {name: Beta up, cmd: "true", mode: background, status: "touch status-ran; true"}
            """,
        "other/notes.yaml": "foo: 1\nbar: [1, 2]\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text))
    (root / "alpha/sub").mkdir()
    monkeypatch.setattr(paths, "LAUNCH_DIR", root)
    return root


@pytest.fixture
def stub_terminal(tmp_path, monkeypatch):
    """Make window mode and 'open in new window' use a fake terminal. Returns the STUB_OUT prefix."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stub = bindir / "fake-term"
    stub.write_text(STUB_TERMINAL)
    stub.chmod(0o755)
    out = tmp_path / "term"
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("STUB_OUT", str(out))
    monkeypatch.setattr(terminals, "LINUX_TERMINALS", [["fake-term"]])
    monkeypatch.setattr(terminals, "MAC_TERMINALS", [["fake-term"]])
    return out
