# Calling-agent reasoning, evidence-aware coaching and private storage

Current design. Superseded implementation details remain in Git history, not in
the agent's active reference set.

The standalone `ai-coach` skill delegates all coaching reasoning to the invoking
agent. Scripts perform read-only Intervals retrieval, dated context assembly,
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

Fixed weekdays, universal upper-body priority, automatic endurance increments,
phase date cutoffs, hard TSB bands and a universal 160%-FTP ceiling are removed.
Progression depends on completed work and feedback, not a previous planned
workout. Maintenance, recovery, deload and taper are valid outcomes. Default
detail covers seven days with provisional longer-term direction.

Private credentials, profile, plans, coaching records, acknowledgment and
versions live outside the skill in configurable `~/.ai-coach/`. Lossless
migration preserves source bytes and legacy plan meaning; conflicts never
overwrite destinations. Revision-guarded local changes preserve previous
versions. Reports/advice are read-only; a planning/adaptation request permits
explained local saves. No operation writes to Intervals.

Explicit source cleanup verifies both private copies and archives before
removing old checkout files. Useful imported profile facts become concise,
English-keyed unconfirmed candidates; obsolete weekday prescriptions and fitness
labels are not active facts. Current credentials contain only Intervals keys.
The Python environment also lives outside the shared skill directory.

The serving AI may be hosted. Explicit acknowledgment precedes retrieval of
relevant training/wellness for that AI. Allowlisted outputs exclude credentials
and unrelated account fields. Local files and gitignore are not a guarantee
that no data leaves the machine.
