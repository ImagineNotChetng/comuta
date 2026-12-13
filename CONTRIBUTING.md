# Contributing

Thanks for your interest in cmdpanel! Bug reports, ideas, example workspaces
and pull requests are all welcome.

## Reporting bugs

Open an issue and include:

- the output of `cmdpanel --version` and `cmdpanel --check`;
- your distribution, desktop and terminal emulator;
- the workspace button that misbehaves, and what you expected to happen.

## Project layout

```
src/cmdpanel/        the application (app.py) and package entry points
scripts/             install.sh and uninstall.sh
examples/            ready-to-use workspaces
docs/                user documentation and screenshots
pyproject.toml       packaging metadata (version comes from src/cmdpanel/app.py)
```

## Development setup

cmdpanel is a Python package in `src/cmdpanel/` (the app lives in `app.py`), built on
[Textual](https://textual.textualize.io/).

```bash
git clone https://github.com/musaburak/cmdpanel.git
```

```bash
cd cmdpanel && uv venv && uv pip install -e .
```

```bash
.venv/bin/cmdpanel examples/starter.yaml
```

Without uv, use `python3 -m venv .venv && .venv/bin/pip install -e .` instead.

For live CSS reloading and a debug console, run the app through Textual's dev tools:

```bash
uv pip install textual-dev
```

```bash
.venv/bin/textual run --dev src/cmdpanel/app.py
```

## Guidelines

- **Linux first.** Features must work on common Linux distributions. Keep macOS working where it is cheap. Windows is supported only through WSL.
- **Commands run as the user.** Never add anything that runs commands the user did not click, except `status:` checks in trusted workspaces.
- **Keep dependencies minimal:** `textual` and `pyyaml` only, unless there is a strong reason.
- **Documentation:** when you add or change a workspace option, update [docs/configuration.md](docs/configuration.md) and [CHANGELOG.md](CHANGELOG.md).
- **Examples:** new example workspaces must use commands that exist on most distributions, or say clearly what they need. Run `cmdpanel --check` on them.

## Pull requests

1. Fork the repository and create a branch.
2. Keep changes focused: one feature or fix per pull request.
3. Describe what changed and how you tested it, for example the terminal and distribution you used.
