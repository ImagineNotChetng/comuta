# Releasing

This page is for maintainers. It describes how versions are numbered and how a
release is published.

## Versions

comuta uses [Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

| Change | Example | Bump |
|---|---|---|
| Bug fix, no change in behaviour you rely on | a crash fix | PATCH: 0.1.0 → 0.1.1 |
| New feature, old workspace files keep working | a new button option | MINOR: 0.1.1 → 0.2.0 |
| Workspace files or keys must change | renaming a field | MAJOR: 1.4.0 → 2.0.0 |

While the version starts with `0.`, the workspace format may still change in a
MINOR release. Such changes are listed under **Changed** in the changelog with
what users must do. `1.0.0` marks a stable format.

Pre-releases add a [PEP 440](https://peps.python.org/pep-0440/#pre-releases)
suffix: `a1` (alpha), `b1` (beta) or `rc1` (release candidate), for example
`0.4.0b1`. They are marked as pre-releases on GitHub and PyPI. pip, pipx and
uv do not install them unless asked: `pip install --pre comuta` or
`pip install comuta==0.4.0b1`. A plain `pip install --upgrade comuta` stays
on the latest stable release.

The version is defined in one place: `__version__` in `src/comuta/__init__.py`.
`comuta --version` and the package metadata read it from there.

## The changelog

Every pull request with a user-visible change adds a line under `## [Unreleased]`
in [CHANGELOG.md](../CHANGELOG.md), in one of the sections `Added`, `Changed`,
`Deprecated`, `Removed`, `Fixed` or `Security`
([Keep a Changelog](https://keepachangelog.com/en/1.1.0/)). At release time,
that text becomes the release notes.

## Publishing a release

1. Make sure `main` is up to date, CI is green and `[Unreleased]` describes
   everything in the release.

2. Prepare the release. This sets `__version__`, moves the `[Unreleased]`
   entries under the new version with today's date, updates the links at the
   bottom of the changelog, and creates a commit and a tag. Nothing is pushed.

   ```bash
   scripts/release.sh 0.2.0
   ```

3. Check the commit (`git show`). Push the branch first:

   ```bash
   git push origin main
   ```

   Wait for its CI run (`gh run watch`). It is the only one that runs the macOS
   tests for this commit; if no macOS runner was free, rerun that job
   (`gh run rerun RUN_ID --failed`) or accept that macOS was not tested.

4. Push the tag:

   ```bash
   git push origin v0.2.0
   ```

Pushing the tag starts the [release workflow](../.github/workflows/release.yml):

1. It runs the test suite on Linux, the lint and the install script checks.
   The macOS tests are left out: they already ran when the release commit was
   pushed to `main` (step 3), and a busy macOS runner pool must not hold up
   the release.
2. It checks that the tag matches `__version__`.
3. It points the relative links and images of the README at GitHub, at the
   release tag, so they work on the PyPI page. This happens only in the
   workflow's own checkout; the README in the repository is not changed.
4. It builds the wheel and the source archive and checks them with
   `twine check`.
5. It creates a GitHub release with the changelog section as release notes and
   the two files attached.
6. If enabled, it publishes the package to PyPI.

Follow it in the **Actions** tab of the repository.

## Undoing

Before pushing, undo the release commit and tag with:

```bash
git tag -d v0.2.0 && git reset --hard HEAD~1
```

If the workflow failed after pushing, fix the problem on `main`, delete the tag
on GitHub and locally, and release again:

```bash
git push origin :refs/tags/v0.2.0 && git tag -d v0.2.0
```

Never reuse a version number that reached PyPI. Publish the next PATCH version
instead.

## Publishing to PyPI

The workflow publishes to [PyPI](https://pypi.org/), so users can run
`pipx install comuta` or `uv tool install comuta`. It uses
[Trusted Publishing](https://docs.pypi.org/trusted-publishers/), so no API token
is stored. It is off until it is set up, once:

1. Create a PyPI account and turn on two-factor authentication.
2. On PyPI, go to **Your account → Publishing** and add a pending publisher on
   the GitHub tab:

   | Field | Value |
   |---|---|
   | PyPI Project Name | `comuta` |
   | Owner | `musaburak` (the GitHub user, not a display name) |
   | Repository name | `comuta` |
   | Workflow name | `release.yml` |
   | Environment name | `pypi` |

3. On GitHub, go to **Settings → Environments** and create an environment named
   `pypi`. Optionally require your approval for it.
4. On GitHub, go to **Settings → Secrets and variables → Actions → Variables**
   and add the repository variable `PUBLISH_TO_PYPI` with the value `true`.

The next release is then published to PyPI too. The screenshots on the PyPI
page load from GitHub, so they show only while the repository is public.
