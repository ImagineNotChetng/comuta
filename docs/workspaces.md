# Workspaces

A workspace is one YAML file of commands. Keep as many as you like: one for
your computer, one per project, one per server. Put a `cmdpanel.yaml` in a
project's root and its commands run in that project's folder.

## Opening a workspace

```bash
cmdpanel                         # the workspace picker opens
cmdpanel ~/projects/app/cmdpanel.yaml
```

Inside cmdpanel, press `w` to open the picker again.

## The workspace picker

![The workspace picker](images/picker.svg)

| Tab | Key | What it does |
|---|---|---|
| **Recent** | `Ctrl+R` | Workspaces you opened before, newest first. Type to filter. `Ctrl+D` removes the selected entry from the list. The file itself is not touched. |
| **Search** | `Ctrl+F` | Finds workspace files in a folder and all its subfolders. Details below. |
| **Browse** | `Ctrl+B` | A folder tree you walk through yourself. Details below. |
| **New** | `Ctrl+N` | Creates a workspace file from a small template in the folder you choose, then opens it. |

In every tab, `↑` `↓` move through the list, `Enter` opens the selected workspace, and `Esc` closes the picker. On startup, `Esc` quits cmdpanel.

### Search

The search starts in the folder you launched cmdpanel from. To search
somewhere else, edit the folder at the top and press Enter.

- Only YAML files with a top-level `groups:` key are listed, so other YAML files do not show up.
- Folders that are almost never useful are skipped: `.git`, `node_modules`, `.venv`, `venv`, `.cache`, `build`, `dist`, `target` and similar.
- The search goes 8 folders deep and stops after 50,000 folders or 20 seconds. The status line says when a limit was hit. Search a smaller folder in that case.

### Browse

![Browsing folders in the workspace picker](images/browse.svg)

The tree shows folders and YAML files. Workspace files are marked **✓ workspace**.

| Key | Action |
|---|---|
| `↑` `↓` | Move |
| `Enter` | Expand or collapse a folder, or open a file |
| `Backspace` | Go to the parent folder |
| `.` | Show or hide hidden folders (such as `.config`) |

You can also type a folder into the path box and press Enter to jump there.

## Switching workspaces

When a workspace is already open, choosing another one asks where to open it:

- **This window:** replaces the current workspace.
- **New window:** starts cmdpanel with the new workspace in a new terminal window. The current window and everything running in it stay as they are.

Each window shows only its own workspace's jobs. If background jobs are still
running when you choose **This window**, you get one more choice:

- **Go back:** nothing changes.
- **Kill all and switch:** stops the jobs, then switches.
- **Open in new window:** leaves the jobs running and opens the workspace in a new window.

Quitting with `q` while jobs are running works the same way: **Go back** or
**Kill all and quit**.

## Trust and restricted mode

`status:` commands run automatically every few seconds. A workspace file you
did not write, such as one in a cloned repository, could run anything that way.
So the first time you open a workspace, cmdpanel asks whether you trust it:

- **Trust:** everything works normally.
- **Restricted mode:**
  - status commands never run;
  - every command asks for confirmation before it runs;
  - the title bar shows `RESTRICTED`.

  Press `t` to trust the workspace later.

Workspaces you create in the **New** tab are trusted automatically. Your
decision is remembered per file in `~/.config/cmdpanel/workspaces.yaml`.

To be asked again, remove the workspace from the Recent list with `Ctrl+D`.
You can also delete its entry from that file.

## Where commands run

Commands run in the workspace file's folder. A button's `cwd` is resolved
relative to that folder:

```yaml
# ~/projects/app/cmdpanel.yaml
groups:
  - name: Build
    buttons:
      - name: Backend tests
        cmd: pytest            # runs in ~/projects/app
        mode: background
      - name: Frontend build
        cmd: npm run build     # runs in ~/projects/app/frontend
        mode: background
        cwd: frontend
```
