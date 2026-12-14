# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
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

[Unreleased]: https://github.com/musaburak/comuta/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/musaburak/comuta/releases/tag/v0.1.0
