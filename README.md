# ai-coach

A personal AI training coach for [Intervals.icu](https://intervals.icu) that does two things.
It runs locally on [Ollama](https://ollama.com) with `qwen2.5-coder:32b`, and Intervals.icu
is only ever read.

## Setup

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

Create `.env`:

```
INTERVALS_ATHLETE_ID=i123456
INTERVALS_API_KEY=your_api_key_here
# optional: OLLAMA_URL, OLLAMA_MODEL (default qwen2.5-coder:32b)
```

## Usage

**1. Report on your latest training** (plans nothing):

```bash
venv/bin/python coach.py --report
```

**2. Plan a period you choose** (saved in `plan.json`; days already planned are skipped):

```bash
venv/bin/python coach.py                                  # next 28 days
venv/bin/python coach.py --days 7                         # next 7 days
venv/bin/python coach.py --from 2026-11-02 --to 2026-11-15
venv/bin/python coach.py --days 14 --replan               # also redo days already planned
```

Nothing runs automatically.

## Configuration

- [profile.yaml](profile.yaml): your goals, `weekschema` (weekday to Slot) and `doeldatum`.
  The Seizoensfase is derived from the weeks left until `doeldatum`, and FTP is read from Intervals.icu.
- [rules.md](rules.md): the coaching rules sent to the LLM.

## How it works

Slots, the TSB-based Slot override and the endurance rides are decided in code. Only
`interval_fiets` and `gym` Workouts are written by the LLM, and its output is validated and
retried. See [GLOSSARY.md](GLOSSARY.md) and [docs/adr](docs/adr).

Code: `coach.py` (CLI), `schedule.py`, `llm.py`, `intervals.py`, `plan.py`, `config.py`.

Activities synced through Strava expose almost no data via the Intervals.icu API, so the
report will be thin for those. Garmin-synced or directly uploaded activities have full data.
