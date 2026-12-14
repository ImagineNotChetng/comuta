# Troubleshooting

Start with:

```bash
comuta check
```

It validates your starter workspace, or the file you pass, and shows what
comuta detected:

```
/home/you/.config/comuta/commands.yaml: OK, workspace "My computer", 15 commands
trust:             trusted
shell:             /bin/bash
terminal recorder: util-linux script
window terminal:   x-terminal-emulator -e  (auto-detected)
```

## `comuta: command not found`

`scripts/install.sh`, pipx and uv all put the command in `~/.local/bin`. Most
distributions add that folder to `PATH` automatically, but only after you log
in again. Until then, start it with `~/.local/bin/comuta`.

To add the folder to `PATH` for good, run `pipx ensurepath` or
`uv tool update-shell`, or add this line to your `~/.bashrc` or `~/.zshrc`:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

## `scripts/install.sh` fails with "python3 -m venv failed"

On Debian and Ubuntu, the `venv` module is a separate package. Install it:

```bash
sudo apt install python3-venv
```

Alternatively, install [uv](https://docs.astral.sh/uv/). `scripts/install.sh` uses uv automatically when it is available.

## A command works in my terminal but fails in comuta

- **It needs input.** Commands in `background` mode have no input. Remove `mode: background` so the command runs in `terminal` mode.
- **It uses an alias.** Aliases are only available in `terminal` and `window` modes. In other modes, write out the full command.
- **It depends on the folder.** Commands run in the workspace file's folder. Set `cwd:` if you need another one.
- **It needs a variable from your shell startup files.** If you start comuta from the app menu, the environment is the desktop session's environment, not your interactive shell's. Start comuta from a terminal, or set the variable inside the command.

## `window` mode opens nothing, or the wrong terminal

Check which terminal `comuta check` reports under `window terminal`. Then
set the terminal you want, with the argument that makes it run a command:

```yaml
settings:
  terminal: gnome-terminal --     # or: konsole -e / kitty / alacritty -e / wezterm start --
```

## Output of `terminal` commands is "(output not recorded)"

comuta records interactive sessions with the `script` tool from util-linux
(BSD `script` on macOS). `comuta check` shows `terminal recorder: none` when
it is missing or not compatible. The command itself still works. Install
util-linux to get the output recorded.

## Status dots stay grey (`…` or `?`)

- **`?`:** the workspace is in restricted mode. Press `t` to trust it.
- **`…`:** the first check has not finished yet. Status commands time out after 5 seconds and then count as **down**.

## Ctrl+click does not mark a command

Your terminal is using Ctrl+click for itself, typically to open links. Use
`Space` on the focused command instead.

## The mouse does not work inside tmux

Add this line to `~/.tmux.conf`, then reload tmux:

```
set -g mouse on
```

## Starting comuta at login

comuta needs a terminal. Started without one, it exits with "comuta: needs a
terminal". In an autostart entry (`~/.config/autostart/comuta.desktop`) either
set `Terminal=true`, or start a terminal that runs comuta:

```ini
[Desktop Entry]
Type=Application
Name=comuta
Exec=gnome-terminal -- comuta
Terminal=false
```

Put your terminal in place of `gnome-terminal --`, and a workspace file after
`comuta` to open it directly.

## The app menu shows a terminal icon for comuta

`comuta setup` installs comuta's icon and points the menu entry at it, also an
entry made by 0.2.0. Some launchers keep showing the old icon in search results
until they reload their app list, for example COSMIC on Pop!_OS. Log out and
back in, or restart the computer.

## The dock shows comuta as "Terminal"

comuta runs inside a terminal, so its window belongs to the terminal app, and
the dock groups it with your other terminal windows. Terminal tools like `htop`
behave the same way.

Some terminals can give a window its own app ID, which the dock matches with
the menu entry `comuta.desktop`: `kitty --class comuta`,
`alacritty --class comuta`, `wezterm start --class comuta` and
`foot --app-id comuta`. With one of them installed, change the `Exec` and
`Terminal` lines of `~/.local/share/applications/comuta.desktop`, for example:

```ini
Exec=kitty --class comuta /path/to/comuta
Terminal=false
StartupWMClass=comuta
```

Keep the path from the `Exec` line `comuta setup` wrote. COSMIC Terminal, GNOME
Terminal, Ptyxis and Konsole have no such option.

## Icons or colors look wrong

Use a terminal with 256-color or true-color support and a font that has the
symbols ● ⏳ ✅ ❌ ⛔ 🚀. Every modern desktop terminal qualifies. The plain
Linux console (TTY) cannot show these symbols; comuta still works there, but
the icons appear as placeholders.

## Reporting a bug

Please include:
- the output of `comuta --version` and `comuta check`;
- your distribution and terminal;
- the button definition that misbehaves.
