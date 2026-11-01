# Existing personal checkout: migration and cleanup

New users do not need migration. Follow the [README](../README.md) onboarding.
Use this guide only for legacy credentials/profile/plan files in an existing
checkout, with the athlete's explicit permission. Do not inspect or send `.env`
contents to the AI.

From the skill folder, with its private runtime installed:

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
"$PYTHON" scripts/migrate.py --source /OLD/CHECKOUT --dry-run
# Only after this athlete acknowledged training/wellness sharing with the serving AI:
"$PYTHON" scripts/migrate.py --source /OLD/CHECKOUT --acknowledge-ai-sharing
```

Private data defaults to `~/.ai-coach/`. Migration preserves source files and
archives the exact bytes, including legacy plan meaning. It does not generate
a plan or mark one completed. Identical destinations are retained; different
destinations are never overwritten. Conflicting copies go into the private
import archive and the command exits nonzero. Reconcile privately, not by
deleting either side.

Useful imported facts awaiting confirmation live in `profile-candidates.json`,
separate from confirmed profile facts. Its English field names do not change
the athlete's original text or establish confirmation. The coach reconfirms
legacy goals, dates, availability and limitations conversationally.

## Explicit source cleanup only

The following removes specific source files only after verifying matching
private copies and archives. It refuses conflicting destinations:

```bash
"$PYTHON" scripts/migrate.py --source /OLD/CHECKOUT --clean-source
"$PYTHON" scripts/private.py tidy --reason "Requested cleanup; preserve useful facts privately"
```

`tidy` normalizes current-schema profile fields and reduces the active credential
file to required Intervals keys, preserving prior files in versions. Useful old
facts remain unconfirmed candidates; old weekday prescriptions and fitness
labels do not become active constraints. The plan is untouched.

This is not routine maintenance and not a side effect of advice/reporting.
Never delete private versions, imports, gym history or recovery backups as
"general cleanup".

## Git history is separate

Moving ignored files or cleaning their current copies does not sanitize earlier
commits. This repository originated as a personal project; its older history
has not been certified free of private data. For sharing, use
`scripts/package.py` to export reviewed current public files without `.git`.
A history rewrite, force push or credential rotation needs a separate,
explicitly authorized task.
