#!/usr/bin/env bash
# Prepare a comuta release: set the version, date the changelog, commit and tag.
# Nothing is pushed. Pushing the tag starts the release workflow on GitHub.
#
#   scripts/release.sh 0.2.0          prepare v0.2.0
#   scripts/release.sh 0.4.0b1        prepare a pre-release (a1, b1, rc1: PEP 440)
#   scripts/release.sh 0.4.0          the final release also lists the notes of 0.4.0b1, ...
#
# See docs/releasing.md.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION_FILE="src/comuta/__init__.py"
REPO_URL="https://github.com/musaburak/comuta"

die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }
say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }

case "${1:-}" in
    -h|--help|"") sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
esac
VERSION="$1"
# PEP 440, so that the version reads the same in comuta --version, the tag and on PyPI.
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+((a|b|rc)[0-9]+)?$ ]] \
    || die "'$VERSION' is not a version like 1.2.3, or 1.2.3a1 / 1.2.3b1 / 1.2.3rc1 for a pre-release"

cd "$ROOT"
[ -z "$(git status --porcelain)" ] || die "the working tree has uncommitted changes"
[ "$(git branch --show-current)" = "main" ] || die "releases are made from the main branch"
git rev-parse -q --verify "refs/tags/v$VERSION" >/dev/null && die "tag v$VERSION already exists"

CURRENT=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$VERSION_FILE")
say "Current version: $CURRENT -> new version: $VERSION"

python3 - "$VERSION" "$REPO_URL" <<'PY'
import datetime, re, sys
version, url = sys.argv[1], sys.argv[2]

# Check and prepare everything first, write files only at the end.
log_file = "CHANGELOG.md"
log = open(log_file).read()
SECTION = r"^## \[{}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)"
PRE_RELEASE = re.compile(r"(a|b|rc)\d+$")
ORDER = ["Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"]


def merge(parts):
    """Join changelog sections into one, with one list per heading (Added, Changed, ...)."""
    intro, lists = [], {}
    for part in parts:
        chunks = re.split(r"^### +(.+?)[ \t]*$", part, flags=re.M)
        if chunks[0].strip():
            intro.append(chunks[0].strip())
        for heading, body in zip(chunks[1::2], chunks[2::2]):
            if body.strip():
                lists.setdefault(heading, []).append(body.strip())
    headings = sorted(lists, key=lambda h: ORDER.index(h) if h in ORDER else len(ORDER))
    return "\n\n".join(intro + [f"### {h}\n" + "\n".join(lists[h]) for h in headings])


match = re.search(SECTION.format("Unreleased"), log, re.M | re.S)
if not match:
    sys.exit("error: CHANGELOG.md has no [Unreleased] section")
notes = match.group(1).strip()
# A final release (0.4.0) also describes its pre-releases (0.4.0b1, 0.4.0b2), so that its notes
# list everything since the last final release. The pre-release sections stay as they are.
pre_releases = []
if not PRE_RELEASE.search(version):
    pre_releases = re.findall(rf"^## \[({re.escape(version)}(?:a|b|rc)\d+)\]", log, re.M)[::-1]
if pre_releases:
    parts = [re.search(SECTION.format(re.escape(p)), log, re.M | re.S).group(1) for p in pre_releases]
    notes = merge(parts + [notes])
    print(f"Including the notes of {', '.join(pre_releases)} in {version}")
if not notes:
    sys.exit("error: CHANGELOG.md has nothing under [Unreleased]; describe the changes first")
today = datetime.date.today().isoformat()
log = log[: match.start()] + f"## [Unreleased]\n\n## [{version}] - {today}\n\n{notes}\n\n" + log[match.end():]

# Link references at the bottom: [Unreleased] compares with the new tag, a final release with
# the previous final release, a pre-release with the version before it.
log = re.sub(r"^\[[^\]]+\]: .*\n?", "", log, flags=re.M).rstrip() + "\n\n"
versions = re.findall(r"^## \[(\d[^\]]*)\]", log, re.M)
links = [f"[Unreleased]: {url}/compare/v{version}...HEAD"]
for i, v in enumerate(versions):
    older = versions[i + 1 :]
    if not PRE_RELEASE.search(v):
        older = [o for o in older if not PRE_RELEASE.search(o)]
    links.append(f"[{v}]: {url}/compare/v{older[0]}...v{v}" if older else f"[{v}]: {url}/releases/tag/v{v}")
log += "\n".join(links) + "\n"

version_file = "src/comuta/__init__.py"
app, n = re.subn(r'^__version__ = ".*"$', f'__version__ = "{version}"', open(version_file).read(), count=1, flags=re.M)
if n != 1:
    sys.exit("error: __version__ not found in " + version_file)

open(log_file, "w").write(log)
open(version_file, "w").write(app)
PY

git add "$VERSION_FILE" CHANGELOG.md
git commit -q -m "chore(release): $VERSION"
git tag -a "v$VERSION" -m "comuta v$VERSION"
say "Created commit and tag v$VERSION:"
git --no-pager log -1 --stat --format='  %h %s'
cat <<MSG

Check the changes, then push main and wait for its CI run (it is the
only one that tests this commit on macOS):

    git push origin main
    gh run watch

Then publish:

    git push origin v$VERSION

To undo before pushing:

    git tag -d v$VERSION && git reset --hard HEAD~1
MSG
