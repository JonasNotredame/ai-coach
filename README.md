# ai-coach

An agent skill for cycling and strength coaching using your actual training.
Your calling AI agent reasons; the Python scripts retrieve data, preserve local
plans and check structure. No script calls a local or hosted model.

## Install, set up once, then coach

1. **Install the skill.** Obtain a fresh, owner-approved `ai-coach.zip` and
   extract its `ai-coach/` folder into one supported agent's skill directory:
   `~/.copilot/skills/ai-coach/` for Copilot CLI, or
   `~/.claude/skills/ai-coach/` for Claude Code. Keep the whole folder, not just
   `SKILL.md`: its scripts and references are required. Do not overwrite an
   existing installation.
2. **Start the setup conversation.** Open your agent and send:

   > Use ai-coach and set it up for me. Check what is already configured,
   > guide me through private credentials and sharing consent, ask the relevant
   > onboarding questions, and ask whether I want gym or watch integration.
   > Ask whether to remember useful context for future sessions. Do not create
   > a training plan yet.

   The agent follows [the setup procedure](references/onboarding.md), helps
   install the private Python runtime with permission, and guides you to enter
   your own Intervals credentials locally, never in chat. It asks about goals,
   availability, equipment, limitations, timezone and language rather than
   requiring a completed profile template.
3. **Use your coach.** Once the basic setup is verified, ask for a report,
   your saved plan, or a new weekly plan. Gym/watch connections are optional;
   their setup includes phone actions the agent cannot perform for you.

You need **Python 3.10+ on macOS/Linux** and a shell-capable agent. This is not
a chat-only service or a Play Store app. The repository is currently private;
new users need an owner-provided clean package or authorized access.
No plugin marketplace or `npx skills` installation path is verified for this
repository; the folder installation above is the documented route.

**No paid Copilot or Claude subscription?** See the optional
[OpenCode + OpenRouter setup](docs/opencode-openrouter.md). OpenCode supplies
the local agent/tools; OpenRouter supplies the selected model. Some models have
free routes with limits; others are pay-as-you-go. This path is based on official
documentation, not yet end-to-end verified with ai-coach. Health data passes
through OpenRouter and the selected model provider, so review privacy before use.

The skill is shared; personal context is not. Each athlete gets their own
private `~/.ai-coach/` directory (or explicitly selected `AI_COACH_DATA_DIR`).
With permission, onboarding and later conversations populate a profile and
compact dated record there. Future agents read those files; they do not need
this chat. Context is curated, not an unlimited transcript, and GitHub is not
a backup of personal data.

This install -> setup conversation -> use structure is informed by
[Matt Pocock's installation guide](https://github.com/mattpocock/skills#installation-30-second-setup).
ai-coach uses its own instructions and private storage, not his plugin or
`/setup-matt-pocock-skills` command.

| Capability | Source | Permission |
|---|---|---|
| Cycling, wellness, FTP and power zones | Intervals.icu | Read-only |
| Gym set logs and dated feedback | Optional OpenGym | Read-only |
| Detailed watch HR, sleep and steps | Optional private Health Connect bridge | Selected read permissions; no health-source or Intervals wellness writes |
| Completed gym copies on the dashboard | OpenGym -> Intervals.icu | Optional explicit opt-in; create-only sync during gym retrieval |
| Upcoming local workout plan | Private files | Reversible saves when you ask to plan/adapt |
| OpenGym routine changes | Separate optional connection | Show the proposal and obtain your approval before each write |

**This is a skill, not a phone app or an autonomous coach service.** It needs a
shell-capable agent such as GitHub Copilot CLI or Claude Code. OpenGym is the
separate phone app. Structural checks do not certify physiological safety.

## Start here

You need Python 3.10+ on macOS/Linux, a shell-capable skill-aware agent, and your
own Intervals.icu athlete ID/API key. Windows is not supported by the current
file-locking implementation. OpenGym and Docker are optional.

### 1. Get a clean skill copy

Use the history-free `ai-coach.zip` distribution, or an authorized checkout of
this repository. Do not forward someone else's private data or a full clone
whose history has not been checked for personal data.

Extract the archive; it contains an `ai-coach/` folder. For global discovery,
place that folder in **one** agent's skill directory:

| Agent | Skill directory |
|---|---|
| GitHub Copilot CLI | `~/.copilot/skills/ai-coach/` |
| Claude Code | `~/.claude/skills/ai-coach/` |

Do not overwrite an existing installation with local customizations. These
paths are examples for an explicit installation, not instructions to create a
symlink or copy private data. Restart an existing agent session if discovery
has not refreshed. Other agents need equivalent skill loading and shell tools;
a chat-only interface cannot execute the scripts.

### 2. Install the private Python runtime

Open a terminal **in the skill folder** (the one containing `SKILL.md`).
Run these commands there:

```bash
DATA_DIR="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}"
mkdir -p "$DATA_DIR"
chmod 700 "$DATA_DIR"
python3 -m venv "$DATA_DIR/venv"
PYTHON="$DATA_DIR/venv/bin/python"
"$PYTHON" -m pip install -r requirements.txt
```

For an existing installation, reuse its runtime; do not recreate it blindly.
Dependencies and all private files stay outside the skill folder.

### 3. Enter your own credentials privately

Copy `.env.example` to `$DATA_DIR/.env` **only if that file does not already
exist**, set its permissions to `600`, and edit it locally:

```text
INTERVALS_ATHLETE_ID=YOUR_ATHLETE_ID
INTERVALS_API_KEY=YOUR_API_KEY
```

Replace both placeholders. Do not paste API keys into chat, command arguments,
Git, screenshots or a support report. Obtain your API key from your own
Intervals.icu account settings. Everyone using this skill needs their own
credentials and private directory.

### 4. Ask the agent to onboard you

For example:

> Use ai-coach and help me get started. Ask about my goals, available training
> time, equipment and limitations. Do not create a plan until we have enough
> information.

The agent explains that relevant training/wellness and profile facts will be
provided to the serving AI, which may be hosted, and asks for your acknowledgment
before retrieval. It then confirms timezone/language and asks only consequential
questions. You do **not** need to fill out the whole profile template manually.
Each athlete must acknowledge sharing separately.

### 5. Use the coach

Try:

- "Report on my latest recorded training." Reports do not change your plan.
- "Show my plan for the next seven days." This shows saved intentions.
- "Plan next week around my availability." Local changes preserve previous versions.
- "Suggest an adjustment to my OpenGym routine." It asks before submitting a change.

From the skill folder, you can also inspect the same allowlisted context:

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
"$PYTHON" scripts/private.py show
"$PYTHON" scripts/context.py --purpose report
"$PYTHON" scripts/plan.py show
```

Set `PYTHON` again in each new shell. Do not substitute raw API dumps for these
outputs. Reports retrieve three local days; planning retrieves six weeks of
activity/wellness plus relevant saved intentions and a compact coaching record.
Unknown timezone needs confirmation or an agreed `--as-of YYYY-MM-DD`.
Missing/null, zero, empty results, old evidence and fetch errors remain distinct.
A saved plan or routine is **not completed training**.

## Full gym and watch setup at a glance

The basic coach above needs no always-running server. For gym and watch
integration, follow this order; both can reuse one awake server and its private
Tailscale connection:

1. Complete the skill installation, private credentials and conversational
   onboarding above.
2. Follow [OpenGym setup](docs/opengym-setup.md): deploy or reuse its server,
   connect the phone, sync your own profile and configure coach evidence access.
3. Optionally pair the separate routine editor and explicitly enable completed
   gym uploads to Intervals. Routine edits still need approval of each proposal.
4. Follow [watch setup](docs/watch-data.md): Samsung Health shares selected watch
   data into Health Connect; add the private receiver to the existing server.
5. Download/install the signed AI Coach Health APK, pair it once, grant read
   permissions and tap **Sync now**.
6. Verify actual gym logs and timestamped watch records, not just connected
   accounts or healthy servers. Missing categories stay missing.

For this Android/Samsung setup, the phone needs **OpenGym, Tailscale, Samsung
Health, Health Connect and AI Coach Health**. Health Connect is built into
Android 14+; otherwise it needs an available app/provider. No separate
Samsung Health -> Intervals wellness sync is required.
The APK and the skill are separate installations; the source-only skill
package does not contain a compiled APK.

## Optional: gym logging with OpenGym

Use the unmodified [OpenGym app](https://github.com/DuarteSantos8/openGym).
No fork is required. The connector is verified against **v1.4.3**; version
changes may need contract checks. Keep its built-in AI coach disabled if this
skill supplies the coaching reasoning.

Follow [OpenGym setup](docs/opengym-setup.md) for a reproducible private server,
phone access, syncing and read-only connection. Routine editing is a separate,
optional step with hidden pairing-code entry and per-proposal approval:
[routine workflow](references/opengym-routines.md).

You can log offline on your phone. An awake server is required for sync, and
the coach cannot see unsynced phone changes. No cloud hosting, VPN installation,
public tunnel or paid account is created by installing this skill.

For completed gym sessions on your Intervals dashboard, explicitly enable
[create-only completed-workout sync](references/intervals-sync.md). It runs when
gym data is retrieved, including reports; it is not a background scheduler.
Overlapping watch recordings and uncertain uploads need review, not blind retries.
No other Intervals write surface is enabled.

## Optional: watch evidence with Health Connect

For Android watch data, follow the single [private Health Connect bridge setup](docs/watch-data.md).
It uses an optional Android reader and the existing Tailscale connection, with
one pairing flow and explicit statuses. The coach can read richer HR/sleep/step
records privately; source resting HR/HRV must actually exist. No separate
Samsung Health -> Intervals wellness sync is required for this coaching setup.
The bridge does not publish wellness to Intervals. Recovery is not a guaranteed
device score.

## What stays private

Private storage defaults to `~/.ai-coach/`; set `AI_COACH_DATA_DIR` to use a
different directory outside the skill. It contains credentials, confirmed
profile, plan, compact record, sharing acknowledgment, connection files,
proposals, backups and versions. OpenGym has its own private server data.
Another agent can reuse this context by loading the skill and the same private
data directory. The repository is not a backup of that memory, and a new
machine needs a separate private-data transfer/backup. The compact record keeps
selected relevant context, not the whole conversation.

Never share those folders or copy them into the repository. Gitignore is only
an accidental-addition guard: it does not remove previously tracked history or
make hosted AI use local-only. A history-free package excludes private files;
it is not a substitute for checking anything you manually add to it.

Read [onboarding](references/onboarding.md) for versioned profile/consent/record
commands, [migration](docs/migration.md) for an existing personal checkout, and
[design](docs/design.md) for the coaching boundaries. Do not run migration or
private cleanup just because you downloaded the skill.

## Share or contribute

Generate a fresh history-free package from reviewed source:

```bash
python3 scripts/package.py --output /OUTSIDE/THE/REPO/ai-coach.zip
```

The command uses a fixed public-file allowlist, refuses symlink inputs and an
existing output, and includes a SHA-256 file manifest. It does not include Git
history, credentials, profiles, training logs, private deployment configuration,
venvs or exercise media. It packages current source, including uncommitted
changes; review it before sharing. Do not send a full repository archive from
your private working directory.

No general redistribution license is granted at present. Repository access is
by owner permission; see [contributing](CONTRIBUTING.md) for the PR workflow,
main-branch protection and third-party licensing boundaries. A clean package
does not itself grant additional rights.

## Checks and troubleshooting

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -m unittest discover -s tests -v
```

Tests use synthetic temporary private directories and mocked API responses,
not athlete fixtures. They validate I/O and coaching contracts, not a model's
judgment or training safety.

| Problem | First check |
|---|---|
| Skill not discovered | Correct skill folder; refresh the agent session |
| Missing credentials | Private `.env`, own athlete ID and API key |
| Sharing acknowledgment required | Complete onboarding; do not bypass consent |
| Timezone unknown | Confirm your IANA timezone with the agent |
| OpenGym `not_synced` | Connect/sync the intended profile; not proof of no training |
| Private HTTPS URL fails on Mac | A Docker Tailscale server does not connect the Mac browser; see the setup guide |
| Routine conflict or uncertain write | Read/reconcile first; do not retry or overwrite blindly |
| Completed gym upload needs review | Inspect `intervals_sync` reasons; preserve ledger and existing activities |
| Watch evidence missing | Confirm watch -> phone -> Health Connect sharing and companion read permissions |
| Private watch bridge missing | `health.py status`, phone permissions, Tailscale and actual capture date |
