# Calling-agent reasoning, evidence-aware coaching and private storage

Current design. Superseded implementation details remain in Git history, not in
the agent's active reference set.

The standalone `ai-coach` skill delegates all coaching reasoning to the invoking
agent. Scripts perform read-only Intervals and optional OpenGym retrieval,
separately authorized create-only completed-gym dashboard sync,
approval-required OpenGym routine storage, dated context assembly,
local storage/migration and structural validation only. There are no model calls
in scripts and no deterministic training prescriptions.

This does not assume a frontier model follows instructions reliably. Structural
validity does not establish physiological safety. Coaching needs evidence-aware
judgment, explicit uncertainty and proportionate handling of symptoms.

Intervals is authoritative for recorded completion, wellness, FTP and power
zones. Profiles hold confirmed facts not available there: goals, events,
day/time availability, real commitments, equipment, preferences, limitations,
timezone and language. Legacy values require confirmation. Missing evidence is
not replaced with zero load, invented FTP or assumed good recovery.

OpenGym supplies optional strength-set observations through a selected private
state file or authenticated GET only. A separate, privately configured routine
editor can write planned routines after the user approves the exact proposal.
It rereads current state, requires upstream revision/write-id CAS, preserves
other state, saves private recovery backups and verifies the result. Concurrent
target/load changes require a new proposal and approval; uncertain writes are
never retried blindly. Routine undo is likewise an approved routine-only write,
not a whole-profile rollback. Connection setup is not permission for any edit;
reports/advice never submit routine changes. No operation edits completed workouts.
In the evidence connector, unchecked/prefilled sets are not completion,
old notes are not current recovery,
and its own automatic progression/recovery displays are not verdicts this skill
adopts. Per-side, timed, drop/rest-pause and recorded load-unit semantics are
preserved without coaching calculations. Images/videos, exercise descriptions,
credentials and unrelated accounts are excluded from AI-visible output.

Fixed weekdays, universal upper-body priority, automatic endurance increments,
phase date cutoffs, hard TSB bands and a universal 160%-FTP ceiling are removed.
Progression depends on completed work and feedback, not a previous planned
workout. Maintenance, recovery, deload and taper are valid outcomes. Default
detail covers seven days with provisional longer-term direction.

Private credentials, profile, plans, coaching records, acknowledgment and
versions live outside the skill in configurable `~/.ai-coach/`. Lossless
migration preserves source bytes and legacy plan meaning; conflicts never
overwrite destinations. Revision-guarded local changes preserve previous
versions. Reports/advice do not change coaching state; a planning/adaptation
request permits explained local saves. Intervals retrieval, plans, settings and
wellness remain read-only. The sole write exception is explicitly enabled
completed OpenGym activity creation during gym retrieval, including reports.
Its private account/source/timezone-bound authorization and versioned attempt
ledger prevent unapproved configuration reuse and blind resubmission.
Stable external identities, remote duplicate checks, a local uploader lock and
verified read-back protect existing activities; ambiguous outcomes and changes
need review rather than automatic update/delete. Gym evidence is retrieved
before Intervals activities so a new copy can appear in that snapshot. The
two source representations are one completed session, not additive load.

The optional Android Health Connect companion sends selected source HR, sleep,
steps and actual resting HR/RMSSD HRV through the existing private Tailscale
connection. One receiver performs strict validation, single-use private pairing
and revisioned bounded snapshot storage; the calling coach reads that source
locally. No health-data GET endpoint, account/medical/GPS export, cloud backup,
source write, activity upload or Intervals wellness write is added.
Background reads require a separate supported/granted permission; denied
permissions, empty datasets, stale records, partial previews and errors are
explicit. Raw HR is not converted into resting HR, HRV or readiness.
The watch-coaching setup requires no separate Samsung Health -> Intervals
wellness route: selected measurements are read privately through Health Connect.
It does not publish dashboard wellness. Previously imported Intervals wellness
remains available, but duplicate representations are not additive wellness
or training.

Explicit source cleanup verifies both private copies and archives before
removing old checkout files. Useful imported profile facts become concise,
English-keyed unconfirmed candidates; obsolete weekday prescriptions and fitness
labels are not active facts. Current credentials contain only Intervals keys.
The Python environment also lives outside the shared skill directory. Optional
OpenGym connection credentials and cached public exercise identities are private
separate files, not athlete-profile fields or shared fixtures.

The serving AI may be hosted. Explicit acknowledgment precedes retrieval of
relevant training/wellness for that AI. Allowlisted outputs exclude credentials
and unrelated account fields. Local files and gitignore are not a guarantee
that no data leaves the machine.

The README is the generic first-use entry point. Optional deployment and legacy
migration have separate guides; anonymous deployment examples do not describe
any user's current tailnet or athlete state. A fixed-allowlist exporter includes
current reviewed public source, tests and guides without Git history or private
data. It does not change licensing, install software, invite collaborators or
enforce main-branch protection; those are separate owner decisions.
