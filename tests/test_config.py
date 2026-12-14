"""Workspace files, the workspace registry and the command line."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import comuta
from comuta.cli import setup as cli_setup
from comuta import config as comuta_config
from comuta import registry as comuta_registry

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
    ],
)
def test_load_config_rejects_invalid_files(workspace, text, message):
    with pytest.raises(comuta_config.ConfigError, match=message):
        comuta_config.load_config(workspace(text))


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


def test_version_flag():
    out = _cli("--version")
    assert out.returncode == 0 and out.stdout.strip() == f"comuta {comuta.__version__}"


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.name)
def test_examples_are_valid(example):
    out = _cli("--check", str(example))
    assert out.returncode == 0, out.stdout + out.stderr
    assert ": OK, workspace" in out.stdout


def test_check_reports_errors(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("groups: [{name: G, buttons: [{name: A}]}]")
    out = _cli("--check", str(bad))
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
    return subprocess.run([sys.executable, "-m", "comuta", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60, env=env)


def test_check_without_starter_explains_instead_of_failing(tmp_path):
    out = _cli_in(tmp_path, "--check")
    assert out.returncode == 0, out.stderr
    assert "No starter workspace" in out.stdout and "comuta --setup" in out.stdout
    assert "shell:" in out.stdout and "window terminal:" in out.stdout


def test_setup_creates_starter_and_menu_entry_once(tmp_path):
    out = _cli_in(tmp_path, "--setup")
    assert out.returncode == 0, out.stderr
    starter = tmp_path / "config/comuta/commands.yaml"
    assert starter.read_text() == cli_setup.starter_text()
    assert 'OK, workspace "My computer"' in _cli_in(tmp_path, "--check").stdout
    assert "trust:             trusted" in _cli_in(tmp_path, "--check").stdout
    if sys.platform != "darwin":
        desktop = (tmp_path / "data/applications/comuta.desktop").read_text()
        assert "Terminal=true" in desktop and "-m comuta" in desktop  # started as python -m comuta

    starter.write_text("groups: [{name: Mine, buttons: [{name: A, cmd: 'true'}]}]")
    again = _cli_in(tmp_path, "--setup")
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
    assert _cli_in(tmp_path, "--setup").returncode == 0
    (tmp_path / "cache/comuta").mkdir(parents=True)
    created = [tmp_path / "config/comuta", tmp_path / "state/comuta", tmp_path / "cache/comuta"]
    if sys.platform != "darwin":
        created.append(tmp_path / "data/applications/comuta.desktop")
    assert all(p.exists() for p in created)

    refused = _cli_in(tmp_path, "--purge")  # no terminal to confirm on
    assert refused.returncode != 0 and "--yes" in refused.stderr
    assert all(p.exists() for p in created)

    out = _cli_in(tmp_path, "--purge", "--yes")
    assert out.returncode == 0, out.stderr
    assert not any(p.exists() for p in created)
    assert "Nothing to delete" in _cli_in(tmp_path, "--purge", "--yes").stdout


def test_starter_ships_with_the_package_for_each_system():
    linux, mac = cli_setup.starter_text(mac=False), cli_setup.starter_text(mac=True)
    assert "name: My computer" in linux and "name: My computer" in mac
    assert "journalctl" in linux and "journalctl" not in mac
    assert "log stream" in mac and "log stream" not in linux
    assert cli_setup.starter_text() == (mac if sys.platform == "darwin" else linux)


def test_old_workspace_file_name_still_names_the_workspace(tmp_path):
    assert comuta_config.workspace_name(tmp_path / "proj/cmdpanel.yaml") == "proj"
