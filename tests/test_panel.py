"""The main screen: running commands, jobs, keys and mouse."""
from __future__ import annotations

import json
import os
import shlex
import sys

from conftest import run

from comuta.ui import app as ui_app
from comuta.ui import dialogs, widgets

DEMO = """\
settings: {status_interval: 1}
groups:
  - name: G1
    buttons:
      - {name: Hello, cmd: "echo hello; echo world; exit 3", mode: background}
      - {name: Up, cmd: "true", mode: background, status: "true"}
      - {name: Down, cmd: "true", mode: background, status: "false"}
  - name: G2
    buttons:
      - {name: Steps, mode: background, steps: ["echo one", "false", "echo never"]}
      - {name: Par, mode: background, parallel: ["echo a", "echo b"]}
      - {name: Det, mode: detach, cmd: "true"}
      - {name: Sleepy, mode: background, cmd: "sleep 30"}
      - {name: Danger, mode: background, cmd: "echo boom", confirm: true}
"""


def items_of(app):
    return {i.command.name: i for i in app.query(widgets.CommandItem)}


def focused(app) -> str:
    f = app.focused
    return type(f).__name__ + (f"({f.command.name})" if isinstance(f, widgets.CommandItem) else "")


def kill_key_active(app) -> bool:
    binding = app.screen.active_bindings.get("k")
    return bool(binding and binding.enabled)


def test_commands_jobs_marking_filter_and_reload(workspace, registry):
    path = workspace(DEMO)

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(1.5)
            items = items_of(app)
            assert len(items) == 8
            assert items["Up"].status is True and items["Down"].status is False

            await pilot.click(items["Hello"])
            await pilot.pause(0.8)
            job = app.jobs[-1]
            assert job.state == "failed" and job.rc == 3 and "world" in job.lines

            await pilot.click(items["Steps"])
            await pilot.pause(0.8)
            job = app.jobs[-1]
            assert job.rc != 0 and not any(line.strip() == "never" for line in job.lines)

            # Mark two buttons (Ctrl+click and Space), run them together with x.
            await pilot.click(items["Par"], control=True)
            items["Det"].focus()
            await pilot.press("space")
            assert items["Par"].marked and items["Det"].marked
            await pilot.press("x")
            await pilot.pause(0.8)
            states = [(j.name, j.state) for j in app.jobs]
            assert ("Par [1]", "ok") in states and ("Par [2]", "ok") in states and ("Det", "launched") in states
            assert not items["Par"].marked

            # Kill a running job from the Jobs panel.
            await pilot.click(items["Sleepy"])
            await pilot.pause(0.5)
            await pilot.press("tab", "k", "escape")
            await pilot.pause(0.5)
            assert app.jobs[-1].state == "killed"

            # confirm: true asks first.
            await pilot.click(items["Danger"])
            await pilot.pause(0.3)
            count = len(app.jobs)
            await pilot.press("n")
            await pilot.pause(0.3)
            assert len(app.jobs) == count
            await pilot.click(items["Danger"])
            await pilot.pause(0.3)
            await pilot.press("y")
            await pilot.pause(0.6)
            assert app.jobs[-1].name == "Danger" and app.jobs[-1].state == "ok"

            # Filter hides buttons and empty groups; Esc clears it.
            await pilot.press("slash", *"par")
            await pilot.pause(0.2)
            hidden = [n for n, i in items.items() if i.has_class("hidden")]
            assert "Par" not in hidden and "Hello" in hidden
            g1 = [label for label in app.query(".group") if label.name == "G1"][0]
            assert g1.has_class("hidden")
            await pilot.press("escape")
            await pilot.pause(0.2)
            assert not any(i.has_class("hidden") for i in items.values())

            # The filter matches the command text too.
            await pilot.press("slash", *"sleep 3")
            await pilot.pause(0.2)
            assert [n for n, i in items.items() if not i.has_class("hidden")] == ["Sleepy"]
            await pilot.press("escape")
            await pilot.pause(0.2)

            # Hot reload: a broken file keeps the old buttons, a valid one replaces them.
            path.write_text("groups: [{name: X, buttons: [{name: bad}]}]")
            await pilot.pause(2.5)
            assert len(list(app.query(widgets.CommandItem))) == 8
            path.write_text("groups: [{name: X, buttons: [{name: Wipe, cmd: 'true', confim: true}]}]")  # a typo
            await pilot.pause(2.5)
            assert len(list(app.query(widgets.CommandItem))) == 8
            path.write_text("groups: [{name: X, buttons: [{name: Only, cmd: 'true'}]}]")
            await pilot.pause(2.5)
            assert [i.command.name for i in app.query(widgets.CommandItem)] == ["Only"]

    run(body())


def test_tab_cycles_panels_and_clicks_focus_them(workspace, registry):
    path = workspace(
        """\
        groups:
          - name: G
            buttons:
              - {name: A, cmd: "seq 1 200", mode: background}
              - {name: B, cmd: "echo bee", mode: background}
              - {name: C, cmd: "echo sea", mode: background, confirm: true}
        """
    )

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test(size=(110, 34)) as pilot:
            await pilot.pause(1)
            items = items_of(app)
            await pilot.press("down", "down", "down")
            assert focused(app) == "CommandItem(C)"
            await pilot.press("up", "enter")
            await pilot.pause(0.5)
            await pilot.click(items["A"])
            await pilot.pause(0.6)

            await pilot.press("tab")
            assert focused(app) == "JobList"
            await pilot.press("up")
            await pilot.pause(0.2)
            assert app.shown_job.name == "B"
            await pilot.press("down")
            await pilot.pause(0.2)
            assert app.shown_job.name == "A"

            await pilot.press("tab")
            assert focused(app) == "OutputLog"
            log = app.query_one("#log")
            await pilot.press("home")
            await pilot.pause(0.2)
            assert log.scroll_y == 0
            await pilot.press("pagedown")
            await pilot.pause(0.2)
            assert log.scroll_y > 0

            await pilot.press("tab")
            assert focused(app) == "CommandItem(A)"
            await pilot.press("shift+tab")
            assert focused(app) == "OutputLog"
            await pilot.press("escape")
            assert focused(app) == "CommandItem(A)"

            await pilot.click("#log")
            await pilot.pause(0.2)
            assert focused(app) == "OutputLog"
            await pilot.click(list(app.query(widgets.JobItem))[0])
            await pilot.pause(0.2)
            assert focused(app) == "JobList" and app.shown_job.name == "B"
            await pilot.click(".group")
            await pilot.pause(0.2)
            assert focused(app) == "CommandItem(A)"

            # Tab inside a dialog stays in the dialog.
            await pilot.click(items["C"])
            await pilot.pause(0.3)
            await pilot.press("tab")
            assert isinstance(app.screen, dialogs.ConfirmScreen)
            await pilot.press("n")

    run(body())


def test_kill_key_only_in_jobs_panel_for_a_running_job(workspace, registry):
    path = workspace(
        """\
        groups:
          - name: G
            buttons:
              - {name: Long, cmd: "sleep 30", mode: background}
              - {name: Quick, cmd: "echo done", mode: background}
        """
    )

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test(size=(140, 34)) as pilot:
            await pilot.pause(1)
            items = items_of(app)
            await pilot.click(items["Long"])
            await pilot.pause(0.5)
            await pilot.click(items["Quick"])
            await pilot.pause(0.8)
            assert not kill_key_active(app)
            await pilot.press("k")
            await pilot.pause(0.2)
            assert app.jobs[0].state == "running"

            # Entering the Jobs panel selects the running job.
            await pilot.press("tab")
            await pilot.pause(0.2)
            assert app.shown_job.name == "Long" and kill_key_active(app)
            await pilot.press("down")
            await pilot.pause(0.2)
            assert not kill_key_active(app)
            await pilot.press("up", "k")
            await pilot.pause(0.4)
            assert app.jobs[0].state == "killed" and not kill_key_active(app)

    run(body())


def test_left_panel_fits_the_longest_button(workspace, registry):
    path = workspace(
        """\
        groups:
          - name: G
            buttons:
              - {name: Short, cmd: "true", mode: background}
              - {name: A considerably longer button name, cmd: "true", mode: background}
        """
    )

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test(size=(140, 34)) as pilot:
            await pilot.pause(1)
            width = app.query_one("#left").size.width
            longest = len("A considerably longer button name")
            # name + mode tag + room for a running job's time ("  ⏳ 99d 23:59") + borders
            assert longest + 14 < width <= longest + 26

    run(body())


def test_kill_escalates_to_sigkill_and_waits_for_the_group(workspace, registry, monkeypatch):
    monkeypatch.setattr(ui_app, "KILL_GRACE", 0.5)
    # A child that moves to its own session but keeps the job's output open (no setsid command on macOS).
    escape = shlex.quote(sys.executable) + " -c 'import os, time; os.setsid(); time.sleep(3)' & sleep 30"
    path = workspace(
        f"""\
        groups:
          - name: G
            buttons:
              - name: Stubborn
                cmd: "trap '' TERM; echo ready; sleep 30"
                mode: background
              - name: Escaper
                cmd: {json.dumps(escape)}
                mode: background
        """
    )

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test(size=(140, 34)) as pilot:
            await pilot.pause(1)
            items = items_of(app)

            # A job that ignores SIGTERM gets SIGKILL after the grace period.
            await pilot.click(items["Stubborn"])
            await pilot.pause(0.5)
            job = app.jobs[-1]
            app.kill_job(job)
            await pilot.pause(0.2)
            assert job.state == "stopping"
            await pilot.pause(1.2)
            assert job.state == "killed" and any("SIGKILL" in line for line in job.lines)

            # A process that left the group keeps the output open: the job still ends.
            await pilot.click(items["Escaper"])
            await pilot.pause(0.5)
            job = app.jobs[-1]
            app.kill_job(job)
            await pilot.pause(1.8)
            assert job.state == "killed" and any("left its group" in line for line in job.lines)

    run(body())


def test_a_job_that_cannot_be_stopped_is_shown_as_running(workspace, registry, monkeypatch):
    # Stands in for processes that run as root (sudo): the group never goes away.
    monkeypatch.setattr(ui_app, "KILL_GRACE", 0.2)
    monkeypatch.setattr(ui_app, "_signal_group", lambda pgid, sig: True)
    path = workspace(
        """\
        groups:
          - name: G
            buttons:
              - {name: Root, cmd: "sleep 30", mode: background}
        """
    )

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test(size=(140, 34)) as pilot:
            await pilot.pause(1)
            await pilot.click(items_of(app)["Root"])
            await pilot.pause(0.4)
            job = app.jobs[-1]
            app.kill_job(job)
            await pilot.pause(2.6)
            assert job.state == "running" and any("could not stop" in line for line in job.lines)
            os.killpg(job.proc.pid, 9)  # clean up for real

    run(body())


def test_a_button_knows_its_job_and_starts_one_copy(workspace, registry, tmp_path):
    flag = tmp_path / "up.flag"
    path = workspace(
        f"""\
        settings: {{status_interval: 1}}
        groups:
          - name: G
            buttons:
              - {{name: Build, cmd: "sleep 30", mode: background}}
              - {{name: Copies, cmd: "sleep 30", mode: background, single: false}}
              - name: Service
                cmd: "sleep 1.5; touch {flag}; sleep 30"
                mode: background
                status: "test -f {flag}"
              - {{name: Health, cmd: "sleep 30", mode: background, status: "true"}}
        """
    )

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test(size=(140, 34)) as pilot:
            await pilot.pause(1.5)
            items = items_of(app)

            # A second press shows the running job instead of starting another one.
            await pilot.click(items["Build"])
            await pilot.pause(0.3)
            build = app.jobs[-1]
            assert "⏳" in items["Build"].render().plain
            await pilot.click(items["Copies"])
            await pilot.pause(0.3)
            assert app.shown_job.name == "Copies"
            await pilot.click(items["Build"])
            await pilot.pause(0.3)
            assert len(app.jobs) == 2 and app.shown_job is build
            # single: false starts a new copy every time.
            await pilot.click(items["Copies"])
            await pilot.pause(0.3)
            assert [j.name for j in app.jobs].count("Copies") == 2

            # A service: starting while its job runs and the check fails, then up.
            assert "down" in items["Service"].render().plain
            await pilot.click(items["Service"])
            await pilot.pause(0.3)
            assert "starting" in items["Service"].render().plain
            await pilot.pause(3.5)
            assert "● up" in items["Service"].render().plain and app.jobs[-1].ready
            await pilot.click(items["Service"])
            await pilot.pause(0.3)
            assert [j.name for j in app.jobs].count("Service") == 1

            # A check that already passes (a health check): no "starting", no question, no notice.
            await pilot.click(items["Health"])
            await pilot.pause(0.3)
            assert not isinstance(app.screen, dialogs.ConfirmScreen)
            assert app.jobs[-1].name == "Health" and app.jobs[-1].ready
            assert "● up" in items["Health"].render().plain
            await pilot.pause(2.5)
            assert not any("Health" in n.message for n in app._notifications)

            for job in app.jobs:
                app.kill_job(job)
            await pilot.pause(0.5)
            assert "⏳" not in items["Build"].render().plain

    run(body())


def test_jobs_show_their_group_when_names_repeat_and_status_gets_the_job_pid(workspace, registry, tmp_path):
    seen = tmp_path / "pid"
    path = workspace(
        f"""\
        settings: {{status_interval: 1}}
        groups:
          - name: main
            buttons:
              - {{name: Compile, cmd: "sleep 30", mode: background}}
              - name: Run
                cmd: "sleep 30"
                mode: background
                status: 'echo "$COMUTA_JOB_PID" > {seen}; [ -n "$COMUTA_JOB_PID" ]'
          - name: main-2
            buttons:
              - {{name: Compile, cmd: "sleep 30", mode: background}}
        """
    )

    async def body():
        app = ui_app.Comuta(registry, path)
        async with app.run_test(size=(160, 34)) as pilot:
            await pilot.pause(1.5)
            assert seen.read_text().strip() == ""  # no job yet
            buttons = list(app.query(widgets.CommandItem))
            for item in buttons:
                await pilot.click(item)
                await pilot.pause(0.3)
            labels = {j.id: str(j.label()) for j in app.jobs}
            compile_main, run, compile_main2 = app.jobs
            assert "Compile · main" in labels[compile_main.id] and "Compile · main-2" in labels[compile_main2.id]
            assert "·" not in labels[run.id]
            assert app.query_one("#log").border_title.endswith("Compile (main-2)")
            assert len(app.jobs) == 3  # different groups: different buttons, so no single clash
            await pilot.pause(2.5)
            assert seen.read_text().strip() == str(run.proc.pid)
            assert "● up" in buttons[1].render().plain
            for job in app.jobs:
                app.kill_job(job)
            await pilot.pause(0.5)

    run(body())


def test_elapsed_shows_hours_and_days_when_needed():
    cases = {0: "0:00", 42: "0:42", 3599: "59:59", 3600: "1:00:00", 2 * 3600 + 23 * 60 + 34: "2:23:34",
             86399: "23:59:59", 86400: "1d 0:00", 3 * 86400 + 4 * 3600 + 5 * 60 + 59: "3d 4:05"}
    for secs, text in cases.items():
        assert widgets.format_elapsed(secs) == text
    assert len(widgets.format_elapsed(99 * 86400 + 86399)) == len(widgets.ELAPSED_WIDEST)
    job = widgets.Job(id=1, name="Build", mode="background", started=100.0, ended=100.0 + 2 * 3600 + 23 * 60 + 34)
    assert job.elapsed() == "2:23:34"
