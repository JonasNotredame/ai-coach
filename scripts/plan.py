#!/usr/bin/env python3
"""Reversible local plan storage; saved entries are not completed activities."""
import argparse
import json

from config import DataError, VALID_WORKOUT_TYPES, parse_date, run_cli, utc_now
from storage import read_json, restore, save, versions
from validate_workout import validate


def load():
    plan, sha = read_json("plan.json", {})
    if not isinstance(plan, dict):
        raise DataError("Plan must map dates to entries; preserve and repair the original.")
    for day, entry in plan.items():
        parse_date(day)
        if not isinstance(entry, dict):
            raise DataError("Each plan entry must be a mapping.")
    return plan, sha


def snapshot(start=None, end=None):
    if start:
        parse_date(start)
    if end:
        parse_date(end)
    if start and end and start > end:
        raise DataError("Plan start must not be after its end.")
    plan, sha = load()
    return {"base_sha": sha, "entries": {
        day: entry for day, entry in sorted(plan.items())
        if (start is None or day >= start) and (end is None or day <= end)
    }, "completion_source": "Intervals.icu, not this plan"}


def execute(args):
    if args.command == "show":
        return snapshot(args.start, args.end)
    if args.command == "versions":
        return {"versions": versions("plan.json")}
    if args.command == "restore":
        return restore("plan.json", args.version, args.base_sha, args.reason)
    parse_date(args.date)
    plan, sha = load()
    if args.command == "get":
        return {"base_sha": sha, "entry": plan.get(args.date)}
    if args.command == "set":
        problem = validate(args.type, args.workout, args.duration_min)
        if problem:
            raise DataError(problem)
        if not args.title.strip():
            raise DataError("Title must be nonempty.")
        entry = dict(plan.get(args.date, {}))
        entry.update(title=args.title, workout=args.workout, type=args.type,
                     duration_min=args.duration_min, planned_at=utc_now(), change_reason=args.reason)
        if args.slot is not None:
            entry["slot"] = args.slot
        plan[args.date] = entry
    elif args.command == "remove":
        plan.pop(args.date, None)
    return save("plan.json", json.dumps(plan, indent=2, ensure_ascii=False,
                allow_nan=False).encode(), args.base_sha, args.reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show")
    show.add_argument("--from", dest="start")
    show.add_argument("--to", dest="end")
    get = sub.add_parser("get")
    get.add_argument("date")
    edit = sub.add_parser("set")
    edit.add_argument("date")
    edit.add_argument("--title", required=True)
    edit.add_argument("--workout", required=True)
    edit.add_argument("--type", required=True, choices=sorted(VALID_WORKOUT_TYPES))
    edit.add_argument("--slot", help="Optional legacy label; not a scheduling rule.")
    edit.add_argument("--duration-min", type=float)
    remove = sub.add_parser("remove")
    remove.add_argument("date")
    sub.add_parser("versions")
    revert = sub.add_parser("restore")
    revert.add_argument("version")
    for command in (edit, remove, revert):
        command.add_argument("--base-sha", required=True)
        command.add_argument("--reason", required=True)
    return execute(parser.parse_args())


if __name__ == "__main__":
    run_cli(main)
