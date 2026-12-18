# Configuration reference

A comuta **workspace** is a YAML file. It can live in any folder and have any
name ending in `.yaml` or `.yml`. Every file with a top-level `groups:` key is
recognized as a workspace.

```yaml
name: My computer          # optional

settings:                  # optional
  status_interval: 10

groups:
  - name: Services
    buttons:
      - name: SSH start
        cmd: sudo systemctl start ssh
        status: systemctl is-active --quiet ssh
```

Changes are picked up as soon as you save the file. If the new version has an
error, comuta shows it and keeps the last working version.

## Writing it with an AI agent

`comuta prompt` prints a guide for AI agents, filled in for your system:

```bash
comuta prompt
```

It explains what comuta does, lists every key and mode, gives the rules (for
example `confirm: true` for anything destructive, fast read-only `status`
commands, no secrets in the file), and shows your operating system, shell,
window terminal and the path of your personal workspace. It tells the agent to
ask you short questions and to finish with `comuta check`. Ask your agent to run
it, or save it and give it the file: `comuta prompt > comuta-guide.md`.

## Checking a file

`comuta check` lists every problem in a file at once, with its line number:

```bash
comuta check path/to/workspace.yaml
```

```
workspace.yaml:12: error: 'Wipe disk': unknown key 'confim' (did you mean 'confirm'?)
workspace.yaml:17: error: 'Lint': 'steps' must be a non-empty list of strings (one command per line, each with '- ')
workspace.yaml:23: warning: 'Build': folder 'nowhere' does not exist (yet)
workspace.yaml: 2 errors, 1 warning - comuta will not load this file
```

- **Errors** stop comuta from loading the file: YAML syntax, a missing `name` or
  command, a wrong type, an unknown `mode`. Unknown keys are errors too, so a
  typo such as `confim: true` cannot silently switch a safety feature off.
- **Warnings** do not: a `cwd` folder that does not exist yet, two buttons with
  the same name in one group, a group without buttons.

It takes several files and exits with status 1 if any of them has an error, so
you can run it in CI or a git pre-commit hook:

```bash
comuta check comuta.yaml deploy/*.yaml
```

For a single file it also shows the trust decision and what comuta detected
(shell, terminal recorder, window terminal). Without a file it checks the
starter workspace.

## Top level

| Key | Type | Default | Description |
|---|---|---|---|
| `name` | string | folder name for `comuta.yaml` / `commands.yaml`, otherwise the file name | Shown in the title bar and the workspace picker. |
| `settings` | mapping | | See [Settings](#settings). |
| `groups` | list | **required** | Groups of buttons, shown in this order. |

## Groups

| Key | Type | Description |
|---|---|---|
| `name` | string | Group title in the command panel. |
| `cwd` | string | Folder of the group's buttons. Relative paths are relative to the workspace file's folder; `~` is expanded. |
| `buttons` | list | The buttons of the group, in order. |

A group's `cwd` saves repeating it on every button. A button's own `cwd` is
relative to it, and an absolute one or one with `~` replaces it:

```yaml
- name: shop-main
  cwd: checkouts/shop-main             # <workspace folder>/checkouts/shop-main
  buttons:
    - name: Compile
      cmd: mvn -DskipTests package
    - name: Run backend
      cmd: ./run.sh
      cwd: backend                       # .../shop-main/backend
```

Buttons in different groups may have the same name, for example a Compile
button for each checkout of a repository. Their jobs then show the group:
`Compile · shop-main`.

## Buttons

Every button needs a `name` and **exactly one** of `cmd`, `steps` or `parallel`.

| Key | Type | Default | Description |
|---|---|---|---|
| `name` | string | **required** | Button label. |
| `cmd` | string | | One shell command. Multi-line scripts work with YAML's `|` block. |
| `steps` | list of strings | | Commands run one after another. Each step is printed before it runs, and the run stops at the first failure. |
| `parallel` | list of strings | | Commands started at the same time. In `background` and `detach` mode each one becomes its own job. |
| `mode` | string | `terminal` | How to run it. See [Run modes](#run-modes). |
| `status` | string | | A command whose exit code decides the status dot: `0` shows a green **up**, anything else a red **down**. |
| `confirm` | boolean | `false` | Ask "Run …?" before running. Use it for anything destructive. |
| `single` | boolean | `true` | One copy at a time. See [One copy at a time](#one-copy-at-a-time). |
| `cwd` | string | the group's `cwd`, else the workspace file's folder | Working directory. Relative paths are relative to the group's `cwd`, else to the workspace file's folder. `~` is expanded. |

### Status

The button's dot shows its `status` check and, while the button's own job
runs, how far that job has come:

| Dot | When |
|---|---|
| `● starting` (yellow) | The button's job was started while the check failed, and the check has not passed since. Checked every 2 seconds until it passes. If the check already passed when the job started (a health check, such as "is the internet up"), there is no starting. |
| `● up` (green) | The check passes. |
| `● down` (red) | The check fails, or takes longer than 5 seconds. If it fails after it passed while the job still runs, you get a notice. |
| `…` / `?` | The first check has not finished yet / the workspace is restricted. |

A button without `status` shows its running job's time instead, for example
`⏳ 1:23`, `⏳ 2:23:34` after a few hours or `⏳ 3d 4:05` after days.

The status command gets the process ID of the button's running job in
`$COMUTA_JOB_PID` (empty when it has none). With it, a status can ask "is the
process this button started up", not "is anything up". For example, when
several checkouts of a project use the same port:

```yaml
status: ss -tlnpH 'sport = :9050' | grep -q "pid=$COMUTA_JOB_PID,"
```

This works when the command ends with `exec`, so that the server keeps the
job's process ID: `cd backend && exec java -jar app.jar`.

A service that should run while you work, such as a VPN or a dev server, is
one `background` button with a `status`:

```yaml
- name: VPN
  cmd: ./connect.sh
  cwd: ~/vpn
  mode: background
  status: curl -s -o /dev/null --max-time 3 https://intranet.example.com/
```

Press it to start, watch the dot go from starting to up, press `k` in the
Jobs panel to stop it.

### One copy at a time

`single` is on unless a button sets `single: false`. While the button's job
still runs, pressing it again shows that job's output instead of starting a
second build or a second VPN. With `single: false` every press starts a new
job.

comuta knows only the jobs it started in this window: a build started in
another terminal does not count.

### Examples

```yaml
- name: Update system
  steps:
    - sudo apt update
    - sudo apt upgrade

- name: Start my day
  mode: detach
  parallel:
    - firefox
    - code ~/projects/app

- name: Frontend build
  cmd: npm run build
  mode: background
  cwd: frontend               # <workspace folder>/frontend

- name: Shut down
  cmd: systemctl poweroff
  confirm: true

- name: Pick a container
  cmd: |
    docker ps --format '{{.Names}}'
    printf "Container: "; read c && docker exec -it "$c" sh
```

## Run modes

| `mode` | Input | Output | Runs after comuta exits | Typical use |
|---|---|---|---|---|
| `terminal` | ✅ full terminal | recorded, shown when you return | no | `sudo`, prompts, `htop`, editors, `ssh` |
| `background` | ❌ | streams into the Output pane | no (you are asked when quitting) | builds, checks, `docker compose up`, `ping` |
| `detach` | ❌ | appended to `~/.cache/comuta/detached.log` | ✅ | GUI apps |
| `window` | ✅ in the new window | in the new window | ✅ | following logs, a second interactive session |

### terminal

comuta hands the whole terminal to the command and comes back when it
finishes. Press Enter to return. Everything you would do in a normal terminal
works: password prompts, `Ctrl+C`, full-screen programs.

The command runs in an interactive shell (`$SHELL -i -c`), so aliases and
functions from your `~/.bashrc` or `~/.zshrc` are available. The session is
recorded with `script`. Where `script` is missing or incompatible, for example
on BusyBox, the command still runs but its output is not recorded.

While a `terminal` command runs, background jobs keep running. Their new output
appears when you return.

### background

The command runs without a terminal: stdin is closed, and stdout and stderr go to
the Output pane. Background jobs run side by side. To stop one, select it in
the Jobs panel and press `k`: its process group gets `SIGTERM`, and `SIGKILL`
if it is still running 5 seconds later. The job shows as killed only when its
processes are gone. comuta cannot stop processes that run as another user,
such as a command started with `sudo`: the job then stays running, and the
output shows how to find them.

A command that waits for input fails here. Use `terminal` mode for those.

### detach

The process starts in its own session and keeps running when comuta exits.
This is the mode for GUI apps. The Jobs list shows it as 🚀 launched.

### window

The command opens in a new terminal window. The window stays open after the
command ends and shows the exit code until you press Enter.

The terminal is detected automatically. On Linux the order is
`x-terminal-emulator`, `gnome-terminal`, `konsole`, `xfce4-terminal`, `kitty`,
`alacritty`, `wezterm`, `foot`, `terminator`, `mate-terminal` and `xterm`. On
macOS it is kitty, Alacritty, WezTerm, then Terminal.app. Override the choice
with `settings.terminal`.

## Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `shell` | string | `$SHELL`, else `/bin/bash` | Shell that runs the commands. |
| `terminal` | string | auto-detected | Command that opens a new terminal window and runs the arguments that follow it, for example `gnome-terminal --`, `konsole -e` or `kitty`. Used by `window` mode and by **Open in new window**. |
| `status_interval` | number | `10` | Seconds between status checks. |

```yaml
settings:
  shell: /usr/bin/zsh
  terminal: kitty
  status_interval: 30
```

## Environment

- Commands run as your user, with the environment comuta was started with.
- `terminal` and `window` commands run in an interactive shell, so your aliases are available.
- `background` and `detach` commands run in a non-interactive shell (`$SHELL -c`). Aliases are not available there; use full commands or scripts.

## Files comuta uses

| Path | Content |
|---|---|
| `~/.config/comuta/commands.yaml` | Starter workspace created by `comuta setup` |
| `~/.config/comuta/trust.yaml` | Which workspaces you trusted or opened in restricted mode. comuta manages this file. |
| `~/.local/state/comuta/recent.yaml` | Recently opened workspaces. comuta manages this file. |
| `~/.cache/comuta/` | `detached.log` and temporary files |
| `~/.local/share/applications/comuta.desktop` | App menu entry created by `comuta setup` (Linux) |
| `~/.local/share/icons/hicolor/scalable/apps/comuta.svg` | Its icon, created by `comuta setup` (Linux) |

These follow the [XDG Base Directory Specification](https://specifications.freedesktop.org/basedir-spec/latest/):
`$XDG_CONFIG_HOME`, `$XDG_STATE_HOME`, `$XDG_CACHE_HOME` and `$XDG_DATA_HOME`
are respected. comuta 0.1.0 kept recent workspaces and trust decisions together
in `~/.config/comuta/workspaces.yaml`; newer versions split that file on their
first start.
