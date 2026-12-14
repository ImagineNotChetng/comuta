# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""The workspace picker: Recent, Search, Browse and New."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, DirectoryTree, Input, Label, OptionList, TabbedContent, TabPane
from textual.widgets.option_list import Option
from textual.worker import get_current_worker

from ..config import probe_workspace, workspace_name
from ..paths import ago, tilde
from ..registry import Registry, WorkspaceEntry

# Workspace search: folders that are never worth descending into, and limits.
SEARCH_SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".nox",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".cache", ".npm", ".cargo", ".rustup",
    ".gradle", ".m2", ".idea", ".vscode", "target", "build", "dist", "snap", ".local",
    ".Trash", "Library",
}


SEARCH_MAX_DEPTH = 8


SEARCH_MAX_DIRS = 50_000


SEARCH_MAX_SECONDS = 20


NEW_WORKSPACE_TEMPLATE = """\
# comuta workspace. All options are described in docs/configuration.md
# in the comuta repository. Commands run in this file's folder unless a
# button sets `cwd`.
name: {name}

groups:
  - name: General
    buttons:
      - name: List files
        cmd: ls -la
        mode: background
      - name: Shell here
        cmd: $SHELL
"""


class WorkspaceTree(DirectoryTree):
    """Folder browser for the picker: folders and YAML files only, workspace files marked."""

    BINDINGS = [
        Binding("backspace", "parent", "Parent folder"),
        Binding("full_stop", "toggle_hidden", "Show hidden"),
    ]

    class RootChanged(Message):
        def __init__(self, path: Path) -> None:
            super().__init__()
            self.path = path

    def __init__(self, path: Path, **kwargs) -> None:
        super().__init__(path, **kwargs)
        self.show_hidden = False
        self._probe_cache: dict[Path, str | None] = {}

    def filter_paths(self, paths):
        shown = []
        for path in paths:
            if path.name.startswith(".") and not self.show_hidden:
                continue
            try:
                if path.is_dir() or (path.suffix in (".yaml", ".yml") and path.is_file()):
                    shown.append(path)
            except OSError:
                continue
        return shown

    def workspace_at(self, path: Path) -> str | None:
        if path not in self._probe_cache:
            self._probe_cache[path] = probe_workspace(path)
        return self._probe_cache[path]

    def render_label(self, node, base_style, style) -> Text:
        label = super().render_label(node, base_style, style)
        entry = node.data
        if entry is not None and not node.allow_expand and self.workspace_at(Path(entry.path)):
            label.append("  ✓ workspace", style="green")
        return label

    def go_to(self, path: Path) -> None:
        self._probe_cache.clear()
        self.path = path
        self.post_message(self.RootChanged(path))

    def action_parent(self) -> None:
        current = Path(self.path).resolve()
        if current.parent != current:
            self.go_to(current.parent)

    def action_toggle_hidden(self) -> None:
        self.show_hidden = not self.show_hidden
        self.reload()


@dataclass
class PickResult:
    path: Path
    created: bool = False


class PickerScreen(ModalScreen[PickResult | None]):
    """Pick a workspace: Recent, Search (a folder and its subfolders), Browse (folder tree) or New."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("ctrl+r", "tab('recent')", "Recent", priority=True),
        Binding("ctrl+f", "tab('search')", "Search", priority=True),
        Binding("ctrl+b", "tab('browse')", "Browse", priority=True),
        Binding("ctrl+n", "tab('new')", "New", priority=True),
        Binding("down", "move(1)", show=False, priority=True),
        Binding("up", "move(-1)", show=False, priority=True),
        Binding("ctrl+d", "forget", "Forget", priority=True),
    ]

    def __init__(self, registry: Registry, start_dir: Path, current: Path | None, startup: bool) -> None:
        super().__init__()
        self.registry = registry
        self.start_dir = start_dir
        self.current = current
        self.startup = startup
        self.recent: list[tuple[WorkspaceEntry, str, bool]] = []  # entry, name, file exists
        self.recent_shown: list[Path] = []
        self.found: list[tuple[str, Path]] = []
        self.found_shown: list[Path] = []
        self.search_root: Path | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="picker"):
            yield Label("Open workspace", classes="dialog-title")
            with TabbedContent(initial="recent", id="tabs"):
                with TabPane("Recent", id="recent"):
                    yield Input(placeholder="type to filter…", id="recent-filter")
                    yield OptionList(id="recent-list")
                with TabPane("Search", id="search"):
                    yield Input(value=tilde(self.start_dir), placeholder="folder to search (Enter to search)",
                                id="search-root")
                    yield Input(placeholder="type to filter…", id="search-filter")
                    yield OptionList(id="search-list")
                    yield Label("", id="search-status")
                with TabPane("Browse", id="browse"):
                    yield Input(value=tilde(self.start_dir), placeholder="folder (Enter to go there)", id="browse-path")
                    yield WorkspaceTree(self.start_dir, id="browse-tree")
                    yield Label(
                        "Enter: open file / expand folder · Backspace: parent folder · .: show hidden",
                        id="browse-status",
                    )
                with TabPane("New", id="new"):
                    yield Label("Folder")
                    yield Input(value=tilde(self.start_dir), id="new-folder")
                    yield Label("File name")
                    yield Input(value="comuta.yaml", id="new-file")
                    with Horizontal(classes="buttons"):
                        yield Button("Create workspace", variant="primary", id="create")
                    yield Label("", id="new-status")
            quit_hint = "Esc quit" if self.startup else "Esc cancel"
            yield Label(
                "Enter open · ↑↓ move · Ctrl+R Recent · Ctrl+F Search · Ctrl+B Browse · Ctrl+N New"
                f" · Ctrl+D forget recent · {quit_hint}",
                id="picker-hint",
            )

    def on_mount(self) -> None:
        self.load_recent()
        if self.recent:
            self.query_one("#recent-filter").focus()
        else:
            self.action_tab("search")

    # ---------------------------------------------------------------- tabs

    def action_tab(self, tab: str) -> None:
        self.query_one("#tabs", TabbedContent).active = tab
        self.after_tab_change(tab)

    @on(TabbedContent.TabActivated, "#tabs")
    def on_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        self.after_tab_change(event.pane.id or "recent")

    def after_tab_change(self, tab: str) -> None:
        focus = {
            "recent": "#recent-filter", "search": "#search-filter", "browse": "#browse-tree", "new": "#new-folder",
        }[tab]
        self.query_one(focus).focus()
        if tab == "search" and self.search_root is None:
            self.start_search()
        self.refresh_bindings()

    def active_tab(self) -> str:
        return self.query_one("#tabs", TabbedContent).active or "recent"

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "forget":
            return self.active_tab() == "recent"
        return True

    def action_move(self, step: int) -> None:
        tab = self.active_tab()
        if tab == "new":
            self.focus_next() if step > 0 else self.focus_previous()
            return
        if tab == "browse":
            tree = self.query_one("#browse-tree", WorkspaceTree)
            tree.focus()
            tree.action_cursor_down() if step > 0 else tree.action_cursor_up()
            return
        options = self.query_one(f"#{tab}-list", OptionList)
        if options.option_count:
            if options.highlighted is None:
                options.highlighted = 0
            else:
                options.highlighted = max(0, min(options.option_count - 1, options.highlighted + step))

    def action_cancel(self) -> None:
        self.dismiss(None)

    # ---------------------------------------------------------------- recent

    def load_recent(self) -> None:
        self.recent = []
        for entry in self.registry.entries():
            exists = entry.path.is_file()
            name = (probe_workspace(entry.path) if exists else None) or workspace_name(entry.path)
            self.recent.append((entry, name, exists))
        self.show_recent()

    def show_recent(self) -> None:
        needle = self.query_one("#recent-filter", Input).value.lower().strip()
        options = self.query_one("#recent-list", OptionList)
        options.clear_options()
        self.recent_shown = []
        for entry, name, exists in self.recent:
            if needle and needle not in f"{name} {entry.path}".lower():
                continue
            prompt = Text()
            prompt.append(name, style="bold" if exists else "dim strike")
            prompt.append(f"   {tilde(entry.path)}", style="dim")
            if entry.path == self.current:
                prompt.append("   (open)", style="green")
            if not exists:
                prompt.append("   missing", style="red")
            elif entry.trusted is False:
                prompt.append("   restricted", style="yellow")
            prompt.append(f"   {ago(entry.last_used)}", style="dim italic")
            options.add_option(Option(prompt))
            self.recent_shown.append(entry.path)
        if options.option_count:
            options.highlighted = 0
        if not self.recent:
            empty = Text("No recent workspaces yet - use Search or New.", style="dim")
            options.add_option(Option(empty, disabled=True))

    @on(Input.Changed, "#recent-filter")
    def on_recent_filter(self) -> None:
        self.show_recent()

    @on(Input.Submitted, "#recent-filter")
    def on_recent_submit(self) -> None:
        self.open_highlighted("recent")

    def action_forget(self) -> None:
        options = self.query_one("#recent-list", OptionList)
        if options.highlighted is None or options.highlighted >= len(self.recent_shown):
            return
        path = self.recent_shown[options.highlighted]
        self.registry.forget(path)
        self.notify(f"Removed {tilde(path)} from recent workspaces")
        self.load_recent()

    # ---------------------------------------------------------------- search

    @on(Input.Submitted, "#search-root")
    def on_search_root(self) -> None:
        self.start_search()
        self.query_one("#search-filter").focus()

    def start_search(self) -> None:
        raw = self.query_one("#search-root", Input).value.strip() or "."
        root = Path(os.path.expanduser(raw))
        if not root.is_absolute():
            root = self.start_dir / root
        root = root.resolve()
        status = self.query_one("#search-status", Label)
        if not root.is_dir():
            status.update(Text(f"Not a folder: {tilde(root)}", style="red"))
            return
        self.search_root = root
        self.found = []
        self.show_found()
        status.update(f"Searching {tilde(root)} …")
        self.search(root)

    @work(thread=True, exclusive=True, group="search")
    def search(self, root: Path) -> None:
        worker = get_current_worker()
        started = time.monotonic()
        folders = found = 0
        limit = ""
        base_depth = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            if worker.is_cancelled:
                return
            folders += 1
            if len(Path(dirpath).parts) - base_depth >= SEARCH_MAX_DEPTH:
                dirnames[:] = []
            else:
                dirnames[:] = sorted(d for d in dirnames if d not in SEARCH_SKIP_DIRS and not d.endswith(".egg-info"))
            for filename in sorted(filenames):
                if filename.endswith((".yaml", ".yml")):
                    path = Path(dirpath) / filename
                    name = probe_workspace(path)
                    if name:
                        found += 1
                        self.app.call_from_thread(self.add_found, name, path)
            if folders % 300 == 0:
                self.app.call_from_thread(self.set_search_status, f"Searching… {folders} folders, {found} found")
            if folders >= SEARCH_MAX_DIRS or time.monotonic() - started > SEARCH_MAX_SECONDS:
                limit = " - stopped early (limit reached), try a smaller folder"
                break
        took = time.monotonic() - started
        self.app.call_from_thread(
            self.set_search_status, f"{found} workspace(s) in {folders} folders, {took:.1f}s{limit}"
        )

    def set_search_status(self, text: str) -> None:
        self.query_one("#search-status", Label).update(text)

    def add_found(self, name: str, path: Path) -> None:
        self.found.append((name, path))
        self.show_found(append_only=(name, path))

    def show_found(self, append_only: tuple[str, Path] | None = None) -> None:
        needle = self.query_one("#search-filter", Input).value.lower().strip()
        options = self.query_one("#search-list", OptionList)
        if append_only is None:
            options.clear_options()
            self.found_shown = []
        candidates = [append_only] if append_only else self.found
        for name, path in candidates:
            inside = self.search_root and path.is_relative_to(self.search_root)
            rel = path.relative_to(self.search_root) if inside else path
            if needle and needle not in f"{name} {rel}".lower():
                continue
            prompt = Text()
            prompt.append(name, style="bold")
            prompt.append(f"   {rel}", style="dim")
            options.add_option(Option(prompt))
            self.found_shown.append(path)
        if options.option_count and options.highlighted is None:
            options.highlighted = 0

    @on(Input.Changed, "#search-filter")
    def on_search_filter(self) -> None:
        self.show_found()

    @on(Input.Submitted, "#search-filter")
    def on_search_submit(self) -> None:
        self.open_highlighted("search")

    # ---------------------------------------------------------------- browse

    @on(Input.Submitted, "#browse-path")
    def on_browse_path(self, event: Input.Submitted) -> None:
        folder = Path(os.path.expanduser(event.value.strip() or "."))
        if not folder.is_absolute():
            folder = self.start_dir / folder
        folder = folder.resolve()
        if not folder.is_dir():
            self.query_one("#browse-status", Label).update(Text(f"Not a folder: {tilde(folder)}", style="red"))
            return
        tree = self.query_one("#browse-tree", WorkspaceTree)
        tree.go_to(folder)
        tree.focus()

    @on(WorkspaceTree.RootChanged)
    def on_browse_root(self, event: WorkspaceTree.RootChanged) -> None:
        self.query_one("#browse-path", Input).value = tilde(event.path)

    @on(DirectoryTree.FileSelected, "#browse-tree")
    def on_browse_file(self, event: DirectoryTree.FileSelected) -> None:
        path = Path(event.path).resolve()
        if probe_workspace(path):
            self.dismiss(PickResult(path))
        else:
            self.query_one("#browse-status", Label).update(
                Text(f"{path.name} is not a comuta workspace (no top-level groups:)", style="red")
            )

    # ---------------------------------------------------------------- open / new

    @on(OptionList.OptionSelected)
    def on_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.open_highlighted("recent" if event.option_list.id == "recent-list" else "search", event.option_index)

    def open_highlighted(self, tab: str, index: int | None = None) -> None:
        options = self.query_one(f"#{tab}-list", OptionList)
        shown = self.recent_shown if tab == "recent" else self.found_shown
        index = options.highlighted if index is None else index
        if index is None or index >= len(shown):
            return
        path = shown[index]
        if not path.is_file():
            self.notify(f"{tilde(path)} no longer exists (Ctrl+D removes it from the list)", severity="warning")
            return
        self.dismiss(PickResult(path))

    @on(Button.Pressed, "#create")
    @on(Input.Submitted, "#new-folder, #new-file")
    def on_create(self) -> None:
        status = self.query_one("#new-status", Label)
        folder = Path(os.path.expanduser(self.query_one("#new-folder", Input).value.strip() or "."))
        if not folder.is_absolute():
            folder = self.start_dir / folder
        folder = folder.resolve()
        filename = self.query_one("#new-file", Input).value.strip() or "comuta.yaml"
        if not filename.endswith((".yaml", ".yml")):
            filename += ".yaml"
        path = folder / filename
        if path.exists():
            status.update(Text(f"{tilde(path)} already exists - open it from Search.", style="red"))
            return
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(NEW_WORKSPACE_TEMPLATE.format(name=json.dumps(folder.name)))
        except OSError as exc:
            status.update(Text(str(exc), style="red"))
            return
        self.dismiss(PickResult(path, created=True))
