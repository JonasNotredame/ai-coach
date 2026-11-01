# Contributing and permissions

Repository access is by the owner's permission. No general-purpose software
license has been selected for ai-coach. Access to the repository is not an
automatic grant to republish it or commercially redistribute a clean package.
Do not claim this project is MIT-licensed or generally licensed open source.

## Pull requests, not direct changes to main

Use a feature branch and open a pull request. Keep changes focused, describe
the intended behavior and run the relevant synthetic tests. Do not commit real
athlete fixtures, account details, credentials, private backups or media.

The owner must enforce the workflow in GitHub settings; this document alone
does not block pushes:

- Grant the minimum repository role needed. For in-repository feature branches,
  collaborators normally need Write, not Maintain/Admin.
- Protect `main` with a ruleset/branch protection requiring pull requests and
  review, preventing force pushes/deletion, and limiting bypass permissions.
- Configure review requirements and any actual required CI checks deliberately.
  This repository currently provides a local test command, not a configured
  required CI check.
- Check GitHub plan support: private-repository protection/ruleset availability
  varies by plan. If enforcement is unavailable, do not promise Write access
  cannot push to main. Use read access plus a permitted fork/PR workflow where
  supported, or another permission arrangement verified by the owner.

Inviting collaborators needs their GitHub usernames. Adding users, changing
roles/protection, publishing source or pushing commits are separate owner actions;
installing or packaging the skill does none of them.

## Third-party boundaries

OpenGym is a separate AGPL-3.0 upstream project; use its official release and
keep its license/NOTICE. This package contains our connector, not the OpenGym
application source or images. OpenGym exercise media has separate restrictions,
including no use as AI input. Do not bundle videos, GIFs or screenshots of those
assets into ai-coach distributions, test fixtures or AI context.

The public exercise-name cache is downloaded privately from the pinned upstream
catalogue with source/license notice metadata. It is not included in the skill
package. Python dependencies retain their own licenses; they are installed
separately, not vendored into the archive.

## Local validation

From the skill folder:

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -m unittest discover -s tests -v
```

Mocked tests cover source distinctions, versioned private saves, routine
approval/CAS/reconciliation and history preservation. A passing test suite does
not prove coaching safety or that the agent obeys approval instructions.
