# Security policy

## Supported versions

Fixes go into the latest release. Pre-releases (such as `0.4.0b1`) are fixed by
the next pre-release or the final release.

| Version | Supported |
|---|---|
| latest release (0.3.x) | yes |
| latest pre-release | yes |
| older versions | no, please upgrade |

## Reporting a vulnerability

Please do not open a public issue for a security problem.

Report it privately on GitHub: open the
[Security tab](https://github.com/musaburak/comuta/security) and choose
**Report a vulnerability**. Only the maintainer can see the report.

Include the comuta version (`comuta --version`), your system and terminal, and
the steps or the workspace file that show the problem. Leave out passwords,
tokens, internal hostnames and other private details; a small made-up workspace
that shows the problem is enough.

comuta is a spare-time project. I aim to answer within a week, but it may
take longer. Once a fix is released, the advisory is published, and you are
credited in it if you like.

## What counts as a security problem

comuta runs the commands written in workspace files, as the user who started it.
Running a command from a workspace you chose to trust is how comuta works, not a
vulnerability. Trust is remembered per file, so later changes to a trusted file
are trusted too (see [Trust and restricted mode](docs/workspaces.md#trust-and-restricted-mode)).

These are in scope, for example:

- a workspace that is not trusted, or opened in restricted mode, runs a
  command or a `status:` check without your confirmation;
- comuta writes files that other users can read or change, or reads its
  settings from a place other users can write to;
- output, logs or the AI prompt (`comuta prompt`) expose secrets that the
  workspace did not print itself.
