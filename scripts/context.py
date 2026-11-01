#!/usr/bin/env python3
"""Dated raw context snapshot, not a readiness score or coaching analysis."""
import argparse
import json
from datetime import timedelta

from config import DataError, local_today, parse_date, profile, run_cli, utc_now
from intervals import Client, require_consent, window
from plan import snapshot
from private import record_snapshot
import opengym
import health


def build(purpose, as_of=None, days=None, client=None, no_sync=False):
    require_consent()
    facts = profile()
    today = parse_date(as_of) if as_of else local_today(facts["facts"])
    oldest, newest = window(days if days is not None else (42 if purpose == "plan" else 3),
                            today.isoformat())
    client = client or Client()
    sources = {}
    operations = {
        "strength_training": lambda: opengym.read(oldest, newest, sync_enabled=False) if no_sync else opengym.read(oldest, newest),
        "activities": lambda: client.activities(oldest, newest),
        "wellness": lambda: client.wellness(oldest, newest),
        "power_profile": client.power_profile,
        "watch_health": lambda: health.read(oldest, newest),
    }
    for name, operation in operations.items():
        try:
            sources[name] = {"fetched_at": utc_now(), **operation()}
        except DataError as error:
            sources[name] = {"status": "error", "error": str(error), "fetched_at": utc_now()}
    partial = any(v["status"] in ("error", "partial") for v in sources.values())
    return {
        "status": "partial" if partial else "ok", "generated_at": utc_now(),
        "as_of_local_date": today.isoformat(), "timezone": facts["facts"].get("timezone"),
        "purpose": purpose, "profile": facts, "sources": sources,
        "plan": snapshot(oldest, (today + timedelta(days=6)).isoformat()),
        "coaching_record": record_snapshot(today.isoformat()),
        "evidence_notes": [
            "Records keep their source dates; successful retrieval is not proof of current recovery.",
            "Missing, explicit null, zero and empty lists are not interchangeable.",
            "Fields-filtered API lists omit nulls: absent fields may be null or unavailable at the source.",
            "Saved workouts are intentions, not evidence of completion.",
            "No physiological safety assessment or training prescription is performed by scripts.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--purpose", required=True, choices=("plan", "report"))
    parser.add_argument("--as-of", help="Explicit local date; otherwise confirmed profile timezone.")
    parser.add_argument("--days", type=int, help="Bounded custom history, default 42 for plan, 3 for report.")
    parser.add_argument("--no-sync", action="store_true", help="Retrieve evidence without any Intervals upload.")
    args = parser.parse_args()
    result = build(args.purpose, args.as_of, args.days, no_sync=args.no_sync)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    if result["status"] == "partial":
        raise SystemExit(1)


if __name__ == "__main__":
    run_cli(main)
