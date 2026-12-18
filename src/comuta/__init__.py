# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Musa Burak Erdihan
"""comuta - a keyboard-driven command launcher that lives in your terminal.

A workspace is a YAML file with commands, in any folder. Start comuta with a
workspace file, or without one to pick from recent workspaces, search a folder
for them, or create a new one. Every command runs as you, with your shell and
environment, exactly as if you had typed it yourself.

Run modes:
  terminal    the UI steps aside, the command gets the full terminal (input,
              sudo password, Ctrl+C, TUIs). Output is recorded and shown later.
  background  runs without a terminal; output streams into the output pane.
  detach      fire and forget (GUI apps); survives comuta exiting.
  window      opens in a new terminal window.
"""

__version__ = "0.4.0b2"

from .cli import main  # noqa: E402  (after __version__, which cli imports)

__all__ = ["__version__", "main"]
