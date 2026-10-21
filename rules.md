# Coaching rules

Only the sections relevant to the Slot and Seizoensfase are sent to the coach.
TSB bands, the Slot override, the weekly gym cap and the endurance rides are
enforced in code (see docs/adr/0001).

## General

- Progressive overload: each Workout must be slightly harder than the previous
  comparable Workout shown below (a bit longer intervals, more repetitions,
  higher watts, more reps/sets or higher RPE).
- Build up faster when the Doeldatum and a new Seizoensfase are close; build
  more gradually when many weeks remain.
- Workout text is written in Dutch.

## Specificity: cycling

- Every cycling Workout MUST contain concrete power targets in watts, computed
  from the given FTP and power zones. Never use a zone name without numbers.
- Good: "3x10min @ 225W (90% FTP), 5min Z2 recovery between blocks"
- Bad: "10min Z4 intervals"
- End with a short Z1 cooldown.

## Specificity: gym

- Every strength Workout MUST list concrete exercises with sets, reps and RPE,
  e.g. "4x8 Squat @ RPE 7-8, 3x10 Romanian Deadlift @ RPE 7".
- Focus on the upper body (primary goal), with some legs and core.

## Phase: Basis

- Low to moderate intensity, focus on aerobic endurance.
- One cycling quality block per week: a Z3 block that builds up weekly
  (e.g. 5x5min -> 4x8min -> 3x10min).

## Phase: Opbouw

- Higher intensity allowed on interval days, e.g. 4-6x4-8min at 91-120% FTP (Z4/Z5).

## Phase: Piek

- Shorter, sharper intervals with full recovery, race-specific efforts
  (e.g. 30/30s, sprints, 105-150% FTP).
