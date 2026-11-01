# Conversational onboarding and private persistence

Watch data is optional. After the core private setup and sharing acknowledgment,
use the [single Health Connect bridge guide](../docs/watch-data.md) if detailed
watch evidence is wanted. Pairing and phone permissions are separate from
Intervals credentials and never enable Intervals wellness writes.

Before retrieving training/wellness, explain that relevant data will be provided
to the serving AI, which may be hosted. Credentials and unrelated account fields
are excluded. Ask for explicit acknowledgment once; do not imply gitignore means
data stays on the machine. Check `private.py show` for recorded scope/date.
When migrating for an athlete who has already explicitly agreed, record that
acknowledgment with `--acknowledge-ai-sharing`. Consent is athlete-specific;
never assume another athlete agreed because a previous user did.

```bash
"$PYTHON" scripts/private.py consent --acknowledge --base-sha SHA
```

The SHA comes from `consent_base_sha` in `show` (initially `missing`). A withdrawal
can restore the pre-consent version; do not retrieve again without renewed consent.

Interview in small conversational steps, not a mandatory form:

- What matters now, and what has a genuine priority/date? Ask about dates only
  when timing affects planning. An expired event/goal needs reconfirmation.
- Which days/time windows and maximum minutes are realistically available?
  Ask whether a fixed commitment is a real constraint or just an old habit.
- What equipment is available? What preferences and limitations change choices?
- Confirm timezone and language, rather than assume from the machine.

Intervals supplies activities, recorded wellness and power anchors. Do not copy
FTP, CTL/ATL, recent interval progression or duplicate history into the profile.
Do not invent fitness level, goals, training days or time limits. Unknown remains
null/omitted; explicitly none can be an empty list. Day keys are English monday
through sunday, but conversation and workout language follow the athlete.

For an imported profile, `show` indicates whether confirmation is needed.
After consent, `private.py candidates` reads concise unconfirmed goal/date/sport/
notes/available-day-count candidates from private `profile-candidates.json`.
Older profile formats are projected to the same candidate shape without
exposing them wholesale. Candidates are not current facts. Reconfirm
availability with time limits; do not turn an old Tuesday interval into a
permanent Tuesday requirement. Exact original files remain in private archives;
read a specific archived profile field only if needed and relevant, never `.env`.

Save the confirmed profile as a full JSON object in a private input file, using
the anonymous template's schema. `confirmed_at` is the local confirmation date.
Optional goals use description/priority/date; events use name/date/priority;
availability entries use max_minutes/windows/fixed_commitments. All confirmed
facts may remain incomplete. Replace the profile using its latest SHA:

```bash
"$PYTHON" scripts/private.py profile --input /PRIVATE/profile-input.json --base-sha SHA --reason "Confirmed goals and availability with athlete"
```

Keep agreed, durable context in a compact record, not a transcript. Each entry
has `kind` (constraint, decision, feedback or change), `date` (local day), `text`
(at most 1000 characters), and optional `valid_until`. Feedback requires an
expiry; do not persist a fleeting recovery check as a permanent constraint.
Symptoms without an expiry are not ongoing facts merely because recorded once.
Context marks dated entries historical and expired feedback explicitly.

An explicit request to remember relevant information, or a recorded standing
preference for that, permits retaining concise user-confirmed context even
during a report/advice conversation. Durable goals/availability/equipment/
preferences belong in the confirmed profile; decisions and dated feedback
belong in the compact record. Do not treat every sentence as useful memory:
exclude transcripts, account details, duplicate activity data and speculation.
Confirm consequential ambiguous or conflicting statements before saving.
For clearly day-specific recovery feedback, use that local date as its expiry;
do not make it a permanent condition.

```bash
"$PYTHON" scripts/private.py record --input /PRIVATE/record-entry.json --base-sha SHA --reason "Agreed adaptation after feedback"
```

The live record retains at most 100 entries; snapshots supply the latest 30.
Previous files are versioned, so old decisions remain recoverable without
loading their whole history. Profile, record and consent each support
`private.py versions FILE` and
`private.py restore FILE VERSION --base-sha SHA --reason "REASON"`.
Delete only the specific temporary input files you created when done.
Report/advice alone never changes profile/plan/record merely because missing
facts are noticed. Explicit memory permission above permits only confirmed
context persistence, not plan or routine changes. Separate explicit permission
can enable [completed gym uploads](intervals-sync.md)
during retrieval; AI-sharing acknowledgment does not grant that write permission.

An explicit cleanup request permits `private.py tidy --reason "REASON"`:
normalize the active profile schema, preserve useful imported facts as candidates,
and reduce the credential file to the required Intervals keys. Previous files
are versioned; the plan is untouched and nothing is marked confirmed. This is
not an automatic side effect of advice, reporting or ordinary retrieval.
