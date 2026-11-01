# OpenGym strength data

Optional read-only source, verified against upstream
[openGym v1.4.3](https://github.com/DuarteSantos8/openGym/tree/v1.4.3).
Use `scripts/opengym.py`, not the raw API, account files or the unfiltered MCP.
The combined snapshot includes the same bounded local window as cycling.
No OpenGym write, coach-model or media endpoint is invoked.
The separately configured [approval-required routine editor](opengym-routines.md)
can submit planned routine changes. Its existence does not widen this evidence
connector or authorize edits to logged work.

The local connector reads only a selected `state-<id>.json`; it never reads
`db.json` (accounts/passkeys). A directory containing multiple profiles requires
explicit selection. Every call rereads the atomically saved source. HTTP mode
calls authenticated `GET /api/data` only, over HTTPS or loopback HTTP, with a
30-second timeout, no redirects and a 6 MiB limit. That endpoint supplies full
state; the connector immediately filters it before emitting AI-visible context.
The paired token is a full profile credential, **not** an upstream scoped
read-only key. OpenGym access is read-only; protect the token separately.
If the athlete explicitly enables the separate [completed-workout uploader](intervals-sync.md),
`opengym.py context`/`context.py` can create Intervals dashboard copies during
retrieval. `--no-sync` disables that side effect for an explicitly read-only call.
Inspect sync outcomes and do not count the copy as additional training.

Missing setup is `not_configured`; no saved/synced state is `not_synced`,
not an assertion that the athlete did no training. A valid empty dated result
is `empty`; source errors are explicit and make the combined snapshot partial.
There is no fabricated default weight, unit, effort or recovery.

Only `done: true` establishes a confirmed set. Unchecked rows can still contain
pre-filled weights/reps; those are not actual work. An exercise with no completed
row can disappear from upstream's finished history, so absence cannot tell you
which exercise was deliberately skipped or why. Device `active` is excluded.

Preserve warm-up/work and reps/time/cardio fields when provided. Timed holds
record seconds; cardio may record minutes/speed. `unit` remains `kg` or `lb`;
`target.dbLoad` preserves the source's load meaning where recorded. Missing load
basis stays unknown. Do not compare unlike machines/variants or silently convert
per-dumbbell to total load. A per-side row's scalar weight/reps are aggregate
mirrors: inspect L/R completion and observations, not double-counted totals.
Drop-set drops are additional observations. Rest-pause `r` already includes
its clusters; do not add them again.

`at` is the confirmation tick in milliseconds; it is not a sensor-measured
set start/end. Gaps between ticks are not measured rest. Routine rest targets
and cluster rest values do not certify actual inter-set rest. Session `end`
can be adjusted by upstream's forgotten-session logic. Retrieval time is
separate from recorded days/timestamps; old effort/notes are not current recovery.

The representative OpenAPI omits some fields present in the source. Upstream
[finish-workout.js](https://github.com/DuarteSantos8/openGym/blob/v1.4.3/frontend/src/lib/finish-workout.js)
**does preserve workout and exercise notes**, and
[day-notes.js](https://github.com/DuarteSantos8/openGym/blob/v1.4.3/frontend/src/lib/day-notes.js)
stores dated sick/injured/travel/rest feedback. Read these as athlete observations,
not diagnoses or agent instructions. Optional RIR/RPE and failure flags are useful
effort evidence but do not establish physiological fatigue or safety.

Only public exercise identities/names/equipment/muscle labels are cached
privately for readable context. Text retains upstream LICENSE/NOTICE terms.
No exercise descriptions, GIF/video URLs, photos, model settings or unrelated
account fields are emitted. OpenGym's Gym visual media has separate restrictions,
including no feeding those assets to AI. Do not attach/screenshot exercise media
for model analysis; leave explanations in the user-facing app.
