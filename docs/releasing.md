# Releasing

This page is for maintainers. It describes how versions are numbered and how a
release is published.

## Versions

cmdpanel uses [Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

| Change | Example | Bump |
|---|---|---|
| Bug fix, no change in behaviour you rely on | a crash fix | PATCH: 0.1.0 → 0.1.1 |
| New feature, old workspace files keep working | a new button option | MINOR: 0.1.1 → 0.2.0 |
| Workspace files or keys must change | renaming a field | MAJOR: 1.4.0 → 2.0.0 |

While the version starts with `0.`, the workspace format may still change in a
MINOR release. Such changes are listed under **Changed** in the changelog with
what users must do. `1.0.0` marks a stable format.

Pre-releases add a suffix, for example `0.2.0-rc.1`. They are marked as
pre-releases on GitHub.

The version is defined in one place: `__version__` in `src/cmdpanel/app.py`.
`cmdpanel --version` and the package metadata read it from there.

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

3. Check the commit (`git show`). Then push the branch and the tag:

   ```bash
   git push origin main v0.2.0
   ```

Pushing the tag starts the [release workflow](../.github/workflows/release.yml):

1. It runs the full test suite.
2. It checks that the tag matches `__version__`.
3. It builds the wheel and the source archive.
4. It creates a GitHub release with the changelog section as release notes and
   the two files attached.
5. If enabled, it publishes the package to PyPI.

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

## Publishing to PyPI (optional, off for now)

The workflow can also publish to [PyPI](https://pypi.org/), so users can run
`uv tool install cmdpanel` or `pipx install cmdpanel`. It uses
[Trusted Publishing](https://docs.pypi.org/trusted-publishers/), so no API token
is stored. To turn it on, once:

1. Make sure the final project name is free on PyPI. Once published, a name
   stays taken.
2. On PyPI, go to **Your projects → Publishing → Add a new pending publisher**
   and enter: owner `musaburak`, repository `cmdpanel`, workflow `release.yml`,
   environment `pypi`.
3. On GitHub, go to **Settings → Environments** and create an environment named
   `pypi`. Optionally require your approval for it.
4. On GitHub, go to **Settings → Secrets and variables → Actions → Variables**
   and add the repository variable `PUBLISH_TO_PYPI` with the value `true`.

The next release is then published to PyPI too.
