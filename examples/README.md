# Example workspaces

Each file is a complete workspace. Open one directly:

```bash
cmdpanel examples/system-admin.yaml
```

Or copy it somewhere and adapt it. Commands run in the workspace file's folder.

| File | For | Highlights |
|---|---|---|
| [`starter.yaml`](starter.yaml) | Every desktop. `scripts/install.sh` installs it as `~/.config/cmdpanel/commands.yaml`. | Disk and memory, network, an SSH server with a status dot, apps, system update for apt/dnf/pacman/zypper, emptying the trash |
| [`system-admin.yaml`](system-admin.yaml) | Servers and workstations | Failed services, error logs, a web server (nginx) with status and config test, kernel log, reboot and shutdown with confirmation |
| [`docker.yaml`](docker.yaml) | A Docker Compose project. Put it next to `compose.yaml`. | Up, down, logs, rebuild steps, shell into a container, prune |
| [`project.yaml`](project.yaml) | A code project. Save it as `cmdpanel.yaml` in the project root. | Git, dev server, tests, build steps, opening editor and browser in parallel, `cwd` for a subfolder |

The first time you open a file, cmdpanel asks whether you trust it. Read the
file first. That is good practice for any workspace you did not write yourself.

Have a useful workspace? Pull requests with new examples are welcome. See [CONTRIBUTING.md](../CONTRIBUTING.md).
