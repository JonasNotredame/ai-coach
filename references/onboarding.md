# Setup reference

Use this when helping someone set up ai-coach. Keep the conversation short:
ask one question at a time, reuse existing answers and explain the next action.

## First-use setup procedure

1. **Check what is already there.** Confirm macOS/Linux, Python 3.10+ and agent
   shell access. Work from the installed skill folder. Private files belong in
   `AI_COACH_DATA_DIR`, or `~/.ai-coach/` by default. Reuse existing setup; if it
   belongs to someone else, ask for a separate private folder.
2. **Prepare Python and credentials.** Use the steps below if needed, asking
   permission before installing dependencies. The athlete enters their own
   Intervals credentials locally. Never read them into chat or put them in
   command arguments. Do not overwrite existing files.
3. **Ask about data sharing.** Run `private.py show` to check existing consent.
   Explain that relevant training, health and profile data will reach the
   chosen AI provider, but credentials and unrelated account details will not.
   Record explicit agreement before fetching Intervals data.
4. **Get to know the athlete.** Use the questions below, skipping facts already
   confirmed. Ask whether useful context should be remembered between sessions.
   Record that choice once; memory permission does not allow plan or external changes.
5. **Check the connection.** After consent, run `context.py --purpose report`.
   Confirm timezone first, or agree on an explicit `--as-of YYYY-MM-DD`.
   Say what is readable, what is missing and whether any request failed.
   Explain Strava restrictions if they affect the results. Offer the optional
   [phone setup](../docs/watch-data.md) only if useful.
6. **Finish setup.** Summarize any remaining action. Do not make a plan or post
   test comments as part of setup. No server, global tool installation or
   changes to another agent's installation are needed.

On later visits, read the saved profile and notes instead of repeating the
interview. A connection check does not prove complete watch or gym coverage.

## Local Python setup

Run these commands from the installed skill folder **only if the private
environment does not already exist**:

```bash
DATA_DIR="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}"
mkdir -p "$DATA_DIR"
chmod 700 "$DATA_DIR"
python3 -m venv "$DATA_DIR/venv"
PYTHON="$DATA_DIR/venv/bin/python"
"$PYTHON" -m pip install -r requirements.txt
```

In each new shell, set `PYTHON` again:

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
"$PYTHON" scripts/private.py show
```

If the private `.env` is absent, copy `.env.example` there and set permissions
to `600`. Have the athlete edit it locally using the ID and API key from
**Intervals settings -> Developer Settings**. Do not display the file.
If Python or another prerequisite is missing, help resolve it before continuing;
do not report setup as complete.

## Record sharing consent

Use `consent_base_sha` from `private.py show` (`missing` for a new file):

```bash
"$PYTHON" scripts/private.py consent --acknowledge --base-sha SHA
```

Consent belongs to this athlete and provider, not everyone using the skill.
Local storage does not make hosted AI processing local-only. Withdrawal can
restore the pre-consent version; stop retrieval until consent is renewed.
For legacy migration, `--acknowledge-ai-sharing` records an agreement already
explicitly given; it is not a shortcut around asking.

## Get to know the athlete

Use these as conversation starters, not a form that must be completed:

| Topic | What to find out |
|---|---|
| Goals | What matters now? Is there an event or real deadline? Recheck expired dates. |
| Time | Which days and time windows work, and how many minutes are available? Which commitments are fixed? |
| Experience | What training have they done, enjoyed or struggled with? |
| Equipment | What bike, gym or home equipment can they use? |
| Preferences and limits | What do they like, dislike or need to avoid? |
| Life demands | Are work, family, travel or sleep affecting training right now? Ask about the effect, not private life details. |
| Location and language | Confirm timezone and preferred language. |
| Fueling, when relevant | Food preferences, allergies/restrictions, stomach tolerance and practical eating/drinking constraints. No compulsory food diary or weight-loss goal. |

Ask only what could change the advice. Do not invent a fitness level, a goal
or a weekly schedule. Unknown fields stay null/omitted; an empty list means
explicitly none. Intervals supplies FTP, load and completed activity history;
do not duplicate those in the profile.

If `show` flags an old profile for confirmation, use `private.py candidates`
after consent to read its proposed facts. Confirm them before use, especially
availability. An old weekday workout is not a permanent commitment.

Do not add a full nutrition interview to every setup. Use
[nutrition guidance](nutrition.md) when needed. When planning is requested,
agree a [longer-term focus and checkpoint](planning.md#longer-term-direction)
and ask which past approaches have worked or caused problems. Setup alone
still does not create that plan or direction.

## Save the profile

Use the [profile template](../profile.example.yaml) and save a full JSON object
in a private input file. Set `confirmed_at` to the local confirmation date.
`background` holds confirmed experience as a list of text facts. Weekday keys
are English monday through sunday. Keep unknown fields unknown.

Use the latest `profile_base_sha` from `private.py show`:

```bash
"$PYTHON" scripts/private.py profile --input /PRIVATE/profile-input.json --base-sha SHA --reason "Confirmed goals and availability with athlete"
```

## Save useful notes

Save only with an explicit request or an existing preference to remember
relevant context. Long-term goals, availability and preferences belong in the
profile. Decisions and dated feedback belong in the coaching record, not a
transcript. Do not save speculation, credentials or duplicate activity history.
Clarify important conflicts before saving.

| Entry field | Value |
|---|---|
| `kind` | `constraint`, `decision`, `feedback` or `change` |
| `date` | Local `YYYY-MM-DD` |
| `text` | A short confirmed note, at most 1000 characters |
| `valid_until` | Required for feedback; use the same local day for a one-day recovery check |

Use `record.base_sha` from `private.py show`:

```bash
"$PYTHON" scripts/private.py record --input /PRIVATE/record-entry.json --base-sha SHA --reason "Agreed adaptation after feedback"
```

Old feedback is not current recovery. Reports alone do not authorize memory
or plan changes. Memory permission never authorizes an external comment;
that needs the [separate approval process](notes.md).

Previous files are kept automatically. The record holds up to 100 notes;
snapshots show the latest 30. To undo a local change, use
`private.py versions FILE`, then
`private.py restore FILE VERSION --base-sha SHA --reason "REASON"`.
If a revision changed, reload and reconcile rather than overwrite it.
Remove only the temporary input files you created.

Use the same record for an agreed training direction and
[dated response observations](coaching.md#learn-from-the-athletes-response).
Direction and review decisions use `decision`; session/fueling outcomes use
`feedback` with expiry. Keep confirmed food preferences in `preferences` and
relevant allergies/restrictions in `limitations`, not new profile fields.
These notes do not authorize a food-app connection or external writes.

Run `private.py tidy --reason "REASON"` only for an explicit private-data cleanup
request. It keeps previous files, preserves imported candidates and leaves
the plan unchanged. Ordinary setup and reporting do not imply cleanup.
