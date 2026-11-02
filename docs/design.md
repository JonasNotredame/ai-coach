# Design and boundaries

The calling agent supplies coaching reasoning. Scripts retrieve facts, assemble
dated context, preserve versioned local files and check workout structure.
They do not call models, prescribe training or certify physiological safety.

## One automated source

Intervals.icu supplies available activity records, wellness and cycling power
settings through HTTP GET only. No activities, plans, routines, settings or
wellness are written externally. Reports are read-only; planning/adaptation
requests permit explained, reversible **local** plan saves.

The sole external write exception is an exactly approved activity comment:
one proposal bound to target/text/account and revision, one POST, then read-back.
No descriptions or existing comments are edited. Uncertain outcomes block
resends; reconciliation is GET-only. Approval is obtained conversationally,
not proven merely by passing a SHA. See [notes](../references/notes.md).

Provider restrictions stay visible. A Strava stub does not reveal what happened
or establish an additional workout. Daily wellness is not raw watch coverage.
Missing/null, zero, empty responses, stale evidence and errors stay distinct.
Neither FTP nor recovery is invented.

Optional third-party phone sync sends Health Connect wellness directly to
Intervals. It is not deployed or operated by this skill. Gym apps keep their
own detailed logs. Brief athlete check-ins supply missing consequential gym
effort, muscle groups and recovery; precise load progression needs real evidence.

## Private context, shared skill

`AI_COACH_DATA_DIR` defaults to `~/.ai-coach/`, outside the skill. It contains:

- credentials and explicit serving-AI sharing acknowledgment;
- confirmed goals, experience, availability, equipment, preferences and limitations;
- saved intentions and a compact dated coaching record;
- previous versions and legacy import archives;
- exact activity-comment proposals and attempt state, when used.

Profiles do not duplicate Intervals history. Old candidate facts need confirmation;
old recovery reports are not current symptoms. With explicit memory permission,
useful confirmed context persists across agents, not entire chat transcripts.
Revision checks prevent silent overwrites; previous versions support undo.
This local undo does not remove a remotely posted comment.
Migration preserves source history and legacy plan meaning.

Relevant data may reach a hosted AI after acknowledgment. Allowlisted outputs
exclude credentials, GPS and unrelated account fields. Gitignore and local
storage are not a promise of local-only inference.

Progressive onboarding, subjective feedback and relevant life demands guide
personalisation. Reviews use dated, comparable evidence; research checks
current relevant science without sending private athlete details to public
search. See [coaching guidance](../references/coaching.md). These are agent
instructions, not scripted coaching analysis or a guarantee of compliance.

Fueling advice is conversational; there is no food-app connector or automated
nutrition reader. Food tracking and calorie targets are not required.
[Nutrition guidance](../references/nutrition.md) covers practical intake,
tolerance, uncertainty and referral boundaries.

Longer-term direction and review checkpoints use the existing private decision
record, while detailed workouts stay in the local plan. Dated response feedback
can inform tentative patterns, not automatic causal conclusions or permanent
athlete scores. Both use the existing consent, memory and revision rules;
no new private schema or automatic reminder service is introduced.

## Keep setup small

Clone the repository into the chosen AI CLI's skill folder, open the agent and
confirm skill discovery, then guide private setup and verify one bounded read-only
snapshot before coaching. No app build, custom installer, server, VPN or routine
editor is needed. Optional history-free packaging uses a fixed public-file
allowlist; it does not change licensing or certify old Git history free of private data.

This design supersedes the former custom gym/watch connectors and completed
workout uploader. Old private configurations are ignored, not reused as write
permission. Their data, signing keys, deployments and history are preserved;
stopping/removing live services is a separate approved operation.
