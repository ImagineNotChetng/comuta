# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- Command-line operations such as `comuta check`, `comuta prompt` and `comuta --version` start without loading the terminal UI.

## [0.4.0b2] - 2026-12-19

### Added
- A group can have a `cwd`: the folder of its buttons. A button's own relative `cwd` is relative to it.
- Status commands get the process ID of the button's running job in `$COMUTA_JOB_PID`, so a status can check "is the process this button started up", for example when several checkouts of a project use the same port.

### Changed
- Buttons in different groups may have the same name without a warning. Their jobs show the group (`Compile · shop-main`), and the Output title always shows it.

### Fixed
- A job's time counted only minutes and seconds, so a job running for hours showed `143:34`. It now shows hours and days when needed: `2:23:34`, `3d 4:05`.

## [0.4.0b1] - 2026-12-15

### Added
- A button knows its own job. While it runs, the button shows the job's time (`⏳ 1:23`), and pressing it again shows that job's output instead of starting a second copy. `single: false` allows several copies.
- A button with `status` whose job was started while the check failed shows a yellow **starting** dot, and checks every 2 seconds until it passes. You get a notice when it comes up, and when it goes down while its job still runs.

### Changed
- Pressing a `background` button whose job still runs no longer starts a second copy (see Added). Add `single: false` to buttons that should start a new job every time.

## [0.3.1] - 2026-12-15

### Fixed
- comuta started without a terminal (for example from an autostart entry without `Terminal=true`) kept running and used 100% of a CPU core. It now exits with a message that says how to start it.
- Stopping a background job with `k` showed it as killed at once, even when its processes kept running. comuta now sends `SIGTERM`, then `SIGKILL` after 5 seconds, and shows the job as killed only when its processes are gone. If some cannot be stopped (processes started with `sudo` run as root), the job stays running and the output says how to find them.

### Changed
- The `/` filter also matches the command text, so typing `htop` finds a button named "Process monitor".

## [0.3.0] - 2026-12-14

### Added
- `comuta prompt` prints a guide for AI agents that write workspace files: what comuta does, the format and its rules, and your system (OS, shell, terminal). Ask your agent to run it; it asks you a few short questions, writes the file and checks it with `comuta check`.
- comuta has an icon. `comuta setup` installs it and points the app menu entry at it, also an entry made by 0.2.0 (run `comuta setup` again); `comuta purge` removes it.

## [0.2.0] - 2026-12-14

### Added
- `comuta setup` creates the starter workspace and the app menu entry. It works the same however comuta was installed and never overwrites existing files.
- A macOS starter workspace with macOS tools and Homebrew. `comuta setup` picks the starter for the system it runs on.
- Update system in the Linux starter also handles Alpine (`apk`, with `doas` when there is no `sudo`), Void (`xbps`) and NixOS (`nixos-rebuild`, with a flake in `/etc/nixos` or a channel).
- An **Internet** button in the starter workspaces, with a status dot that shows whether the internet is reachable.
- **Internet check** in the starter workspaces runs `steps`: it pings your router, then the internet, then looks up a name, and stops at the first failure with a hint about where the problem is.
- **System overview** in the starter workspaces starts uptime, memory and disk usage in `parallel`, as three background jobs.
- `comuta purge` deletes the app menu entry, settings, recent workspaces and cache, for every install method. Run it before uninstalling; it asks first unless you add `--yes`.
- `comuta check` reports every problem at once, as `file:line: error: ...` or `warning: ...`, takes several files, and exits with status 1 if any has an error.

### Changed
- Commands are now subcommands: `comuta check`, `comuta setup` and `comuta purge`. The `--check` option is gone, and so is the hidden `-c`/`--config` option left over from cmdpanel; open a file with `comuta FILE`.
- Unknown keys in a workspace file are now errors, with a hint such as "did you mean 'confirm'?". Before, a typo like `confim: true` was silently ignored. Wrong types, an empty file, a missing `groups:` and repeated keys are reported too, instead of crashing or loading an empty workspace.
- Recent workspaces moved to `~/.local/state/comuta/recent.yaml` and trust decisions to `~/.config/comuta/trust.yaml`, following the XDG Base Directory Specification. The old `~/.config/comuta/workspaces.yaml` is split automatically on the first start.
- `comuta check` without a starter workspace explains how to check another file or create one, and still shows the detected shell and terminals, instead of failing.
- `scripts/uninstall.sh` removes only the program, like `pipx uninstall`, and keeps the app menu entry. Its `--purge` option moved into comuta as `comuta purge`.
- `scripts/install.sh` now only installs the program, like pipx and uv: it no longer creates the starter workspace and the app menu entry (run `comuta setup`), and its `--no-desktop` option is gone.
- The quick start installs from PyPI with pipx.
- The starter workspaces ship inside the package (`src/comuta/starters/`) instead of `examples/`.
- The code is split from one `app.py` into modules with one job each; see the code layout in CONTRIBUTING.md.
- The starter workspaces only use tools that come with the system: the SSH server, Firefox and Flatpak buttons are gone, and Empty trash explains itself when `gio` is missing.
- comuta is now described as a keyboard-driven command launcher, in the package description, the app menu entry and `--help`. The mouse still works everywhere.
- Documentation: the README and the key reference lead with the keyboard, macOS testing is described accurately, and troubleshooting covers `PATH` for pipx and uv installs.

## [0.1.0] - 2026-12-14

### Added
- Command panel built from a YAML workspace file, with groups, mouse and keyboard control.
- Run modes `terminal`, `background`, `detach` and `window`.
- `steps` (sequential) and `parallel` commands, plus marking several buttons and running them together.
- Status dots driven by a `status:` command, `confirm:` for risky commands, and `cwd:`.
- Jobs panel with live output, exit codes and killing running background jobs.
- Workspaces:
  - a picker with Recent, Search, Browse and New tabs;
  - opening a workspace in this window or a new one;
  - protection for running jobs.
- Trust prompt and restricted mode for workspaces opened for the first time.
- Hot reload of the workspace file, filtering, and editing in `$EDITOR`.
- `scripts/install.sh` / `uninstall.sh --purge`, packaging for `uv tool` / `pipx`, and `--check` / `--version`.
- Linux support. Experimental macOS support (BSD `script`, Terminal.app).
- Released under the MIT License.

[Unreleased]: https://github.com/musaburak/comuta/compare/v0.4.0b2...HEAD
[0.4.0b2]: https://github.com/musaburak/comuta/compare/v0.4.0b1...v0.4.0b2
[0.4.0b1]: https://github.com/musaburak/comuta/compare/v0.3.1...v0.4.0b1
[0.3.1]: https://github.com/musaburak/comuta/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/musaburak/comuta/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/musaburak/comuta/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/musaburak/comuta/releases/tag/v0.1.0
