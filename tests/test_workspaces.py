"""The workspace picker, switching workspaces, trust and quitting."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from conftest import run

from comuta import config as comuta_config
from comuta import paths
from comuta.ui import app as ui_app
from comuta.ui import widgets


def screen_name(app) -> str:
    return type(app.screen).__name__


def names(app) -> list[str]:
    return [i.command.name for i in app.query(widgets.CommandItem)]


def test_picker_switching_trust_and_new_window(wsroot, registry, stub_terminal, monkeypatch):
    monkeypatch.setenv("STUB_NORUN", "1")
    alpha = (wsroot / "alpha/comuta.yaml").resolve()
    beta = (wsroot / "beta/deep/tools.yaml").resolve()
    gamma = (wsroot / "gamma/comuta.yaml").resolve()
    registry.set_trusted(alpha, True)
    registry.touch(alpha)

    async def body():
        app = ui_app.Comuta(registry, None)
        async with app.run_test(size=(130, 40)) as pilot:
            await pilot.pause(0.8)
            assert screen_name(app) == "PickerScreen"
            await pilot.press("enter")
            await pilot.pause(0.8)
            assert app.config.name == "Alpha"

            # Commands run in the workspace folder unless cwd is set.
            items = {i.command.name: i for i in app.query(widgets.CommandItem)}
            await pilot.click(items["Where"])
            await pilot.pause(0.6)
            await pilot.click(items["Sub"])
            await pilot.pause(0.6)
            assert app.jobs[0].lines[1] == str(alpha.parent)
            assert app.jobs[1].lines[1] == str(alpha.parent / "sub")
            await pilot.click(items["Long"])
            await pilot.pause(0.3)

            # Search finds workspaces below the launch folder and skips node_modules and the like.
            await pilot.press("w")
            await pilot.pause(0.4)
            await pilot.press("ctrl+f")
            await pilot.pause(1.5)
            picker = app.screen
            found = [str(p.relative_to(wsroot)) for _, p in picker.found]
            assert "alpha/comuta.yaml" in found and "beta/deep/tools.yaml" in found
            assert not any("node_modules" in f or "notes" in f for f in found)
            await pilot.press(*"tools")
            await pilot.pause(0.3)
            assert picker.found_shown == [beta]

            # New workspace: trust prompt, then where to open, then the running-jobs warning.
            await pilot.press("enter")
            await pilot.pause(0.4)
            assert app.screen.title_text == "New workspace"
            await pilot.press("r")  # restricted
            await pilot.pause(0.4)
            assert app.screen.title_text == "Open workspace"
            await pilot.press("t")  # this window
            await pilot.pause(0.4)
            assert app.screen.title_text == "Jobs still running"
            await pilot.press("escape")  # go back
            await pilot.pause(0.3)
            assert screen_name(app) == "Screen" and app.config.name == "Alpha"
            assert app.jobs[-1].state == "running"

            # Again, now kill all and switch. Trust is remembered, so no trust prompt.
            await pilot.press("w")
            await pilot.pause(0.4)
            await pilot.press("ctrl+f")
            await pilot.pause(1.2)
            await pilot.press(*"tools", "enter")
            await pilot.pause(0.4)
            assert app.screen.title_text == "Open workspace"
            await pilot.press("t")
            await pilot.pause(0.3)
            await pilot.press("k")
            await pilot.pause(1.0)
            assert app.config.name == "tools" and app.jobs == [] and app.restricted

            # Restricted mode: no status checks, every command asks first.
            await pilot.pause(0.5)
            assert not (beta.parent / "status-ran").exists()
            await pilot.click(widgets.CommandItem)
            await pilot.pause(0.3)
            assert screen_name(app) == "ConfirmScreen"
            await pilot.press("n")
            await pilot.pause(0.2)

            # t trusts the workspace.
            await pilot.press("t")
            await pilot.pause(0.3)
            assert app.screen.title_text == "Trust workspace"
            await pilot.press("t")
            await pilot.pause(1.0)
            assert not app.restricted and registry.trusted(beta) is True
            assert (beta.parent / "status-ran").exists()

            # New tab: create a workspace and open it in a new window.
            await pilot.press("w")
            await pilot.pause(0.4)
            await pilot.press("ctrl+n")
            await pilot.pause(0.3)
            app.screen.query_one("#new-folder").value = str(wsroot / "gamma")
            await pilot.click("#create")
            await pilot.pause(0.4)
            assert gamma.exists() and app.screen.title_text == "Open workspace"
            await pilot.press("n")
            await pilot.pause(1.5)
            argv = Path(f"{stub_terminal}.argv").read_text().split("\n")
            assert argv[:4] == [sys.executable, "-m", "comuta", str(gamma)]
            assert app.config.name == "tools" and registry.trusted(gamma) is True
            assert comuta_config.load_config(gamma).commands  # the template is a valid workspace

            # Recent list: newest first, Ctrl+D forgets an entry.
            await pilot.press("w")
            await pilot.pause(0.5)
            picker = app.screen
            assert [p.parent.name for p in picker.recent_shown][0] == "gamma"
            await pilot.press("ctrl+d")
            await pilot.pause(0.3)
            assert "gamma" not in [p.parent.name for p in picker.recent_shown]
            await pilot.press("escape")
            await pilot.pause(0.3)
            assert screen_name(app) == "Screen"

    run(body())


def labels(tree) -> list[str]:
    out: list[str] = []

    def walk(node, depth):
        for child in node.children:
            mark = ""
            if child.data and not child.allow_expand and tree.workspace_at(Path(child.data.path)):
                mark = "  ✓"
            out.append("  " * depth + child.label.plain + mark)
            if child.is_expanded:
                walk(child, depth + 1)

    walk(tree.root, 0)
    return out


def test_browse_tab(wsroot, registry, monkeypatch):
    monkeypatch.setattr(paths, "LAUNCH_DIR", wsroot / "beta")
    registry.set_trusted((wsroot / "alpha/comuta.yaml").resolve(), True)

    async def body():
        app = ui_app.Comuta(registry, None)
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause(0.8)
            await pilot.press("ctrl+b")
            await pilot.pause(0.8)
            picker = app.screen
            tree = picker.query_one("#browse-tree")
            assert type(app.focused).__name__ == "WorkspaceTree"

            await pilot.press("backspace")  # parent folder
            await pilot.pause(0.8)
            top = labels(tree)
            assert "alpha" in top and "other" in top and ".hidden" not in top
            await pilot.press("full_stop")  # show hidden
            await pilot.pause(0.8)
            assert ".hidden" in labels(tree)
            await pilot.press("full_stop")
            await pilot.pause(0.8)

            # A YAML file that is not a workspace does not open.
            tree.cursor_line = labels(tree).index("other") + 1
            await pilot.press("enter")
            await pilot.pause(0.6)
            await pilot.press("down", "enter")
            await pilot.pause(0.4)
            assert screen_name(app) == "PickerScreen"

            # Typing a path jumps there; a workspace file opens.
            path_input = picker.query_one("#browse-path")
            path_input.value = str(wsroot / "alpha")
            path_input.focus()
            await pilot.press("enter")
            await pilot.pause(0.8)
            tree.cursor_line = labels(tree).index("comuta.yaml  ✓") + 1
            await pilot.press("enter")
            await pilot.pause(0.8)
            assert app.config.name == "Alpha"

    run(body())


def test_escape_in_startup_picker_quits(wsroot, registry):
    async def body():
        app = ui_app.Comuta(registry, None)
        async with app.run_test() as pilot:
            await pilot.pause(0.5)
            await pilot.press("escape")
            await pilot.pause(0.5)
            assert not app.is_running

    run(body())


def test_quit_with_running_job_asks_and_kills_the_process_group(wsroot, registry):
    alpha = (wsroot / "alpha/comuta.yaml").resolve()
    registry.set_trusted(alpha, True)
    pid = None

    async def body():
        nonlocal pid
        app = ui_app.Comuta(registry, alpha)
        async with app.run_test(size=(120, 34)) as pilot:
            await pilot.pause(0.8)
            items = {i.command.name: i for i in app.query(widgets.CommandItem)}
            await pilot.click(items["Long"])
            await pilot.pause(0.4)
            pid = app.jobs[-1].proc.pid
            await pilot.press("q")
            await pilot.pause(0.3)
            assert app.screen.title_text == "Jobs still running"
            await pilot.press("escape")  # go back
            await pilot.pause(0.3)
            assert app.is_running and app.jobs[-1].state == "running"
            await pilot.press("q")
            await pilot.pause(0.3)
            await pilot.press("k")  # kill all and quit
            await pilot.pause(0.5)
            assert not app.is_running

    run(body())
    import time

    time.sleep(0.5)
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        pass
    else:
        raise AssertionError("the job's process group is still alive")
