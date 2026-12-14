# Example workspaces

Each file is a complete workspace. Open one directly:

```bash
comuta examples/system-admin.yaml
```

Or copy it somewhere and adapt it. Commands run in the workspace file's folder.

| File | For | Highlights |
|---|---|---|
| [`starters/linux.yaml`](../src/comuta/starters/linux.yaml) | Every Linux desktop. It ships with comuta: `comuta --setup` copies it to `~/.config/comuta/commands.yaml`. | Disk and memory, a parallel system overview, network with an Internet status dot and a step-by-step Internet check, files, system update for apt/dnf/pacman/zypper/apk/xbps and NixOS, emptying the trash |
| [`starters/macos.yaml`](../src/comuta/starters/macos.yaml) | macOS. `comuta --setup` uses it on a Mac. | The same with macOS tools: Finder and Homebrew updates |
| [`system-admin.yaml`](system-admin.yaml) | Servers and workstations | Failed services, error logs, a web server (nginx) with status and config test, kernel log, reboot and shutdown with confirmation |
| [`docker.yaml`](docker.yaml) | A Docker Compose project. Put it next to `compose.yaml`. | Up, down, logs, rebuild steps, shell into a container, prune |
| [`project.yaml`](project.yaml) | A code project. Save it as `comuta.yaml` in the project root. | Git, dev server, tests, build steps, opening editor and browser in parallel, `cwd` for a subfolder |

The first time you open a file, comuta asks whether you trust it. Read the
file first. That is good practice for any workspace you did not write yourself.

Have a useful workspace? Pull requests with new examples are welcome. See [CONTRIBUTING.md](../CONTRIBUTING.md).
