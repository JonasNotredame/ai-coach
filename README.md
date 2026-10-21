# ai-coach

A personal AI training coach for [Intervals.icu](https://intervals.icu). It reads your
current fitness (CTL/ATL/TSB) and FTP from Intervals.icu, asks a locally running LLM
(Qwen, via [Ollama](https://ollama.com)) to decide tomorrow's training based on your
profile and training rules, and saves the result locally in `plan.json` (plus a readable `plan.png`).
Intervals.icu is **read-only** — nothing is ever written back to it.

```
[ Intervals.icu API ] ──(fitness, FTP, activities)──> [ coach.py ]
                                                              │
                                             (profile.yaml + rules.md)
                                                              ▼
[ plan.json (local) ]     <──(save workout)────── [ Qwen via Ollama ]
```

## Prerequisites

- Python 3
- [Ollama](https://ollama.com) running locally with a Qwen model pulled, e.g.:
  ```bash
  ollama pull qwen2.5-coder:32b
  ```
- An [Intervals.icu](https://intervals.icu) account and API key (Settings → Developer)

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```
INTERVALS_ATHLETE_ID=i123456
INTERVALS_API_KEY=your_api_key_here
```

Optional overrides (defaults shown):

```
OLLAMA_URL=http://localhost:11434/api/chat
OLLAMA_MODEL=qwen2.5-coder:32b
```

## Configuration

- **[profile.yaml](profile.yaml)** — your sports, goals, level, `weekschema` (a fixed
  weekly schedule: `rust`/`gym`/`interval_fiets`/`duurrit`/`lange_duurrit` per weekday),
  and your `doeldatum` (target date to be in shape). Progressive overload starts from the
  last comparable Workout in `plan.json`. The season phase (Basis/Opbouw/Piek) and weekly volume are **not** set
  manually — they're derived automatically from how many weeks remain until
  `doeldatum` (see "Season planning" below). The weekday-to-slot mapping is
  deterministic (decided in code, not by the LLM); the coach only fills in the concrete
  content of that slot. FTP is also _not_ set here — it's fetched live from your
  Intervals.icu sport settings, and used to compute exact wattage targets per power zone.
- **[rules.md](rules.md)** — the judgment rules sent to the LLM (English), split in
  sections: general progression, cycling/gym specificity (concrete watts/sets/reps)
  and what each Seizoensfase means. Only the sections relevant to the Slot are sent.
  TSB bands, the Slot override, the weekly gym cap and the endurance rides are
  enforced in code (see [docs/adr](docs/adr)).

## Usage

The coach does two things.

**1. Report on your latest training** (plans nothing):

```bash
venv/bin/python coach.py --report
```

**2. Plan a period of your choice.** With no options it plans the next 28 days (this is
what the daily job runs):

```bash
venv/bin/python coach.py                                  # next 28 days
venv/bin/python coach.py --days 7                         # next 7 days
venv/bin/python coach.py --from 2026-11-02 --to 2026-11-15
venv/bin/python coach.py --days 14 --replan               # also redo days already planned
venv/bin/python coach.py --show                           # show the saved plan (+ plan.png)
```

Days already in `plan.json` are left alone unless you pass `--replan`; tomorrow is always
refreshed with the latest fitness and weather. `--indoor` / `--outdoor` force tomorrow's
ride indoors/outdoors.

Code layout: `coach.py` (CLI), `schedule.py` (Slots, Slot override, endurance rides),
`llm.py` (Ollama calls, report, validation), `intervals.py` (Intervals.icu API),
`plan.py` (`plan.json` + `plan.png`), `config.py`. Vocabulary: see [GLOSSARY.md](GLOSSARY.md).

For each day planned, the Slot is resolved from `weekschema`, the weather forecast can
turn an outdoor ride into an indoor `VirtualRide`, and the concrete Workout is saved to
`plan.json`. Only `interval_fiets` and `gym` Slots call the LLM; `duurrit` and
`lange_duurrit` are built in code with a duration that grows weekly, and LLM output is
validated (retried up to 3 times). If TSB is too low the Slot is downgraded first
(< -10: intervals become an easy ride, < -20: rest).

## Season planning

The season phase (Basis/Opbouw/Piek) is derived automatically from how many weeks
remain until `doeldatum` in profile.yaml — more than 10 weeks out is Basis, 4-10 weeks
is Opbouw, 3 or fewer is Piek (see `rules.md`). Nothing needs to be updated by hand as
the season progresses. `weekschema` maps each weekday to a slot, decided in code (not
by the LLM) so your schedule is always respected exactly; the coach only fills in
_what_ that day's session looks like. In Basis phase, Friday's interval slot
automatically downgrades to an easy endurance ride (which may include a few sprints),
since you only do one quality session per week at that point in the season.

The plan is a **rolling 4-week window**, not a fixed one-off plan. Each run refreshes
only tomorrow and tops up the far edge of the window — it does not wipe and regenerate
already-planned days, so good future plans aren't needlessly redone just because you
trained today. To force a day to be re-planned, delete its entry from `plan.json`.

### Report on a finished training

`--report` has Qwen write a short Dutch report on your latest activity (how it went, what
it means for your form, one recommendation).

> **Data source matters.** Activities synced via **Strava** expose almost no data
> through the Intervals.icu API (no power/HR/RPE/load — just a timestamp), no matter
> which device recorded them. Activities synced via **Garmin Connect** (direct, with
> activity types selected in Intervals.icu → Settings → Garmin) or uploaded directly
> to Intervals.icu (e.g. a smart trainer app) come through with full data instead.
>
> Rides from the Garmin watch sync directly and get full data. Gym/strength sessions
> from the Samsung watch currently go out via Strava, so those will still show up as
> near-empty activities for `--analyze` — there's no direct Samsung-to-Intervals.icu
> sync available. If you want rich gym data too, log sets/reps/RPE manually in
> Intervals.icu after the session, or find an app that uploads `WeightTraining`
> activities to Intervals.icu directly instead of via Strava.

## How to talk to the coach

There's no chat interface — you "talk" to the AI coach by running `coach.py` with
different flags, and it talks back by printing to the terminal and saving the planned
workout to `plan.json`.

| You want to...                                 | Run this                                                                                                       |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Get/refresh tomorrow's plan                    | `python3 coach.py`                                                                                             |
| See the saved plan                             | `python3 coach.py --show`                                                                                      |
| Get your last session reviewed + plan tomorrow | `python3 coach.py --analyze`                                                                                   |
| Change what the coach should do                | Edit [profile.yaml](profile.yaml) or [rules.md](rules.md) — no restart needed, they're read fresh on every run |
| Check what the automated run did overnight     | `cat coach.log` / `cat coach.error.log`                                                                        |

The coach itself has no memory between runs beyond what's stored in Intervals.icu
(fitness data, FTP, past activities), `plan.json` and the two config files — every
run re-reads the current state and reasons from scratch.

## Daily automation

A launchd job runs plain `coach.py` every day at **20:00** as a safety net, so tomorrow
always has a plan even if you forget to run it manually. It's installed at
`~/Library/LaunchAgents/com.jonasnotredame.aicoach.plist`.

- Logs: `coach.log` / `coach.error.log` in this folder
- Disable: `launchctl unload ~/Library/LaunchAgents/com.jonasnotredame.aicoach.plist`
- Re-enable: `launchctl load ~/Library/LaunchAgents/com.jonasnotredame.aicoach.plist`
