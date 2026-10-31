# ai-coach

A shareable agent skill for evidence-aware cycling and strength coaching.
The **calling AI agent** does the reasoning; Python scripts only retrieve,
store and structurally validate data. No script calls a local or hosted model.
Intervals.icu is **read-only**. Structural checks do not establish
physiological safety or guarantee coaching quality.

## Install and discover

Requires Python 3.10+ on macOS/Linux and a shell-capable skill-aware agent.
From this directory:

```bash
DATA_DIR="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}"
mkdir -p "$DATA_DIR"
chmod 700 "$DATA_DIR"
python3 -m venv "$DATA_DIR/venv"
PYTHON="$DATA_DIR/venv/bin/python"
"$PYTHON" -m pip install -r requirements.txt
```

This folder is the standalone skill: `SKILL.md`, `scripts/`, `references/`,
anonymous templates and documentation. GitHub Copilot CLI and Claude Code
support this `SKILL.md` format; place a **clean copy** in their documented skill
directory (for example, `~/.copilot/skills/ai-coach/` or
`~/.claude/skills/ai-coach/`) if you choose to install globally, then create its
Python environment. Other agents need equivalent skill discovery plus shell
execution; chat-only agents cannot run these scripts. No global installation,
symlink, background service or account registration is performed automatically.
For Copilot, `~/.copilot/skills/ai-coach/SKILL.md` makes the skill available
across repositories for this user; it is not limited to this checkout.
An already-running session may need a new session to refresh discovery.

The project contains instructions, source, anonymous templates and tests only;
private data and the Python environment belong outside it. To install a skill
without repository metadata, copy **only**
`SKILL.md`, `README.md`, `requirements.txt`, `.env.example`,
`profile.example.yaml`, `scripts/*.py`, `references/*.md` and `docs/design.md`.
Include `tests/*.py` and `evals/evals.json` if you want the validation suite too.
Never include `.env`, `profile.yaml`, `plan.json`, private archives, logs or venv.
Invoke `ai-coach` using the agent's skill selector, or ask for a cycling/strength
training report, onboarding, or an upcoming plan. The agent reads `SKILL.md`
and loads focused references on demand.

## Private setup and migration

Private data defaults to `~/.ai-coach/`; override with `AI_COACH_DATA_DIR`.
It holds credentials (`.env`), confirmed profile (`profile.yaml`), local plan
(`plan.json`), compact record (`record.json`), acknowledgment (`consent.json`),
version snapshots and lossless import archives. Do not put these in the skill
folder. Credentials can also come from environment variables.
Useful imported facts awaiting confirmation live in `profile-candidates.json`,
separate from confirmed profile facts. Its English keys do not alter the athlete's
original text or imply confirmation.

For a new athlete, create the private directory with owner-only permissions,
copy `.env.example` there and fill credentials privately. Use conversational
onboarding for the profile; the anonymous template is a shape, not a required
manual questionnaire. Do not send `.env` or API keys to the agent.

For an existing personal checkout, inspect and then copy its legacy files:

```bash
"$PYTHON" scripts/migrate.py --source /OLD/CHECKOUT --dry-run
# Only when the athlete has explicitly agreed to relevant training/wellness
# being provided to the serving AI:
"$PYTHON" scripts/migrate.py --source /OLD/CHECKOUT --acknowledge-ai-sharing
```

Migration normally keeps source files and archives the exact bytes, including
legacy plan meaning. It never labels plans completed or generates a new plan.
An identical destination is retained; a different destination is never
overwritten. Conflicting source copies go into the private import archive,
the command reports conflicts and exits nonzero. Reconcile those privately
before continuing; do not erase history to resolve a conflict.

For **explicitly requested** cleanup, add `--clean-source`. It removes source
files only after verifying exact matching private copies and archives, and never
when a destination conflicts. Then normalize useful private facts without
inventing confirmations or changing the plan:

```bash
"$PYTHON" scripts/migrate.py --source /OLD/CHECKOUT --clean-source
"$PYTHON" scripts/private.py tidy --reason "Requested cleanup; preserve useful facts privately"
```

The normalized active profile holds only current-schema facts. Old goals, dates,
notes and available-day counts remain unconfirmed candidates; obsolete weekday
prescriptions and fitness labels are excluded. Original bytes remain recoverable
in private imports/versions. `tidy` strips unrelated environment keys from the
active credential file and preserves the prior file in versions.

Gitignore prevents accidental additions, not disclosure from previously tracked
history. Share only the clean allowlist above. Migration without the explicit
cleanup flag does not imply permission to delete sources.

## Privacy and usage

The serving AI may be hosted: relevant training/wellness and confirmed profile
facts are supplied in the conversation after explicit acknowledgment.
Local storage and gitignore **do not** mean no data leaves the machine.
Outputs exclude credentials, unrelated account fields, GPS streams and private
API descriptions. No other third-party uploads are made by scripts.

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
"$PYTHON" scripts/private.py show
"$PYTHON" scripts/context.py --purpose report
"$PYTHON" scripts/context.py --purpose plan
```

The plan snapshot uses six weeks of activity summaries and available wellness;
reports use three days. Unknown timezone needs confirmation or an explicit
local `--as-of YYYY-MM-DD`. Additional retrieval is bounded and targeted.
Missing/null, zero, empty results, stale records and fetch failures are distinct;
filtered API lists may omit null fields, which the output explicitly notes.

Planning defaults to seven detailed days and provisional longer-term direction,
using confirmed goals, day/time limits, equipment, completed work and recovery.
There are no universal weekdays, target dates, harder-every-time rules or TSB
readiness bands. A report/advice request never mutates the plan. A plan/adaptation
request permits explained reversible local saves; every write requires a
revision SHA and reason. See [SKILL.md](SKILL.md) and
[onboarding](references/onboarding.md) for command details.

```bash
"$PYTHON" scripts/plan.py show
"$PYTHON" scripts/plan.py versions
"$PYTHON" scripts/plan.py restore VERSION --base-sha SHA --reason "Undo agreed change"
```

Only the source Intervals records or explicit athlete feedback establish
completion; legacy `slot` labels are preserved but no longer drive scheduling.
If the athlete requests a fresh start, archive and retire old active intentions
before creating the new plan; retaining historical backups is not a reason to
keep old prescriptions active.
The [design](docs/design.md) summarizes current decisions; superseded
implementation details remain in Git history rather than active references.

## Validation

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -m unittest discover -s tests -v
```

Tests use synthetic private directories and mocked API responses, not athlete
fixtures. They exercise storage, migration, missing data, snapshot boundaries
and representative coaching-contract scenarios. They do not certify a model's
coaching judgment or physiological safety.
