#!/usr/bin/env python3
"""Make README.md work on PyPI: point relative links and images at GitHub.

PyPI shows the README of the package, but cannot follow links to other files
of the repository. The release workflow runs this on its own checkout just
before building, so the README in the repository keeps its relative links.
Links point at the release tag, so each PyPI release shows its own docs.

    scripts/pypi_readme.py TAG OWNER/REPO [FILE]
    scripts/pypi_readme.py v0.1.0 musaburak/comuta
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

IMAGE = (".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp")
# Markdown links/images `](target)` and HTML `src="target"` / `href="target"`.
LINK = re.compile(r'(?P<pre>\]\(|(?:src|href)=")(?P<target>[^)"\s]+)')


def absolute(target: str, tag: str, repo: str, root: Path) -> str:
    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):  # http:, https:, mailto: ...
        return target
    if target.startswith("#"):
        return f"https://github.com/{repo}/blob/{tag}/README.md{target}"
    path, _, fragment = target.partition("#")
    fragment = f"#{fragment}" if fragment else ""
    if path.lower().endswith(IMAGE):
        return f"https://raw.githubusercontent.com/{repo}/{tag}/{path}"
    kind = "tree" if path.endswith("/") or (root / path).is_dir() else "blob"
    return f"https://github.com/{repo}/{kind}/{tag}/{path.rstrip('/')}{fragment}"


def main() -> None:
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    tag, repo = sys.argv[1], sys.argv[2]
    readme = Path(sys.argv[3] if len(sys.argv) == 4 else "README.md")
    text = readme.read_text()
    new = LINK.sub(lambda m: m["pre"] + absolute(m["target"], tag, repo, readme.parent), text)
    readme.write_text(new)
    changed = sum(a != b for a, b in zip(LINK.findall(text), LINK.findall(new), strict=False))
    print(f"{readme}: {changed} links now point at {repo}@{tag}")


if __name__ == "__main__":
    main()
