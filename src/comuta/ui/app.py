# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""The comuta application: the main window and running commands."""
from __future__ import annotations

import asyncio
import os
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

from rich.cells import cell_len
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Header, Input, Label, ListView, RichLog

from .. import paths, terminals
from ..config import MODE_TAGS, Command, Config, ConfigError, load_config
from ..paths import tilde
from ..registry import Registry
from .dialogs import Choice, ChoiceScreen, ConfirmScreen
from .picker import PickerScreen
from .widgets import ELAPSED_WIDEST, CommandItem, CommandList, Job, JobItem, JobList, OutputLog

KILL_GRACE = 5.0  # seconds between SIGTERM and SIGKILL when a job is stopped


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
        self.ticks = 0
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
                yield OutputLog(id="log", wrap=True, markup=False, highlight=False, max_lines=terminals.MAX_LINES)
        yield Footer()

    async def on_mount(self) -> None:
        self.query_one("#jobs").border_title = "Jobs"
        self.query_one("#log").border_title = "Output"
        paths.LOG_DIR.mkdir(parents=True, exist_ok=True)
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
                    PickerScreen(self.registry, paths.LAUNCH_DIR, self.config_path, startup)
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
                    await self.stop_jobs(running)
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
        scratch = paths.LOG_DIR / f"workspace-{int(time.time() * 1000)}.command"
        try:
            terminal = self.config.terminal if self.config else None
            argv = terminals.new_window_argv(terminal, payload, str(path.parent), scratch)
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
                line += "  ● starting"
            elif command.mode == "background":
                line += f"  ⏳ {ELAPSED_WIDEST}"  # the running job's time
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
        await asyncio.gather(*(self.check_status(i) for i in items), return_exceptions=True)

    @work(exclusive=True, group="status-starting")
    async def refresh_starting(self) -> None:
        """Check starting buttons more often than status_interval, so "up" shows soon."""
        items = [i for i in self.screen_stack[0].query(CommandItem) if i.starting()]
        if items and not self.restricted:
            await asyncio.gather(*(self.check_status(i) for i in items), return_exceptions=True)

    async def check_status(self, item: CommandItem) -> None:
        # The button's running job, so a status can ask "is MY process up" (empty if none).
        pids = [str(j.proc.pid) for j in item.own_jobs() if j.proc]
        env = {**os.environ, "COMUTA_JOB_PID": pids[0] if pids else ""}
        proc = await asyncio.create_subprocess_exec(
            self.config.shell, "-c", item.command.status,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=item.command.workdir(), start_new_session=True, env=env,
        )
        try:
            rc = await asyncio.wait_for(proc.wait(), 5)
        except asyncio.TimeoutError:
            os.killpg(proc.pid, signal.SIGKILL)
            rc = 1
        item.set_status(rc == 0)

    # ------------------------------------------------------------------ jobs

    def running_jobs(self) -> list[Job]:
        return [j for j in self.jobs if j.state == "running"]

    def new_job(self, name: str, mode: str, key: tuple[str, str] | None = None) -> Job:
        job = Job(self.next_job_id, name, mode, key=key)
        if key:
            job.show_group = sum(c.name == key[1] for c in self.config.commands) > 1
        # "starting" means: started while its status check failed. If the check already
        # passes (a health check like "is the internet up"), the job is ready from the start.
        job.ready = any(i.status is True for i in self.screen_stack[0].query(CommandItem) if i.command.key == key)
        self.next_job_id += 1
        self.jobs.append(job)
        item = JobItem(job)
        self.job_items[job.id] = item
        jobs_view = self.query_one("#jobs", ListView)
        jobs_view.append(item)
        self.call_after_refresh(lambda: setattr(jobs_view, "index", len(jobs_view.children) - 1))
        self.show_job(job)
        self.refresh_button(key)
        return job

    def update_job(self, job: Job) -> None:
        if item := self.job_items.get(job.id):
            item.refresh_label()
        self.refresh_button(job.key)

    def refresh_button(self, key: tuple[str, str] | None) -> None:
        for item in self.screen_stack[0].query(CommandItem):
            if item.command.key == key:
                item.refresh()

    def tick_jobs(self) -> None:
        self.ticks += 1
        for job in self.jobs:
            if job.active:
                self.update_job(job)
        if self.ticks % 2 == 0 and any(i.starting() for i in self.screen_stack[0].query(CommandItem)):
            self.refresh_starting()

    def reveal_job(self, job: Job) -> None:
        """Show a job's output and select it in the Jobs panel."""
        self.show_job(job)
        if item := self.job_items.get(job.id):
            jobs_view = self.query_one("#jobs", ListView)
            jobs_view.index = list(jobs_view.children).index(item)

    def add_line(self, job: Job, line: str) -> None:
        job.lines.append(line)
        if len(job.lines) > terminals.MAX_LINES:
            del job.lines[: len(job.lines) - terminals.MAX_LINES]
        if self.shown_job is job:
            self.query_one("#log", RichLog).write(Text.from_ansi(line))

    def show_job(self, job: Job) -> None:
        self.shown_job = job
        log = self.query_one("#log", RichLog)
        log.border_title = f"Output · #{job.id} {job.name}" + (f" ({job.key[0]})" if job.key else "")
        log.clear()
        for line in job.lines:
            log.write(Text.from_ansi(line))

    def job_done(self, job: Job, rc: int) -> None:
        if job.ended is not None:  # already finished by stop_job
            return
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
        # single: a button whose job still runs shows that job instead of starting another one.
        to_run = []
        for command in commands:
            running = [j for j in self.jobs if j.key == command.key and j.active]
            if command.single and running:
                self.reveal_job(running[0])
                self.notify(f"{command.name} is already running ({running[0].elapsed()}) - showing its output")
            else:
                to_run.append(command)
        if not to_run:
            return
        risky = [c.name for c in to_run if c.confirm or self.restricted]
        if risky:
            question = f"Run {', '.join(risky)}?"
            if self.restricted:
                question += "\n(restricted workspace - press t in the main window to trust it)"
            self.push_screen(ConfirmScreen(question), lambda ok: ok and self.run_commands(to_run))
        else:
            self.run_commands(to_run)

    def run_commands(self, commands: list[Command]) -> None:
        # Start everything that does not need the terminal first ...
        for command in commands:
            if command.mode == "background":
                for name, script, shown in self.split_parallel(command):
                    self.run_background(name, script, shown, command.workdir(), command.key)
            elif command.mode == "detach":
                for name, script, shown in self.split_parallel(command):
                    self.run_detached(name, script, shown, command.workdir(), command.key)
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
        job = self.new_job(command.name, "terminal", command.key)
        typescript = paths.LOG_DIR / f"job-{job.id}.typescript"
        # `script` records everything while keeping a real tty for the command.
        argv = terminals.terminal_argv(shell, script, typescript)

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
        job.lines = terminals.read_typescript(typescript) if typescript.exists() else ["(output not recorded)"]
        typescript.unlink(missing_ok=True)
        self.show_job(job)
        self.job_done(job, rc)

    def run_background(self, name: str, script: str, shown: str, cwd: str,
                       key: tuple[str, str] | None = None) -> None:
        job = self.new_job(name, "background", key)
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
            if job.ended is not None:  # stop_job gave up on the output
                return
            buffer += chunk
            *complete, buffer = buffer.split(b"\n")
            for raw in complete:
                self.add_line(job, raw.decode(errors="replace").rstrip("\r"))
        if buffer:
            self.add_line(job, buffer.decode(errors="replace").rstrip("\r"))
        self.job_done(job, await proc.wait())

    def run_detached(self, name: str, script: str, shown: str, cwd: str,
                     key: tuple[str, str] | None = None) -> None:
        job = self.new_job(name, "detach", key)
        logfile = paths.LOG_DIR / "detached.log"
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
        job = self.new_job(command.name, "window", command.key)
        scratch = paths.LOG_DIR / f"window-{job.id}.command"
        try:
            argv = terminals.window_argv(
                self.config.terminal, self.config.shell, command.script(), command.workdir(), scratch)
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
        """Stop a running job in the background (the `k` key)."""
        if job.state == "running" and job.proc and job.proc.returncode is None:
            self.run_worker(self.stop_job(job), group="jobs")

    async def stop_jobs(self, jobs: list[Job]) -> list[Job]:
        """Stop several jobs at once. Returns the ones that are still running."""
        await asyncio.gather(*(self.stop_job(job) for job in jobs))
        return [job for job in jobs if job.state == "running"]

    async def stop_job(self, job: Job) -> None:
        """SIGTERM to the job's process group, SIGKILL after KILL_GRACE seconds,
        then check that the group is really gone before showing the job as killed."""
        if job.state != "running" or not job.proc or job.proc.returncode is not None:
            return
        pgid = job.proc.pid  # the job runs in its own session, so its pid is the group id
        job.state = "stopping"
        self.update_job(job)
        self.query_one("#jobs").refresh_bindings()
        self.add_line(job, "\x1b[2mstopping (SIGTERM)...\x1b[0m")
        if _signal_group(pgid, signal.SIGTERM) and not await _group_gone(pgid, KILL_GRACE):
            self.add_line(job, f"\x1b[2mstill running after {KILL_GRACE:g} s, sending SIGKILL\x1b[0m")
            _signal_group(pgid, signal.SIGKILL)
            if not await _group_gone(pgid, 2):
                # Usually processes that run as another user (sudo): comuta may not signal them.
                job.state = "running"
                self.add_line(job, "\x1b[31mcould not stop every process of this job "
                                   "(processes started with sudo run as root, and comuta cannot signal them). "
                                   f"See them with: ps -o pid,user,args -g {pgid}\x1b[0m")
                self.notify(f"{job.name}: still running, could not stop it", severity="error")
                self.update_job(job)
                self.query_one("#jobs").refresh_bindings()
                return
        # The group is gone. Normally the output closes now and job_done follows.
        for _ in range(20):
            if job.ended is not None:
                return
            await asyncio.sleep(0.05)
        # A process that left the group (setsid, sudo with its own session) still holds the output.
        self.add_line(job, "\x1b[33mthe job's processes are gone, but a process that left its group still "
                           "writes to its output - comuta stops following it\x1b[0m")
        self.job_done(job, job.proc.returncode if job.proc.returncode is not None else -signal.SIGTERM)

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
            show = not needle or any(needle in text.lower() for text in (c.name, c.group, c.display()))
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
        for job in [j for j in self.jobs if everything or not j.active]:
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
            self.notify("Stopping jobs...")
            stuck = await self.stop_jobs(self.running_jobs())
            if stuck:
                self.exit(message="comuta: still running, could not stop: " + ", ".join(
                    f"{job.name} (ps -o pid,user,args -g {job.proc.pid})" for job in stuck))
            else:
                self.exit()


def _signal_group(pgid: int, sig: int) -> bool:
    """Send sig to a process group. False if the group no longer exists."""
    try:
        os.killpg(pgid, sig)
    except ProcessLookupError:
        return False
    except PermissionError:  # every process left in it belongs to another user
        pass
    return True


async def _group_gone(pgid: int, timeout: float) -> bool:
    """Wait up to timeout seconds for every process of a group to exit."""
    deadline = time.monotonic() + timeout
    while True:
        if not _signal_group(pgid, 0):
            return True
        if time.monotonic() >= deadline:
            return False
        await asyncio.sleep(0.05)
