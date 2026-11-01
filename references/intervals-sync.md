# Completed gym activities on the Intervals dashboard

This is a narrow, optional exception to read-only Intervals access. It is not
permission to upload plans, modify wellness/settings or edit/delete activities.
The athlete must explicitly authorize automatic uploads of completed OpenGym
work before configuration. Sharing data with the serving AI or enabling the gym
source does not itself grant that permission. Routine edits still require
approval of each exact proposal.

## Enable or stop

After the athlete agrees, with their own Intervals credentials, confirmed IANA
timezone and selected, synced OpenGym evidence profile:

```bash
"$PYTHON" scripts/intervals_sync.py enable --acknowledge-completed-workout-uploads
"$PYTHON" scripts/intervals_sync.py show
"$PYTHON" scripts/intervals_sync.py disable
```

Owner-only private `intervals-sync.json` records scope/date and binds permission
to the Intervals athlete, OpenGym source/profile and timezone. Changing those
blocks old approval; preserve and reconcile the existing config/ledger before
reconfiguration, rather than deleting history to force a retry. Disabling stops
future uploads; it does not delete existing Intervals activities.

`context.py` and `opengym.py context` run enabled sync during gym retrieval,
including a report. There is no scheduler: the server must have received phone
changes and the coach must retrieve the relevant window. Reports cover three
local days by default; planning covers 42. An older session outside that window
is not uploaded until a relevant bounded window includes it.

For a retrieval without any upload:

```bash
"$PYTHON" scripts/context.py --purpose report --no-sync
"$PYTHON" scripts/opengym.py context --days 3 --no-sync
```

## What is eligible

Only finished `workouts` history, never device `active` or routines. Require a
stable workout ID, at least one explicitly confirmed set/side, recorded start/end,
positive duration no longer than 12 hours, a nonfuture end, and agreement between
the recorded local day and start in the confirmed timezone. Incomplete or
questionable records produce an explicit review reason, not invented timestamps.
The 12-hour bound is an import sanity check, not a physiological judgment.

Create a manual `WeightTraining` activity with name, UTC/local start, recorded
session duration, and a readable completed-work summary. Duration includes rest
and may reflect OpenGym's forgotten-session adjustment; it is not measured
moving time. Confirmed weights/reps/time, sides, drops, recorded RIR/RPE and
workout/exercise notes are copied. Target weights/reps are not performance;
only recorded load-basis metadata is retained to interpret actual weights.
Scalar side mirrors and rest-pause clusters are not counted twice.

No fabricated HR, calories, FTP, training load or recovery score is sent.
Media, account details, tokens and unrelated day notes are excluded. OpenGym
remains the authoritative detailed gym log; Intervals is its dashboard copy,
not another completed session when interpreting the combined snapshot.

## Duplicates, concurrency and uncertain writes

Verified against the public [API](https://intervals.icu/api/v1/docs) on 2026-11-01.
Only `POST /api/v1/athlete/{id}/activities/manual` creates an activity.
Existing records are retrieved first, and the created activity is read back
to verify the exact exported fields. No PUT/DELETE or calendar write is used.

- Stable `external_id` identifies the source session; a verified existing copy
  is not uploaded again. A process lock serializes retrievals using the same
  private directory.
- A possible overlapping strength/watch recording prevents a new upload.
  No automatic merge, overwrite or deletion is attempted.
- A private ledger stores identity, payload hash, attempt/outcome and returned
  activity ID before/after submission, without duplicating the full gym history.
  Network failures, unexpected responses and failed read-back stay uncertain.
  Later retrieval can reconcile a matching remote copy, but never resubmits an
  uncertain attempt. Deleted imports are not recreated automatically.
- Changed source summaries or athlete-edited remote copies need review, not
  automatic updates. Reconciliation does not prove which writer caused a copy.

Private ledger/config changes are versioned. Do not remove/restore their history
to bypass guards. Independent installations/private directories have independent
locks, so use one uploader for an athlete; this is not a server-side exactly-once
transaction. The API's bulk external-ID upsert promises are OAuth-app scoped;
this API-key integration does not assume they guarantee idempotency.

`intervals_sync.status` and per-record reasons are visible in the snapshot.
Partial/error results exit nonzero while preserving available evidence. Check
those outcomes before saying a workout was uploaded. A later watch upload could
still create a duplicate outside this tool's control: configure the phone bridge
to exclude strength activities if OpenGym is your strength uploader.
