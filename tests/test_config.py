"""Workspace files, the workspace registry and the command line."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import comuta
from comuta import config as comuta_config
from comuta import registry as comuta_registry
from comuta import terminals
from comuta.cli import prompt as cli_prompt
from comuta.cli import setup as cli_setup

REPO = Path(__file__).resolve().parent.parent
EXAMPLES = sorted((REPO / "examples").glob("*.yaml")) + sorted((REPO / "src/comuta/starters").glob("*.yaml"))


def test_load_config_reads_groups_settings_and_modes(workspace):
    path = workspace(
        """\
        name: Demo
        settings: {shell: /bin/sh, terminal: "xterm -e", status_interval: 3}
        groups:
          - name: G
            buttons:
              - {name: One, cmd: "echo 1"}
              - {name: Two, steps: ["a", "b"], mode: background, cwd: sub, confirm: true}
              - {name: Three, parallel: ["x", "y"], mode: detach, status: "true"}
        """
    )
    config = comuta_config.load_config(path)
    assert config.name == "Demo"
    assert (config.shell, config.terminal, config.status_interval) == ("/bin/sh", "xterm -e", 3.0)
    one, two, three = config.commands
    assert one.mode == "terminal" and one.cmd == "echo 1"
    assert two.steps == ["a", "b"] and two.confirm and two.workdir() == str(path.parent / "sub")
    assert three.parallel == ["x", "y"] and three.mode == "detach" and three.status == "true"
    assert one.workdir() == str(path.parent)


@pytest.mark.parametrize(
    "text, message",
    [
        ("groups: [{name: G, buttons: [{cmd: x}]}]", "missing 'name'"),
        ("groups: [{name: G, buttons: [{name: A}]}]", "exactly one of"),
        ("groups: [{name: G, buttons: [{name: A, cmd: x, steps: [y]}]}]", "exactly one of"),
        ("groups: [{name: G, buttons: [{name: A, cmd: x, mode: fast}]}]", "unknown mode"),
        ("groups: [{name: G, buttons: [{name: A, steps: [1, 2]}]}]", "list of strings"),
        ("- just a list", "top level"),
        ("groups: [unclosed", "YAML syntax error"),
        ("", "file is empty"),
        ("name: X", "no 'groups:'"),
        ("groups: {name: G}", "must be a list of groups"),
        ("groups: [{name: G, buttons: [{name: A, cmd: x, confirm: please}]}]", "true or false"),
        ("groups: [{name: G, buttons: [{name: A, cmd: [x, y]}]}]", "must be text, not a list"),
        ("settings: {status_interval: soon}\ngroups: [{name: G, buttons: [{name: A, cmd: x}]}]", "status_interval"),
        ("groups: [{name: G, buttons: [{name: A, cmd: x, cmd: y}]}]", "appears twice"),
    ],
)
def test_load_config_rejects_invalid_files(workspace, text, message):
    with pytest.raises(comuta_config.ConfigError, match=message):
        comuta_config.load_config(workspace(text))


@pytest.mark.parametrize(
    "line, message",
    [
        ("  - {name: A, cmd: x, confim: true}", "'A': unknown key 'confim' (did you mean 'confirm'?)"),
        ("  - {name: A, cmd: x, stauts: up}", "did you mean 'status'?"),
        ("  - {name: A, cmd: x, mod: background}", "did you mean 'mode'?"),
        ("  - {name: A, cmd: x, buttons: []}", "'buttons' belongs in a group"),
        ("  - {name: A, cmd: x, colour: red}", "known keys here: name, cmd, steps"),
    ],
)
def test_unknown_keys_are_errors_with_a_hint(workspace, line, message):
    path = workspace("groups:\n- name: G\n  buttons:\n" + line + "\n")
    config, problems = comuta_config.check_config(path)
    assert config is None
    assert [(p.line, p.error) for p in problems] == [(4, True)]
    assert message in problems[0].message


def test_every_problem_is_reported_with_its_line(workspace):
    path = workspace(
        """\
        name: Demo
        setings: {shell: /bin/zsh}
        groups:
          - name: Deploy
            mode: background
            buttons:
              - name: Wipe
                cmd: rm -rf /tmp/x
                confim: true
              - name: Lint
                steps: make lint
        """
    )
    config, problems = comuta_config.check_config(path)
    assert config is None
    assert [(p.line, p.error) for p in problems] == [(2, True), (5, True), (9, True), (11, True)]
    assert "group 'Deploy': unknown key 'mode' ('mode' belongs in a button)" in problems[1].message
    with pytest.raises(comuta_config.ConfigError, match=r"line 2: .*setings.*\(and 3 more - run comuta check for all"):
        comuta_config.load_config(path)


def test_warnings_do_not_stop_a_workspace_from_loading(workspace):
    path = workspace(
        """\
        groups:
          - name: G
            buttons:
              - {name: A, cmd: x, cwd: missing-folder}
              - {name: A, cmd: y}
          - name: Empty
        """
    )
    config, problems = comuta_config.check_config(path)
    assert config is not None and len(config.commands) == 2
    assert [(p.line, p.error) for p in problems] == [(4, False), (5, False), (6, False)]
    assert "folder 'missing-folder' does not exist" in problems[0].message
    assert "in group 'G' has the same name (line 4)" in problems[1].message and "no buttons" in problems[2].message
    assert comuta_config.load_config(path).commands[0].cwd == "missing-folder"


def test_check_takes_several_files_and_fails_if_any_is_broken(tmp_path):
    good, bad = tmp_path / "good.yaml", tmp_path / "bad.yaml"
    good.write_text("groups: [{name: G, buttons: [{name: A, cmd: 'true'}]}]\n")
    bad.write_text("groups:\n- name: G\n  buttons:\n  - {name: A, cmd: x, confim: true}\n")
    out = _cli_in(tmp_path, "check", str(good), str(bad))
    assert out.returncode == 1
    assert f"{good}: OK, workspace" in out.stdout
    assert f"{bad}:4: error: 'A': unknown key 'confim'" in out.stdout
    assert f"{bad}: 1 error - comuta will not load this file" in out.stdout
    assert "trust:" not in out.stdout  # the environment is shown only for a single file
    assert _cli_in(tmp_path, "check", str(good)).returncode == 0
    assert _cli_in(tmp_path, "check", str(tmp_path / "missing.yaml")).returncode == 1


def test_commands_and_removed_options(tmp_path):
    help_text = _cli_in(tmp_path, "--help").stdout
    assert all(f"  {name}" in help_text for name in ("check", "setup", "purge"))
    assert "--yes" in _cli_in(tmp_path, "purge", "--help").stdout
    for args in (["--check"], ["--setup"], ["--purge"], ["-c", "x.yaml"], ["a.yaml", "b.yaml"], ["setup", "extra"]):
        out = _cli_in(tmp_path, *args)
        assert out.returncode == 2 and "unrecognized arguments" in out.stderr, args
    # A file named like a command opens with its path.
    out = _cli_in(tmp_path, "./setup")
    assert out.returncode == 1 and "setup not found" in out.stderr


def test_the_app_needs_a_terminal(tmp_path):
    # From an autostart entry without Terminal=true it used to spin at 100% CPU.
    out = _cli_in(tmp_path)  # stdin is /dev/null, stdout a pipe
    assert out.returncode == 1 and "needs a terminal" in out.stderr and "Terminal=true" in out.stderr
    good = tmp_path / "ws.yaml"
    good.write_text("groups: [{name: G, buttons: [{name: A, cmd: 'true'}]}]")
    assert "needs a terminal" in _cli_in(tmp_path, str(good)).stderr


def test_group_cwd_is_the_folder_of_its_buttons(workspace):
    path = workspace(
        """\
        groups:
          - name: main
            cwd: repos/main
            buttons:
              - {name: Compile, cmd: x}
              - {name: Run backend, cmd: x, cwd: backend}
              - {name: Home, cmd: x, cwd: /tmp}
          - name: main-2
            cwd: repos/main-2
            buttons:
              - {name: Compile, cmd: x}
        """
    )
    base = path.parent
    for sub in ("repos/main/backend", "repos/main-2"):
        (base / sub).mkdir(parents=True)
    config, problems = comuta_config.check_config(path)
    assert problems == []  # equal names in different groups are fine
    dirs = {(c.group, c.name): c.workdir() for c in config.commands}
    assert dirs[("main", "Compile")] == str(base / "repos/main")
    assert dirs[("main", "Run backend")] == str(base / "repos/main/backend")
    assert dirs[("main", "Home")] == "/tmp"
    assert dirs[("main-2", "Compile")] == str(base / "repos/main-2")
    (base / "repos/main-2").rmdir()
    _, problems = comuta_config.check_config(path)
    assert [p.line for p in problems] == [9] and "folder 'repos/main-2' does not exist" in problems[0].message


def test_workspace_name_falls_back_to_folder_or_file_name(tmp_path):
    assert comuta_config.workspace_name(tmp_path / "proj/comuta.yaml") == "proj"
    assert comuta_config.workspace_name(tmp_path / "proj/tools.yaml") == "tools"
    assert comuta_config.workspace_name(tmp_path / "proj/tools.yaml", "Named") == "Named"


def test_probe_workspace_recognises_only_comuta_files(wsroot):
    assert comuta_config.probe_workspace(wsroot / "alpha/comuta.yaml") == "Alpha"
    assert comuta_config.probe_workspace(wsroot / "beta/deep/tools.yaml") == "tools"
    assert comuta_config.probe_workspace(wsroot / "other/notes.yaml") is None
    assert comuta_config.probe_workspace(wsroot / "missing.yaml") is None


def test_registry_remembers_trust_and_orders_by_last_use(tmp_path):
    reg = comuta_registry.Registry(tmp_path / "reg.yaml")
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    assert not reg.exists() and reg.trusted(a) is None
    reg.set_trusted(a, True)
    reg.set_trusted(b, False)
    reg.touch(b)
    assert reg.exists()
    assert reg.trusted(a) is True and reg.trusted(b) is False
    assert [e.path for e in reg.entries()] == [b, a]
    reg.forget(b)
    assert [e.path for e in comuta_registry.Registry(tmp_path / "reg.yaml").entries()] == [a]


def test_registry_ignores_a_broken_file(tmp_path):
    (tmp_path / "reg.yaml").write_text("workspaces: [unclosed")
    assert comuta_registry.Registry(tmp_path / "reg.yaml").entries() == []


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "comuta", *args], capture_output=True, text=True, timeout=60, env=os.environ.copy()
    )


@pytest.mark.parametrize("command", ["--version", "check", "prompt"])
def test_noninteractive_commands_do_not_import_textual(command):
    probe = """\
import sys
from comuta import main
try:
    main()
finally:
    assert "textual" not in sys.modules
"""
    subprocess.run([sys.executable, "-c", probe, command], capture_output=True, check=True, timeout=60)


def test_version_flag():
    out = _cli("--version")
    assert out.returncode == 0 and out.stdout.strip() == f"comuta {comuta.__version__}"


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.name)
def test_examples_are_valid(example):
    out = _cli("check", str(example))
    assert out.returncode == 0, out.stdout + out.stderr
    assert ": OK, workspace" in out.stdout


def test_check_reports_errors(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("groups: [{name: G, buttons: [{name: A}]}]")
    out = _cli("check", str(bad))
    assert out.returncode != 0 and "exactly one of" in out.stdout + out.stderr


def test_settings_move_from_the_old_name(tmp_path):
    old, new = tmp_path / "cmdpanel", tmp_path / "comuta"
    old.mkdir()
    (old / "commands.yaml").write_text("groups: [{name: G, buttons: [{name: A, cmd: 'true'}]}]")
    elsewhere = tmp_path / "proj/cmdpanel.yaml"
    (old / "workspaces.yaml").write_text(  # the 0.1.0 format
        f"workspaces:\n- path: {(old / 'commands.yaml').resolve()}\n  trusted: true\n  last_used: 5\n"
        f"- path: {elsewhere}\n  trusted: false\n  last_used: 3\n"
    )

    assert comuta_registry.migrate_legacy_config(old, new)
    assert not old.exists() and (new / "commands.yaml").is_file()
    moved = comuta_registry.Registry(new / "trust.yaml", tmp_path / "state/recent.yaml")
    assert comuta_registry.migrate_registry(new / "workspaces.yaml", moved)
    assert moved.trusted((new / "commands.yaml").resolve()) is True
    assert moved.trusted(elsewhere) is False  # workspaces outside the folder are unchanged
    assert not comuta_registry.migrate_legacy_config(old, new)  # only once


def test_registry_file_is_split_into_trust_and_recent(tmp_path):
    old = tmp_path / "config/workspaces.yaml"
    old.parent.mkdir()
    old.write_text(
        "workspaces:\n"
        "- {path: /w/new.yaml, trusted: true, last_used: 200}\n"
        "- {path: /w/old.yaml, trusted: false, last_used: 100}\n"
        "- {path: /w/unasked.yaml, trusted: null, last_used: 50}\n"
    )
    reg = comuta_registry.Registry(tmp_path / "config/trust.yaml", tmp_path / "state/recent.yaml")

    assert comuta_registry.migrate_registry(old, reg)
    assert not old.exists()
    assert [(str(e.path), e.trusted, e.last_used) for e in reg.entries()] == [
        ("/w/new.yaml", True, 200), ("/w/old.yaml", False, 100), ("/w/unasked.yaml", None, 50)]
    assert "last_used" not in reg.trust_file.read_text()  # settings and state are apart
    assert "trusted" not in reg.recent_file.read_text()
    assert not comuta_registry.migrate_registry(old, reg)  # only once


def test_forget_drops_recent_entry_and_trust(registry):
    path = Path("/w/a.yaml")
    registry.set_trusted(path, True)
    registry.touch(path)
    registry.forget(path)
    assert registry.entries() == [] and registry.trusted(path) is None


def _cli_in(home: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, **{f"XDG_{k}_HOME": str(home / k.lower()) for k in ("CONFIG", "CACHE", "STATE", "DATA")}}
    return subprocess.run([sys.executable, "-m", "comuta", *args], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=60, env=env)


def test_check_without_starter_explains_instead_of_failing(tmp_path):
    out = _cli_in(tmp_path, "check")
    assert out.returncode == 0, out.stderr
    assert "No starter workspace" in out.stdout and "comuta setup" in out.stdout
    assert "shell:" in out.stdout and "window terminal:" in out.stdout


def test_setup_creates_starter_and_menu_entry_once(tmp_path):
    out = _cli_in(tmp_path, "setup")
    assert out.returncode == 0, out.stderr
    starter = tmp_path / "config/comuta/commands.yaml"
    assert starter.read_text() == cli_setup.starter_text()
    assert 'OK, workspace "My computer"' in _cli_in(tmp_path, "check").stdout
    assert "trust:             trusted" in _cli_in(tmp_path, "check").stdout
    if sys.platform != "darwin":
        desktop = (tmp_path / "data/applications/comuta.desktop").read_text()
        assert "Terminal=true" in desktop and "-m comuta" in desktop  # started as python -m comuta
        assert "Icon=comuta\n" in desktop
        icon = tmp_path / "data/icons/hicolor/scalable/apps/comuta.svg"
        assert icon.read_text() == cli_setup.icon_svg()

    starter.write_text("groups: [{name: Mine, buttons: [{name: A, cmd: 'true'}]}]")
    again = _cli_in(tmp_path, "setup")
    assert "kept" in again.stdout and "Mine" in starter.read_text()  # never overwrites


def test_menu_entry_starts_the_command_comuta_was_started_as(tmp_path, monkeypatch):
    exe = tmp_path / "my bin/comuta"
    exe.parent.mkdir()
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    monkeypatch.setattr(sys, "argv", [str(exe)])
    assert cli_setup.own_command() == [str(exe)]
    assert cli_setup.desktop_quote(str(exe)) == f'"{exe}"'
    monkeypatch.setattr(sys, "argv", ["/x/comuta/__main__.py"])
    assert cli_setup.own_command() == [sys.executable, "-m", "comuta"]


def test_purge_deletes_what_comuta_created_and_asks_first(tmp_path):
    assert _cli_in(tmp_path, "setup").returncode == 0
    (tmp_path / "cache/comuta").mkdir(parents=True)
    created = [tmp_path / "config/comuta", tmp_path / "state/comuta", tmp_path / "cache/comuta"]
    if sys.platform != "darwin":
        created.append(tmp_path / "data/applications/comuta.desktop")
        created.append(tmp_path / "data/icons/hicolor/scalable/apps/comuta.svg")
    assert all(p.exists() for p in created)

    refused = _cli_in(tmp_path, "purge")  # no terminal to confirm on
    assert refused.returncode != 0 and "--yes" in refused.stderr
    assert all(p.exists() for p in created)

    out = _cli_in(tmp_path, "purge", "--yes")
    assert out.returncode == 0, out.stderr
    assert not any(p.exists() for p in created)
    assert "Nothing to delete" in _cli_in(tmp_path, "purge", "--yes").stdout


@pytest.mark.skipif(sys.platform == "darwin", reason="the menu entry and icon are Linux only")
def test_setup_gives_a_0_2_0_menu_entry_the_icon_and_keeps_the_icon_current(tmp_path):
    entry = tmp_path / "data/applications/comuta.desktop"
    entry.parent.mkdir(parents=True)
    entry.write_text("[Desktop Entry]\nName=comuta\nExec=comuta\nIcon=utilities-terminal\n")
    icon = tmp_path / "data/icons/hicolor/scalable/apps/comuta.svg"
    icon.parent.mkdir(parents=True)
    icon.write_text("<svg>old</svg>")
    out = _cli_in(tmp_path, "setup")
    assert "now with the comuta icon" in out.stdout and "icon:              updated" in out.stdout
    assert entry.read_text() == "[Desktop Entry]\nName=comuta\nExec=comuta\nIcon=comuta\n"
    assert icon.read_text() == cli_setup.icon_svg()

    entry.write_text("[Desktop Entry]\nName=my comuta\nIcon=utilities-terminal\n")  # the user's own
    _cli_in(tmp_path, "setup")
    assert "Icon=utilities-terminal" in entry.read_text()


def test_icon_ships_with_the_package():
    svg = cli_setup.icon_svg()
    assert svg.startswith("<svg") and 'viewBox="0 0 128 128"' in svg


def test_starter_ships_with_the_package_for_each_system():
    linux, mac = cli_setup.starter_text(mac=False), cli_setup.starter_text(mac=True)
    assert "name: My computer" in linux and "name: My computer" in mac
    assert "journalctl" in linux and "journalctl" not in mac
    assert "log stream" in mac and "log stream" not in linux
    assert cli_setup.starter_text() == (mac if sys.platform == "darwin" else linux)


def test_old_workspace_file_name_still_names_the_workspace(tmp_path):
    assert comuta_config.workspace_name(tmp_path / "proj/cmdpanel.yaml") == "proj"


def test_prompt_lists_every_key_and_mode_and_fills_every_placeholder(monkeypatch):
    monkeypatch.setattr(terminals, "os_label", lambda: "TestOS 1.0 (Linux)")
    text = cli_prompt.prompt_text()
    assert "TestOS 1.0 (Linux)" in text and comuta_config.MODES[0] in text
    for keys in comuta_config.LEVELS.values():
        for key in keys:
            assert f"`{key}`" in text, key
    for mode in comuta_config.MODES:
        assert f"`{mode}`" in text, mode
    assert not re.findall(r"\{\w+\}", text), "unfilled placeholder"


def test_prompt_example_is_a_valid_workspace(tmp_path):
    example = re.search(r"```yaml\n(.*?)```", cli_prompt.prompt_text(), re.S).group(1)
    path = tmp_path / "comuta.yaml"
    path.write_text(example)
    config, problems = comuta_config.check_config(path)
    assert config is not None and not problems, [str(p) for p in problems]
    assert {c.mode for c in config.commands} >= {"terminal", "background"}


def test_prompt_command_prints_the_guide(tmp_path):
    out = _cli_in(tmp_path, "prompt")
    assert out.returncode == 0 and out.stdout.startswith("# Writing a comuta workspace")
    assert "comuta check FILE" in out.stdout
