# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""Widgets of the main window: commands, jobs and output."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from rich.text import Text
from textual import events
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.message import Message
from textual.widgets import Label, ListItem, ListView, RichLog, Static

from ..config import MODE_TAGS, Command

# The longest time format_elapsed gives for under 100 days: the room a button keeps for its job's time.
ELAPSED_WIDEST = "99d 23:59"


def format_elapsed(secs: int) -> str:
    """0:42, 2:23:34, 3d 4:05: hours and days only once they are needed, no seconds from a day on."""
    minutes, secs = divmod(secs, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    if days:
        return f"{days}d {hours}:{minutes:02d}"
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


@dataclass
class Job:
    id: int
    name: str
    mode: str
    started: float = field(default_factory=time.monotonic)
    ended: float | None = None
    state: str = "running"  # running | stopping | ok | failed | launched | killed
    rc: int | None = None
    lines: list[str] = field(default_factory=list)
    proc: asyncio.subprocess.Process | None = None
    key: tuple[str, str] | None = None  # the button that started it (Command.key)
    ready: bool = False  # its button's status check has passed since it started
    show_group: bool = False  # another group has a button with the same name

    ICONS = {"running": "⏳", "stopping": "🛑", "ok": "✅", "failed": "❌", "launched": "🚀", "killed": "⛔"}

    @property
    def active(self) -> bool:
        """Its process may still be running (running or being stopped)."""
        return self.state in ("running", "stopping")

    def finish(self, rc: int) -> None:
        self.rc = rc
        self.ended = time.monotonic()
        if self.state in ("killed", "stopping"):
            self.state = "killed"
        else:
            self.state = "ok" if rc == 0 else "failed"

    def elapsed(self) -> str:
        return format_elapsed(int((self.ended or time.monotonic()) - self.started))

    def label(self) -> Text:
        t = Text(f"{self.ICONS[self.state]} #{self.id} {self.name}")
        if self.show_group and self.key:
            t.append(f" · {self.key[0]}", style="dim")
        if self.state != "launched":
            t.append(f"  {self.elapsed()}", style="dim")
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

    def own_jobs(self) -> list[Job]:
        """This button's jobs that are still running."""
        return [j for j in getattr(self.app, "jobs", []) if j.key == self.command.key and j.active]

    def starting(self) -> bool:
        """Its job runs, but its status check has not passed yet."""
        running = self.own_jobs()
        return bool(self.command.status and running and not any(j.ready for j in running))

    def render(self) -> Text:
        t = Text()
        t.append(" ● " if self.marked else " ○ ", style="bold yellow" if self.marked else "dim")
        t.append(self.command.name)
        t.append(f"  {MODE_TAGS[self.command.mode]}", style="dim")
        running = self.own_jobs()
        if self.command.status:
            if self.status is None:
                t.append("  ?" if getattr(self.app, "restricted", False) else "  …", style="dim")
            elif self.starting():
                t.append("  ● starting", style="yellow")
            else:
                t.append("  ● up" if self.status else "  ● down", style="green" if self.status else "red")
        elif running:
            t.append(f"  {Job.ICONS[running[0].state]} {running[0].elapsed()}", style="dim")
        return t

    def set_status(self, ok: bool | None) -> None:
        running = self.own_jobs()
        if ok and running and not any(j.ready for j in running):
            for job in running:
                job.ready = True
            self.app.notify(f"{self.command.name} is up")
        elif ok is False and self.status and any(j.ready for j in running):
            self.app.notify(f"{self.command.name} is down, its job still runs", severity="error")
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
