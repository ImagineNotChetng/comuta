# Contributing

Thanks for your interest in comuta! Bug reports, ideas, example workspaces
and pull requests are all welcome. Everyone taking part follows the
[Code of Conduct](CODE_OF_CONDUCT.md).

## Reporting bugs

Open an issue with the **Bug report** form. It asks for:

- the output of `comuta --version` and `comuta check`;
- your distribution, desktop and terminal emulator;
- the workspace button that misbehaves, and what you expected to happen.

Issues are public, so leave out passwords, tokens, internal hostnames and
company or project names. Report security problems privately, as the
[security policy](SECURITY.md) describes.

## Project layout

```
src/comuta/          the package, see "Code layout" below
tests/               pytest test suite
scripts/             install.sh, uninstall.sh and release.sh
examples/            ready-to-use workspaces
docs/                user documentation and screenshots
.github/workflows/   CI (tests on Linux and macOS) and the release workflow
pyproject.toml       packaging metadata (version comes from src/comuta/__init__.py)
```

## Code layout

Each module has one job, so you (or an AI assistant) only need to read the
part you change:

```
src/comuta/
  __init__.py        __version__ and main
  paths.py           where comuta keeps its files (XDG), tilde() and ago()
  config.py          workspace files: Command, Config, load_config
  registry.py        trust decisions and recent workspaces, and their migrations
  terminals.py       terminals for new windows, the script recorder, command lines
  ui/app.py          the application: main window and running commands
  ui/widgets.py      commands, jobs and output widgets
  ui/dialogs.py      confirm and choice dialogs
  ui/picker.py       the workspace picker
  cli/__init__.py    command line parsing
  cli/check.py       comuta check
  cli/setup.py       comuta setup
  cli/purge.py       comuta purge
  cli/prompt.py      comuta prompt, which fills in prompt.md
  prompt.md          the guide for AI agents; keep it in step with config.py
  starters/          the starter workspaces for Linux and macOS
```

Other modules read the paths and terminal settings as `paths.LOG_DIR` or
`terminals.IS_MAC`, never `from .paths import LOG_DIR`. That way the tests can
point them somewhere else with `monkeypatch`.

## Development setup

comuta is a Python package in `src/comuta/`, built on
[Textual](https://textual.textualize.io/).

```bash
git clone https://github.com/musaburak/comuta.git
```

```bash
cd comuta && uv venv && uv pip install -e ".[dev]"
```

```bash
.venv/bin/comuta examples/project.yaml
```

Without uv, use `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"` instead.

## Running the tests

```bash
.venv/bin/python -m pytest
```

The tests drive the real app with Textual's test pilot and run real commands, so
they take about two minutes. They use temporary folders and never touch your own
`~/.config/comuta`. `tests/test_pty.py` starts comuta in a pseudo terminal
and needs the `script` command. GitHub Actions runs the same tests on every pull
request and every push to `main`: on Ubuntu with Python 3.10 to 3.14, with the
oldest Textual and PyYAML that comuta supports, and on macOS. It also builds
the package and checks the install scripts, and repeats the whole run every
week.

## Linting

```bash
.venv/bin/ruff check .
```

The rules are in `pyproject.toml`: pycodestyle, pyflakes, import order, likely
bugs (bugbear) and modern syntax for Python 3.10, with lines up to 120
characters. `ruff check --fix .` fixes import order and most other findings.
`.[dev]` installs the exact ruff version that CI uses, so both report the same
findings, and a pull request fails if ruff reports anything.

For live CSS reloading and a debug console, run the app through Textual's dev tools:

```bash
uv pip install textual-dev
```

```bash
.venv/bin/textual run --dev -c .venv/bin/comuta
```

## Guidelines

- **Linux first.** Features must work on common Linux distributions. Keep macOS working where it is cheap. Windows is supported only through WSL.
- **Commands run as the user.** Never add anything that runs commands the user did not start, except `status:` checks in trusted workspaces.
- **Keep dependencies minimal:** `textual` and `pyyaml` only, unless there is a strong reason.
- **Tests:** add or update a test in `tests/` for every fix and feature.
- **Changelog:** add a line under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md) for every user-visible change.
- **Documentation:** when you add or change a workspace option, update [docs/configuration.md](docs/configuration.md).
- **Examples:** new example workspaces must use commands that exist on most distributions, or say clearly what they need. Run `comuta check` on them.
- **Public content:** no passwords, tokens, internal hostnames, or company or project names in code, docs, examples or commit messages. Use made-up names such as `example.com`.

## Pull requests

`main` only changes through pull requests, and it must always pass CI.
(Maintainers may push release commits and small non-feature changes directly;
see [docs/releasing.md](docs/releasing.md#repository-rules).)

1. For a new feature, open an issue first, so the idea can be discussed before
   you write the code. Small fixes can go straight to a pull request.
2. Fork the repository and create a branch. Any name works;
   `<type>/<issue>-<topic>` is suggested, for example `feat/7-stagger` or
   `fix/13-timer-hours`.
3. Keep changes focused: one feature or fix per pull request.
4. Make sure `python -m pytest` and `ruff check .` pass.
5. Open the pull request. If it is not ready for review yet, open it as a
   **draft**: CI still runs, and nobody reviews it until you mark it ready.
   Leave **Allow edits by maintainers** on, so a maintainer can fix a small
   thing or update your branch instead of asking you to.
6. Describe what changed and how you tested it, for example the terminal and
   distribution you used. For a change you can see, add a screenshot or a
   short recording, before and after. Check the [guidelines](#guidelines)
   above: CI cannot check the changelog, the documentation or the examples for
   you.

GitHub runs CI on your branch merged with the current `main`. If you open a
pull request for the first time, a maintainer starts the run. A pull request
can be merged when:

- the required checks pass: lint, the Linux tests, the lowest-versions tests,
  the build, the install scripts and the pull request title (macOS is reported
  but not required);
- every review conversation is resolved;
- the branch is up to date with `main`. If it is not, use **Update branch** on
  the pull request page, or rebase locally and push again.

Pull requests are merged with **squash merge**: `main` gets one commit per pull
request, titled with the pull request's title, and the branch is deleted. The
commits on your branch do not reach `main`, so their messages are up to you,
and merge commits from **Update branch** are fine.

### Pull request titles

The title becomes the commit on `main`, so it follows
[Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), and a
check fails the pull request until it does:

```
<type>(<scope>): <description>
```

- **type:** `feat` (a new feature), `fix` (a bug fix), `perf`, `refactor`,
  `docs`, `test`, `ci`, `build`, `chore` or `revert`.
- **scope** (optional): the part of comuta it changes: `config`, `ui`, `jobs`,
  `status`, `cli`, `setup`, `check`, `prompt` or `release`.
- **description:** imperative, starts with a lowercase letter, no full stop.
  The whole title is at most 72 characters.
- A change that breaks existing workspace files or options adds `!` before the
  colon (`feat(config)!: ...`) and explains the change in the description.

Examples: `fix(ui): show hours and days on the job timer`,
`feat(jobs): start parallel commands a few seconds apart`,
`docs: describe the release flow`.

Link the issue in the description with `Fixes #123`, so it closes on merge.
Commits on your branch may use the same format; it is suggested, not required.

Releases are made by the maintainer, see [docs/releasing.md](docs/releasing.md).

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
