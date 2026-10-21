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
  ollama pull qwen2.5:14b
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
OLLAMA_MODEL=qwen2.5:14b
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

Run manually whenever you want a plan for tomorrow:

```bash
source venv/bin/activate
python3 coach.py
```

Code layout: `coach.py` (CLI), `schedule.py` (Slots, Slot override, endurance rides),
`llm.py` (Ollama calls, validation), `intervals.py` (Intervals.icu API), `plan.py`
(`plan.json` + `plan.png`), `config.py`. Vocabulary: see [GLOSSARY.md](GLOSSARY.md).

This will:

1. Fetch your current CTL/ATL/TSB and FTP
2. Refresh **tomorrow's** workout with the latest fitness/weather (and `--analyze`
   feedback, if used) — this always runs, since tomorrow is what actually benefits
   from being up to date
3. Fill in any **empty days further out** in the rolling 4-week window — normally just
   the single new day that falls at the 4-week mark, so a normal run is only 1-2 LLM
   calls, not a full rebuild. Rest days and days already in `plan.json` are left alone.
4. For each day planned, resolve the fixed slot from `weekschema` (rest / gym /
   interval / long ride), check the weather forecast (an outdoor slot becomes an
   indoor trainer session (`VirtualRide`) if rain/storm is forecast, or if you pass
   `--indoor` for tomorrow), and ask the coach for the concrete content (exact wattage
   from your FTP, or sets/reps for gym) before saving it to `plan.json`. Only
   `interval_fiets` and `gym` Slots call the LLM; `duurrit`/`lange_duurrit` are built
   in code with a duration that grows weekly, and the output is validated (retried up
   to 3 times). If TSB is too low the Slot is downgraded first (< -10: intervals become
   an easy ride, < -20: rest).

Show the saved plan (also regenerates `plan.png`) without planning anything:

```bash
python3 coach.py --show
```

Force an indoor/trainer session for tomorrow regardless of the forecast:

```bash
python3 coach.py --indoor
```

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

### After finishing a training

Run with `--analyze` right after a session to summarise it (rule-based, no LLM, from
load/RPE/feel) and use that feedback when planning tomorrow:

```bash
python3 coach.py --analyze
```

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
