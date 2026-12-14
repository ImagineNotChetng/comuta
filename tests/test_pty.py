"""End-to-end tests in a real pseudo terminal: terminal mode and the startup picker."""
from __future__ import annotations

import fcntl
import os
import pty
import re
import select
import shutil
import struct
import sys
import termios
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(shutil.which("script") is None, reason="needs the `script` command")

# The shell's own prompt. comuta first prints a header with the command text,
# which also contains `Name? ` but in quotes (`"Name? "`, zsh `"n?Name? "`).
# Typing before the shell is ready would lose the input on macOS, where
# `script` flushes pending input when it starts.
PROMPT = rb'(?<![?"])Name\? '

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\x1b[=>]")


class Terminal:
    """comuta (or any `argv`) running in a pty, 120x40."""

    def __init__(self, args, cwd, env, argv=None):
        self.buf = b""
        argv = argv or [sys.executable, "-m", "comuta", *args]
        self.pid, self.fd = pty.fork()
        if self.pid == 0:  # child
            os.chdir(cwd)
            os.environ.update(env, TERM="xterm-256color")
            os.execv(argv[0], argv)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))

    def until(self, pattern: bytes, timeout: float = 15) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            ready, _, _ = select.select([self.fd], [], [], 0.2)
            if ready:
                try:
                    self.buf += os.read(self.fd, 65536)
                except OSError:
                    return False
            if re.search(pattern, self.buf):
                return True
        return False

    def send(self, data: bytes) -> None:
        self.buf = b""
        os.write(self.fd, data)

    def exited(self, timeout: float = 8) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self.until(rb"\Z(?!x)", 0.3)  # keep draining output
            pid, _ = os.waitpid(self.pid, os.WNOHANG)
            if pid == self.pid:
                return True
        return False

    def close(self) -> None:
        try:
            os.kill(self.pid, 9)
            os.waitpid(self.pid, 0)
        except (ProcessLookupError, ChildProcessError):
            pass
        os.close(self.fd)


def diagnose(term: Terminal, env: dict) -> str:
    """Why terminal mode did not return: raw output, live processes, the recording."""
    import subprocess

    raw = term.buf[-1500:]
    ps = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,stat=,command="], capture_output=True, text=True).stdout
    children, tree = {term.pid}, []
    for _ in range(5):  # walk down the process tree from comuta
        for line in ps.splitlines():
            pid, ppid, *rest = line.split(None, 3)
            if int(ppid) in children and int(pid) not in children:
                children.add(int(pid))
                tree.append(line.strip())
    recordings = []
    for ts in sorted((Path(env["XDG_CACHE_HOME"]) / "comuta").glob("*.typescript")):
        recordings.append(f"{ts.name}: {ts.read_bytes()[-600:]!r}")
    term.send(b"\r")  # does an extra key press unblock it?
    unblocked = term.until(rb"press Enter to return", 5)
    return "\n".join([
        f"comuta did not return after the command ended (extra Enter helped: {unblocked})",
        f"--- raw terminal output ---\n{raw!r}",
        "--- processes below comuta ---", *tree,
        "--- recordings ---", *(recordings or ["(none)"]),
    ])


@pytest.fixture
def ask_workspace(tmp_path):
    path = tmp_path / "ask.yaml"
    path.write_text(
        "groups:\n"
        "  - name: T\n"
        "    buttons:\n"
        "      - name: Ask\n"
        "        cmd: 'read -p \"Name? \" n; echo \"hi $n\"; exit 4'\n"
    )
    config = tmp_path / "config"
    (config / "comuta").mkdir(parents=True)
    (config / "comuta/trust.yaml").write_text(f"workspaces:\n- path: {path.resolve()}\n  trusted: true\n")
    return path, {"XDG_CONFIG_HOME": str(config), "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_DATA_HOME": str(tmp_path / "data"), "SHELL": "/bin/bash"}


def test_terminal_mode_is_interactive_and_recorded(ask_workspace, tmp_path):
    path, env = ask_workspace
    term = Terminal([str(path)], tmp_path, env)
    try:
        assert term.until(rb"Ask"), "UI did not start"
        time.sleep(0.5)
        term.send(b"\r")
        assert term.until(PROMPT), "command did not get the terminal"
        term.send(b"bob\r")
        if not term.until(rb"press Enter to return"):
            pytest.fail(diagnose(term, env))
        assert b"hi bob" in ANSI.sub(b"", term.buf) and b"exit 4" in ANSI.sub(b"", term.buf)
        term.send(b"\r")
        assert term.until(rb"hi bob", 8), "recorded output not shown in the output pane"
        term.send(b"q")
        assert term.exited()
    finally:
        term.close()


def test_startup_picker_opens_a_recent_workspace(ask_workspace, tmp_path):
    _, env = ask_workspace
    term = Terminal([], tmp_path, env)
    try:
        assert term.until(rb"Open workspace") and term.until(rb"ask")
        term.send(b"\r")
        assert term.until(rb"Ask"), "workspace did not open"
        term.send(b"q")
        assert term.exited()
    finally:
        term.close()


# Interactive input in the shells comuta runs commands with. `read` differs:
# bash uses `read -p PROMPT`, zsh `read "VAR?PROMPT"`.
ASK = {
    "/bin/bash": 'read -p "Name? " n; echo "hi $n"; exit 4',
    "/bin/zsh": 'read "n?Name? "; echo "hi $n"; exit 4',
}


@pytest.mark.parametrize("recorded", [True, False], ids=["recorded", "plain"])
@pytest.mark.parametrize("shell", sorted(ASK), ids=lambda s: s.rsplit("/", 1)[-1])
def test_shell_gets_input_without_comuta(shell, recorded, tmp_path):
    """The terminal-mode command line alone, without comuta: does input reach `read`?"""
    from comuta import terminals

    if not os.path.exists(shell):
        pytest.skip(f"{shell} is not installed")
    script = ASK[shell]
    if recorded:
        argv = terminals.terminal_argv(shell, script, tmp_path / "rec.typescript")
        argv[0] = shutil.which(argv[0]) or argv[0]
    else:
        argv = [shell, "-i", "-c", script]
    term = Terminal([], tmp_path, {"HOME": str(tmp_path), "SHELL": shell}, argv=argv)
    try:
        assert term.until(PROMPT), f"no prompt: {term.buf!r}"
        term.send(b"bob\r")
        got = term.until(rb"hi bob", 8)
        assert got, f"input did not reach read: {term.buf!r}"
        assert term.exited()
    finally:
        term.close()


@pytest.mark.parametrize("shell", sorted(ASK), ids=lambda s: s.rsplit("/", 1)[-1])
def test_terminal_mode_with_each_shell(shell, tmp_path):
    """Terminal mode through comuta, with bash and with zsh (the macOS default)."""
    if not os.path.exists(shell):
        pytest.skip(f"{shell} is not installed")
    path = tmp_path / "ask.yaml"
    cmd = repr(ASK[shell]).replace("\\'", "''")
    path.write_text("groups:\n  - name: T\n    buttons:\n      - name: Ask\n        cmd: " + cmd + "\n")
    config = tmp_path / "config"
    (config / "comuta").mkdir(parents=True)
    (config / "comuta/trust.yaml").write_text(f"workspaces:\n- path: {path.resolve()}\n  trusted: true\n")
    env = {"XDG_CONFIG_HOME": str(config), "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_DATA_HOME": str(tmp_path / "data"),
        "SHELL": shell, "HOME": str(tmp_path)}
    term = Terminal([str(path)], tmp_path, env)
    try:
        assert term.until(rb"Ask"), "UI did not start"
        time.sleep(0.5)
        term.send(b"\r")
        assert term.until(PROMPT), "command did not get the terminal"
        term.send(b"bob\r")
        if not term.until(rb"press Enter to return"):
            pytest.fail(diagnose(term, env))
    finally:
        term.close()
