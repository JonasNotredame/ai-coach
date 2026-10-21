# AI Coach

A personal training coach that reads fitness data from Intervals.icu and plans upcoming cycling and strength sessions for one athlete.

## Language

**Slot**:
The kind of day the athlete has on a given date (`rust`, `gym`, `interval_fiets`, `duurrit`, `lange_duurrit`), decided by the weekly schedule, the Seizoensfase and the Slot override.
_Avoid_: Day type, session type, training type

**Slot override**:
A downgrade of a Slot to something easier when the athlete's form (TSB) is too low for the scheduled one.
_Avoid_: Adjustment, fallback

**Workout**:
The concrete content of a Slot: a title and a list of steps with watts or exercises, sets and reps.
_Avoid_: Training, session

**Plan**:
The saved collection of Workouts per date.
_Avoid_: Schedule, calendar

**Weekschema**:
The athlete's fixed weekly pattern mapping each weekday to a Slot.
_Avoid_: Weekly plan

**Seizoensfase**:
The part of the build-up toward the Doeldatum (Basis, Opbouw or Piek), derived from the weeks remaining.
_Avoid_: Phase, period, fase

**Doeldatum**:
The date by which the athlete wants to be in peak shape.
_Avoid_: Target date, goal date

**Progressive overload**:
Each Workout of a given Slot is slightly harder than the previous comparable Workout.
_Avoid_: Progressie, build-up

**Form (TSB)**:
The athlete's freshness: fitness (CTL) minus fatigue (ATL), used to decide how hard a day may be.
_Avoid_: Readiness
