#!/usr/bin/env python3
"""Structural validation only; this does not assess physiological safety."""
import argparse
import json
import math

from config import VALID_WORKOUT_TYPES, run_cli


def validate(workout_type, workout, duration_min=None):
    if workout_type not in VALID_WORKOUT_TYPES:
        return "Unsupported workout type."
    if not isinstance(workout, str) or not workout.strip():
        return "Workout instructions must be nonempty text."
    if duration_min is not None and (
        isinstance(duration_min, bool) or not isinstance(duration_min, (int, float))
        or not math.isfinite(duration_min) or duration_min <= 0
    ):
        return "Duration must be a finite positive number or null."
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--type", required=True, choices=sorted(VALID_WORKOUT_TYPES))
    parser.add_argument("--workout", required=True)
    parser.add_argument("--duration-min", type=float)
    args = parser.parse_args()
    problem = validate(args.type, args.workout, args.duration_min)
    print(json.dumps({"structurally_valid": problem is None, "problem": problem,
                      "physiological_safety_assessed": False}))
    if problem:
        raise SystemExit(1)


if __name__ == "__main__":
    run_cli(main)
