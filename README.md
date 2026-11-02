# ai-coach

A cycling and strength coaching skill for your AI agent.
**Intervals.icu is the only automated data source.** The agent does the coaching;
scripts read evidence and preserve your private profile, memory and local plans.
No server, Docker, Tailscale or custom phone app is required.

## 1. Install the skill

You need Python 3.10+ on macOS/Linux, an Intervals account and an AI agent with
skill support, file access and shell tools. A chat-only interface is not enough.

Extract an owner-provided, history-free `ai-coach.zip` into **one** location:

| Agent | Skill folder |
|---|---|
| GitHub Copilot CLI | `~/.copilot/skills/ai-coach/` |
| Claude Code | `~/.claude/skills/ai-coach/` |
| OpenCode | `~/.config/opencode/skills/ai-coach/` |

Keep the complete folder, including scripts and references. Do not overwrite
an existing installation with local changes. Restart your agent if needed.
OpenCode + OpenRouter is an [optional no-subscription route](docs/opencode-openrouter.md);
it is documented but not end-to-end tested with ai-coach. Free models have limits.

## 2. Ask your agent to set it up

> Use ai-coach and set it up for me. Reuse any existing configuration, guide
> me through local credentials and sharing consent, and ask about my goals,
> availability, equipment and limitations. Ask whether to remember useful
> context for future sessions. Do not create a training plan yet.

The agent follows [onboarding](references/onboarding.md), asks only relevant
questions and helps install dependencies with your permission.
You enter your Intervals athlete ID and API key **locally, never in chat**.
Find them in your Intervals account settings under Developer Settings.

Private data lives in `~/.ai-coach/` or your chosen `AI_COACH_DATA_DIR`.
The shared skill contains no athlete data. Relevant training, wellness and
profile facts are sent to the serving AI after your acknowledgment; local
storage does **not** make hosted AI processing local-only.

## 3. Connect your training and watch to Intervals

Connect recording apps/devices in Intervals settings. Check the actual data:
being visible on its website does not guarantee availability through its API.
**Strava-imported activities are restricted**: the coach may see only a start
time and source, not sport, duration, heart rate or gym detail. Other providers
can also restrict API access. A stub is not evidence of a separate gym session.

For Samsung/Android wellness, use the optional phone-only route:

**Samsung Health -> Health Connect -> intervals-icu-health-sync -> Intervals.icu**

Follow the [short watch setup](docs/watch-data.md). It syncs daily wellness,
not workouts, detailed HR samples or gym sets. No connection to your computer
or private server is needed; the phone uploads directly to Intervals.

Keep using Hevy or another app to log gym progression. Full gym sync is not
required. If it matters for advice, tell the coach when you trained, muscle
groups, approximate effort and current soreness. It does not need every set
for scheduling around rides; exact load progression needs actual set/load evidence.
There is no Hevy API, CSV importer or routine editor in this skill.

## 4. Use your coach

- "Report on my latest training." Does not change your plan.
- "Review this week, including how training felt and work stress."
- "Show my plan for the next seven days." Shows saved intentions.
- "Plan next week around my availability." Saves locally, preserving versions.
- "Remember that Wednesdays are limited to 20 minutes." Saves useful context privately.
- "Add a comment to that session: felt weak during 3x10." Shows the exact target/text for approval first.

New sessions read your private profile and concise dated record, not another
agent's chat history. With permission, that context grows as useful facts are
confirmed. It is not a transcript or a copy of every activity. Back up or
securely transfer your private directory separately; GitHub does not contain it.

The coach builds on your goals, experience, preferences and relevant life
constraints, not a standard athlete template. For substantive training/recovery
questions it checks current scientific evidence when browsing is available and
cites sources; it says when it cannot check.

The only external write is an [explicitly approved session comment](references/notes.md)
in Intervals. No workout uploads, plan publishing or description edits.
A saved plan is not proof of completion, missing recovery data is not good
recovery, and structural checks do not certify training safety.

## Manual setup and connection check

Normally your agent guides this. To install the runtime manually, run from the
skill folder. Reuse an existing environment rather than recreating it:

```bash
DATA_DIR="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}"
mkdir -p "$DATA_DIR"
chmod 700 "$DATA_DIR"
python3 -m venv "$DATA_DIR/venv"
PYTHON="$DATA_DIR/venv/bin/python"
"$PYTHON" -m pip install -r requirements.txt
```

Copy `.env.example` to `$DATA_DIR/.env` **only if absent**, set permissions to
`600`, then edit it locally with your own credentials. Complete consent and
profile questions through the agent before fetching:

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
"$PYTHON" scripts/private.py show
"$PYTHON" scripts/context.py --purpose report
```

Reports fetch three local days; plans fetch six weeks of activity/wellness
and current power settings. Unknown timezone requires confirmation or an
agreed `--as-of YYYY-MM-DD`. Errors, empty histories and missing values stay
distinct. See [data semantics](references/data.md) if a field is unclear.

## Maintain or share

Run synthetic tests and export a clean package:

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -m unittest discover -s tests -v
"$PYTHON" scripts/package.py --output /OUTSIDE/THE/REPO/ai-coach.zip
```

The package excludes private files and Git history. Older repository history
has not been certified free of personal data; do not share a full clone as
a clean distribution. Access/redistribution requires the owner's permission.
See [contributing](CONTRIBUTING.md), [design](docs/design.md) and
[legacy migration](docs/migration.md) only when needed.

Upgrading from the former gym/watch connectors? Their private data, versions,
signing files and deployed services are not deleted by this source cleanup.
Old connector configuration is ignored. Stopping services or removing their
private storage is a separate, explicitly authorized operation.
