# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""Small modal dialogs: yes/no and a choice between buttons."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label, Static


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [("y", "answer(True)", "Yes"), ("n", "answer(False)", "No"), ("escape", "answer(False)", "No")]

    def __init__(self, question: str) -> None:
        super().__init__()
        self.question = question

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(self.question)
            with Horizontal(classes="buttons"):
                yield Button("Yes (y)", variant="warning", id="yes")
                yield Button("No (n)", id="no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_answer(self, value: bool) -> None:
        self.dismiss(value)


@dataclass
class Choice:
    id: str  # "cancel" dismisses with None
    label: str
    key: str  # single key, or "escape"
    variant: str = "default"


class ChoiceScreen(ModalScreen[Optional[str]]):
    """A question with a few buttons, each with its own key. Esc always cancels (None)."""

    def __init__(self, title: str, question: str, choices: list[Choice]) -> None:
        super().__init__()
        self.title_text = title
        self.question = question
        self.choices = choices

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(self.title_text, classes="dialog-title")
            yield Static(self.question)
            with Horizontal(classes="buttons"):
                for choice in self.choices:
                    key = "esc" if choice.key == "escape" else choice.key
                    yield Button(f"{choice.label} ({key})", id=choice.id, variant=choice.variant)

    def answer(self, choice_id: str) -> None:
        self.dismiss(None if choice_id == "cancel" else choice_id)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.answer(event.button.id or "cancel")

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            event.stop()
            event.prevent_default()
            self.dismiss(None)
            return
        for choice in self.choices:
            if event.key == choice.key:
                event.stop()
                event.prevent_default()
                self.answer(choice.id)
                return
