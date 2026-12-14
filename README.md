<img src="src/comuta/icon.svg" alt="" width="96" height="96" align="right">

# comuta

[![CI](https://github.com/musaburak/comuta/actions/workflows/ci.yml/badge.svg)](https://github.com/musaburak/comuta/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/musaburak/comuta?sort=semver)](https://github.com/musaburak/comuta/releases)
[![PyPI](https://img.shields.io/pypi/v/comuta)](https://pypi.org/project/comuta/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Your everyday terminal commands, one keystroke away.**

comuta is a keyboard-driven command launcher that runs inside your terminal.
You list the commands you use all the time (starting a service, following a log,
updating the system, opening your editor) in a small YAML file. comuta turns
them into a panel: pick one, press `Enter`, and it runs. The mouse works too,
if your hand is already on it.

![comuta showing a workspace with commands, a jobs list and command output](docs/images/main.svg)

Commands run as you, in your shell, with your environment and aliases, exactly
as if you had typed them. `sudo` password prompts, `[y/N]` questions, `Ctrl+C`
and full-screen programs like `htop` all work.

## Features

- **One keystroke to run.** Move with the arrow keys or type `/` to filter, then press `Enter`. Commands come from a plain YAML file that you can keep under version control.
- **The right run mode for each command:**
  - interactive commands get the whole terminal;
  - long jobs run in the background and stream their output into the window;
  - GUI apps are launched detached;
  - anything can open in a new terminal window.
- **Several things at once.** Run steps in sequence, start commands in parallel, or mark a few buttons and run them together.
- **Live status.** A green or red dot shows whether a service is up.
- **Workspaces.** Keep one file per project or machine and switch between them, in the same window or a new one.
- **Safe by default.** A workspace you open for the first time runs nothing on its own until you trust it.
- **Hot reload.** Save the file and the buttons update.
- **Mouse optional.** Every action has a key. Clicking works too.
- **Works anywhere a terminal does.** That includes over SSH.

## Quick start

```bash
pipx install comuta
```

```bash
comuta setup
```

```bash
comuta
```

No pipx? `uv tool install comuta` works the same way, and [Installation](#installation)
has the other methods. `comuta setup` creates a starter workspace and an app
menu entry.

1. The workspace picker opens. Choose **My computer**, the starter workspace that `comuta setup` created.
2. Move to **Disk usage** and press `Enter`. The result appears on the right.
3. Type `/proc` and press `Enter` to jump to **Process monitor**, then `Enter` again. `htop` (or `top`) takes over the terminal. Press `q` to come back.
4. Press `e` to edit the workspace in your editor. Save it, and the buttons update.

## Installation

**Requirements:**
- Linux or macOS (see [Platform support](#platform-support)).
- Python 3.10 or newer.

Pick one of these:

| Method | Command | Installs from | Uninstall |
|---|---|---|---|
| [pipx or uv](#from-pypi-with-pipx-or-uv) | `pipx install comuta` or `uv tool install comuta` | PyPI | `pipx uninstall comuta` / `uv tool uninstall comuta` |
| [pip](#with-pip) | `pip install comuta` in a virtual environment | PyPI | `pip uninstall comuta` |
| [Install script](#with-the-install-script) | `scripts/install.sh` | a clone of this repository | `scripts/uninstall.sh` |

All of them install the same program into a Python environment and give you
the `comuta` command, nothing else. Then run this once:

```bash
comuta setup
```

| `comuta setup` creates | What it is |
|---|---|
| `~/.config/comuta/commands.yaml` | The starter workspace |
| `~/.local/share/applications/comuta.desktop` | An app menu entry (Linux only) |
| `~/.local/share/icons/hicolor/scalable/apps/comuta.svg` | The icon of the menu entry (Linux only) |

It never overwrites a file that already exists. You can also skip it and create
your first workspace in the **New** tab of the workspace picker.

Use one method at a time. They all put the `comuta` command into
`~/.local/bin`, so a second one would replace or clash with the first.
Uninstall the old one before you switch.

### With the install script

```bash
git clone https://github.com/musaburak/comuta.git
```

```bash
cd comuta && scripts/install.sh
```

The script needs no root. Like pipx and uv, it installs comuta into a Python
environment of its own:

| Created by `scripts/install.sh` | What it is |
|---|---|
| `~/.local/share/comuta/venv` | A private Python environment with comuta and its dependencies |
| `~/.local/share/comuta/uninstall.sh` | A copy of the uninstaller |
| `~/.local/bin/comuta` | The `comuta` command |

Then run `comuta setup` as above.

This installs the latest development version from the `main` branch. To install
a [release](https://github.com/musaburak/comuta/releases) instead, check out its
tag before running the script, for example `git checkout v0.1.0`.

The script uses [uv](https://docs.astral.sh/uv/) when it is installed and falls back to `python3 -m venv` otherwise.
On Debian and Ubuntu, the fallback needs the `python3-venv` package.
After installing you can delete the cloned folder.

To upgrade, update the clone and run the script again. It keeps your workspaces.

```bash
git pull && scripts/install.sh
```

### From PyPI, with pipx or uv

If you use [pipx](https://pipx.pypa.io/) or [uv](https://docs.astral.sh/uv/):

```bash
pipx install comuta
```

```bash
uv tool install comuta
```

Both install comuta into its own environment and put the `comuta` command on
your `PATH`. Upgrade with `pipx upgrade comuta` or `uv tool upgrade comuta`.

To try the development version from the `main` branch:

```bash
pipx install git+https://github.com/musaburak/comuta.git
```

### With pip

pip installs comuta into whichever Python environment it belongs to. Use a
virtual environment, for example one that only holds comuta:

```bash
python3 -m venv ~/.venvs/comuta && ~/.venvs/comuta/bin/pip install comuta
```

```bash
~/.venvs/comuta/bin/comuta
```

On Debian and Ubuntu, `python3 -m venv` needs the `python3-venv` package.
Add `~/.venvs/comuta/bin` to your `PATH`, or link the command into it, to start
it as plain `comuta`. Upgrade with `~/.venvs/comuta/bin/pip install -U comuta`.

On most current distributions, `pip install` into the system Python is blocked
with "externally-managed-environment". That is on purpose: use a virtual
environment, or pipx or uv, which create one for you.

## Uninstall

Uninstall with the tool you installed with:

| Installed with | Uninstall |
|---|---|
| pipx | `pipx uninstall comuta` |
| uv | `uv tool uninstall comuta` |
| pip | `pip uninstall comuta` with the same pip, or delete the virtual environment |
| Install script | `scripts/uninstall.sh`, or `~/.local/share/comuta/uninstall.sh` if you deleted the cloned folder |

All of them remove only the program and the `comuta` command. Your workspaces,
settings and the app menu entry stay, so a reinstall picks up where you left off.

To remove everything comuta created, run this **before** you uninstall, while
the `comuta` command still exists:

```bash
comuta purge
```

It lists what it deletes and asks first: the app menu entry,
`~/.config/comuta` (the starter workspace and your trust decisions),
`~/.local/state/comuta` (recent workspaces) and `~/.cache/comuta` (logs).
The program itself stays until you uninstall it.

Workspace files you keep in your own folders, such as a project's `comuta.yaml`, are never touched.

## Your first workspace

A workspace is a YAML file of grouped buttons:

```yaml
name: My computer

groups:
  - name: Services
    buttons:
      - name: SSH start
        cmd: sudo systemctl start ssh
        status: systemctl is-active --quiet ssh   # green dot while it runs

      - name: Follow system log
        cmd: journalctl -f
        mode: window                             # opens in a new terminal window

  - name: Everyday
    buttons:
      - name: Disk usage
        cmd: df -h
        mode: background                         # output appears in the Output pane

      - name: Update system
        steps:                                   # one after another, stops on failure
          - sudo apt update
          - sudo apt upgrade

      - name: Start my day
        mode: detach                             # GUI apps, keep running after comuta exits
        parallel:                                # all at once
          - firefox
          - code ~/projects
```

Commands run in the workspace file's folder. A project workspace saved as
`~/projects/app/comuta.yaml` therefore runs `npm test` in `~/projects/app`.

### With an AI agent

Rather write no YAML at all? `comuta prompt` prints a guide for AI coding
agents: what comuta does, the file format, its rules, and your system (OS,
shell, terminal). Tell your agent, for example:

> Run `comuta prompt` and follow it: add this project's tests to comuta.yaml.

The agent asks you a few short questions where it needs to, writes the file and
checks it with `comuta check`.

### Run modes

| `mode` | What happens | Good for |
|---|---|---|
| `terminal` (default) | comuta steps aside and the command gets the whole terminal. Its output is recorded and shown when you return. | `sudo`, prompts, `htop`, editors |
| `background` | Runs without input. Output streams into the Output pane. Several can run at once, and `k` stops one. | status checks, builds, `docker compose up` |
| `detach` | Starts and lets go. The process keeps running after comuta exits. | GUI apps |
| `window` | Opens in a new terminal window. | log following, a second interactive session |

The full reference covers every button and setting: [docs/configuration.md](docs/configuration.md).

## Examples

Ready-to-use workspaces are in [examples/](examples/):

| File | What's inside |
|---|---|
| [`starters/linux.yaml`](src/comuta/starters/linux.yaml) | The Linux starter workspace: disk, memory, a parallel system overview, network with an Internet status dot and a step-by-step Internet check, files, system update for apt/dnf/pacman/zypper/apk/xbps and NixOS, emptying the trash |
| [`starters/macos.yaml`](src/comuta/starters/macos.yaml) | The macOS starter workspace: the same with macOS tools and Homebrew |
| [`system-admin.yaml`](examples/system-admin.yaml) | Failed services, error logs, a web server with status, reboot and shutdown with confirmation |
| [`docker.yaml`](examples/docker.yaml) | Compose up, down, logs and rebuild, shell into a container, cleanup |
| [`project.yaml`](examples/project.yaml) | Git, dev server, tests, build steps, opening editor and browser together |

Open one directly:

```bash
comuta examples/system-admin.yaml
```

## Workspaces

![The workspace picker with recent workspaces](docs/images/picker.svg)

Start `comuta` without a file, or press `w` inside it, to open the workspace picker. It has four tabs:

- **Recent:** workspaces you opened before.
- **Search:** finds workspace files in a folder and its subfolders.
- **Browse:** a folder tree you walk through yourself.
- **New:** creates a workspace from a template.

When you switch workspaces, comuta asks whether to open the new one in this window or in a new one. Running jobs are never stopped without asking.

The details, including trust and restricted mode, are in [docs/workspaces.md](docs/workspaces.md).

## Keyboard and mouse

| | Keyboard | Mouse |
|---|---|---|
| Run a command | `Enter` | click |
| Mark commands, then run them together | `Space`, then `x` | `Ctrl`+click |
| Move between Commands, Jobs and Output | `Tab` / `Shift+Tab`, `Esc` back to Commands | click the panel |
| Stop a running background job | `Tab` to Jobs, `k` | |
| Filter commands | `/` | |
| Switch workspace | `w` | |
| Edit the workspace file | `e` | |
| Quit | `q` | |

All keys are listed in [docs/keys.md](docs/keys.md).

## Platform support

| Platform | Status |
|---|---|
| Linux (Debian, Ubuntu, Fedora, Arch, openSUSE, ...) | Supported. This is the main platform. |
| macOS | Experimental. The full test suite runs on macOS for every change, with bash and zsh, but comuta is not yet in daily use on a Mac. Reports are welcome. |
| Windows | Use it inside [WSL](https://learn.microsoft.com/windows/wsl/). Native Windows is not supported. |
| Remote servers over SSH | Works. `terminal` and `background` modes are the useful ones there. |

Check what comuta detected on your system:

```bash
comuta check
```

It prints your shell, whether terminal output can be recorded, and which terminal opens new windows.
If something does not work, see [docs/troubleshooting.md](docs/troubleshooting.md).

## Documentation

- [Configuration reference](docs/configuration.md): every field and setting
- [Workspaces](docs/workspaces.md): picker, switching, trust
- [Keyboard and mouse](docs/keys.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Changelog](CHANGELOG.md)

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Acknowledgements

- Built on [Textual](https://textual.textualize.io/) by Textualize.
- Developed with the help of [Claude Code](https://claude.com/claude-code), Anthropic's AI coding assistant.

## License

comuta is released under the [MIT License](LICENSE). Copyright (c) 2026 Musa Burak Erdihan.
