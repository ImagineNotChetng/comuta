# Keyboard and mouse

Everything in cmdpanel works with the mouse and with the keyboard. The footer
always shows the keys that work in the panel you are in.

## Panels

The main window has three panels: **Commands** on the left, **Jobs** at the top
right and **Output** below it. The active panel has a highlighted border.

| Action | Mouse | Keyboard |
|---|---|---|
| Go to a panel | click it | `Tab` (next), `Shift+Tab` (previous) |
| Back to Commands | click the command panel | `Esc` |

## Commands panel

| Action | Mouse | Keyboard |
|---|---|---|
| Run a command | click | `Enter` |
| Move | | `↑` `↓` |
| Mark or unmark a command | `Ctrl`+click | `Space` |
| Run all marked commands | | `x` |
| Clear all marks | | `Esc` |
| Filter commands by name or group | | `/`, type, `Enter` to jump to the first match, `Esc` to close |

When several marked commands run together, the ones that do not need the
terminal (`background`, `detach`, `window`) start first. `terminal` commands
then run one after another.

## Jobs panel

| Action | Mouse | Keyboard |
|---|---|---|
| Show a job's output | click it | `↑` `↓` |
| Stop the selected running job | | `k` |

When you move into the Jobs panel, the newest running job is selected
automatically. `k` only appears in the footer while the selected job is
running.

| Icon | Meaning |
|---|---|
| ⏳ | running |
| ✅ | finished successfully |
| ❌ | finished with an error (the exit code is shown) |
| ⛔ | stopped with `k` |
| 🚀 | launched (`detach` and `window` modes) |

## Output panel

| Action | Mouse | Keyboard |
|---|---|---|
| Scroll | mouse wheel | `↑` `↓` `PgUp` `PgDn` `Home` `End` |

## Everywhere in the main window

| Key | Action |
|---|---|
| `w` | Open the workspace picker |
| `e` | Edit the workspace file in `$VISUAL` / `$EDITOR` (default `nano`) |
| `r` | Reload the workspace file. Saving it reloads automatically too. |
| `c` | Remove finished jobs from the list |
| `t` | Trust the workspace (only in restricted mode) |
| `q` | Quit |
| `Ctrl+P` | Command palette |

## Workspace picker

| Key | Action |
|---|---|
| `Ctrl+R` / `Ctrl+F` / `Ctrl+B` / `Ctrl+N` | Recent / Search / Browse / New tab |
| `↑` `↓` | Move through the list |
| `Enter` | Open the selected workspace |
| `Ctrl+D` | Remove the selected workspace from Recent |
| `Esc` | Close the picker (quits on startup) |
| `Backspace`, `.` | In Browse: parent folder, show hidden folders |

## Dialogs

Every dialog button shows its key in parentheses, for example **Kill all and
quit (k)**. `Esc` always cancels.

## Notes on terminals

- **Ctrl+click** is caught by some terminals (to open links). Use `Space` to mark commands there.
- **tmux:** enable the mouse with `set -g mouse on` in `~/.tmux.conf`.
