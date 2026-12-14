"""Terminal recording and window terminals on Linux and macOS."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from conftest import run

from comuta import terminals
from comuta.ui import app as ui_app
from comuta.ui import widgets


@pytest.mark.parametrize(
    "flavor, expected",
    [
        ("util-linux", ["script", "-q", "-e", "-c", "/bin/zsh -i -c 'echo hi'", "/x/t.ts"]),
        ("bsd", ["script", "-q", "/x/t.ts", "/bin/zsh", "-i", "-c", "echo hi"]),
        (None, ["/bin/zsh", "-i", "-c", "echo hi"]),
    ],
)
def test_terminal_argv_for_each_script_flavor(monkeypatch, flavor, expected):
    monkeypatch.setattr(terminals, "script_flavor", lambda: flavor)
    assert terminals.terminal_argv("/bin/zsh", "echo hi", Path("/x/t.ts")) == expected


def test_detect_terminal_picks_the_first_installed(stub_terminal, monkeypatch):
    monkeypatch.setattr(terminals, "IS_MAC", False)
    monkeypatch.setattr(terminals, "LINUX_TERMINALS", [["no-such-term", "-e"], ["fake-term"]])
    assert terminals.detect_terminal() == ["fake-term"]
    monkeypatch.setattr(terminals, "LINUX_TERMINALS", [["no-such-term"]])
    assert terminals.detect_terminal() is None
    with pytest.raises(LookupError):
        terminals.window_argv(None, "/bin/bash", "true", None, Path("/x/w.command"))


def test_macos_falls_back_to_terminal_app(tmp_path, monkeypatch):
    monkeypatch.setattr(terminals, "IS_MAC", True)
    monkeypatch.setattr(terminals, "MAC_TERMINALS", [["no-such-term"]])
    command_file = tmp_path / "w.command"
    argv = terminals.window_argv(None, "/bin/bash", "echo from-mac-window; pwd", str(tmp_path), command_file)
    assert argv[:3] == ["open", "-a", "Terminal"]
    out = subprocess.run(["sh", str(command_file)], input="\n", capture_output=True, text=True, timeout=10)
    assert "from-mac-window" in out.stdout and str(tmp_path) in out.stdout and "[exit 0]" in out.stdout


def test_window_mode_runs_in_a_terminal_and_keeps_it_open(workspace, registry, stub_terminal, monkeypatch):
    monkeypatch.setattr(terminals, "IS_MAC", False)
    path = workspace("groups: [{name: W, buttons: [{name: Win, mode: window, cmd: 'echo in-window; exit 5'}]}]")

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test() as pilot:
            await pilot.pause(0.8)
            await pilot.click(widgets.CommandItem)
            await pilot.pause(2)
            assert app.jobs[0].state == "launched"

    run(body())
    output = Path(f"{stub_terminal}.out").read_text()
    assert "in-window" in output and "[exit 5]" in output
