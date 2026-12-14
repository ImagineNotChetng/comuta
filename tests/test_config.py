"""Workspace files, the workspace registry and the command line."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import comuta
import comuta.app as cp

REPO = Path(__file__).resolve().parent.parent
EXAMPLES = sorted((REPO / "examples").glob("*.yaml"))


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
    config = cp.load_config(path)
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
    with pytest.raises(cp.ConfigError, match=message):
        cp.load_config(workspace(text))


def test_workspace_name_falls_back_to_folder_or_file_name(tmp_path):
    assert cp.workspace_name(tmp_path / "proj/comuta.yaml") == "proj"
    assert cp.workspace_name(tmp_path / "proj/tools.yaml") == "tools"
    assert cp.workspace_name(tmp_path / "proj/tools.yaml", "Named") == "Named"


def test_probe_workspace_recognises_only_comuta_files(wsroot):
    assert cp.probe_workspace(wsroot / "alpha/comuta.yaml") == "Alpha"
    assert cp.probe_workspace(wsroot / "beta/deep/tools.yaml") == "tools"
    assert cp.probe_workspace(wsroot / "other/notes.yaml") is None
    assert cp.probe_workspace(wsroot / "missing.yaml") is None


def test_registry_remembers_trust_and_orders_by_last_use(tmp_path):
    reg = cp.Registry(tmp_path / "reg.yaml")
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    assert not reg.exists() and reg.trusted(a) is None
    reg.set_trusted(a, True)
    reg.set_trusted(b, False)
    reg.touch(b)
    assert reg.exists()
    assert reg.trusted(a) is True and reg.trusted(b) is False
    assert [e.path for e in reg.entries()] == [b, a]
    reg.forget(b)
    assert [e.path for e in cp.Registry(tmp_path / "reg.yaml").entries()] == [a]


def test_registry_ignores_a_broken_file(tmp_path):
    (tmp_path / "reg.yaml").write_text("workspaces: [unclosed")
    assert cp.Registry(tmp_path / "reg.yaml").entries() == []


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
    reg = cp.Registry(old / "workspaces.yaml")
    reg.set_trusted((old / "commands.yaml").resolve(), True)
    reg.set_trusted(elsewhere, False)

    assert cp.migrate_legacy_config(old, new)
    assert not old.exists() and (new / "commands.yaml").is_file()
    moved = cp.Registry(new / "workspaces.yaml")
    assert moved.trusted((new / "commands.yaml").resolve()) is True
    assert moved.trusted(elsewhere) is False  # workspaces outside the folder are unchanged
    assert not cp.migrate_legacy_config(old, new)  # only once


def test_old_workspace_file_name_still_names_the_workspace(tmp_path):
    assert cp.workspace_name(tmp_path / "proj/cmdpanel.yaml") == "proj"
