# Conversational onboarding and private persistence

Intervals is the only automated source. Optional
[phone wellness sync](../docs/watch-data.md) feeds it directly; ai-coach does
not deploy gym/watch services. Its only external write is an optional,
[exactly approved activity comment](notes.md), separate from onboarding.

## First-use setup procedure

Use this for a setup request or an unconfigured athlete. This is one guided
conversation, not a new skill or a required slash command.

1. Confirm a supported shell-capable agent, macOS/Linux and Python 3.10+.
   Run from the installed skill folder. Resolve the explicitly configured
   `AI_COACH_DATA_DIR`, defaulting to `~/.ai-coach/`. Check for an existing
   runtime and private files; reuse them. If the directory belongs to a
   different athlete, ask for a separate location instead of repurposing it.
2. If needed, guide the [private runtime installation](../README.md#manual-setup-and-connection-check).
   Obtain permission before creating a runtime or installing dependencies.
   No global installations, symlinks or server deployment are implied.
   Do not treat missing tooling as a completed setup.
3. Use `private.py show` to inspect allowlisted profile/record and consent.
   Check only whether credential configuration exists, never output its
   contents. Guide the athlete to copy the anonymous template when absent
   and edit credentials in their own local terminal/editor. Existing files
   are not overwritten; secrets do not go in chat or command arguments.
4. Explain serving-AI sharing and record the athlete's explicit acknowledgment
   using the current consent revision. Before consent, do not retrieve health
   data. Ask the consequential onboarding questions below, preserving unknown
   facts and confirming imported candidates. Save confirmed answers privately
   using the versioned profile workflow, not in the shared skill.
5. Ask once whether relevant confirmed facts/preferences/decisions and dated
   feedback should be remembered for future agents. Record the choice as a
   compact private decision. Existing recorded choices need not be asked again.
   Permission to remember is not permission to change plans or external data.
6. Check which activity/wellness categories are actually readable in Intervals.
   Explain restricted Strava stubs and missing gym detail. Ask about gym work
   only when it affects advice; app logging does not require full set syncing.
   Offer the optional [phone wellness guide](../docs/watch-data.md) if needed,
   explaining that it writes wellness independently of this skill's retrieval.
7. After sharing consent, verify a bounded combined report snapshot with
   `context.py --purpose report`. Distinguish errors, empty histories and
   restricted records. Summarize readable evidence, missing information and
   outstanding actions. A connection check is not a plan or
   proof of complete watch coverage. Do not create real workouts to test setup.

On later sessions, read the existing profile/record and refresh only relevant
evidence; do not repeat the whole interview. A new machine needs its own runtime,
credential handling and secure transfer of any desired private context.

## Sharing consent and athlete interview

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
- What relevant cycling/strength experience, past responses, enjoyment and
  confidence should shape the approach? Ask progressively when useful, not
  for a mandatory fitness label or a complete training biography.
- Do work/family demands, stress, travel or shift work change usable time or
  recovery right now? Ask about training consequences, not unnecessary private
  details. Distinguish durable constraints from temporary circumstances.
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
Optional `background` is a list of confirmed experience/context facts.
Do not duplicate completed activity history there. Goals use
description/priority/date; events use name/date/priority;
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
context persistence, not plan changes or external comments. Only the separate
exact-approval comment workflow permits an Intervals write; old connector/upload
configuration or earlier permissions never authorize it.

An explicit cleanup request permits `private.py tidy --reason "REASON"`:
normalize the active profile schema, preserve useful imported facts as candidates,
and reduce the credential file to the required Intervals keys. Previous files
are versioned; the plan is untouched and nothing is marked confirmed. This is
not an automatic side effect of advice, reporting or ordinary retrieval.
