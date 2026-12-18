"""scripts/release.sh, run in a throwaway git repository."""
from __future__ import annotations

import datetime
import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "release.sh"
URL = "https://github.com/musaburak/comuta"
TODAY = datetime.date.today().isoformat()
GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
           "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

CHANGELOG = f"""\
# Changelog

## [Unreleased]

### Fixed
- A fix after the second beta.

## [0.4.0b2] - 2026-12-16

### Changed
- A change in the second beta.

### Fixed
- A fix in the second beta.

## [0.4.0b1] - 2026-12-15

### Added
- A feature in the first beta.

### Changed
- A change in the first beta.

## [0.3.1] - 2026-12-14

### Fixed
- An old fix.

[Unreleased]: {URL}/compare/v0.4.0b2...HEAD
[0.4.0b2]: {URL}/compare/v0.4.0b1...v0.4.0b2
[0.4.0b1]: {URL}/compare/v0.3.1...v0.4.0b1
[0.3.1]: {URL}/releases/tag/v0.3.1
"""

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts" / "release.sh")
    (tmp_path / "src" / "comuta").mkdir(parents=True)
    (tmp_path / "src" / "comuta" / "__init__.py").write_text('__version__ = "0.4.0b2"\n')
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "initial")
    return tmp_path


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, check=True, capture_output=True, text=True).stdout


def release(repo: Path, version: str) -> subprocess.CompletedProcess:
    cmd = ["bash", "scripts/release.sh", version]
    return subprocess.run(cmd, cwd=repo, env=GIT_ENV, capture_output=True, text=True)


def section(log: str, version: str) -> str:
    start = log.index(f"## [{version}]")
    end = log.index("\n## [", start + 1)
    return log[start:end].strip()


def test_final_release_collects_its_pre_releases(repo):
    result = release(repo, "0.4.0")
    assert result.returncode == 0, result.stderr
    assert "0.4.0b1, 0.4.0b2" in result.stdout
    log = (repo / "CHANGELOG.md").read_text()
    assert section(log, "0.4.0") == textwrap.dedent(f"""\
        ## [0.4.0] - {TODAY}

        ### Added
        - A feature in the first beta.

        ### Changed
        - A change in the first beta.
        - A change in the second beta.

        ### Fixed
        - A fix in the second beta.
        - A fix after the second beta.""")
    # The pre-release sections stay, and [Unreleased] is empty.
    assert "## [Unreleased]\n\n## [0.4.0]" in log
    assert section(log, "0.4.0b2").endswith("- A fix in the second beta.")
    assert f"[0.4.0]: {URL}/compare/v0.3.1...v0.4.0\n" in log
    assert f"[0.4.0b2]: {URL}/compare/v0.4.0b1...v0.4.0b2\n" in log
    assert f"[Unreleased]: {URL}/compare/v0.4.0...HEAD\n" in log
    assert git(repo, "tag", "--list") == "v0.4.0\n"
    assert '__version__ = "0.4.0"' in (repo / "src" / "comuta" / "__init__.py").read_text()


def test_final_release_with_empty_unreleased(repo):
    log = (repo / "CHANGELOG.md").read_text().replace("### Fixed\n- A fix after the second beta.\n\n", "", 1)
    (repo / "CHANGELOG.md").write_text(log)
    git(repo, "commit", "-q", "-am", "empty unreleased")
    result = release(repo, "0.4.0")
    assert result.returncode == 0, result.stderr
    notes = section((repo / "CHANGELOG.md").read_text(), "0.4.0")
    assert "- A fix in the second beta." in notes
    assert "after the second beta" not in notes


def test_pre_release_takes_only_unreleased(repo):
    result = release(repo, "0.4.0rc1")
    assert result.returncode == 0, result.stderr
    log = (repo / "CHANGELOG.md").read_text()
    assert section(log, "0.4.0rc1") == f"## [0.4.0rc1] - {TODAY}\n\n### Fixed\n- A fix after the second beta."
    assert f"[0.4.0rc1]: {URL}/compare/v0.4.0b2...v0.4.0rc1\n" in log


def test_release_without_notes_stops(repo):
    log = CHANGELOG.replace("### Fixed\n- A fix after the second beta.\n\n", "", 1)
    (repo / "CHANGELOG.md").write_text(log)
    git(repo, "commit", "-q", "-am", "empty unreleased")
    result = release(repo, "0.4.1")
    assert result.returncode != 0
    assert "nothing under [Unreleased]" in result.stderr
    assert git(repo, "tag", "--list") == ""
