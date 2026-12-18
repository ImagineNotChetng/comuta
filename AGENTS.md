# Notes for AI coding agents

comuta is a keyboard-driven command launcher for the terminal: Python 3.10+,
[Textual](https://textual.textualize.io/) and PyYAML. Users describe buttons in
a YAML workspace file. [CONTRIBUTING.md](CONTRIBUTING.md) has the project and
code layout and the guidelines; this file adds what an agent needs on top.

## Commands

```bash
uv venv && uv pip install -e ".[dev]"     # set up (or: python3 -m venv .venv && .venv/bin/pip install -e ".[dev]")
.venv/bin/python -m pytest                # tests, about two minutes; they drive the real app
.venv/bin/ruff check .                    # lint; CI fails on any finding
.venv/bin/comuta check examples/*.yaml    # validate workspace files
```

A change is done when the tests and ruff pass.

## Running comuta yourself

Never run comuta, or a test of yours, against the user's real files. Point
every XDG directory at a temporary folder first:

```bash
d=$(mktemp -d)
XDG_CONFIG_HOME=$d/config XDG_STATE_HOME=$d/state XDG_CACHE_HOME=$d/cache XDG_DATA_HOME=$d/data \
  .venv/bin/comuta check examples/project.yaml
```

The app itself needs a terminal: without one it exits with "needs a terminal".
Test the UI with Textual's pilot, as `tests/test_panel.py` does, not by
starting it.

## Keep these in step

- A workspace key added, removed or changed in `config.py` also changes
  `src/comuta/prompt.md` (the guide `comuta prompt` prints for agents),
  `docs/configuration.md`, and a line under `[Unreleased]` in `CHANGELOG.md`.
  `tests/test_config.py` checks that `prompt.md` lists every key and mode.
- A new command line option or subcommand also changes `README.md` and the
  epilog in `cli/__init__.py`.
- Starter workspaces (`src/comuta/starters/`) and `examples/` must pass
  `comuta check`.

## Conventions

- PEP 8 with lines up to 120 characters; ruff enforces it.
- Tests run on Linux and macOS. Use only POSIX tools in test commands: macOS
  has no `setsid`, `ss` or `/proc`. Start a helper with `sys.executable` when a
  test needs something special.
- Other modules use `paths.LOG_DIR` and `terminals.IS_MAC`, never
  `from .paths import LOG_DIR`, so tests can monkeypatch them.
- Versions follow PEP 440: `0.4.0`, pre-releases `0.4.0b1`. Releases are made
  by the maintainer with `scripts/release.sh`, see `docs/releasing.md`. Do not
  bump the version, tag or publish unless asked.
- Work on a branch (suggested: `<type>/<issue>-<topic>`, such as
  `fix/13-timer-hours`) and open a pull request; never push to `main`. Only
  the maintainer may push small non-feature changes and release commits to
  `main` directly (see `docs/releasing.md`), and only when they ask for it.
- Pull request titles follow Conventional Commits, and CI checks them:
  `<type>(<scope>): <description>`, at most 72 characters, description
  imperative and lowercase, no full stop. Types: feat, fix, perf, refactor,
  docs, test, ci, build, chore, revert. Scopes (optional): config, ui, jobs,
  status, cli, setup, check, prompt, release. `!` before the colon for a
  breaking change. The title becomes the squash commit on `main`; see
  CONTRIBUTING.md.
- Commit messages on a branch: the same format is suggested; a body says
  what changed and why, wrapped at 72 characters.
- Documentation: short sentences, the user's point of view, an example for
  each option.

## Public content

The repository, its issues and pull requests are public. Examples in code,
docs, tests, commit messages and issues use generic names (`example.com`, "a
VPN script", "several checkouts of one repository"), never details of a real
company, project, host or person.
